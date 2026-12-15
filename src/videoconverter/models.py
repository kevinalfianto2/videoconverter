"""Shared types: errors, option enums and small immutable result objects."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class ConversionError(Exception):
    """Conversion failed."""


class FFmpegNotFoundError(ConversionError):
    """FFmpeg could not be located on this machine."""


class ConversionCancelledError(ConversionError):
    """Conversion was cancelled by the caller."""


class Quality(str, Enum):
    """x264 quality presets, used only when video has to be re-encoded.

    The value maps to the CRF setting (lower = better quality, bigger file).
    """

    HIGH = "high"
    BALANCED = "balanced"
    SMALL = "small"

    @property
    def crf(self) -> int:
        return {Quality.HIGH: 18, Quality.BALANCED: 23, Quality.SMALL: 28}[self]


class Mode(str, Enum):
    """FAST copies streams that MP4 can already hold; REENCODE always re-encodes the video."""

    FAST = "fast"
    REENCODE = "reencode"


class IfExists(str, Enum):
    """What to do when the output file already exists."""

    RENAME = "rename"  # name (1).mp4, name (2).mp4, ...
    OVERWRITE = "overwrite"
    ERROR = "error"


@dataclass(frozen=True)
class MediaInfo:
    """What we learned about an input file."""

    duration: float | None = None
    video_codec: str | None = None
    audio_codecs: tuple[str, ...] = ()

    @property
    def is_known(self) -> bool:
        return self.video_codec is not None


@dataclass(frozen=True)
class StreamPlan:
    """Which streams can be copied untouched and which must be re-encoded."""

    copy_video: bool
    copy_audio: bool
    video_codec: str | None = None


@dataclass(frozen=True)
class ConversionResult:
    output: Path
    copied_video: bool
    copied_audio: bool

    @property
    def description(self) -> str:
        if self.copied_video and self.copied_audio:
            return "fast copy, no re-encode"
        if self.copied_video:
            return "video copied, audio converted"
        return "re-encoded"
