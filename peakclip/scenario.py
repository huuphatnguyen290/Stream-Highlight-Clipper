from dataclasses import dataclass
from hashlib import blake2s
from random import Random

from .events import ChatEvent


@dataclass(frozen=True)
class Burst:
    start: int
    duration: int
    multiplier: float
    ramp: bool = False

    def rate(self, second: int) -> float:
        elapsed = second - self.start
        if not 0 <= elapsed < self.duration:
            return 1
        if self.ramp:
            return 1 + (self.multiplier - 1) * (elapsed + 1) / self.duration
        return self.multiplier


def volume(second: int, baseline: int, bursts: tuple[Burst, ...]) -> int:
    return round(baseline * max((1, *(burst.rate(second) for burst in bursts))))


def events_for_second(
    stream: str, second: int, count: int, seed: int = 42, namespace: str = "scenario"
) -> list[ChatEvent]:
    rng = Random(f"{seed}:{stream}:{second}")
    tag = blake2s(f"{namespace}:{seed}:{stream}".encode(), digest_size=6).hexdigest()
    phrases = ("What a play!", "that timing", "GG", "Did anyone catch that?", "Let's go!")
    return [
        ChatEvent(
            f"{tag}-{second}-{index}",
            stream,
            f"viewer-{rng.randrange(1, 1001)}",
            rng.choice(phrases),
            second + (index * 1000 // count) / 1000,
            second + 1,
        )
        for index in range(count)
    ]
