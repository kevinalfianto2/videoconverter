"""Convert a single .mov file to .mp4. No GUI dependency, so it is easy to test and reuse."""

from __future__ import annotations

import logging
import os
import subprocess
import threading
from collections import deque
from collections.abc import Callable
from pathlib import Path

from videoconverter import ffmpeg
from videoconverter.models import (
    ConversionCancelledError,
    ConversionError,
    ConversionResult,
    IfExists,
    Mode,
    Quality,
)

logger = logging.getLogger(__name__)

SOURCE_SUFFIX = ".mov"
OUTPUT_SUFFIX = ".mp4"

ProgressCallback = Callable[[float], None]


def default_output_path(source: str | Path) -> Path:
    """Same folder and name as the source, with an .mp4 extension."""
    return Path(source).with_suffix(OUTPUT_SUFFIX)


def unique_path(path: Path) -> Path:
    """Return ``path`` if free, otherwise ``name (1).ext``, ``name (2).ext``, ..."""
    if not path.exists():
        return path
    counter = 1
    while True:
        candidate = path.with_name(f"{path.stem} ({counter}){path.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def validate_source(source: Path) -> None:
    if not source.is_file():
        raise FileNotFoundError(f"Input file not found: {source}")
    if source.suffix.lower() != SOURCE_SUFFIX:
        raise ValueError(f"Input must be a {SOURCE_SUFFIX} file, got '{source.suffix}'")


def convert(
    source: str | Path,
    destination: str | Path | None = None,
    quality: Quality = Quality.BALANCED,
    *,
    mode: Mode = Mode.FAST,
    if_exists: IfExists = IfExists.RENAME,
    on_progress: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
) -> ConversionResult:
    """Convert one .mov file to .mp4.

    In ``Mode.FAST`` video/audio that MP4 can already hold are copied without re-encoding;
    only incompatible streams are re-encoded (using ``quality`` for video).

    Output is written to ``<name>.mp4.part`` and renamed on success, so a failed or cancelled
    run never leaves a corrupt .mp4 behind.

    Raises:
        FileNotFoundError, ValueError, FileExistsError: bad arguments.
        FFmpegNotFoundError: FFmpeg is missing.
        ConversionCancelledError: ``cancel_event`` was set.
        ConversionError: FFmpeg failed.
    """
    src = Path(source)
    validate_source(src)

    dst = Path(destination) if destination else default_output_path(src)
    if dst.suffix.lower() != OUTPUT_SUFFIX:
        raise ValueError(f"Output must be a {OUTPUT_SUFFIX} file, got '{dst.suffix}'")
    if not dst.parent.is_dir():
        raise FileNotFoundError(f"Output folder does not exist: {dst.parent}")
    if dst.exists():
        if if_exists is IfExists.ERROR:
            raise FileExistsError(f"Output file already exists: {dst}")
        if if_exists is IfExists.RENAME:
            dst = unique_path(dst)

    binary = ffmpeg.find_ffmpeg()
    info = ffmpeg.probe(binary, src)
    plan = ffmpeg.plan_streams(info, mode)
    temp = dst.with_name(dst.name + ".part")
    cmd = ffmpeg.build_command(binary, src, temp, plan, quality)
    logger.info("Converting %s -> %s (plan=%s)", src, dst, plan)
    logger.debug("Command: %s", cmd)

    try:
        _run(cmd, info.duration, on_progress, cancel_event)
        os.replace(temp, dst)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise

    if on_progress:
        on_progress(1.0)
    return ConversionResult(dst, plan.copy_video, plan.copy_audio)


def _run(
    cmd: list[str],
    duration: float | None,
    on_progress: ProgressCallback | None,
    cancel_event: threading.Event | None,
) -> None:
    tail: deque[str] = deque(maxlen=15)  # last log lines, shown if FFmpeg fails
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,  # single pipe: no deadlock risk
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=ffmpeg.no_window_flag(),
        )
    except OSError as exc:
        raise ConversionError(f"Could not start FFmpeg: {exc}") from exc

    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            if cancel_event is not None and cancel_event.is_set():
                proc.terminate()
                proc.wait(timeout=10)
                raise ConversionCancelledError("Conversion cancelled")
            seconds = ffmpeg.parse_progress_seconds(line)
            if seconds is not None:
                if on_progress and duration:
                    on_progress(min(seconds / duration, 0.99))
            elif line.strip() and "=" not in line:
                tail.append(line.strip())
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()

    if proc.wait() != 0:
        detail = "\n".join(tail) or "unknown error"
        raise ConversionError(f"FFmpeg failed (exit code {proc.returncode}):\n{detail}")
