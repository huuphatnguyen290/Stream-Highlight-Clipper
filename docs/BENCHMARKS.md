# Benchmarks and results

The retained results were measured on Windows x64 on December 4, 2026. The Python suite used Python 3.14.7 and local FFmpeg binaries. `benchmarks/run.py` writes JSON with command, time, platform and test parameters. `benchmarks/e2e.py` runs a separate loopback demo. Browser tests used Chromium.

| Measurement | Result | Scope |
| --- | --- | --- |
| Event throughput | 1,500,000 unique events in 22.25 s, about **67,421 events/s** | Four simulated streams with 5,000 events per simulated second for 300 seconds. Runs unpaced in Python and includes JSON round-tripping, validation, deduplication and window evaluation. |
| Detection accuracy | Six true positives, zero false positives, zero misses or duplicates. Precision and recall 1.00 | Seven labeled synthetic fixtures and six expected events. |
| Detection delay | 8.0 s mean in the labeled fixtures, 5.001 s from spike start on one live demo run | Synthetic fixtures count event-time delay. The live run includes the two-second local watermark. |
| FFmpeg processing | Six stream copies averaged 242 ms. Six re-encodes averaged 605.8 ms. Across all runs, p50 299 ms and p95 896 ms | Eight-second 360p and 720p clips with two-second segments. The timing includes assembly, validation, and thumbnail extraction. Peak sampled child RSS was 179 MiB. |
| Clip duration error | Maximum 64 ms on stream copy. 0 ms at FFprobe's reporting precision on the measured re-encodes | Output duration compared to requested duration. Absolute alignment with a production source frame is a separate measurement. |
| Local end to end | 5.786 s from synthetic spike start to first completed API result | One full live capture and FFmpeg run. The worker took 0.492 s to render, and media publication took about 2 ms. |
| Local video range request | 4.171 ms to first byte, HTTP 206 | One API loopback sample. |
| Local browser startup | Desktop median 887 ms and throttled mobile median 1,300 ms from navigation to first frame | Five Chromium runs per profile against the local Docker Compose frontend. Measured play-to-first-frame medians were 55 ms and 470 ms. |
| AWS sustained Lambda processing | Pending an authorized deployment and test | Target is 5,000 successfully processed unique records per second for at least five minutes. |
| CloudFront cached video TTFB | Pending an authorized deployment and test | Target is under 200 ms under documented cache, network and location conditions. |

The end-to-end sample had all requested post-roll available when detection finished. Its timestamp fields distinguish when the requested post-roll ended, when processing started, when local publication finished, and when an API poll observed it. Queue time and capture lateness can increase under other scenarios.

## Reproduce locally

```sh
python -m benchmarks.run --out .runtime/benchmarks/detection.json detection
python -m benchmarks.run --out .runtime/benchmarks/local-rate.json local-rate --wire --rate 5000 --seconds 300
python -m benchmarks.run --out .runtime/benchmarks/video.json video --duration 8 --segment 2 --trials 3
python -m benchmarks.e2e --out .runtime/benchmarks/end-to-end.json
```

Change `--resolution`, `--segment`, `--duration`, `--preset` and `--concurrency` to explore video workload trade-offs. Generate those results on an otherwise quiet host, and record CPU, FFmpeg version and input pattern. The video JSON records output size and scratch usage. Install the `bench` extra to sample combined child-process resident memory every 10 ms. For cloud tests, collect worker peak memory from the Lambda REPORT logs. Frame alignment and visual quality need separate verification against source ground truth.

## Run cloud benchmarks after authorization

1. Start the isolated benchmark profile and check its quota, logs, queue depth, source retention and budget.
2. Run `ingestion` for 300 seconds at each of 100, 500, 1,000, 2,500, 5,000 and 10,000 events/s. Use separate intervals, no unrelated writers and one shared AWS region. Preserve successful and attempted counts, SDK p50/p95/p99, retries, partial failures and shard distribution.
3. Wait for CloudWatch data and run `processing` for the corresponding UTC interval. Use minute-aligned start and end times for the cleanest attribution. Compare the unique-event sum with producer success, check for late records, and confirm the five individual minute totals. Inspect Lambda REPORT logs for billed duration and peak memory.
4. With an approved deployed clip URL, run the `cdn` driver from stated locations and networks. It records DNS, connection and TLS phase timings, range TTFB, bytes, HTTP errors and cache headers. For a cold comparison use a newly published object, which avoids invasive production invalidations. Test warm hits over multiple requests. The CloudFront playback route can be measured separately in Chromium.
5. Save the provenance alongside the measurements and destroy the benchmark stack when finished.

```sh
python -m benchmarks.run --out .runtime/benchmarks/ingestion-5000.json ingestion --stream KINESIS_NAME --stream-id arena-finals --rate 5000 --seconds 300 --run-aws
python -m benchmarks.run --out .runtime/benchmarks/lambda-5000.json processing --function PROCESSOR_NAME --start 2026-12-04T18:30:00Z --seconds 300 --run-aws
python -m benchmarks.run --out .runtime/benchmarks/cdn-desktop.json cdn https://DISTRIBUTION.cloudfront.net/clips/KEY/original.mp4 --network desktop --location "us-east test client" --run-aws
cd apps/frontend
node scripts/measure-playback.mjs https://DISTRIBUTION.cloudfront.net/clips/CLIP_ID desktop
node scripts/measure-playback.mjs https://DISTRIBUTION.cloudfront.net/clips/CLIP_ID mobile
```

The mobile script applies 75 ms RTT, 1.6 Mbps download and 0.75 Mbps upload via Chromium. Prefer real mobile and desktop runs for deployment acceptance and document each client location, latency, network and clip size. CloudFront public prices and region behavior may differ from the local environment. [CloudFront monitoring metrics](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/monitoring-using-cloudwatch.html)

Measured artifacts are under [benchmarks/results](../benchmarks/results). The labeled results retain individual scenarios and all candidate detector results.
