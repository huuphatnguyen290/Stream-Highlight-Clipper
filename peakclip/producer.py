import random
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from hashlib import blake2s
from time import perf_counter, sleep
from typing import Any

from .events import ChatEvent


@dataclass
class PublishStats:
    attempted: int = 0
    successful: int = 0
    failed: int = 0
    retries: int = 0
    partial_batches: int = 0
    throttled: int = 0
    shards: Counter[str] = field(default_factory=Counter)
    latencies_ms: list[float] = field(default_factory=list)


def digest(value: str) -> bytes:
    return blake2s(value.encode(), digest_size=16).digest()


def publish_batches(events: Iterable[ChatEvent], partitions: int = 256,
                    payload_bytes: int = 4096) -> Iterator[list[dict[str, Any]]]:
    if not 1 <= partitions <= 4096 or not 256 <= payload_bytes <= 16384:
        raise ValueError("Unsupported partition or payload configuration")
    records: list[dict[str, Any]] = []
    size = 0
    for event in events:
        key = f"{event.stream_id}#{int.from_bytes(digest(event.event_id)[:4], 'big') % partitions}"
        data = event.encode()
        if len(data) > payload_bytes:
            raise ValueError("Encoded event exceeds configured payload size")
        record_bytes = len(data) + len(key.encode())
        if len(records) == 500 or size + record_bytes > 5 * 1024 * 1024:
            yield records
            records, size = [], 0
        records.append({"PartitionKey": key, "Data": data})
        size += record_bytes
    if records:
        yield records


def publish(client: Any, stream: str, records: list[dict[str, Any]], attempts: int = 5) -> PublishStats:
    stats = PublishStats(attempted=len(records))
    pending = records
    for attempt in range(attempts):
        start = perf_counter()
        results = client.put_records(StreamName=stream, Records=pending)["Records"]
        stats.latencies_ms.append((perf_counter() - start) * 1000)
        if len(results) != len(pending):
            raise RuntimeError("Kinesis returned an unexpected result count")
        remaining = []
        for record, result in zip(pending, results, strict=True):
            if error := result.get("ErrorCode"):
                remaining.append(record)
                stats.throttled += int(error == "ProvisionedThroughputExceededException")
            else:
                stats.successful += 1
                stats.shards[result["ShardId"]] += 1
        if not remaining:
            return stats
        stats.partial_batches += 1
        pending = remaining
        if attempt + 1 < attempts:
            stats.retries += len(pending)
            sleep(random.uniform(0, min(2, 0.05 * 2 ** attempt)))
    stats.failed = len(pending)
    return stats
