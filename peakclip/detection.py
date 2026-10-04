from dataclasses import dataclass
from hashlib import sha256
from math import isclose

from .settings import DetectionConfig
from .windows import Window


@dataclass(frozen=True, slots=True)
class Highlight:
    clip_id: str
    stream_id: str
    detected_at: int
    spike_start: int
    peak_at: int
    clip_start: int
    clip_end: int
    current_rate: float
    baseline_rate: float
    ratio: float
    unique_users: int

    @property
    def duration(self) -> int:
        return self.clip_end - self.clip_start


@dataclass(slots=True)
class DetectorState:
    active: bool = False
    cooldown_until: int = 0
    previous_clip_end: int = 0

    def evaluate(self, stream: str, window: Window, config: DetectionConfig) -> Highlight | None:
        threshold = window.baseline_rate * config.spike_multiplier
        qualifies = (
            window.messages >= config.minimum_messages
            and window.baseline_rate > 0
            and (window.current_rate >= threshold or isclose(window.current_rate, threshold))
        )
        if not qualifies:
            self.active = False
            return None
        if self.active:
            return None
        self.active = True
        anchor = window.peak_second - config.reaction_delay_seconds
        start = anchor - config.pre_roll_seconds
        end = anchor + config.post_roll_seconds
        if window.end < self.cooldown_until or start < self.previous_clip_end:
            return None
        self.cooldown_until = window.end + config.cooldown_seconds
        self.previous_clip_end = end
        key = sha256(f"{stream}:{window.end}".encode()).hexdigest()[:24]
        return Highlight(key, stream, window.end,
                         window.rise_second if window.rise_second is not None else window.peak_second,
                         window.peak_second, start, end, window.current_rate, window.baseline_rate,
                         window.ratio, window.unique_users)
