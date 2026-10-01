from dataclasses import dataclass
from functools import lru_cache
from statistics import fmean, median, pstdev
from typing import Any

from .scenario import Burst, volume

WINDOW = 10
BASELINE = 60
COOLDOWN = 45
METHODS = ("3× sliding window", "Exponential moving average", "Rolling Z-score", "Median absolute deviation",
           "Unique chatter growth", "Emote frequency", "Keyword frequency", "Combined engagement")


@dataclass(frozen=True)
class Case:
    name: str
    baseline: int
    bursts: tuple[Burst, ...]
    expected: tuple[tuple[int, int], ...]


CASES = (
    Case("subthreshold 2x", 20, (Burst(100, 15, 2),), ()),
    Case("exact threshold", 20, (Burst(100, 15, 3),), ((100, 124),)),
    Case("two isolated bursts", 20, (Burst(100, 12, 5), Burst(220, 15, 4)), ((100, 121), (220, 244))),
    Case("sustained", 16, (Burst(100, 45, 5),), ((100, 154),)),
    Case("overlapping bursts", 12, (Burst(100, 20, 4), Burst(110, 22, 6)), ((100, 141),)),
    Case("ramp", 18, (Burst(100, 21, 6, True),), ((100, 129),)),
    Case("near silent", 0, (Burst(100, 16, 5),), ()),
)


def match_detections(found: list[int], expected: tuple[tuple[int, int], ...]) -> dict[str, Any]:
    claimed = set()
    duplicates = 0
    delays = []
    for at in found:
        match = next((index for index, (start, end) in enumerate(expected) if start <= at <= end), None)
        if match is not None:
            if match in claimed:
                duplicates += 1
            else:
                claimed.add(match)
                delays.append(at - expected[match][0])
    return {"truePositives": len(claimed), "falsePositives": len(found) - len(claimed),
            "missed": len(expected) - len(claimed), "duplicates": duplicates, "delays": delays}


def signals(history: list[int], now: int, emotes: int, keywords: int,
            chatter_count: int, normal_chatters: int) -> tuple[bool, ...]:
    rate = fmean(history)
    ema = float(history[0])
    for value in history[1:]:
        ema = .06 * value + .94 * ema
    center = median(history)
    spread = max(1, 1.4826 * median(abs(value - center) for value in history))
    ratio = now / rate if rate else 0
    engagement_score = ratio * .55 + chatter_count / max(normal_chatters, 1) * .25 + (
        emotes + keywords
    ) / max(rate, 1) * .2
    return (
        ratio >= 3, ema > 0 and now / ema >= 3, (now - rate) / max(1, pstdev(history)) >= 5 and ratio >= 2,
        (now - center) / spread >= 6 and ratio >= 2,
        chatter_count >= 2.5 * max(normal_chatters, 1), emotes >= .95 * rate and emotes >= 5,
        keywords >= .65 * rate and keywords >= 5, engagement_score >= 2.5,
    )


@lru_cache(maxsize=1)
def comparison() -> dict[str, Any]:
    samples: dict[str, list[dict[str, Any]]] = {name: [] for name in METHODS}
    for case in CASES:
        timeline = [volume(second, case.baseline, case.bursts) for second in range(275)]
        found: list[list[int]] = [[] for _ in METHODS]
        active = [False] * len(METHODS)
        for end in range(BASELINE + WINDOW, len(timeline)):
            reference = timeline[end-WINDOW-BASELINE:end-WINDOW]
            current = timeline[end-WINDOW:end]
            current_rate = fmean(current)
            burst = current_rate >= 2.5 * case.baseline
            decisions = signals(reference, current_rate, round(current_rate * (.36 if burst else .12)),
                                round(current_rate * (.22 if burst else .08)),
                                round(current_rate * (.85 if burst else .7)), round(case.baseline * .7))
            for index, decision in enumerate(decisions):
                qualifies = sum(current) >= 30 and sum(reference) > 0 and decision
                if qualifies and not active[index] and (not found[index] or end - found[index][-1] >= COOLDOWN):
                    found[index].append(end)
                active[index] = qualifies
        for index, name in enumerate(METHODS):
            samples[name].append({"case": case.name, "detections": found[index],
                                  **match_detections(found[index], case.expected)})
    results = {}
    for name, rows in samples.items():
        totals = {key: sum(row[key] for row in rows) for key in ("truePositives", "falsePositives",
                                                                "missed", "duplicates")}
        true, false, missed = (totals[key] for key in ("truePositives", "falsePositives", "missed"))
        precision, recall = true / max(1, true + false), true / max(1, true + missed)
        delays = [value for row in rows for value in row["delays"]]
        opportunities = len(CASES) * (275 - BASELINE - WINDOW)
        results[name] = {
            **totals, "precision": precision, "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0,
            "falsePositiveRate": false / max(1, opportunities - true - missed),
            "missRate": missed / max(1, true + missed),
            "duplicateRate": totals["duplicates"] / max(1, true + false),
            "meanDelaySeconds": fmean(delays) if delays else None, "cases": rows,
        }
    return {"dataset": "Seven deterministic chat-volume scenarios with synthetic chatter, emote and keyword signals",
            "results": results}
