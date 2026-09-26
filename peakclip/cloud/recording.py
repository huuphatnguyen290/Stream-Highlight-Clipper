import os
from concurrent.futures import ThreadPoolExecutor
from time import time
from typing import Any

from boto3.dynamodb.conditions import Key

from ..hls import Segment
from ..models import Stream
from ..recorder import SEGMENT_LIMIT, segment_name
from ..source import Fetch, https_fetch, resolve_media
from .catalog import numbers
from .telemetry import log, metric


def segment_key(stream: str, segment: Segment) -> dict[str, str]:
    return {"pk": f"SEGMENTS#{stream}", "sk": f"{round(segment.start * 1000):015}#{segment.sequence:010}"}


class Archive:
    def __init__(self, table: Any, s3: Any, bucket: str):
        self.table = table
        self.s3 = s3
        self.bucket = bucket

    def find(self, stream: str, start: float, end: float) -> list[Segment]:
        key = Key("pk").eq(f"SEGMENTS#{stream}") & Key("sk").between(
            f"{max(0, round((start-60)*1000)):015}", f"{round(end*1000):015}~",
        )
        params: dict[str, Any] = {"KeyConditionExpression": key, "ConsistentRead": True}
        segments = []
        while True:
            result = self.table.query(**params)
            segments.extend(Segment(int(row["sequence"]), float(row["start"]), float(row["duration"]),
                                    row["uri"], int(row["discontinuity"])) for row in result["Items"])
            if not (cursor := result.get("LastEvaluatedKey")):
                return segments
            params["ExclusiveStartKey"] = cursor

    def capture(self, stream: Stream, fetch: Fetch, now: float, retention: int = 600) -> int:
        playlist = resolve_media(stream.hls_url, fetch)
        candidates = [seg for seg in playlist if now - retention <= seg.end <= now + 30]
        if not candidates:
            return 0
        existing = {seg.uri for seg in self.find(stream.stream_id, candidates[0].start, candidates[-1].end)}

        def save(segment: Segment) -> int:
            uri = f"streams/{stream.stream_id}/segments/{segment_name(segment)}"
            if uri in existing:
                return 0
            data = fetch(segment.uri, SEGMENT_LIMIT)
            self.s3.put_object(Bucket=self.bucket, Key=uri, Body=data, ContentType="video/mp2t",
                               CacheControl="private, no-store")
            self.table.put_item(Item=numbers({
                **segment_key(stream.stream_id, segment), "start": segment.start, "sequence": segment.sequence,
                "duration": segment.duration, "uri": uri, "discontinuity": segment.discontinuity,
                "expires": int(segment.end) + retention,
            }))
            return 1

        with ThreadPoolExecutor(max_workers=8) as pool:
            return sum(pool.map(save, candidates))


def handler(event: dict[str, Any], context: Any) -> dict[str, int]:
    from .resources import catalog, client, table

    hosts = frozenset(os.environ.get("HLS_HOSTS", "").lower().split(",")) - {""}
    fetch = https_fetch(hosts)
    archive = Archive(table("SEGMENTS_TABLE"), client("s3"), os.environ["MEDIA_BUCKET"])
    count = errors = 0
    for stream in catalog().streams():
        try:
            count += archive.capture(stream, fetch, time())
        except Exception as exc:
            errors += 1
            log("archive_failed", streamId=stream.stream_id, errorType=type(exc).__name__)
    metric("Recorder", SegmentsArchived=count, ArchiveErrors=errors)
    return {"archived": count, "errors": errors}
