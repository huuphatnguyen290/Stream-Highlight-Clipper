from typing import Any
from uuid import uuid4

from .local_store import LocalStore
from .models import JobStatus


class LocalJobs:
    def __init__(self, store: LocalStore, lease_seconds: int = 650):
        self.store = store
        self.lease_seconds = lease_seconds

    def claim(self, now: float) -> tuple[str, dict[str, Any]] | None:
        token = uuid4().hex
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE clips SET status=? WHERE status=? AND available>?",
                       (JobStatus.WAITING, JobStatus.DETECTED, now))
            db.execute("UPDATE clips SET status=? WHERE status IN (?, ?) AND available<=?",
                       (JobStatus.QUEUED, JobStatus.DETECTED, JobStatus.WAITING, now))
            row = db.execute("""UPDATE clips SET status=?, token=?, lease=?, attempts=attempts+1
                WHERE id=(SELECT id FROM clips WHERE
                  (status IN (?,?) AND available<=?) OR (status IN (?,?) AND lease<=?)
                  ORDER BY available LIMIT 1) RETURNING *""",
                             (JobStatus.PROCESSING, token, now + self.lease_seconds, JobStatus.QUEUED,
                              JobStatus.RETRY, now, JobStatus.PROCESSING, JobStatus.UPLOADING, now)).fetchone()
        return (token, self.store.decode_clip(row)) if row else None

    def transition(self, clip: dict[str, Any], token: str, before: JobStatus, after: JobStatus,
                   available: float, **updates: Any) -> bool:
        with self.store.connect() as db:
            result = db.execute("UPDATE clips SET status=?, available=?, body=? WHERE id=? AND token=? AND status=?",
                                (after, available, __import__("json").dumps({**clip, **updates}),
                                 clip["clipId"], token, before))
            return result.rowcount == 1
