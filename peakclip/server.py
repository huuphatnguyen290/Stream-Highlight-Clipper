import argparse
import json
import logging
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, unquote, urlsplit
from uuid import uuid4

from .api import API, ApiError, authorized
from .demo import Demo
from .demo_control import DemoControl

LOG = logging.getLogger(__name__)
MEDIA_TYPES = {".mp4": "video/mp4", ".jpg": "image/jpeg",
               ".m3u8": "application/vnd.apple.mpegurl", ".ts": "video/mp2t"}


def byte_range(header: str, size: int) -> tuple[int, int]:
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
    if match is None or not size or not any(match.groups()):
        raise ValueError("Invalid range")
    first, last = match.groups()
    start = int(first) if first else max(0, size - int(last))
    end = min(size - 1, int(last)) if first and last else size - 1
    if start > end:
        raise ValueError("Range is outside the resource")
    return start, end


def make_handler(api: API, media: Path, token: str) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.dispatch()

        def do_HEAD(self) -> None:
            self.dispatch()

        def do_POST(self) -> None:
            self.dispatch()

        def dispatch(self) -> None:
            target = urlsplit(self.path)
            path = unquote(target.path)
            request_id = uuid4().hex
            try:
                if path.startswith("/media/") and self.command in {"GET", "HEAD"}:
                    self.send_media(path.removeprefix("/media/"))
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= 8192:
                    raise ApiError(413, "Request body is too large")
                self.connection.settimeout(10)
                body = json.loads(self.rfile.read(length)) if length else None
                status, payload = api.route(
                    "GET" if self.command == "HEAD" else self.command, path.removeprefix("/api/"),
                    dict(parse_qsl(target.query, max_num_fields=20)), body,
                    authorized(self.headers.get("Authorization", ""), token),
                )
                self.send_json(status, payload, request_id)
            except ApiError as exc:
                self.send_json(exc.status, {"error": str(exc), "requestId": request_id}, request_id)
            except (ValueError, TypeError, OverflowError) as exc:
                self.send_json(400, {"error": str(exc), "requestId": request_id}, request_id)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return
            except Exception:
                LOG.exception("request_failed requestId=%s", request_id)
                self.send_json(500, {"error": "Internal server error", "requestId": request_id}, request_id)

        def send_json(self, status: int, payload: Any, request_id: str) -> None:
            data = json.dumps(payload, separators=(",", ":")).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Request-Id", request_id)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def send_media(self, relative: str) -> None:
            path = (media / relative).resolve()
            media_type = MEDIA_TYPES.get(path.suffix)
            if not path.is_relative_to(media) or not media_type or not path.is_file():
                raise ApiError(404, "Media not found")
            with path.open("rb") as file:
                size = os.fstat(file.fileno()).st_size
                start, end, status = 0, size - 1, 200
                if header := self.headers.get("Range"):
                    try:
                        start, end = byte_range(header, size)
                        status = 206
                    except ValueError:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{size}")
                        self.end_headers()
                        return
                self.send_response(status)
                self.send_header("Content-Type", media_type)
                self.send_header("Content-Length", str(end - start + 1))
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Cache-Control", "no-store" if path.suffix == ".m3u8" else "public, max-age=3600")
                if status == 206:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.end_headers()
                if self.command == "HEAD":
                    return
                file.seek(start)
                remaining = end - start + 1
                while remaining and (block := file.read(min(remaining, 64 * 1024))):
                    self.wfile.write(block)
                    remaining -= len(block)

        def log_message(self, fmt: str, *args: Any) -> None:
            LOG.debug("http status=%s", args[1] if len(args) > 1 else "-")

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local PeakClip demo")
    parser.add_argument("--data", type=Path, default=Path(".runtime"))
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--stream", action="append")
    parser.add_argument("--auto-spike", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    token = os.environ.get("PEAKCLIP_ADMIN_TOKEN", "local-demo")
    if args.host not in {"127.0.0.1", "localhost"} and not os.environ.get("PEAKCLIP_ADMIN_TOKEN"):
        parser.error("Set PEAKCLIP_ADMIN_TOKEN when binding to a non-loopback address")
    streams = args.stream or ["arena-finals", "studio-live"]
    demo = Demo(args.data, streams)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(
        API(demo.store, "/media", control=DemoControl(demo)),
                                                                     demo.media, token))
    demo.start()
    if args.auto_spike:
        demo.simulate(streams[0], 5, 9)
    LOG.info("peakclip_listening port=%d", server.server_port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        demo.close()


if __name__ == "__main__":
    main()
