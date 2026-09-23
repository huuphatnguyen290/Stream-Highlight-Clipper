from peakclip.local_jobs import LocalJobs
from peakclip.local_store import LocalStore
from peakclip.models import JobStatus


def test_worker_lease_is_fenced_after_restart(tmp_path):
    store = LocalStore(tmp_path / "local.db")
    store.save_window("one", {"windowEnd": 1}, {"clipId": "clip", "detectedAt": "2026",
                      "spikeRatio": 3, "status": JobStatus.DETECTED}, 10)
    jobs = LocalJobs(store, lease_seconds=5)
    assert jobs.claim(2) is None
    assert store.get_clip("clip")["status"] == JobStatus.WAITING
    first = jobs.claim(10)
    assert first and jobs.claim(12) is None
    second = jobs.claim(16)
    assert second and second[0] != first[0]
    assert not jobs.transition(first[1], first[0], JobStatus.PROCESSING, JobStatus.COMPLETED, 17)
    assert jobs.transition(second[1], second[0], JobStatus.PROCESSING, JobStatus.COMPLETED, 18)
    assert jobs.claim(40) is None
    assert store.get_clip("clip")["attempts"] == 2
