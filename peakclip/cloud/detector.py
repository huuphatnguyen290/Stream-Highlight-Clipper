import os
from dataclasses import asdict
from time import perf_counter, time
from typing import Any

from boto3.dynamodb.types import TypeSerializer
from botocore.exceptions import ClientError

from ..detection import DetectorState
from ..models import Stream, clip_dict, engagement
from ..windows import summarize
from .buckets import Buckets
from .catalog import Catalog, clip_row, json_body
from .telemetry import log, metric

SERIAL = TypeSerializer()


def attributes(values: dict[str, Any]) -> dict[str, Any]:
    return {key: SERIAL.serialize(value) for key, value in values.items()}


def evaluate_stream(catalog: Catalog, client: Any, buckets: Buckets, stream: Stream,
                    now: float, lateness: int) -> int:
    cfg = stream.config
    table = catalog.table
    state_key = {"pk": f"STATE#{stream.stream_id}", "sk": "DETECTOR"}
    stored = table.get_item(Key=state_key, ConsistentRead=True).get("Item")
    first_end = stream.started + cfg.window_seconds + cfg.baseline_seconds
    end = int(stored["cursor"]) + cfg.evaluation_interval_seconds if stored else first_end
    state = DetectorState(**{key: int(value) if key != "active" else value
                             for key, value in stored["detector"].items()}) if stored else DetectorState()
    watermark = min(int(now - max(cfg.allowed_lateness_seconds, lateness) - 2), end + 119)
    if end > watermark:
        return 0
    snapshots = buckets.read(stream.stream_id, end - cfg.window_seconds - cfg.baseline_seconds, watermark)
    previous = int(stored["cursor"]) if stored else None
    highlights = 0
    for window_end in range(end, watermark + 1, cfg.evaluation_interval_seconds):
        window = summarize(snapshots, window_end, cfg.window_seconds, cfg.baseline_seconds)
        clip = state.evaluate(stream.stream_id, window, cfg)
        state_write: dict[str, Any] = {
            "TableName": table.name,
            "Item": attributes({**state_key, "cursor": window_end, "detector": asdict(state)}),
            "ConditionExpression": "attribute_not_exists(pk)" if previous is None else "#cursor = :previous",
        }
        if previous is not None:
            state_write["ExpressionAttributeNames"] = {"#cursor": "cursor"}
            state_write["ExpressionAttributeValues"] = attributes({":previous": previous})
        trend = {"pk": f"TREND#{stream.stream_id}", "sk": f"{window_end:012}",
                 "body": json_body(engagement(window, cfg.spike_multiplier, clip)), "expires": window_end + 86400}
        transaction = [{"Put": state_write}, {"Put": {"TableName": table.name, "Item": attributes(trend)}}]
        if clip:
            transaction.append({"Put": {"TableName": table.name, "Item": attributes(clip_row(clip_dict(clip))),
                                        "ConditionExpression": "attribute_not_exists(pk)"}})
        try:
            client.transact_write_items(TransactItems=transaction)
        except ClientError as error:
            reasons = error.response.get("CancellationReasons", [])
            if reasons and reasons[0].get("Code") == "ConditionalCheckFailed":
                return highlights
            raise
        previous = window_end
        if clip:
            highlights += 1
            log("highlight_detected", streamId=stream.stream_id, clipId=clip.clip_id,
                windowId=window_end, spikeRatio=round(clip.ratio, 3))
            metric("Detector", DetectionLagMs=round((now - window_end) * 1000), Highlights=1)
    return highlights


def handler(event: dict[str, Any], context: Any) -> dict[str, int]:
    from .resources import bucket_table, catalog, client

    started = perf_counter()
    repository = catalog()
    count = sum(evaluate_stream(repository, client("dynamodb"), Buckets(bucket_table()), stream, time(),
                                int(os.environ.get("ALLOWED_LATENESS", "15")))
                for stream in repository.streams())
    metric("Detector", EvaluationDurationMs=round((perf_counter() - started) * 1000, 2))
    return {"highlights": count}
