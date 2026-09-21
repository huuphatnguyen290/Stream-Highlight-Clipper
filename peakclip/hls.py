import math
import re
from dataclasses import dataclass
from urllib.parse import urljoin

from .clock import timestamp


@dataclass(frozen=True, slots=True)
class Segment:
    sequence: int
    start: float
    duration: float
    uri: str
    discontinuity: int

    @property
    def end(self) -> float:
        return self.start + self.duration


@dataclass(frozen=True, slots=True)
class Playlist:
    segments: tuple[Segment, ...]
    variants: tuple[tuple[int, str], ...]


def parse_playlist(text: str, url: str) -> Playlist:
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "#EXTM3U":
        raise ValueError("Invalid HLS playlist header")
    sequence = discontinuity = 0
    cursor: float | None = None
    duration: float | None = None
    bandwidth: int | None = None
    segments = []
    variants = []
    for raw in lines[1:]:
        line = raw.strip()
        if not line:
            continue
        tag, _, value = line.partition(":")
        if tag == "#EXT-X-MEDIA-SEQUENCE":
            sequence = int(value)
        elif tag == "#EXT-X-DISCONTINUITY-SEQUENCE":
            discontinuity = int(value)
        elif tag == "#EXT-X-DISCONTINUITY":
            discontinuity += 1
            cursor = None
        elif tag == "#EXT-X-PROGRAM-DATE-TIME":
            cursor = timestamp(value)
        elif tag == "#EXTINF":
            duration = float(value.partition(",")[0])
            if not math.isfinite(duration) or not 0 < duration <= 60:
                raise ValueError("Unsupported HLS segment duration")
        elif tag == "#EXT-X-STREAM-INF":
            match = re.search(r"(?:^|,)BANDWIDTH=(\d+)(?:,|$)", value)
            bandwidth = int(match[1]) if match else 0
        elif tag in {"#EXT-X-MAP", "#EXT-X-BYTERANGE", "#EXT-X-SESSION-KEY", "#EXT-X-GAP"}:
            raise ValueError(f"Unsupported HLS tag {tag}")
        elif tag == "#EXT-X-KEY" and value.partition(",")[0] != "METHOD=NONE":
            raise ValueError("Encrypted HLS is unsupported")
        elif not tag.startswith("#"):
            if bandwidth is not None:
                variants.append((bandwidth, urljoin(url, line)))
                bandwidth = None
                continue
            if duration is None or cursor is None:
                raise ValueError("HLS segment missing duration or program date-time anchor")
            segment = Segment(sequence, cursor, duration, urljoin(url, line), discontinuity)
            segments.append(segment)
            sequence += 1
            cursor = segment.end
            duration = None
    if not segments and not variants:
        raise ValueError("HLS playlist is empty")
    return Playlist(tuple(segments), tuple(sorted(variants)))
