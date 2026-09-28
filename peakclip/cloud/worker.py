import os
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, time
from typing import Any
from uuid import uuid4

from botocore.exceptions import ClientError

from ..boundaries import select_clip
from ..clock import identifier, timestamp
from ..models import JobStatus
from ..recorder import SEGMENT_LIMIT, atomic_write
from ..source import bounded
from ..video import encode
from .catalog import decode_clip, json_body
from .recording import Archive
from .telemetry import log, metric


def conditional(error: ClientError) -> bool:
    return error.response["Error"]["Code"] == "ConditionalCheckFailedException"


class Worker:
    def __init__(self, table: Any, archive: Archive):
        self.table = table
        self.archive = archive

    def claim(self, key: dict[str, str], token: str, now: int) -> dict[str, Any] | None:
        try:
            result = self.table.update_item(
                Key=key, UpdateExpression="SET #status=:working, lease=:lease, #token=:token ADD attempts :one",
                ConditionExpression="attribute_exists(pk) AND #status <> :done AND #status <> :failed "
                                    "AND (attribute_not_exists(lease) OR lease<=:now)",
                ExpressionAttributeNames={"#status": "status", "#token": "token"},
                ExpressionAttributeValues={":working": JobStatus.PROCESSING, ":done": JobStatus.COMPLETED,
                                           ":failed": JobStatus.FAILED, ":lease": now + 300, ":token": token,
                                           ":now": now, ":one": 1}, ReturnValues="ALL_NEW",
            )
        except ClientError as error:
            if conditional(error):
                return None
            raise
        return decode_clip(result["Attributes"])

    def transition(self, key: dict[str, str], token: str, status: JobStatus, clip: dict[str, Any]) -> bool:
        complete = status in {JobStatus.COMPLETED, JobStatus.FAILED}
        expression = "SET #status=:status, body=:body"
        values = {":status": status, ":body": json_body(clip), ":owner": token}
        if status == JobStatus.COMPLETED:
            expression += ", expires=:expires"
            values[":expires"] = int(time()) + int(os.environ.get("CLIP_RETENTION_DAYS", "30")) * 86400
        if complete:
            expression += " REMOVE jobPk, jobSk, lease, #token"
        elif status == JobStatus.RETRY:
            expression += " REMOVE lease, #token"
        try:
            self.table.update_item(Key=key, UpdateExpression=expression, ConditionExpression="#token=:owner",
                                   ExpressionAttributeNames={"#status": "status", "#token": "token"},
                                   ExpressionAttributeValues=values)
        except ClientError as error:
            if conditional(error):
                return False
            raise
        return True

    def process(self, clip_id: str) -> None:
        identifier(clip_id, "clipId")
        key = {"pk": f"CLIP#{clip_id}", "sk": "METADATA"}
        token = uuid4().hex
        clip = self.claim(key, token, int(time()))
        if not clip:
            return
        started = perf_counter()
        s3, bucket = self.archive.s3, self.archive.bucket
        stream = clip["streamId"]
        prefix = f"clips/{stream}/{clip_id}/{token}"
        uploaded = []
        try:
            start = timestamp(clip["clipStartAt"])
            end = timestamp(clip["clipEndAt"])
            selection = select_clip(self.archive.find(stream, start, end), start, end)
            with TemporaryDirectory(prefix="peakclip-") as directory:
                root = Path(directory)
                local = []
                total = 0
                for index, segment in enumerate(selection.segments):
                    item = s3.get_object(Bucket=bucket, Key=segment.uri)
                    with item["Body"] as content:
                        body = bounded(content.read, SEGMENT_LIMIT)
                    total += len(body)
                    if total > 512 * 1024 * 1024:
                        raise ValueError("Combined segment size exceeds workspace budget")
                    file = root / f"input-{index}.ts"
                    atomic_write(file, body)
                    local.append(replace(segment, uri=str(file)))
                info, artifacts, mode = encode(replace(selection, segments=tuple(local)), root, "fast")
                if not self.transition(key, token, JobStatus.UPLOADING, clip):
                    return
                upload_start = perf_counter()
                for artifact in artifacts:
                    uri = f"{prefix}/{artifact}"
                    s3.upload_file(str(root / artifact), bucket, uri, ExtraArgs={
                        "ContentType": "video/mp4" if artifact.endswith(".mp4") else "image/jpeg",
                        "CacheControl": "public, max-age=31536000, immutable",
                    })
                    uploaded.append({"Key": uri})
                metric("Worker", UploadDurationMs=round((perf_counter() - upload_start) * 1000))
                elapsed = perf_counter() - started
                published = self.transition(key, token, JobStatus.COMPLETED, {
                    **clip, "mediaPrefix": prefix, "files": artifacts, "durationSeconds": info.duration,
                    "width": info.width, "height": info.height, "processingMode": mode,
                    "completedAtEpoch": time(), "processingSeconds": round(elapsed, 3),
                })
                if not published and uploaded:
                    s3.delete_objects(Bucket=bucket, Delete={"Objects": uploaded})
                elif published:
                    log("clip_completed", clipId=clip_id, streamId=stream, jobId=clip_id)
                    metric("Worker", ClipDurationMs=round(elapsed * 1000), CompletedJobs=1)
        except Exception as exc:
            # A metadata-write timeout can leave its result ambiguous. Keep the files unless
            # the fenced failure transition proves this attempt did not finalize the job.
            failed = clip["attempts"] >= 5
            changed = self.transition(key, token, JobStatus.FAILED if failed else JobStatus.RETRY,
                                      {**clip, "lastError": type(exc).__name__})
            if changed and uploaded:
                s3.delete_objects(Bucket=bucket, Delete={"Objects": uploaded})
            log("clip_failed", clipId=clip_id, streamId=stream, errorType=type(exc).__name__, terminal=failed)
            metric("Worker", FailedAttempts=1, TerminalJobs=int(failed))
            if not failed:
                raise


def handler(event: dict[str, Any], context: Any) -> dict[str, list[dict[str, str]]]:
    from .resources import client, table

    archive = Archive(table("SEGMENTS_TABLE"), client("s3"), os.environ["MEDIA_BUCKET"])
    worker = Worker(table("CATALOG_TABLE"), archive)
    failures = []
    for message in event["Records"]:
        try:
            worker.process(message["body"])
        except Exception:
            failures.append({"itemIdentifier": message["messageId"]})
    return {"batchItemFailures": failures}
