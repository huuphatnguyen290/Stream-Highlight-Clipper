# Spike detection

For evaluation boundary `t`, sum chat messages in `[t − W, t)` and divide by `W`. For the baseline, sum messages in `[t − W − B, t − W)` and divide by `B`. The intervals are disjoint. Seconds with zero chat are part of the rate calculation. Reactions, donations, subscriptions, and emotes can be ingested as events. The primary signal counts chat messages.

The production defaults are a 10-second detection window, 120-second baseline, 3× threshold, and 30-message minimum. Detection starts after a full baseline and current window have elapsed. A zero baseline suppresses the ratio. The local demo uses a 20-second baseline and 5-second current window for a faster walkthrough.

If the rate meets or exceeds 3× baseline, the detector records one clip for that engagement episode. The state remains active while the ratio stays above the configured threshold. A returning spike must clear the cooldown and cannot overlap the preceding clip interval. Adjacent qualifying windows consequently share one clip. The clip anchors on the busiest second available at detection and shifts it backward by the reaction delay. The first elevated bucket and the busiest bucket are tracked separately.

## Event time and watermarks

The event timestamp identifies its one-second bucket. Processing time determines which seconds can be finalized. Late events within the accepted horizon can arrive out of order without changing the decision. Inputs older than the sealed cutoff are counted and dropped. AWS adds delivery slack ahead of the detector snapshot so in-flight writes can settle. The system exposes late-record counts and iterator age as indicators of data lost at this boundary.

## Synthetic comparisons

`peakclip/comparison.py` compares the 3× rule with EMA, rolling Z-score, median absolute deviation, unique chatter growth, emote frequency, keyword frequency, and a combined score. Seven deterministic scenarios include a harmless 2× increase, an exact threshold, separate events, an overlapping spike, a ramp, sustained activity, and a silent baseline.

The comparison matches detections to labeled intervals at most once each. Extra detections count as false positives, repeated matches count as duplicates, and unmatched intervals count as missed. The units are synthetic labels and synthetic one-second opportunities. The heuristic score is the multiplier, and the results describe the selected fixtures only.
