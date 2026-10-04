import argparse
import json
import threading
from datetime import UTC, datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep, time
from typing import Any
from urllib.request import Request, urlopen

from peakclip.api import API
from peakclip.clock import timestamp
from peakclip.demo import Demo
from peakclip.demo_control import DemoControl
from peakclip.server import make_handler


def fetch(url: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    request = Request(url, json.dumps(body).encode() if body else None, headers={
        "Authorization": "Bearer e2e-demo", "Content-Type": "application/json",
    })
    with urlopen(request, timeout=5) as response:
        return json.load(response)


def measure(root: Path) -> dict[str, Any]:
    demo = Demo(root, ["benchmark"])
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(
        API(demo.store, "/media", control=DemoControl(demo)), demo.media, "e2e-demo",
    ))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    demo.start()
    host = f"http://127.0.0.1:{server.server_port}"
    try:
        trigger = fetch(host + "/api/streams/benchmark/simulate", {"multiplier": 5, "seconds": 9})
        began = perf_counter()
        while perf_counter() - began < 65:
            items = fetch(host + "/api/highlights")["items"]
            if len(items) == 1 and items[0]["status"] == "COMPLETED":
                visible = time()
                break
            sleep(.2)
        else:
            raise TimeoutError("The generated highlight did not become available")
        clip = items[0]
        playback = fetch(host + f"/api/highlights/{clip['clipId']}/playback")
        video = Request(host + playback["renditions"]["original"], headers={"Range": "bytes=0-65535"})
        first_byte = perf_counter()
        with urlopen(video, timeout=5) as response:
            status = response.status
            response.read(1)
            ttfb = (perf_counter() - first_byte) * 1000

        spike = trigger["scheduledAtEpoch"]
        observed = clip["detectionObservedAtEpoch"]
        peak_ingest = clip["peakBucketIngestedAtEpoch"]
        window = timestamp(clip["detectedAt"])
        post_roll_ready = timestamp(clip["clipEndAt"])
        processing = clip["processingStartedAtEpoch"]
        publish = clip["publishStartedAtEpoch"]
        complete = clip["completedAtEpoch"]
        return {
            "benchmark": "end-to-end", "environment": "local live FFmpeg and API on loopback",
            "measuredAt": datetime.now(UTC).isoformat(), "ratio": clip["spikeRatio"], "attempts": clip["attempts"],
            "mode": clip["processingMode"], "clipDurationSeconds": clip["durationSeconds"],
            "timestampEpochSeconds": {"syntheticSpikeStart": spike, "peakBucketIngested": peak_ingest,
                "windowEnd": window, "detectorFinished": observed, "requestedPostRollEnd": post_roll_ready,
                "workerStarted": processing, "videoEncoded": publish, "metadataCompleted": complete,
                "apiVisible": visible},
            "latencySeconds": {
                "spikeToDetection": round(observed - spike, 3),
                "windowEndToDetection": round(observed - window, 3),
                "postRollStillNeededAtDetection": round(max(0, post_roll_ready - observed), 3),
                "detectionOrPostRollToSuccessfulWorkerStart": round(processing - max(post_roll_ready, observed), 3),
                "workerToEncoded": round(publish - processing, 3),
                "localPublish": round(complete - publish, 3),
                "commitToApiPoll": round(visible - complete, 3),
                "spikeToApiVisible": round(visible - spike, 3),
            },
            "rangeRequest": {"status": status, "loopbackFirstByteMs": round(ttfb, 3)},
        }
    finally:
        server.shutdown()
        server.server_close()
        demo.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure a full local PeakClip run")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="peakclip-bench-") as temporary:
        result = measure(Path(temporary))
    payload = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
