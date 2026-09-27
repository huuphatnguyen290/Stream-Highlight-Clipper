import json

from botocore.exceptions import ClientError

from peakclip.cloud import http
from peakclip.cloud.buckets import Buckets, records, route
from peakclip.scenario import events_for_second


def test_bucket_retry_does_not_increment_an_existing_event():
    class Table:
        row = {}
        raced = False

        def get_item(self, **kwargs):
            assert kwargs["ConsistentRead"]
            return {"Item": self.row} if self.row else {}

        def put_item(self, Item, **kwargs):
            if not self.raced:
                self.raced = True
                self.row = Item
                raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "PutItem")
            assert kwargs["ExpressionAttributeValues"] == {":prev": 1}
            self.row = Item

    table = Table()
    events = events_for_second("stream", 100, 1)
    key = route(events[0])
    assert Buckets(table).write(*key, records(events)) == (0, 1)
    assert table.row["count"] == 1
    assert Buckets(table).write(*key, records(events)) == (0, 1)


def test_gateway_strips_cloudfront_api_prefix(monkeypatch):
    class FakeCatalog:
        def streams(self):
            return []

    monkeypatch.setattr(http, "catalog", FakeCatalog)
    monkeypatch.setenv("MEDIA_BASE_URL", "")
    response = http.handler({"requestContext": {"http": {"method": "GET"}}, "rawPath": "/api/streams"},
                            type("Context", (), {"aws_request_id": "req"})())
    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"items": []}
