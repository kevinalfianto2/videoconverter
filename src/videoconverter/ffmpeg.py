"""Everything that talks to the FFmpeg binary: locating, probing and building commands."""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from videoconverter.models import (
    FFmpegNotFoundError,
    MediaInfo,
    Mode,
    Quality,
    StreamPlan,
)

logger = logging.getLogger(__name__)

ENV_FFMPEG = "VIDEOCONVERTER_FFMPEG"

# Codecs that can be stored in an MP4 container unchanged and play almost everywhere.
VIDEO_COPY_CODECS = frozenset({"h264", "hevc", "mpeg4", "av1"})
AUDIO_COPY_CODECS = frozenset({"aac", "mp3", "ac3", "eac3"})

_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_STREAM_RE = re.compile(r"Stream #\d+:\d+[^:\n]*: (Video|Audio): (\w+)")


def no_window_flag() -> int:
    """Stops a console window flashing up on Windows (0 on other platforms)."""
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _exe_name() -> str:
    return "ffmpeg.exe" if os.name == "nt" else "ffmpeg"


def _bundled_dirs() -> list[Path]:
    dirs: list[Path] = []
    frozen_root = getattr(sys, "_MEIPASS", None)  # set inside a PyInstaller build
    if frozen_root:
        dirs.append(Path(frozen_root) / "ffmpeg")
    dirs.append(Path(__file__).resolve().parents[2] / "vendor" / "ffmpeg")  # source checkout
    return dirs


def find_ffmpeg() -> str:
    """Locate ffmpeg: env var, then the bundled copy, then PATH."""
    override = os.environ.get(ENV_FFMPEG)
    if override:
        if Path(override).is_file():
            return override
        raise FFmpegNotFoundError(f"{ENV_FFMPEG} points to a missing file: {override}")
    for folder in _bundled_dirs():
        candidate = folder / _exe_name()
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("ffmpeg")
    if found:
        return found
    raise FFmpegNotFoundError(
        "FFmpeg was not found. Put ffmpeg.exe in vendor\\ffmpeg, add it to PATH, "
        f"or set {ENV_FFMPEG} to its full path."
    )


def parse_media_info(text: str) -> MediaInfo:
    """Parse the banner printed by ``ffmpeg -i <file>``."""
    duration = None
    match = _DURATION_RE.search(text)
    if match:
        hours, minutes, seconds = match.groups()
        duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)

    video: str | None = None
    audio: list[str] = []
    for kind, codec in _STREAM_RE.findall(text):
        if kind == "Video" and video is None:
            video = codec
        elif kind == "Audio":
            audio.append(codec)
    return MediaInfo(duration=duration, video_codec=video, audio_codecs=tuple(audio))


def probe(ffmpeg: str, source: Path) -> MediaInfo:
    """Inspect a file. Uses ffmpeg itself so only one binary has to be shipped."""
    try:
        result = subprocess.run(
            [ffmpeg, "-hide_banner", "-i", str(source)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            creationflags=no_window_flag(),
        )  # exits with code 1 ("no output file") - that is expected, so no check=True
    except (OSError, subprocess.SubprocessError):
        logger.warning("Could not probe %s", source)
        return MediaInfo()
    return parse_media_info(result.stdout)


def plan_streams(info: MediaInfo, mode: Mode) -> StreamPlan:
    """Decide what can be copied. Unknown input means: re-encode everything (safe choice)."""
    if not info.is_known:
        return StreamPlan(copy_video=False, copy_audio=False)
    copy_video = mode is Mode.FAST and info.video_codec in VIDEO_COPY_CODECS
    copy_audio = all(codec in AUDIO_COPY_CODECS for codec in info.audio_codecs)
    return StreamPlan(copy_video, copy_audio, info.video_codec)


def build_command(
    ffmpeg: str, source: Path, destination: Path, plan: StreamPlan, quality: Quality
) -> list[str]:
    """Build the argument list (no shell involved, so paths with spaces are safe)."""
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-nostats",
        "-loglevel", "error",
        "-progress", "pipe:1",
        "-y",
        "-i", str(source),
        "-map", "0:v:0",  # first video stream
        "-map", "0:a?",   # all audio streams, if any (drops MOV-only data tracks)
    ]
    if plan.copy_video:
        cmd += ["-c:v", "copy"]
        if plan.video_codec == "hevc":
            cmd += ["-tag:v", "hvc1"]  # lets Apple players recognise HEVC in MP4
    else:
        cmd += [
            "-c:v", "libx264", "-preset", "medium", "-crf", str(quality.crf),
            "-pix_fmt", "yuv420p",  # widest player compatibility
        ]
    cmd += ["-c:a", "copy"] if plan.copy_audio else ["-c:a", "aac", "-b:a", "192k"]
    cmd += ["-movflags", "+faststart", "-f", "mp4", str(destination)]
    return cmd


def parse_progress_seconds(line: str) -> float | None:
    """Elapsed output time from an FFmpeg ``-progress`` line, or None."""
    key, _, value = line.strip().partition("=")
    if key != "out_time_us":
        return None
    try:
        return int(value) / 1_000_000
    except ValueError:  # FFmpeg prints "N/A" at the start
        return None
