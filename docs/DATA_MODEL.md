# Data model

The API reads by key or index. DynamoDB table scans are unnecessary for the supported access patterns.

| Access pattern | Partition key | Sort key or index |
| --- | --- | --- |
| Stream catalog | `STREAMS` | `streamId` |
| Stream detector cursor | `STATE#streamId` | `DETECTOR` |
| Highlight or job by ID | `CLIP#clipId` | `METADATA` |
| Recent stream highlights | `streamPk = streamId` | `streamSk = detectedAt#clipId` on `stream` |
| Global recent highlights | `feedPk = HIGHLIGHTS` | `feedSk = detectedAt#clipId` on `feed` |
| Top engagement | Global or per-stream score key | Fixed-width ratio, detection time and clip ID on `score` or `stream-score` |
| Pending and running jobs | `jobPk = ACTIVE` | Due epoch and clip ID on sparse `jobs` |
| Engagement series | `TREND#streamId` | Window-end epoch |
| Latest simulator chat | `CHAT#streamId` | `LATEST` with one-hour TTL |
| Segment interval | `SEGMENTS#streamId` | Program date-time milliseconds and sequence |
| Chat contributions | `B#streamId#minute#stripe` | Event-time second |

Browsing uses cursor pagination. Recent time filters use the sort key directly. Score queries with time filters apply them to the fetched results and may have an empty page with a continuation cursor. Recent and score indexes can be eventually consistent while an individual clip uses a strongly consistent lookup.

## Aggregation and deduplication

Event IDs are immutable within a stream and event timestamps must stay stable on retry. A 128-bit event hash selects one of 32 DynamoDB stripes independently from Kinesis partitioning. The stripe row packs accepted event hashes and the distinct audience hashes for that second into binary attributes. The consumer queries the existing version, merges previously unseen events, and replaces the item with a conditional compare-and-swap. A lost write acknowledgement can replay safely within the lateness horizon. A replay with a changed timestamp violates the producer contract. The finite hash width introduces a theoretical collision risk.

DynamoDB deduplication takes place on aggregated contribution rows. PeakClip avoids a separate database item for each raw chat event. Dense stripes can approach the item budget and increased contention adds SDK round trips. Grouping records, increasing stripe count, switching to a durable append-only reduction, or avoiding per-event hashes for a protocol with stable shard checkpoints are different scaling choices with different failure semantics.

A failed DynamoDB write returns the contributing record sequence numbers to the event source mapping. Kinesis retries from the lowest failed sequence and can replay successful records after that position. Invalid events and events outside the processing watermark are counted and acknowledged. [Kinesis partial batch responses](https://docs.aws.amazon.com/lambda/latest/dg/services-kinesis-batchfailurereporting.html)

## Expiration

Bucket rows and engagement samples have a one-day TTL. The segment index has a ten-minute expiration and the S3 segment prefix has a one-day expiration. DynamoDB TTL and S3 expiry run asynchronously. Published clips are retained for 30 days in the demo and seven days in the benchmark. SQLite stores clip metadata locally and deletes engagement samples older than an hour during writes.
