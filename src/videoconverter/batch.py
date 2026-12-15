"""Convert many files one after another, reporting progress through callbacks."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from videoconverter.converter import OUTPUT_SUFFIX, convert
from videoconverter.models import (
    ConversionCancelledError,
    ConversionError,
    ConversionResult,
    IfExists,
    Mode,
    Quality,
)

logger = logging.getLogger(__name__)


class JobStatus(str, Enum):
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class JobResult:
    source: Path
    status: JobStatus
    result: ConversionResult | None = None
    error: str | None = None

    @property
    def summary(self) -> str:
        if self.status is JobStatus.DONE and self.result:
            return f"{self.result.output.name} ({self.result.description})"
        if self.status is JobStatus.CANCELLED:
            return "Cancelled"
        lines = (self.error or "Unknown error").strip().splitlines()
        return lines[-1] if lines else "Unknown error"


def convert_batch(
    sources: Sequence[str | Path],
    output_dir: str | Path | None = None,
    quality: Quality = Quality.BALANCED,
    *,
    mode: Mode = Mode.FAST,
    if_exists: IfExists = IfExists.RENAME,
    on_file_start: Callable[[int, Path], None] | None = None,
    on_file_progress: Callable[[int, float], None] | None = None,
    on_file_done: Callable[[int, JobResult], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> list[JobResult]:
    """Convert ``sources`` sequentially. One failing file does not stop the rest.

    Output files go to ``output_dir`` (created if needed) or next to each source.
    Returns one JobResult per file that was attempted; if cancelled, the files not yet
    started are not in the list.
    """
    folder = Path(output_dir) if output_dir else None
    if folder:
        folder.mkdir(parents=True, exist_ok=True)

    results: list[JobResult] = []
    for index, raw in enumerate(sources):
        if cancel_event is not None and cancel_event.is_set():
            break
        source = Path(raw)
        destination = folder / source.with_suffix(OUTPUT_SUFFIX).name if folder else None
        if on_file_start:
            on_file_start(index, source)

        try:
            result = convert(
                source,
                destination,
                quality,
                mode=mode,
                if_exists=if_exists,
                on_progress=(lambda f, i=index: on_file_progress(i, f)) if on_file_progress else None,
                cancel_event=cancel_event,
            )
            job = JobResult(source, JobStatus.DONE, result=result)
        except ConversionCancelledError:
            job = JobResult(source, JobStatus.CANCELLED)
        except (ConversionError, OSError, ValueError) as exc:
            logger.warning("Failed to convert %s: %s", source, exc)
            job = JobResult(source, JobStatus.FAILED, error=str(exc))

        results.append(job)
        if on_file_done:
            on_file_done(index, job)
        if job.status is JobStatus.CANCELLED:
            break
    return results
