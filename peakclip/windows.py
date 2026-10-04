from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(slots=True)
class Bucket:
    messages: int = 0
    users: set[str] = field(default_factory=set)

    def add(self, user: str) -> None:
        self.messages += 1
        self.users.add(user)


@dataclass(frozen=True, slots=True)
class Window:
    end: int
    messages: int
    current_rate: float
    baseline_rate: float
    unique_users: int
    peak_second: int
    rise_second: int | None = None

    @property
    def ratio(self) -> float:
        return self.current_rate / self.baseline_rate if self.baseline_rate > 0 else 0


def summarize(buckets: Mapping[int, Bucket], end: int, current: int, history: int) -> Window:
    current_start = end - current
    baseline_count = sum(buckets[s].messages for s in range(current_start - history, current_start)
                         if s in buckets)
    active = [(s, buckets[s]) for s in range(current_start, end) if s in buckets]
    count = sum(bucket.messages for _, bucket in active)
    users = {user for _, bucket in active for user in bucket.users}
    peak = max(active, key=lambda pair: pair[1].messages, default=(end - 1, Bucket()))[0]
    baseline_rate = baseline_count / history
    rise = next((second for second, bucket in active if bucket.messages > baseline_rate), None)
    return Window(end, count, count / current, baseline_rate, len(users), peak, rise)
