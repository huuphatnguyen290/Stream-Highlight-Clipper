import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .models import PENDING, JobStatus, Stream
from .settings import DetectionConfig


class LocalStore:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS streams (id TEXT PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS engagement (
                  stream TEXT, window INTEGER, body TEXT NOT NULL, PRIMARY KEY(stream, window)
                );
                CREATE TABLE IF NOT EXISTS clips (
                  id TEXT PRIMARY KEY, stream TEXT NOT NULL, detected TEXT NOT NULL, ratio REAL NOT NULL,
                  status TEXT NOT NULL, available REAL NOT NULL, lease REAL NOT NULL DEFAULT 0,
                  token TEXT, attempts INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS clips_stream ON clips(stream, detected DESC, id DESC);
                CREATE INDEX IF NOT EXISTS clips_latest ON clips(detected DESC, id DESC);
                CREATE INDEX IF NOT EXISTS clips_score ON clips(ratio DESC, detected DESC, id DESC);
                CREATE INDEX IF NOT EXISTS clips_schedule ON clips(status, available);
            """)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def put_stream(self, stream: Stream) -> None:
        with self.connect() as db:
            db.execute("INSERT INTO streams VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                       (stream.stream_id, json.dumps(asdict(stream))))

    @staticmethod
    def decode_stream(body: str) -> Stream:
        stream = json.loads(body)
        stream["config"] = DetectionConfig.from_mapping(stream["config"])
        return Stream(**stream)

    def get_stream(self, stream: str) -> Stream | None:
        with self.connect() as db:
            row = db.execute("SELECT body FROM streams WHERE id=?", (stream,)).fetchone()
        return self.decode_stream(row["body"]) if row else None

    def streams(self) -> list[Stream]:
        with self.connect() as db:
            rows = db.execute("SELECT body FROM streams ORDER BY id").fetchall()
        return [self.decode_stream(row["body"]) for row in rows]

    def save_window(self, stream: str, window: dict[str, Any], clip: dict[str, Any] | None,
                    available: float = 0) -> None:
        with self.connect() as db:
            db.execute("INSERT OR IGNORE INTO engagement VALUES (?, ?, ?)",
                       (stream, window["windowEnd"], json.dumps(window)))
            db.execute("DELETE FROM engagement WHERE stream=? AND window<?",
                       (stream, window["windowEnd"] - 3600))
            if clip:
                db.execute("""INSERT OR IGNORE INTO clips
                    (id, stream, detected, ratio, status, available, body) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                           (clip["clipId"], stream, clip["detectedAt"], clip["spikeRatio"], clip["status"],
                            available, json.dumps(clip)))

    def trend(self, stream: str, limit: int) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute("SELECT body FROM engagement WHERE stream=? ORDER BY window DESC LIMIT ?",
                              (stream, limit)).fetchall()
        return [json.loads(row["body"]) for row in reversed(rows)]

    @staticmethod
    def decode_clip(row: sqlite3.Row) -> dict[str, Any]:
        return {**json.loads(row["body"]), "status": row["status"], "attempts": row["attempts"]}

    def get_clip(self, clip: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM clips WHERE id=?", (clip,)).fetchone()
        return self.decode_clip(row) if row else None

    def highlights(self, stream: str | None, sort: str, after: Any, limit: int,
                   start: str | None = None, end: str | None = None
                   ) -> tuple[list[dict[str, Any]], Any]:
        ordering = ("ratio", "detected", "id") if sort == "score" else ("detected", "id")
        key = ", ".join(ordering)
        conditions = []
        params: list[Any] = []
        for value, clause in ((stream, "stream=?"), (start, "detected>=?"), (end, "detected<=?")):
            if value:
                conditions.append(clause)
                params.append(value)
        if after is not None:
            if (not isinstance(after, list) or len(after) != len(ordering)
                    or not all(isinstance(value, str) for value in after[-2:])
                    or sort == "score" and type(after[0]) not in (int, float)):
                raise ValueError("Invalid highlight cursor")
            conditions.append(f"({key}) < ({', '.join('?' for _ in ordering)})")
            params.extend(after)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        order_by = ", ".join(f"{column} DESC" for column in ordering)
        with self.connect() as db:
            rows = db.execute(f"SELECT * FROM clips{where} ORDER BY {order_by} LIMIT ?", (*params, limit + 1)
                              ).fetchall()
        cursor = [rows[limit - 1][column] for column in ordering] if len(rows) > limit else None
        return [self.decode_clip(row) for row in rows[:limit]], cursor

    def pending(self, limit: int) -> list[dict[str, Any]]:
        states = (*PENDING, JobStatus.PROCESSING, JobStatus.UPLOADING)
        with self.connect() as db:
            rows = db.execute(
                f"SELECT * FROM clips WHERE status IN ({','.join('?' for _ in states)}) ORDER BY available LIMIT ?",
                (*states, limit),
            ).fetchall()
        return [self.decode_clip(row) for row in rows]
