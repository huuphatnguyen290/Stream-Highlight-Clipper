import os
import subprocess
from pathlib import Path

FFMPEG = os.environ.get("PEAKCLIP_FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("PEAKCLIP_FFPROBE", "ffprobe")


def hls_command(width: int, height: int, segment_seconds: int, live: bool = True,
                seconds: int = 0, source: Path | None = None) -> list[str]:
    if (not 1 <= segment_seconds <= 10 or width not in {640, 854, 1280, 1920}
            or height not in {360, 480, 720, 1080} or not live and seconds < 1):
        raise ValueError("Unsupported simulator configuration")
    command = [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    if live:
        command += ["-re"]
    if source is None:
        command += ["-f", "lavfi", "-i", f"testsrc2=size={width}x{height}:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]
    else:
        command += ["-stream_loop", "-1", "-i", str(source.resolve())]
    if not live:
        command += ["-t", str(seconds)]
    flags = "program_date_time+independent_segments+temp_file"
    if live:
        flags += "+delete_segments"
    return command + [
        "-c:v", "libx264", "-preset", "veryfast", "-threads", "2", "-pix_fmt", "yuv420p",
        "-g", str(segment_seconds * 30), "-sc_threshold", "0", "-c:a", "aac", "-f", "hls",
        "-hls_time", str(segment_seconds), "-hls_list_size", "90" if live else "0",
        "-strftime", "0", "-hls_flags", flags, "-hls_segment_filename", "part-%06d.ts", "live.m3u8",
    ]


def start_live(directory: Path, width: int = 1280, height: int = 720,
               source: Path | None = None) -> subprocess.Popen[bytes]:
    directory.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(hls_command(width, height, 2, source=source), cwd=directory)
