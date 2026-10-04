import os
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from time import time
from typing import Any
from urllib.parse import urlsplit

from botocore.exceptions import ClientError

from ..api import ApiError
from ..models import Stream
from ..settings import DetectionConfig
from ..source import approved_url
from .catalog import json_body
from .resources import catalog, client


@lru_cache(maxsize=1)
def admin_token() -> str:
    name = os.environ.get("ADMIN_SECRET", "")
    return client("secretsmanager").get_secret_value(SecretId=name)["SecretString"] if name else ""


class CloudControl:
    def add_stream(self, stream: str, title: str, category: str, body: dict[str, Any]) -> Stream:
        source = body.get("hlsUrl")
        if not isinstance(source, str) or len(source) > 2048:
            raise ValueError("An approved HLS source URL is required")
        if urlsplit(source).query:
            raise ValueError("Register a playback-safe playlist URL without credentials or query secrets")
        approved_url(source, frozenset(os.environ.get("HLS_HOSTS", "").lower().split(",")) - {""})
        config = body.get("detection", {})
        if not isinstance(config, dict):
            raise ValueError("Detection settings must be an object")
        created = Stream(stream, title, int(time()), source, category, DetectionConfig.from_mapping(config))
        try:
            catalog().put_stream(created)
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ApiError(409, "Stream already exists") from error
            raise
        return created

    def simulate(self, stream: str, multiplier: float, duration: int,
                 changes: dict[str, object]) -> dict[str, Any]:
        if changes:
            raise ValueError("Set cloud detection settings when registering the stream")
        client("lambda").invoke(
            FunctionName=os.environ["SIMULATOR_FUNCTION"], InvocationType="Event",
            Payload=json_body({"stream": stream, "multiplier": multiplier, "seconds": duration}).encode(),
        )
        return {"streamId": stream, "multiplier": multiplier, "seconds": duration}

    def recent_chat(self, stream: str) -> list[dict[str, str]]:
        return catalog().demo_chat(stream)

    def metrics(self) -> dict[str, Any]:
        now = datetime.now(UTC)
        specs = [
            ("ingested", "AWS/Kinesis", "IncomingRecords", "StreamName", os.environ["CHAT_STREAM"], "Sum"),
            ("processed", "PeakClip", "UniqueEvents", "Service", "Processor", "Sum"),
            ("batchMs", "PeakClip", "BatchDurationMs", "Service", "Processor", "Average"),
            ("iteratorAgeMs", "AWS/Lambda", "IteratorAge", "FunctionName", os.environ["PROCESSOR_NAME"], "Maximum"),
            ("bucketThrottles", "AWS/DynamoDB", "ThrottledRequests", "TableName", os.environ["BUCKETS_TABLE"], "Sum"),
            ("queueDepth", "AWS/SQS", "ApproximateNumberOfMessagesVisible", "QueueName",
             os.environ["JOBS_QUEUE_NAME"], "Maximum"),
        ]
        if distribution := os.environ.get("CDN_DISTRIBUTION"):
            specs.append(("cacheHitRate", "AWS/CloudFront", "CacheHitRate", "DistributionId",
                          distribution, "Average"))
        queries = []
        for label, namespace, metric, dimension, value, statistic in specs:
            dimensions = [{"Name": dimension, "Value": value}]
            if namespace == "AWS/CloudFront":
                dimensions.append({"Name": "Region", "Value": "Global"})
            if label == "bucketThrottles":
                dimensions.append({"Name": "Operation", "Value": "PutItem"})
            queries.append({"Id": label.lower(), "MetricStat": {"Metric": {
                "Namespace": namespace, "MetricName": metric, "Dimensions": dimensions,
            }, "Period": 60, "Stat": statistic}})
        response = client("cloudwatch").get_metric_data(
            MetricDataQueries=queries, StartTime=now - timedelta(minutes=15), EndTime=now,
        )
        return {"environment": "aws", "series": {row["Id"]: [
            {"at": at.isoformat(), "value": value} for at, value in zip(row["Timestamps"], row["Values"], strict=True)
        ] for row in response["MetricDataResults"]}}
