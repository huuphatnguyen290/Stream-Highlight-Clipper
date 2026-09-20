import math
from collections.abc import Mapping
from dataclasses import dataclass, fields


@dataclass(frozen=True, slots=True)
class DetectionConfig:
    window_seconds: int = 10
    baseline_seconds: int = 120
    spike_multiplier: float = 3
    minimum_messages: int = 30
    evaluation_interval_seconds: int = 1
    cooldown_seconds: int = 45
    allowed_lateness_seconds: int = 5
    pre_roll_seconds: int = 15
    post_roll_seconds: int = 15
    reaction_delay_seconds: int = 2

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if field.name == "spike_multiplier":
                if type(value) not in (float, int) or not math.isfinite(value) or not 1 < value <= 100:
                    raise ValueError("spike_multiplier must be greater than 1 and at most 100")
            elif type(value) is not int or not 0 <= value <= 3600:
                raise ValueError(f"{field.name} must be an integer from 0 to 3600")
        if min(self.window_seconds, self.baseline_seconds, self.minimum_messages,
               self.evaluation_interval_seconds, self.pre_roll_seconds + self.post_roll_seconds) < 1:
            raise ValueError("Windows, evaluation intervals, minimum counts and clip duration must be positive")
        if self.pre_roll_seconds + self.post_roll_seconds > 180:
            raise ValueError("Clips must be at most 180 seconds")

    def watermark(self, now: float) -> int:
        return math.floor(now - self.allowed_lateness_seconds)

    @classmethod
    def from_mapping(cls, values: Mapping[str, object]) -> "DetectionConfig":
        allowed = {field.name for field in fields(cls)}
        if unknown := set(values) - allowed:
            raise ValueError(f"Unknown detection fields: {', '.join(sorted(unknown))}")
        return cls(**values)  # type: ignore[arg-type]
