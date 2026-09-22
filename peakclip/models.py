from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any

from .clock import iso
from .detection import Highlight
from .settings import DetectionConfig
from .windows import Window


class JobStatus(StrEnum):
    DETECTED = "DETECTED"
    WAITING = "WAITING_FOR_SEGMENTS"
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    UPLOADING = "UPLOADING"
    COMPLETED = "COMPLETED"
    RETRY = "RETRYABLE_FAILURE"
    FAILED = "TERMINAL_FAILURE"


PENDING = (JobStatus.DETECTED, JobStatus.WAITING, JobStatus.QUEUED, JobStatus.RETRY)


@dataclass(frozen=True, slots=True)
class Stream:
    stream_id: str
    title: str
    started: int
    hls_url: str
    category: str = "Simulation"
    config: DetectionConfig = DetectionConfig()

    def public(self) -> dict[str, Any]:
        return {
            "streamId": self.stream_id,
            "title": self.title,
            "startedAt": iso(self.started),
            "status": "LIVE",
            "hlsUrl": self.hls_url,
            "category": self.category,
            "detection": asdict(self.config),
        }


def clip_dict(clip: Highlight, status: JobStatus = JobStatus.DETECTED) -> dict[str, Any]:
    return {
        "clipId": clip.clip_id,
        "jobId": clip.clip_id,
        "streamId": clip.stream_id,
        "detectedAt": iso(clip.detected_at),
        "spikeStartAt": iso(clip.spike_start),
        "peakAt": iso(clip.peak_at),
        "clipStartAt": iso(clip.clip_start),
        "clipEndAt": iso(clip.clip_end),
        "durationSeconds": clip.duration,
        "currentChatRate": clip.current_rate,
        "baselineChatRate": clip.baseline_rate,
        "spikeRatio": clip.ratio,
        "uniqueChatters": clip.unique_users,
        "score": round(clip.ratio, 4),
        "status": str(status),
        "attempts": 0,
    }


def engagement(window: Window, multiplier: float, clip: Highlight | None) -> dict[str, Any]:
    return {
        "windowEnd": window.end,
        "at": iso(window.end),
        "currentRate": window.current_rate,
        "baselineRate": window.baseline_rate,
        "threshold": window.baseline_rate * multiplier,
        "ratio": window.ratio,
        "highlightId": clip.clip_id if clip else None,
    }
