import json
from dataclasses import asdict
from decimal import Decimal
from typing import Any

from boto3.dynamodb.conditions import Key

from ..clock import timestamp
from ..models import Stream
from ..settings import DetectionConfig

ACTIVE = "ACTIVE"


def json_body(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), allow_nan=False)


def stream_row(stream: Stream) -> dict[str, Any]:
    return {"pk": "STREAMS", "sk": stream.stream_id, "body": json_body(asdict(stream))}


def clip_row(clip: dict[str, Any]) -> dict[str, Any]:
    clip_id, stream, detected = clip["clipId"], clip["streamId"], clip["detectedAt"]
    ordered = f"{detected}#{clip_id}"
    return {
        "pk": f"CLIP#{clip_id}", "sk": "METADATA", "body": json_body(clip), "status": clip["status"],
        "attempts": 0, "feedPk": "HIGHLIGHTS", "feedSk": ordered, "streamPk": stream, "streamSk": ordered,
        "scorePk": "HIGHLIGHTS", "streamScorePk": stream,
        "scoreSk": f"{min(9_999_999_999, round(clip['spikeRatio'] * 10_000)):010}#{ordered}",
        "jobPk": ACTIVE, "jobSk": f"{int(timestamp(clip['clipEndAt'])):012}#{clip_id}",
        "due": int(timestamp(clip["clipEndAt"])),
    }


def decode_stream(row: dict[str, Any]) -> Stream:
    body = json.loads(row["body"])
    body["config"] = DetectionConfig.from_mapping(body["config"])
    return Stream(**body)


def decode_clip(row: dict[str, Any]) -> dict[str, Any]:
    return {**json.loads(row["body"]), "status": row["status"], "attempts": int(row["attempts"])}


class Catalog:
    def __init__(self, table: Any):
        self.table = table

    def streams(self) -> list[Stream]:
        return [decode_stream(row) for row in self.query_all(Key("pk").eq("STREAMS"), ConsistentRead=True)]

    def put_stream(self, stream: Stream) -> None:
        self.table.put_item(Item=stream_row(stream), ConditionExpression="attribute_not_exists(pk)")

    def get_stream(self, stream: str) -> Stream | None:
        row = self.table.get_item(Key={"pk": "STREAMS", "sk": stream}, ConsistentRead=True).get("Item")
        return decode_stream(row) if row else None

    def get_clip(self, clip: str) -> dict[str, Any] | None:
        row = self.table.get_item(Key={"pk": f"CLIP#{clip}", "sk": "METADATA"}, ConsistentRead=True).get("Item")
        return decode_clip(row) if row else None

    def query_all(self, condition: Any, **kwargs: Any) -> list[dict[str, Any]]:
        rows = []
        while True:
            response = self.table.query(KeyConditionExpression=condition, **kwargs)
            rows.extend(response["Items"])
            if not (key := response.get("LastEvaluatedKey")):
                return rows
            kwargs["ExclusiveStartKey"] = key

    def trend(self, stream: str, limit: int) -> list[dict[str, Any]]:
        result = self.table.query(KeyConditionExpression=Key("pk").eq(f"TREND#{stream}"),
                                  ScanIndexForward=False, Limit=limit)
        return [json.loads(row["body"]) for row in reversed(result["Items"])]

    def store_demo_chat(self, stream: str, messages: list[dict[str, str]], second: int) -> None:
        self.table.put_item(Item={"pk": f"CHAT#{stream}", "sk": "LATEST", "expires": second + 3600,
                                  "body": json_body(messages)})

    def demo_chat(self, stream: str) -> list[dict[str, str]]:
        item = self.table.get_item(Key={"pk": f"CHAT#{stream}", "sk": "LATEST"}).get("Item")
        return json.loads(item["body"]) if item else []

    def highlights(self, stream: str | None, sort: str, after: Any, limit: int,
                   start: str | None = None, end: str | None = None
                   ) -> tuple[list[dict[str, Any]], dict[str, str] | None]:
        if sort == "score":
            index, pk, sk = ("stream-score", "streamScorePk", "scoreSk") if stream else ("score", "scorePk", "scoreSk")
        else:
            index, pk, sk = ("stream", "streamPk", "streamSk") if stream else ("feed", "feedPk", "feedSk")
        condition = Key(pk).eq(stream or "HIGHLIGHTS")
        if sort == "recent":
            if start and end:
                condition &= Key(sk).between(start, end + "~")
            elif start:
                condition &= Key(sk).gte(start)
            elif end:
                condition &= Key(sk).lte(end + "~")
        query: dict[str, Any] = {"IndexName": index, "KeyConditionExpression": condition,
                                 "ScanIndexForward": False, "Limit": limit}
        if after:
            if not isinstance(after, dict) or set(after) != {"pk", "sk", pk, sk} or not all(
                isinstance(value, str) for value in after.values()
            ):
                raise ValueError("Invalid highlight cursor")
            query["ExclusiveStartKey"] = after
        result = self.table.query(**query)
        items = [decode_clip(row) for row in result["Items"]]
        if sort == "score":
            items = [clip for clip in items if (not start or clip["detectedAt"] >= start)
                     and (not end or clip["detectedAt"] <= end)]
        return items, result.get("LastEvaluatedKey")

    def pending(self, limit: int) -> list[dict[str, Any]]:
        result = self.table.query(IndexName="jobs", KeyConditionExpression=Key("jobPk").eq(ACTIVE), Limit=limit)
        return [decode_clip(row) for row in result["Items"]]


def numbers(item: dict[str, Any]) -> dict[str, Any]:
    return {key: Decimal(str(value)) if isinstance(value, float) else value for key, value in item.items()}
