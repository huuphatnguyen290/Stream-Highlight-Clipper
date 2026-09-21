from dataclasses import dataclass
from typing import Sequence

from .hls import Segment


class SegmentsUnavailable(Exception):
    pass


@dataclass(frozen=True, slots=True)
class ClipSelection:
    segments: tuple[Segment, ...]
    offset: float
    duration: float

    @property
    def aligned(self) -> bool:
        span = self.segments[-1].end - self.segments[0].start
        return self.offset <= 0.025 and abs(span - self.duration) <= 0.025


def select_clip(segments: Sequence[Segment], start: float, end: float) -> ClipSelection:
    if not 0 < end - start <= 180:
        raise ValueError("Clip duration must be greater than zero and at most 180 seconds")
    selected = tuple(sorted((seg for seg in segments if seg.start < end and seg.end > start),
                            key=lambda seg: seg.start))
    tolerance = 0.025
    if not selected or selected[0].start > start + tolerance or selected[-1].end < end - tolerance:
        raise SegmentsUnavailable("Clip interval is not fully retained yet")
    for prev, current in zip(selected, selected[1:]):
        if current.discontinuity != prev.discontinuity or abs(current.start - prev.end) > tolerance:
            raise SegmentsUnavailable("Clip crosses a gap or discontinuity")
    return ClipSelection(selected, max(0.0, start - selected[0].start), end - start)
