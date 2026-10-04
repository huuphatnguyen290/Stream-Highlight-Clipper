import os
from time import sleep, time
from typing import Any

from ..producer import publish, publish_batches
from ..scenario import events_for_second
from .resources import catalog, client
from .telemetry import metric


def handler(event: dict[str, Any], context: Any) -> dict[str, int]:
    repository = catalog()
    stream = repository.get_stream(event["stream"])
    if stream is None:
        return {"published": 0}
    warmup = stream.config.baseline_seconds + 2
    if warmup > 650:
        raise ValueError("Cloud simulator requires a baseline of at most 648 seconds")
    duration, factor = int(event["seconds"]), float(event["multiplier"])
    started, sent = int(time()) + 1, 0
    for offset in range(warmup + duration + stream.config.window_seconds):
        second = started + offset
        sleep(max(0, second - time()))
        count = round(12 * factor) if warmup <= offset < warmup + duration else 12
        events = events_for_second(stream.stream_id, second, count, namespace=context.aws_request_id)
        successful = 0
        for batch in publish_batches(events):
            stats = publish(client("kinesis"), os.environ["CHAT_STREAM"], batch)
            successful += stats.successful
            metric("Producer", PublishedEvents=stats.successful, FailedEvents=stats.failed)
        sent += successful
        if successful == len(events):
            repository.store_demo_chat(stream.stream_id, [row.wire() for row in events[-20:]], second)
    return {"published": sent}
