import base64

from peakclip.cloud.consumer import consume
from peakclip.scenario import events_for_second


def item(event, sequence):
    return {"kinesis": {"data": base64.b64encode(event.encode()).decode(), "sequenceNumber": sequence}}


def test_consumer_reports_failed_sequences_and_drops_invalid_and_late_records():
    class Store:
        def write(self, stream, second, stripe, values):
            if stream == "broken":
                raise TimeoutError()
            return len(values), 0

    normal = events_for_second("one", 100, 1)[0]
    late = events_for_second("one", 80, 1)[0]
    broken = events_for_second("broken", 100, 1)[0]
    result = consume([item(normal, "1"), item(normal, "2"), item(late, "3"),
                      {"kinesis": {"data": "@!", "sequenceNumber": "4"}},
                      item(broken, "5")], Store(), 103, 5)
    assert result == {"batchItemFailures": [{"itemIdentifier": "5"}]}
