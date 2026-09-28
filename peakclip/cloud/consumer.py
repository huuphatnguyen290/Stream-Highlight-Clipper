import base64
import binascii
import os
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter, time
from typing import Any

from ..events import ChatEvent
from .buckets import Buckets, records, route
from .telemetry import log, metric


def consume(batch: list[dict[str, Any]], buckets: Buckets, now: float, lateness: int,
            max_bytes: int = 4096, request_id: str = "") -> dict[str, list[dict[str, str]]]:
    started = perf_counter()
    counts: Counter[str] = Counter()
    groups: dict[tuple[str, int, int], list[tuple[str, ChatEvent]]] = defaultdict(list)
    for record in batch:
        try:
            entry = record["kinesis"]
            event = ChatEvent.decode(base64.b64decode(entry["data"], validate=True), max_bytes)
        except (ValueError, KeyError, TypeError, binascii.Error, UnicodeError):
            counts["InvalidEvents"] += 1
            continue
        if event.at > now + 30:
            counts["InvalidEvents"] += 1
            continue
        # Replayed accepted data bypasses no state: finalized seconds are immutable.
        if int(event.at) < int(now - lateness):
            counts["LateEvents"] += 1
            continue
        groups[route(event)].append((entry["sequenceNumber"], event))

    def write(group: tuple[tuple[str, int, int], list[tuple[str, ChatEvent]]]) -> tuple[list[str], int, int]:
        key, rows = group
        try:
            unique, duplicates = buckets.write(*key, records(event for _, event in rows))
            return [], unique, duplicates + len(rows) - unique - duplicates
        except Exception as exc:
            log("bucket_write_failed", streamId=key[0], requestId=request_id, errorType=type(exc).__name__)
            return [sequence for sequence, _ in rows], 0, 0

    failures = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        for failed, unique, duplicate in pool.map(write, groups.items()):
            failures.extend({"itemIdentifier": sequence} for sequence in failed)
            counts["UniqueEvents"] += unique
            counts["DuplicateEvents"] += duplicate
    metric("Processor", **{"UniqueEvents": 0, "DuplicateEvents": 0, "InvalidEvents": 0, "LateEvents": 0,
           **counts}, EventsReceived=len(batch), FailedRecords=len(failures),
           BatchDurationMs=round((perf_counter() - started) * 1000, 2))
    return {"batchItemFailures": failures}


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    from .resources import bucket_table

    return consume(event["Records"], Buckets(bucket_table()), time(),
                   int(os.environ.get("ALLOWED_LATENESS", "15")),
                   int(os.environ.get("MAX_EVENT_BYTES", "4096")), context.aws_request_id)
