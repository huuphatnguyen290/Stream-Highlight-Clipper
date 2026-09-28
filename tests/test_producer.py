from peakclip.producer import publish, publish_batches
from peakclip.scenario import events_for_second


def test_partitions_and_batch_limits():
    batches = list(publish_batches(events_for_second("one", 1, 1200)))
    assert [len(batch) for batch in batches] == [500, 500, 200]
    assert len({item["PartitionKey"] for item in batches[0]}) > 100


def test_partial_failure_only_retries_failed_records():
    class Client:
        calls = 0

        def put_records(self, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return {"Records": [{"ShardId": "a"}, {"ErrorCode": "ProvisionedThroughputExceededException"}]}
            assert len(kwargs["Records"]) == 1
            assert kwargs["Records"][0]["Data"] == b"retry"
            return {"Records": [{"ShardId": "b"}]}

    stats = publish(Client(), "test", [{"Data": b"first"}, {"Data": b"retry"}])
    assert (stats.successful, stats.retries, stats.throttled) == (2, 1, 1)
    assert stats.shards == {"a": 1, "b": 1}
