import random
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from ..events import ChatEvent, EventType
from ..producer import digest
from ..windows import Bucket

STRIPES = 32


def bucket_key(stream: str, second: int, stripe: int) -> dict[str, str]:
    return {"pk": f"B#{stream}#{second // 60}#{stripe:02}", "sk": f"{second:012}"}


def route(event: ChatEvent) -> tuple[str, int, int]:
    return event.stream_id, int(event.at), digest(event.event_id)[0] % STRIPES


def records(rows: Iterable[ChatEvent]) -> dict[bytes, bytes]:
    return {digest(event.event_id): digest(event.user_id) if event.kind == EventType.CHAT else b""
            for event in rows}


class Buckets:
    def __init__(self, table: Any):
        self.table = table

    def write(self, stream: str, second: int, stripe: int, incoming: dict[bytes, bytes]) -> tuple[int, int]:
        key = bucket_key(stream, second, stripe)
        if not incoming:
            return 0, 0
        for attempt in range(8):
            prior = self.table.get_item(Key=key, ConsistentRead=True).get("Item", {})
            seen = bytes(prior.get("seen", b""))
            known = {seen[i:i + 16] for i in range(0, len(seen), 16)}
            new = {event: user for event, user in incoming.items() if event not in known}
            if not new:
                return 0, len(incoming)
            users = bytes(prior.get("users", b""))
            chatters = [user for user in new.values() if user]
            users = b"".join(sorted({users[i:i + 16] for i in range(0, len(users), 16)} | set(chatters)))
            seen += b"".join(new)
            if len(seen) + len(users) > 360_000:
                raise ValueError("Aggregation stripe exceeded item budget")
            version = int(prior.get("version", 0))
            params: dict[str, Any] = {"ConditionExpression": "attribute_not_exists(pk)"}
            if version:
                params = {"ConditionExpression": "version = :prev", "ExpressionAttributeValues": {":prev": version}}
            item = {**key, "version": version + 1, "seen": seen,
                    "count": int(prior.get("count", 0)) + len(chatters), "expires": second + 24 * 3600}
            if users:
                item["users"] = users
            try:
                self.table.put_item(Item=item, **params)
                return len(new), len(incoming) - len(new)
            except ClientError as error:
                if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
                    raise
                sleep(random.uniform(0, 0.003 * (attempt + 1)))
        raise RuntimeError("Concurrent bucket write exhausted retries")

    def partition(self, stream: str, minute: int, stripe: int, start: int, end: int) -> Iterator[dict]:
        key = bucket_key(stream, minute * 60, stripe)
        params: dict[str, Any] = {
            "KeyConditionExpression": Key("pk").eq(key["pk"]) & Key("sk").between(f"{start:012}", f"{end-1:012}"),
            "ProjectionExpression": "sk,#count,users",
            "ExpressionAttributeNames": {"#count": "count"},
            "ConsistentRead": True,
        }
        while True:
            response = self.table.query(**params)
            yield from response["Items"]
            if not (cursor := response.get("LastEvaluatedKey")):
                return
            params["ExclusiveStartKey"] = cursor

    def read(self, stream: str, start: int, end: int) -> dict[int, Bucket]:
        buckets: dict[int, Bucket] = {}
        if end <= start:
            return buckets
        parts = [(minute, stripe) for minute in range(start // 60, (end - 1) // 60 + 1)
                 for stripe in range(STRIPES)]
        with ThreadPoolExecutor(max_workers=12) as pool:
            for items in pool.map(lambda part: list(self.partition(stream, *part, start, end)), parts):
                for item in items:
                    second = int(item["sk"])
                    bucket = buckets.setdefault(second, Bucket())
                    bucket.messages += int(item["count"])
                    users = bytes(item.get("users", b""))
                    bucket.users.update(users[i:i + 16].hex() for i in range(0, len(users), 16))
        return buckets
