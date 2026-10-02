import shutil
import subprocess
from pathlib import Path
from time import time

import pytest

from peakclip.api import API
from peakclip.engine import Engine
from peakclip.local_jobs import LocalJobs
from peakclip.local_store import LocalStore
from peakclip.local_worker import LocalWorker
from peakclip.models import JobStatus, Stream, clip_dict, engagement
from peakclip.recorder import Recorder
from peakclip.scenario import events_for_second
from peakclip.settings import DetectionConfig
from peakclip.simulator import FFMPEG, FFPROBE, hls_command
from peakclip.source import local_fetch, resolve_media
from peakclip.video import probe

pytestmark = pytest.mark.skipif(not shutil.which(FFMPEG) or not shutil.which(FFPROBE),
                                reason="FFmpeg and FFprobe are required for media integration tests")


def test_qualifying_spike_records_segments_and_publishes_playable_video(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    subprocess.run(hls_command(640, 360, 2, live=False, seconds=16), cwd=source, check=True, timeout=30)
    uri = (source / "live.m3u8").as_uri()
    fetch = local_fetch(source)
    start = int(resolve_media(uri, fetch)[0].start) + 1
    recorder = Recorder(tmp_path / "retained")
    assert recorder.poll(uri, fetch, start + 16) == 8
    assert recorder.poll(uri, fetch, start + 16) == 0

    settings = DetectionConfig(window_seconds=2, baseline_seconds=4, minimum_messages=12,
                               cooldown_seconds=5, allowed_lateness_seconds=1, reaction_delay_seconds=0,
                               pre_roll_seconds=3, post_roll_seconds=3)
    store = LocalStore(tmp_path / "metadata.db")
    store.put_stream(Stream("test", "Test stream", start, "/media/live/test/live.m3u8", config=settings))
    engine = Engine("test", start, settings)
    for offset in range(12):
        second = start + offset
        engine.ingest(events_for_second("test", second, 24 if 5 <= offset < 8 else 6), second + 1)
        for window, clip in engine.advance(second + 1):
            store.save_window("test", engagement(window, settings.spike_multiplier, clip),
                              clip_dict(clip) if clip else None, time() - 1)

    jobs = LocalJobs(store)
    media = tmp_path / "media"
    worker = LocalWorker(jobs, {"test": recorder}, media)
    assert worker.work()
    assert not worker.work()
    api = API(store, "/media")
    _, listing = api.route("GET", "/highlights", {}, None)
    [clip] = listing["items"]
    assert clip["status"] == JobStatus.COMPLETED
    assert clip["spikeRatio"] == 4.0
    _, playback = api.route("GET", f"/highlights/{clip['clipId']}/playback", {}, None)
    movie = media / Path(playback["renditions"]["original"].removeprefix("/media/"))
    assert probe(movie, 6).height == 360
    assert (media / playback["thumbnailUrl"].removeprefix("/media/")).stat().st_size > 100
