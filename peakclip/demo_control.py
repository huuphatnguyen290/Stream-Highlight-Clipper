from typing import Any

from .demo import Demo
from .models import Stream


class DemoControl:
    def __init__(self, demo: Demo):
        self.demo = demo

    def add_stream(self, stream: str, title: str, category: str, _body: dict[str, Any]) -> Stream:
        return self.demo.add_stream(stream, title, category)

    def simulate(self, stream: str, multiplier: float, duration: int,
                 changes: dict[str, object]) -> dict[str, Any]:
        return self.demo.simulate(stream, multiplier, duration, changes)

    def recent_chat(self, stream: str) -> list[dict[str, str]]:
        with self.demo.lock:
            return list(self.demo.chat.get(stream, []))

    def metrics(self) -> dict[str, Any]:
        with self.demo.lock:
            return {"environment": "local", "eventCounts": dict(self.demo.counts)}
