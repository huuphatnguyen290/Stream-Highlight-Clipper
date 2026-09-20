import pytest

from peakclip.clock import timestamp
from peakclip.events import ChatEvent


def test_event_round_trip():
    event = ChatEvent("evt-1", "stream-1", "user-1", "That was incredible!", 1.5, 1.75)
    assert ChatEvent.decode(event.encode()) == event


@pytest.mark.parametrize("data", [b"[]", b"{}", b"bad json", b" " * 4097])
def test_reject_invalid_payload(data):
    with pytest.raises(ValueError):
        ChatEvent.decode(data)


def test_reject_naive_timestamp():
    with pytest.raises(ValueError, match="timezone"):
        timestamp("2026-12-04T18:30:00")
