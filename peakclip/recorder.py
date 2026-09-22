import sqlite3
from pathlib import Path
from tempfile import NamedTemporaryFile

from .hls import Segment
from .source import Fetch, resolve_media

SEGMENT_LIMIT = 24 * 1024 * 1024


def segment_name(segment: Segment) -> str:
    return f"{round(segment.start * 1000)}-{segment.sequence}-{segment.discontinuity}.ts"


def atomic_write(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        staged = Path(temp.name)
        temp.write(body)
    try:
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


class Recorder:
    def __init__(self, directory: Path, retention: int = 600):
        self.directory = directory
        self.retention = retention
        directory.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(directory / "segments.sqlite3", check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS segments (
            sequence INTEGER, start REAL, duration REAL, uri TEXT PRIMARY KEY, discontinuity INTEGER
        )""")

    def poll(self, url: str, fetch: Fetch, now: float) -> int:
        count = 0
        for seg in resolve_media(url, fetch):
            name = segment_name(seg)
            path = self.directory / name
            if seg.end < now - self.retention or path.is_file():
                continue
            atomic_write(path, fetch(seg.uri, SEGMENT_LIMIT))
            with self.db:
                self.db.execute("INSERT OR IGNORE INTO segments VALUES (?, ?, ?, ?, ?)",
                                (seg.sequence, seg.start, seg.duration, name, seg.discontinuity))
            count += 1
        cutoff = now - self.retention
        expired = self.db.execute("SELECT uri FROM segments WHERE start + duration < ?", (cutoff,)).fetchall()
        with self.db:
            self.db.execute("DELETE FROM segments WHERE start + duration < ?", (cutoff,))
        for (name,) in expired:
            (self.directory / name).unlink(missing_ok=True)
        return count

    def segments(self, start: float, end: float) -> list[Segment]:
        rows = self.db.execute("SELECT * FROM segments WHERE start < ? AND start + duration > ? ORDER BY start",
                               (end, start)).fetchall()
        return [Segment(seq, at, duration, str(self.directory / name), disc)
                for seq, at, duration, name, disc in rows]
