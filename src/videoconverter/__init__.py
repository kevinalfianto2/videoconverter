"""videoconverter: batch-convert .mov videos to .mp4 using FFmpeg."""

from videoconverter.batch import JobResult, JobStatus, convert_batch
from videoconverter.converter import convert, default_output_path, unique_path
from videoconverter.models import (
    ConversionCancelledError,
    ConversionError,
    ConversionResult,
    FFmpegNotFoundError,
    IfExists,
    Mode,
    Quality,
)

__version__ = "0.2.0"

__all__ = [
    "ConversionCancelledError",
    "ConversionError",
    "ConversionResult",
    "FFmpegNotFoundError",
    "IfExists",
    "JobResult",
    "JobStatus",
    "Mode",
    "Quality",
    "__version__",
    "convert",
    "convert_batch",
    "default_output_path",
    "unique_path",
]
