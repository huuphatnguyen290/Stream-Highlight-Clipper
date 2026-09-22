import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .boundaries import ClipSelection
from .simulator import FFMPEG, FFPROBE


@dataclass(frozen=True, slots=True)
class VideoInfo:
    duration: float
    width: int
    height: int
    audio: bool
    bytes: int


def run(args: list[str], directory: Path, timeout: int = 105) -> str:
    result = subprocess.run(args, cwd=directory, capture_output=True, timeout=timeout, check=False)
    if result.returncode:
        raise RuntimeError(f"{Path(args[0]).name} returned {result.returncode}")
    return result.stdout.decode("utf-8")


def probe(file: Path, expected: float) -> VideoInfo:
    raw = run([FFPROBE, "-v", "error", "-show_streams", "-show_format", "-of", "json", file.name],
              file.parent, 20)
    data: dict[str, Any] = json.loads(raw)
    video = next((stream for stream in data["streams"] if stream["codec_type"] == "video"), None)
    audio = next((stream for stream in data["streams"] if stream["codec_type"] == "audio"), None)
    duration = float(data["format"]["duration"])
    if (not video or video["codec_name"] != "h264" or audio and audio["codec_name"] != "aac"
            or abs(duration - expected) > 0.25):
        raise ValueError("Output codec or duration validation failed")
    if audio and abs(float(audio.get("start_time", 0)) - float(video.get("start_time", 0))) > 0.15:
        raise ValueError("Audio/video timestamp validation failed")
    return VideoInfo(duration, int(video["width"]), int(video["height"]), audio is not None,
                     file.stat().st_size)


def assemble(selection: ClipSelection, workspace: Path) -> None:
    if sum(Path(segment.uri).stat().st_size for segment in selection.segments) > 512 * 1024 * 1024:
        raise ValueError("Combined segment size exceeds workspace budget")
    manifest = ["ffconcat version 1.0"]
    for index, segment in enumerate(selection.segments):
        filename = f"segment-{index:03}.ts"
        shutil.copyfile(segment.uri, workspace / filename)
        manifest += [f"file {filename}", f"duration {segment.duration:.6f}"]
    (workspace / "selection.ffconcat").write_text("\n".join(manifest) + "\n", encoding="ascii")


def encode(selection: ClipSelection, workspace: Path, mode: str = "accurate",
           renditions: bool = True, preset: str = "veryfast") -> tuple[VideoInfo, list[str], str]:
    if mode not in {"accurate", "fast"} or preset not in {"ultrafast", "veryfast", "fast", "medium"}:
        raise ValueError("Invalid video processing mode or preset")
    assemble(selection, workspace)
    base = [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    input_args = ["-protocol_whitelist", "file", "-f", "concat", "-safe", "1", "-i", "selection.ffconcat"]
    maps = ["-map", "0:v:0", "-map", "0:a:0?"]
    accurate = ["-c:v", "libx264", "-threads", "2", "-preset", preset, "-pix_fmt", "yuv420p", "-c:a", "aac"]
    output = ["-movflags", "+faststart", "original.mp4"]
    info = None
    used = "accurate"
    if mode == "fast" and selection.aligned:
        try:
            run(base + input_args + maps + ["-c", "copy"] + output, workspace)
            info = probe(workspace / "original.mp4", selection.duration)
            run(base + ["-xerror", "-i", "original.mp4", "-f", "null", "-"], workspace)
            used = "fast"
        except (RuntimeError, ValueError):
            pass
    if used == "accurate":
        run(base + input_args + ["-ss", f"{selection.offset:.6f}", "-t", f"{selection.duration:.6f}"]
            + maps + accurate + output, workspace)
        info = probe(workspace / "original.mp4", selection.duration)
    assert info is not None
    artifacts = ["original.mp4", "thumbnail.jpg"]
    run(base + ["-ss", str(max(0.0, info.duration / 2)), "-i", "original.mp4", "-frames:v", "1",
                "-vf", "scale=min(960\\,iw):-2", "-q:v", "3", "thumbnail.jpg"], workspace)
    if renditions:
        for height in (720, 480):
            if info.height <= height:
                continue
            name = f"{height}p.mp4"
            run(base + ["-i", "original.mp4", "-vf", f"scale=-2:{height}"] + maps + accurate
                + ["-movflags", "+faststart", name], workspace)
            probe(workspace / name, selection.duration)
            artifacts.append(name)
    return info, artifacts, used
