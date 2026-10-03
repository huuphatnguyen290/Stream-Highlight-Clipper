import logging
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, time

from .boundaries import select_clip
from .clock import timestamp
from .local_jobs import LocalJobs
from .models import JobStatus
from .recorder import Recorder, atomic_write
from .video import encode

LOG = logging.getLogger(__name__)


class LocalWorker:
    def __init__(self, jobs: LocalJobs, recorders: dict[str, Recorder], media: Path):
        self.jobs = jobs
        self.recorders = recorders
        self.media = media

    def work(self) -> bool:
        claimed = self.jobs.claim(time())
        if claimed is None:
            return False
        token, clip = claimed
        stream, clip_id = clip["streamId"], clip["clipId"]
        status = JobStatus.PROCESSING
        started = perf_counter()
        processing_at = time()
        try:
            start, end = timestamp(clip["clipStartAt"]), timestamp(clip["clipEndAt"])
            segments = self.recorders[stream].segments(start, end)
            selection = select_clip(segments, start, end)
            with TemporaryDirectory(prefix="peakclip-") as temporary:
                workspace = Path(temporary)
                info, files, mode = encode(selection, workspace, "fast")
                if not self.jobs.transition(clip, token, status, JobStatus.UPLOADING, time()):
                    return True
                status = JobStatus.UPLOADING
                publish_at = time()
                prefix = f"clips/{stream}/{clip_id}/{token}"
                try:
                    for name in files:
                        atomic_write(self.media / prefix / name, (workspace / name).read_bytes())
                    updated = self.jobs.transition(
                        clip, token, status, JobStatus.COMPLETED, time(), mediaPrefix=prefix,
                        files=files, durationSeconds=info.duration, width=info.width, height=info.height,
                        processingMode=mode, processingSeconds=round(perf_counter() - started, 3),
                        processingStartedAtEpoch=processing_at, publishStartedAtEpoch=publish_at,
                        completedAtEpoch=time(),
                    )
                    if not updated:
                        shutil.rmtree(self.media / prefix, ignore_errors=True)
                except OSError:
                    shutil.rmtree(self.media / prefix, ignore_errors=True)
                    raise
            LOG.info("clip_complete streamId=%s clipId=%s", stream, clip_id)
        except Exception as error:
            terminal = clip["attempts"] >= 6
            LOG.warning("clip_attempt_failed streamId=%s clipId=%s errorType=%s", stream, clip_id,
                        type(error).__name__)
            self.jobs.transition(clip, token, status, JobStatus.FAILED if terminal else JobStatus.RETRY,
                                 time() + min(30, 2 ** clip["attempts"]), lastError=type(error).__name__)
        return True
