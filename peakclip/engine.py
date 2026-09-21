from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from heapq import heappop, heappush
from math import floor

from .detection import DetectorState, Highlight
from .events import ChatEvent, EventType
from .settings import DetectionConfig
from .windows import Bucket, Window, summarize


@dataclass
class Engine:
    stream: str
    started: int
    config: DetectionConfig
    next_end: int = field(init=False)
    sealed: int = field(init=False)
    detector: DetectorState = field(default_factory=DetectorState)
    buckets: dict[int, Bucket] = field(default_factory=dict)
    seen: set[str] = field(default_factory=set)
    expiry: list[tuple[int, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.next_end = self.started + self.config.baseline_seconds + self.config.window_seconds
        self.sealed = self.started

    def ingest(self, events: Iterable[ChatEvent], now: float) -> Counter[str]:
        counts: Counter[str] = Counter()
        cutoff = max(self.sealed, self.config.watermark(now))
        for event in events:
            if event.stream_id != self.stream or event.at > now + 30:
                counts["invalid"] += 1
                continue
            if event.event_id in self.seen:
                counts["duplicate"] += 1
                continue
            second = floor(event.at)
            if second < cutoff:
                counts["late"] += 1
                continue
            self.seen.add(event.event_id)
            heappush(self.expiry, (second, event.event_id))
            counts["unique"] += 1
            if event.kind == EventType.CHAT:
                self.buckets.setdefault(second, Bucket()).add(event.user_id)
        return counts

    def advance(self, now: float) -> list[tuple[Window, Highlight | None]]:
        cfg = self.config
        self.sealed = max(self.sealed, cfg.watermark(now))
        output = []
        while self.next_end <= self.sealed:
            window = summarize(self.buckets, self.next_end, cfg.window_seconds, cfg.baseline_seconds)
            output.append((window, self.detector.evaluate(self.stream, window, cfg)))
            self.next_end += cfg.evaluation_interval_seconds
        oldest = self.next_end - cfg.window_seconds - cfg.baseline_seconds
        self.buckets = {second: bucket for second, bucket in self.buckets.items() if second >= oldest}
        while self.expiry and self.expiry[0][0] < self.sealed:
            _, event_id = heappop(self.expiry)
            self.seen.remove(event_id)
        return output
