# PeakClip

PeakClip turns bursts of livestream chat activity into playable video highlights. It compares live message volume with a rolling baseline, retains the corresponding HLS segments, and generates shareable MP4 clips with FFmpeg.

![PeakClip discovery showing a real generated highlight](docs/screenshots/discovery.png)

## Run locally

Start the complete demo with Docker. It uses generated HLS video and synthetic chat and schedules a spike automatically.

```sh
docker compose up --build
```

Open [http://localhost:5173](http://localhost:5173). A highlight usually appears after about 30 seconds, including baseline warm-up. Watch the Live monitor as chat increases, then open the generated clip. The simulator's local admin token is `local-demo` unless you set `PEAKCLIP_ADMIN_TOKEN`. Compose publishes API and frontend ports to loopback.

For native development on Windows, macOS or Linux, install Python 3.12+, Node.js 22, FFmpeg and FFprobe. Use `py` in place of `python` on Windows installations that use the Python Launcher.

```sh
python -m pip install -e ".[dev,aws,bench]"
python -m peakclip.server --auto-spike
```

In a second terminal:

```sh
cd apps/frontend
npm ci
npm run dev
```

Use `python -m peakclip.trigger --stream arena-finals` from the repository root to schedule another spike. Environment settings are listed in [.env.example](.env.example).

## How it works

```mermaid
flowchart LR
  Chat[Chat events] --> Stream[Kinesis]
  Stream --> Bucket[Lambda and DynamoDB buckets]
  Bucket --> Decision[3× sliding-window detector]
  Decision --> Queue[SQS clip jobs]
  Video[HLS segment archive] --> Worker[FFmpeg worker]
  Queue --> Worker --> S3[Private S3 media]
  S3 --> CDN[CloudFront] --> React[React viewer]
  Decision --> Catalog[DynamoDB clip metadata]
  Worker --> Catalog --> API[API Gateway] --> React
```

- The consumer batches events and groups them by event-time second and stripe.
- The detector compares a recent window to an earlier baseline and creates a deterministic job after a qualifying spike.
- The video worker aligns program date-time with chat timestamps, waits for the clip interval, and creates a fast-start MP4, thumbnail, and applicable renditions.
- The viewer supports discovery filters, shareable clip pages, HLS playback, live engagement charts, simulator controls, processing jobs, and protected metrics.

The native demo uses SQLite and local media directories. CDK defines separate AWS demo and benchmark profiles with Kinesis, Lambda, DynamoDB, EventBridge, SQS, S3, CloudFront, API Gateway, IAM, Secrets Manager, and CloudWatch.

| Live monitor | Highlight player |
| --- | --- |
| ![Live monitor with observed engagement and chat](docs/screenshots/live-monitor.png) | ![Highlight player with the generated video and engagement metrics](docs/screenshots/viewer.png) |

[View the mobile screenshot](docs/screenshots/mobile.png)

## Verified results

| Local workload | Observed result |
| --- | --- |
| Chat serialization, validation and detection | 1.5 million unique events at about 67,421 events/s, unpaced and in memory |
| Labeled spike detection | Six detections, zero false positives, zero missed labels |
| FFmpeg | 242 ms mean for aligned copies and 606 ms mean for re-encoding eight-second clips |
| Full local live pipeline | 5.786 s from injected spike to a completed highlight visible through the API |

Sustained AWS processing of 5,000 unique events/s and cached CloudFront TTFB below 200 ms are deployment acceptance targets. See the [benchmark methodology](docs/BENCHMARKS.md) and [raw results](benchmarks/results). The [illustrative AWS cost](docs/COST_ESTIMATION.md) is $31–57 per month for the documented demo workload.

## Verify and deploy

```sh
python -m pytest
python -m ruff check
cd apps/frontend
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

The [AWS deployment guide](docs/AWS_DEPLOYMENT.md) covers local CDK synthesis, authorized deployment, browser asset upload, stream registration and cleanup.

## Repository guide

| Location | Purpose |
| --- | --- |
| `peakclip/` | Python pipeline, HTTP API, development runtime and AWS adapters |
| `apps/frontend/` | React, TypeScript, Vite and Playwright |
| `infrastructure/` | AWS CDK configuration and alarm definitions |
| `benchmarks/` | Reproducible workloads and measurements |
| `tests/` | Schema, event-time algorithm, adapters and actual FFmpeg integration |
| `docs/` | Engineering details, screenshots and learning material |

[Architecture](docs/ARCHITECTURE.md) · [Data model](docs/DATA_MODEL.md) · [Spike detection](docs/SPIKE_DETECTION.md) · [HLS and FFmpeg](docs/HLS_AND_FFMPEG.md) · [OpenAPI](docs/openapi.yaml)

## Operating limits

The AWS recorder expects an approved HTTPS source with program date-time and independently downloadable, unencrypted MPEG-TS segments. Demo playback is public through CloudFront. Viewer signing, support for more HLS container types, continuous capture for short-retention origins, and long-running Fargate video jobs are future extensions.
