import logging
import threading
from collections import Counter, deque
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from time import sleep, time
from typing import Any

from .clock import identifier
from .engine import Engine
from .local_jobs import LocalJobs
from .local_store import LocalStore
from .local_worker import LocalWorker
from .models import Stream, clip_dict, engagement
from .recorder import Recorder
from .scenario import events_for_second
from .settings import DetectionConfig
from .simulator import start_live
from .source import local_fetch

LOG = logging.getLogger(__name__)
DEMO_DETECTION = DetectionConfig(window_seconds=5, baseline_seconds=20, pre_roll_seconds=5,
                                 post_roll_seconds=5, cooldown_seconds=20, allowed_lateness_seconds=2)


class Demo:
    def __init__(self, directory: Path, stream_ids: Sequence[str]):
        self.directory = directory.resolve()
        self.media = self.directory / "media"
        self.store = LocalStore(self.directory / "peakclip.sqlite3")
        self.recorders: dict[str, Recorder] = {}
        self.engines: dict[str, Engine] = {}
        self.chat: dict[str, deque[dict[str, str]]] = {}
        self.receipts: dict[str, dict[int, float]] = {}
        self.counts: Counter[str] = Counter()
        self.bursts: dict[str, tuple[int, int, float]] = {}
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.processes = []
        self.threads: list[threading.Thread] = []
        for stream_id in stream_ids:
            self.add_stream(stream_id, stream_id.replace("-", " ").title(), "Simulation")
        self.worker = LocalWorker(LocalJobs(self.store), self.recorders, self.media)

    def add_stream(self, stream_id: str, title: str, category: str) -> Stream:
        identifier(stream_id, "streamId")
        with self.lock:
            if stream_id in self.engines:
                raise ValueError("Stream already exists")
            now = int(time())
            directory = self.media / "live" / stream_id
            process = start_live(directory, 854, 480)
            self.processes.append(process)
            stream = Stream(stream_id, title, now, f"/media/live/{stream_id}/live.m3u8",
                            category, DEMO_DETECTION)
            self.store.put_stream(stream)
            self.engines[stream_id] = Engine(stream_id, now, stream.config)
            self.recorders[stream_id] = Recorder(self.directory / "retained" / stream_id)
            self.chat[stream_id] = deque(maxlen=20)
            self.receipts[stream_id] = {}
            return stream

    def simulate(self, stream: str, multiplier: float, seconds: int,
                 changes: dict[str, object] | None = None) -> dict[str, Any]:
        with self.lock:
            engine = self.engines[stream]
            if changes:
                config = DetectionConfig.from_mapping({
                    **{name: getattr(engine.config, name) for name in engine.config.__dataclass_fields__},
                    **changes,
                })
                start = int(time())
                replacement = Engine(stream, start, config)
                replacement.detector = engine.detector
                self.engines[stream] = engine = replacement
                existing = self.store.get_stream(stream)
                assert existing is not None
                self.store.put_stream(replace(existing, config=config))
            start = max(int(time()) + 1, engine.started + engine.config.baseline_seconds + 2)
            self.bursts[stream] = (start, start + seconds, multiplier)
            return {"streamId": stream, "scheduledAtEpoch": start, "multiplier": multiplier, "seconds": seconds}

    def tick(self, second: int) -> None:
        with self.lock:
            for stream, engine in self.engines.items():
                if second < engine.started:
                    continue
                start, end, factor = self.bursts.get(stream, (0, 0, 1))
                volume = round(8 * factor) if start <= second < end else 8
                events = events_for_second(stream, second, volume)
                self.chat[stream].extend(event.wire() for event in events[-20:])
                self.counts.update(engine.ingest(events, second + 1))
                receipts = self.receipts[stream]
                receipts[second] = time()
                receipts.pop(second - engine.config.window_seconds - engine.config.allowed_lateness_seconds - 2,
                             None)
                for window, highlight in engine.advance(second + 1):
                    self.store.save_window(stream, engagement(window, engine.config.spike_multiplier, highlight),
                                           {**clip_dict(highlight), "detectionObservedAtEpoch": time(),
                                            "peakBucketIngestedAtEpoch": receipts.get(highlight.peak_at)}
                                           if highlight else None,
                                           highlight.clip_end if highlight else 0)

    def run_engine(self) -> None:
        second = int(time())
        while not self.stop.wait(0.12):
            while second < int(time()):
                self.tick(second)
                second += 1
            with self.lock:
                recorders = list(self.recorders.items())
            for stream, recorder in recorders:
                source = self.media / "live" / stream
                playlist = source / "live.m3u8"
                if playlist.exists():
                    try:
                        recorder.poll(playlist.as_uri(), local_fetch(source), time())
                    except (ValueError, OSError) as error:
                        LOG.warning("capture_failed streamId=%s errorType=%s", stream, type(error).__name__)

    def run_worker(self) -> None:
        while not self.stop.is_set():
            if not self.worker.work():
                sleep(0.35)

    def start(self) -> None:
        for target in (self.run_engine, self.run_worker):
            thread = threading.Thread(target=target, daemon=True)
            self.threads.append(thread)
            thread.start()

    def close(self) -> None:
        self.stop.set()
        for process in self.processes:
            process.terminate()
        for process in self.processes:
            process.wait(timeout=5)
        for thread in self.threads:
            thread.join(timeout=3)
        if all(not thread.is_alive() for thread in self.threads):
            for recorder in self.recorders.values():
                recorder.db.close()
