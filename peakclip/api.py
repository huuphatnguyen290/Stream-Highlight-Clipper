import base64
import binascii
import json
import secrets
from collections.abc import Callable, Mapping
from typing import Any, Protocol

from .clock import identifier, iso, timestamp
from .comparison import comparison
from .models import JobStatus, Stream


class Repository(Protocol):
    def streams(self) -> list[Stream]: ...
    def get_stream(self, stream: str) -> Stream | None: ...
    def get_clip(self, clip: str) -> dict[str, Any] | None: ...
    def highlights(self, stream: str | None, sort: str, after: Any, limit: int,
                   start: str | None = None, end: str | None = None
                   ) -> tuple[list[dict[str, Any]], Any]: ...
    def trend(self, stream: str, limit: int) -> list[dict[str, Any]]: ...
    def pending(self, limit: int) -> list[dict[str, Any]]: ...


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        super().__init__(message)


def cursor_encode(value: Any) -> str | None:
    return base64.urlsafe_b64encode(json.dumps(value, separators=(",", ":")).encode()).decode() if value else None


def cursor_decode(value: str) -> Any:
    if len(value) > 4096:
        raise ValueError("Invalid cursor")
    try:
        return json.loads(base64.b64decode(value, altchars=b"-_", validate=True))
    except (UnicodeDecodeError, ValueError, binascii.Error) as exc:
        raise ValueError("Invalid cursor") from exc


def authorized(header: str, token: str) -> bool:
    return bool(token) and secrets.compare_digest(header.encode(), f"Bearer {token}".encode())


class API:
    def __init__(self, store: Repository, media_root: str, *, control: Any = None,
                 signed_url: Callable[[str], str] | None = None):
        self.store = store
        self.media_root = media_root.rstrip("/")
        self.control = control
        self.signed_url = signed_url

    def media(self, key: str) -> str:
        return self.signed_url(key) if self.signed_url else f"{self.media_root}/{key}"

    def present(self, clip: dict[str, Any]) -> dict[str, Any]:
        public = {key: value for key, value in clip.items()
                  if key not in {"mediaPrefix", "files", "lastError"}}
        if clip.get("status") == JobStatus.COMPLETED:
            public["thumbnailUrl"] = self.media(f"{clip['mediaPrefix']}/thumbnail.jpg")
        return public

    def listing(self, stream: str | None, query: Mapping[str, str]) -> dict[str, Any]:
        sort = query.get("sort", "recent")
        if sort not in {"recent", "score"}:
            raise ValueError("Unknown highlight sort")
        limit = min(100, max(1, int(query.get("limit", 24))))
        filters = [iso(timestamp(query[key])) if query.get(key) else None for key in ("from", "to")]
        if all(filters) and filters[0] > filters[1]:
            raise ValueError("Invalid highlight time range")
        context = [stream, sort, *filters]
        token = cursor_decode(query["cursor"]) if query.get("cursor") else None
        if token is not None and (not isinstance(token, list) or len(token) != 2 or token[0] != context):
            raise ValueError("Cursor does not match this query")
        clips, next_cursor = self.store.highlights(stream, sort, token[1] if token else None, limit, *filters)
        return {"items": [self.present(clip) for clip in clips],
                "nextCursor": cursor_encode([context, next_cursor]) if next_cursor else None}

    def route(self, method: str, path: str, query: Mapping[str, str], body: Any,
              admin: bool = False) -> tuple[int, Any]:
        parts = [part for part in path.strip("/").split("/") if part]
        if method == "GET":
            return 200, self.read(parts, query, admin)
        if method == "POST":
            if not admin:
                raise ApiError(401, "Administrator authorization is required")
            if not isinstance(body, dict):
                raise ValueError("Expected a JSON object")
            return (201 if parts == ["streams"] else 202), self.write(parts, body)
        raise ApiError(405, "Method not allowed")

    def read(self, parts: list[str], query: Mapping[str, str], admin: bool) -> Any:
        match parts:
            case ["detection-comparison"]:
                return comparison()
            case ["streams"]:
                return {"items": [stream.public() for stream in self.store.streams()]}
            case ["streams", stream_id, *resource]:
                stream = self.store.get_stream(identifier(stream_id))
                if not stream:
                    raise ApiError(404, "Stream not found")
                if not resource:
                    return stream.public()
                if resource == ["highlights"]:
                    return self.listing(stream_id, query)
                if resource == ["engagement"]:
                    return {"items": self.store.trend(stream_id, min(3600, max(1, int(query.get("limit", 180)))))}
                if resource == ["chat"]:
                    return {"items": self.control.recent_chat(stream_id) if self.control else []}
            case ["highlights"]:
                return self.listing(None, query)
            case ["highlights", clip_id, *resource]:
                clip = self.store.get_clip(identifier(clip_id))
                if not clip:
                    raise ApiError(404, "Highlight not found")
                if not resource:
                    return self.present(clip)
                if resource == ["playback"]:
                    if clip["status"] != JobStatus.COMPLETED:
                        raise ApiError(409, "Clip is still processing")
                    return {"clipId": clip_id, "thumbnailUrl": self.present(clip)["thumbnailUrl"],
                            "renditions": {name.removesuffix(".mp4"): self.media(f"{clip['mediaPrefix']}/{name}")
                                           for name in clip["files"] if name.endswith(".mp4")}}
            case ["jobs", job_id]:
                clip = self.store.get_clip(identifier(job_id))
                if not clip:
                    raise ApiError(404, "Job not found")
                return self.present(clip)
            case ["pipeline"]:
                return {"items": [self.present(clip) for clip in self.store.pending(30)]}
            case ["metrics"]:
                if not admin:
                    raise ApiError(401, "Administrator authorization is required")
                return self.control.metrics() if self.control else {}
        raise ApiError(404, "Endpoint not found")

    def write(self, parts: list[str], body: dict[str, Any]) -> Any:
        if self.control is None:
            raise ApiError(404, "Simulator is disabled")
        match parts:
            case ["streams"]:
                stream = identifier(body.get("streamId"), "streamId")
                title, category = body.get("title"), body.get("category", "Simulation")
                if not isinstance(title, str) or not 1 <= len(title.strip()) <= 120:
                    raise ValueError("Title must contain 1–120 characters")
                if not isinstance(category, str) or not 1 <= len(category.strip()) <= 40:
                    raise ValueError("Category must contain 1–40 characters")
                return self.control.add_stream(stream, title.strip(), category.strip(), body).public()
            case ["streams", stream, "simulate"]:
                if not self.store.get_stream(identifier(stream)):
                    raise ApiError(404, "Stream not found")
                multiplier, duration = body.get("multiplier", 5), body.get("seconds", 8)
                if type(multiplier) not in (int, float) or not 1 <= multiplier <= 30:
                    raise ValueError("Multiplier must be between 1 and 30")
                if type(duration) is not int or not 1 <= duration <= 120:
                    raise ValueError("Seconds must be between 1 and 120")
                changes = body.get("detection", {})
                if not isinstance(changes, dict):
                    raise ValueError("Detection settings must be an object")
                return self.control.simulate(stream, multiplier, duration, changes)
        raise ApiError(404, "Endpoint not found")
