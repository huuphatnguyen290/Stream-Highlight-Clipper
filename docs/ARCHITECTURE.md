# Architecture

PeakClip aggregates livestream chat by event time, detects engagement spikes against an earlier baseline, and generates MP4 clips for browser playback.

```mermaid
flowchart LR
  Producer[Chat producer] --> Kinesis[Kinesis Data Streams]
  Kinesis --> Consumer[Batch consumer Lambda]
  Consumer --> Buckets[(DynamoDB aggregation buckets)]
  Buckets --> Detector[Scheduled detector Lambda]
  Detector --> Catalog[(DynamoDB catalog and dispatch state)]
  Catalog --> Dispatcher[Dispatcher Lambda]
  Dispatcher --> Queue[SQS clip queue]
  Queue --> Worker[FFmpeg container Lambda]
  HLS[Approved HLS playlist] --> Recorder[Recorder Lambda]
  Recorder --> Index[(DynamoDB segment index)]
  Recorder --> Media[(Private S3 media)]
  Index --> Worker
  Media --> Worker
  Worker --> Media
  Worker --> Catalog
  Catalog --> API[API Gateway and Lambda]
  API --> CDN[CloudFront]
  Media --> CDN
  CDN --> App[React viewer]
```

## Local execution

The Python process starts FFmpeg HLS producers, emits deterministic chat as wall-clock time advances, and evaluates one engine per stream. It records HLS media to rolling directories and saves engagement, metadata, and lease state in SQLite. A dedicated worker thread renders clips while the detector keeps consuming chat. Vite or Nginx proxies the API and local media to the React app. Docker Compose wraps the same modules and keeps data in a named volume.

## AWS execution

The CDK stack provisions independent functions for chat ingestion, detector, segment capture, outbox dispatch, FFmpeg processing, administrative simulation, and HTTP. SQS sets a scaling boundary between chat and FFmpeg. The CloudFront distribution serves the web app and completed media from private S3 origins using OAC. Its API behavior forwards the viewer request to API Gateway with caching disabled.

A one-minute EventBridge cadence drives capture, detection, and dispatch. These schedules run independently, so a capture tick can land after the first attempt for a clip. Segment retention and queue retries absorb that delay. The local demo evaluates windows approximately every second and is suitable for testing the complete interaction quickly.

## Failure and recovery

```mermaid
stateDiagram-v2
  [*] --> DETECTED
  DETECTED --> WAITING_FOR_SEGMENTS
  DETECTED --> QUEUED
  WAITING_FOR_SEGMENTS --> QUEUED
  QUEUED --> PROCESSING
  PROCESSING --> UPLOADING
  UPLOADING --> COMPLETED
  PROCESSING --> RETRYABLE_FAILURE
  UPLOADING --> RETRYABLE_FAILURE
  RETRYABLE_FAILURE --> PROCESSING
  PROCESSING --> TERMINAL_FAILURE
  RETRYABLE_FAILURE --> TERMINAL_FAILURE
  COMPLETED --> [*]
  TERMINAL_FAILURE --> [*]
```

- The detector stores the decision cursor, engagement sample, and optional clip/outbox item in one DynamoDB transaction. Competing invocations race on the cursor condition.
- Dispatch sends a message before updating its next dispatch deadline. A crash between these steps can cause duplicate messages. Workers claim by status and lease, and completion is conditional on the claim token.
- Each attempt has a separate media prefix. Metadata exposes only the completed prefix. A superseded worker cannot replace the clip referenced by a completed job.
- Short failures release the lease and retry. A worker timeout leaves the lease in place until expiry. Application failures can reach terminal state after five AWS attempts or six local attempts. SQS dead-letters repeated invocation failures.
- The due-job index is eventually consistent. Its availability affects dispatch latency. Correctness comes from the conditional writes on the base table.
- CloudWatch correlates detection and processing with stream, clip, job and request identifiers. Metrics track invalid and late records, duplicates, unique throughput, worker attempts, upload duration and archive errors. CloudWatch also exposes iterator age, queue lag and CDN cache-hit rate.

## Capacity

Kinesis records are spread over 256 stable keys by default. For small payloads, 5,000 records/s requires at least five fully utilized provisioned shards at the documented 1,000-write/s per shard ceiling. Hash skew, payload bytes, retries and headroom increase that requirement. The benchmark profile starts with 16 shards, and both profiles also accept on-demand mode. Check actual per-shard throughput and iterator age when measuring. [Kinesis quotas](https://docs.aws.amazon.com/streams/latest/dev/service-sizes-and-limits.html)

Lambda polls several shards independently, so the detector derives ordering from event-time buckets rather than batch arrival. The analytical result can still lose data that arrives after the configured watermark. The cloud consumer and detector use a common lateness minimum plus a two-second commit grace interval. CloudWatch lag and late-event counts indicate when the allowance needs adjustment. [Lambda Kinesis event source](https://docs.aws.amazon.com/lambda/latest/dg/with-kinesis.html)
