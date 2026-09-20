import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .clock import identifier, iso, timestamp


class EventType(StrEnum):
    CHAT = "CHAT_MESSAGE"
    REACTION = "REACTION"
    EMOTE = "EMOTE"
    DONATION = "DONATION"
    SUBSCRIPTION = "SUBSCRIPTION"


@dataclass(frozen=True, slots=True)
class ChatEvent:
    event_id: str
    stream_id: str
    user_id: str
    message: str
    at: float
    received_at: float
    kind: EventType = EventType.CHAT
    source: str = "simulator"

    @classmethod
    def decode(cls, payload: bytes, max_bytes: int = 4096) -> "ChatEvent":
        if len(payload) > max_bytes:
            raise ValueError("Event exceeds payload size limit")
        data: Any = json.loads(payload)
        if not isinstance(data, dict):
            raise ValueError("Event must be an object")
        try:
            message = data["message"]
            if not isinstance(message, str) or len(message) > 2048:
                raise ValueError("Invalid message")
            event = cls(
                identifier(data["eventId"], "eventId"),
                identifier(data["streamId"], "streamId"),
                identifier(data["userId"], "userId"),
                message,
                timestamp(data["timestamp"]),
                timestamp(data["receivedAt"]),
                EventType(data["eventType"]),
                identifier(data["source"], "source"),
            )
        except (KeyError, TypeError, OverflowError, OSError) as exc:
            raise ValueError("Invalid event fields") from exc
        if event.at > event.received_at + 30:
            raise ValueError("Event timestamp is too far ahead of receipt")
        return event

    def wire(self) -> dict[str, str]:
        return {
            "eventId": self.event_id,
            "streamId": self.stream_id,
            "userId": self.user_id,
            "message": self.message,
            "timestamp": iso(self.at),
            "receivedAt": iso(self.received_at),
            "eventType": self.kind.value,
            "source": self.source,
        }

    def encode(self) -> bytes:
        return json.dumps(self.wire(), separators=(",", ":"), ensure_ascii=False).encode()
