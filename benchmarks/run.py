import argparse
import json
import platform
from collections import Counter, deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep, time
from typing import Any

from peakclip.boundaries import select_clip
from peakclip.comparison import comparison
from peakclip.engine import Engine
from peakclip.producer import PublishStats, publish, publish_batches
from peakclip.scenario import events_for_second
from peakclip.settings import DetectionConfig
from peakclip.simulator import FFMPEG, hls_command
from peakclip.source import local_fetch, resolve_media
from peakclip.video import encode, run

from .resources import ChildMemory


def percentiles(values: list[float]) -> dict[str, float | None]:
    ordered = sorted(values)
    return {f"p{p}": round(ordered[min(len(ordered)-1, (len(ordered)*p+99)//100-1)], 3)
            if ordered else None for p in (50, 95, 99)}


def local_rate(args: argparse.Namespace) -> dict[str, Any]:
    now = int(time())
    cfg = DetectionConfig(baseline_seconds=10, window_seconds=5, allowed_lateness_seconds=2)
    engines = {f"stream-{i}": Engine(f"stream-{i}", now, cfg) for i in range(args.streams)}
    counts: Counter[str] = Counter()
    latencies = []
    start = perf_counter()
    count, extra = divmod(args.rate, args.streams)
    for offset in range(args.seconds):
        tick = perf_counter()
        for index, (name, engine) in enumerate(engines.items()):
            events = events_for_second(name, now+offset, count + int(index < extra))
            if args.wire:
                events = [type(event).decode(event.encode()) for event in events]
            counts.update(engine.ingest(events, now+offset+1))
            engine.advance(now+offset+1)
        latencies.append(1000 * (perf_counter() - tick))
    seconds = perf_counter() - start
    return {"environment": "local, in-memory, unpaced event time", "events": dict(counts),
            "wireRoundTrip": args.wire, "streams": args.streams, "seconds": seconds,
            "uniqueEventsPerSecond": round(counts["unique"] / seconds, 2),
            "simulatedSecondProcessingMs": percentiles(latencies), "simulatedSeconds": args.seconds}


def video(args: argparse.Namespace) -> dict[str, Any]:
    outputs = []
    groups = []
    for resolution in args.resolution:
        width, height = map(int, resolution.split("x"))
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            run(hls_command(width, height, args.segment, live=False, seconds=args.duration + 2 * args.segment),
                root, 120)
            uri = (root / "live.m3u8").as_uri()
            playlist = resolve_media(uri, local_fetch(root))
            selection_start = playlist[0].start + args.segment
            selection = select_clip([
                type(seg)(seg.sequence, seg.start, seg.duration, str(root / Path(seg.uri).name), seg.discontinuity)
                for seg in playlist
            ], selection_start, selection_start + args.duration)
            for mode in ("fast", "accurate"):
                def trial(n: int) -> dict[str, Any]:
                    workspace = root / f"{mode}-{n}"
                    workspace.mkdir()
                    start = perf_counter()
                    info, _, actual = encode(selection, workspace, mode, False, args.preset)
                    elapsed = perf_counter() - start
                    return {**asdict(info), "resolution": resolution, "requestedMode": mode, "actualMode": actual,
                            "latencyMs": round(elapsed * 1000, 2), "processingFactor": elapsed / args.duration,
                            "absoluteDurationErrorMs": round(abs(info.duration - args.duration) * 1000, 2),
                            "temporaryBytes": sum(path.stat().st_size for path in workspace.iterdir())}
                with ChildMemory() as memory, ThreadPoolExecutor(max_workers=args.concurrency) as pool:
                    outputs.extend(pool.map(trial, range(args.trials)))
                groups.append({"resolution": resolution, "requestedMode": mode,
                               "peakCombinedChildRssBytes": memory.peak_bytes})
    return {"environment": "local FFmpeg with generated test pattern", "segmentSeconds": args.segment,
            "durationSeconds": args.duration, "preset": args.preset, "concurrency": args.concurrency,
            "ffmpeg": run([FFMPEG, "-version"], Path.cwd()).splitlines()[0],
            "processingMs": percentiles([output["latencyMs"] for output in outputs]), "trials": outputs,
            "memoryGroups": groups}


def ingestion(args: argparse.Namespace) -> dict[str, Any]:
    import boto3
    from botocore.config import Config

    client = boto3.client("kinesis", config=Config(max_pool_connections=20, retries={"mode": "standard"}))
    counters: Counter[str] = Counter()
    shards: Counter[str] = Counter()
    latency = []
    start = perf_counter()
    start_epoch = int(time()) + 1
    pending = deque()

    def merge(stats: PublishStats) -> None:
        for name in ("attempted", "successful", "failed", "retries", "partial_batches", "throttled"):
            counters[name] += getattr(stats, name)
        shards.update(stats.shards)
        latency.extend(stats.latencies_ms)

    with ThreadPoolExecutor(max_workers=16) as pool:
        for offset in range(args.seconds):
            second = start_epoch + offset
            sleep(max(0, second - time()))
            events = events_for_second(args.stream_id, second, args.rate, args.seed,
                                       namespace=f"benchmark-{start_epoch}")
            batches = list(publish_batches(events, args.partitions))
            for index, batch in enumerate(batches):
                sleep(max(0, second + index / len(batches) - time()))
                if len(pending) >= 32:
                    merge(pending.popleft().result())
                pending.append(pool.submit(publish, client, args.stream, batch))
        while pending:
            merge(pending.popleft().result())
    seconds = perf_counter() - start
    return {"environment": "AWS Kinesis", "region": client.meta.region_name, "stream": args.stream,
            "requestedRate": args.rate, "requestedSeconds": args.seconds, "elapsedSeconds": seconds,
            "startEpoch": start_epoch, "endEpoch": time(), "counts": dict(counters),
            "producerRequestMs": percentiles(latency), "shardDistribution": dict(shards),
            "successfulEventsPerSecond": counters["successful"] / seconds}


def processing(args: argparse.Namespace) -> dict[str, Any]:
    from datetime import timedelta

    import boto3

    namespace, processor = "PeakClip", [{"Name": "Service", "Value": "Processor"}]
    function = [{"Name": "FunctionName", "Value": args.function}]
    specs = [
        ("unique", namespace, "UniqueEvents", processor, "Sum"),
        ("duplicates", namespace, "DuplicateEvents", processor, "Sum"),
        ("failed", namespace, "FailedRecords", processor, "Sum"),
        ("batchtime", namespace, "BatchDurationMs", processor, "Average"),
        ("iteratorage", "AWS/Lambda", "IteratorAge", function, "Maximum"),
        ("errors", "AWS/Lambda", "Errors", function, "Sum"),
        ("concurrency", "AWS/Lambda", "ConcurrentExecutions", function, "Maximum"),
    ]
    queries = [{"Id": label, "MetricStat": {"Metric": {"Namespace": ns, "MetricName": name,
                "Dimensions": dimensions}, "Period": 60, "Stat": stat}} for label, ns, name, dimensions, stat in specs]
    start = datetime.fromisoformat(args.start)
    end = start + timedelta(seconds=args.seconds)
    client = boto3.client("cloudwatch")
    response = client.get_metric_data(MetricDataQueries=queries, StartTime=start, EndTime=end)
    rows = {row["Id"]: dict(zip((stamp.isoformat() for stamp in row["Timestamps"]), row["Values"], strict=True))
            for row in response["MetricDataResults"]}
    rate = sum(rows["unique"].values()) / args.seconds if rows.get("unique") else None
    return {"environment": "AWS CloudWatch", "region": client.meta.region_name,
            "interval": [start.isoformat(), end.isoformat()], "minuteBuckets": rows,
            "averageUniqueEventsPerSecond": rate}


def cdn(args: argparse.Namespace) -> dict[str, Any]:
    import shutil
    import subprocess
    from urllib.parse import urlsplit

    target = urlsplit(args.url)
    if target.scheme != "https" or not target.hostname or not target.hostname.endswith(".cloudfront.net"):
        raise ValueError("Use the HTTPS URL of the deployed CloudFront video")
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if curl is None:
        raise ValueError("curl is required for CDN benchmarking")
    samples = []
    for _ in range(args.trials):
        result = subprocess.run([
            curl, "--silent", "--show-error", "--max-time", "25", "--range", "0-65535",
            "--output", str(Path("NUL" if platform.system() == "Windows" else "/dev/null")),
            "--write-out", "%{time_namelookup},%{time_connect},%{time_appconnect},%{time_starttransfer},"
            "%{time_total},%{size_download},%{http_code},%header{x-cache}", args.url,
        ], capture_output=True, text=True, check=False, timeout=26)
        if not result.stdout:
            raise RuntimeError(f"curl could not record a timing sample (exit status {result.returncode})")
        dns, connect, tls, ttfb, total, size, code, cache = result.stdout.strip().split(",", 7)
        samples.append({"status": int(code), "curlExit": result.returncode,
                        "dnsMs": float(dns)*1000, "connectMs": float(connect)*1000,
                        "tlsMs": float(tls)*1000, "ttfbMs": float(ttfb)*1000, "totalMs": float(total)*1000,
                        "bytes": int(size), "cache": cache})
    successes = [value for value in samples if not value["curlExit"] and value["status"] == 206]
    hits = [value for value in successes if value["cache"].startswith("Hit")]
    return {"environment": "CloudFront direct range requests", "host": target.hostname,
            "networkProfile": args.network, "location": args.location, "cacheHitRate": len(hits) / len(samples),
            "failedRanges": len(samples) - len(successes),
            "hitTtfbMs": percentiles([item["ttfbMs"] for item in hits]),
            "allTtfbMs": percentiles([item["ttfbMs"] for item in successes]), "samples": samples}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run PeakClip benchmarks and save machine-readable evidence")
    parser.add_argument("--out", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("detection")
    local = commands.add_parser("local-rate")
    local.add_argument("--rate", type=int, default=5000)
    local.add_argument("--seconds", type=int, default=300)
    local.add_argument("--streams", type=int, default=4)
    local.add_argument("--wire", action="store_true")
    ffmpeg = commands.add_parser("video")
    ffmpeg.add_argument("--resolution", nargs="+", default=["640x360", "1280x720"])
    ffmpeg.add_argument("--segment", type=int, default=2)
    ffmpeg.add_argument("--duration", type=int, default=8)
    ffmpeg.add_argument("--preset", default="veryfast")
    ffmpeg.add_argument("--trials", type=int, default=3)
    ffmpeg.add_argument("--concurrency", type=int, default=1)
    ingest = commands.add_parser("ingestion")
    ingest.add_argument("--stream", required=True)
    ingest.add_argument("--stream-id", required=True)
    ingest.add_argument("--rate", type=int, choices=[100, 500, 1000, 2500, 5000, 10000], default=5000)
    ingest.add_argument("--seconds", type=int, default=300)
    ingest.add_argument("--partitions", type=int, default=256)
    ingest.add_argument("--seed", type=int, default=42)
    ingest.add_argument("--run-aws", action="store_true", required=True)
    cloud = commands.add_parser("processing")
    cloud.add_argument("--function", required=True)
    cloud.add_argument("--start", required=True)
    cloud.add_argument("--seconds", type=int, default=300)
    cloud.add_argument("--run-aws", action="store_true", required=True)
    delivery = commands.add_parser("cdn")
    delivery.add_argument("url")
    delivery.add_argument("--network", required=True)
    delivery.add_argument("--location", required=True)
    delivery.add_argument("--trials", type=int, default=30)
    delivery.add_argument("--run-aws", action="store_true", required=True)
    actions: dict[str, Callable[[argparse.Namespace], dict[str, Any]]] = {
        "detection": lambda _: comparison(), "local-rate": local_rate, "video": video,
        "ingestion": ingestion, "processing": processing, "cdn": cdn,
    }
    args = parser.parse_args()
    for option in ("seconds", "concurrency", "trials", "streams", "rate"):
        if hasattr(args, option) and getattr(args, option) < 1:
            parser.error(f"--{option} must be positive")
    result = {"benchmark": args.command, "measuredAt": datetime.now(UTC).isoformat(),
              "host": {"system": platform.system(), "architecture": platform.machine(),
                       "python": platform.python_version()},
              **actions[args.command](args)}
    payload = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
