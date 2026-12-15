"""Command line entry point. With no input files, the GUI is launched."""

from __future__ import annotations

import argparse
import glob
import logging
import sys
import threading
from collections.abc import Sequence
from pathlib import Path

from videoconverter import __version__
from videoconverter.batch import JobResult, JobStatus, convert_batch
from videoconverter.models import IfExists, Mode, Quality


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="videoconverter",
        description="Convert .mov videos to .mp4. Run without arguments to open the GUI.",
    )
    parser.add_argument("inputs", nargs="*", help="one or more .mov files (wildcards allowed)")
    parser.add_argument(
        "-o", "--output-dir", type=Path, help="folder for the .mp4 files (default: next to input)"
    )
    parser.add_argument(
        "-q", "--quality", choices=[q.value for q in Quality], default=Quality.BALANCED.value,
        help="quality when video must be re-encoded (default: balanced)",
    )
    parser.add_argument(
        "--reencode", action="store_true",
        help="always re-encode video instead of copying it when possible",
    )
    parser.add_argument(
        "-f", "--force", action="store_true",
        help="overwrite existing files (default: save as 'name (1).mp4')",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="show debug logging")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def expand_inputs(patterns: Sequence[str]) -> list[Path]:
    """Expand wildcards ourselves: PowerShell and cmd do not do it for programs."""
    paths: list[Path] = []
    for pattern in patterns:
        if any(ch in pattern for ch in "*?["):
            matches = sorted(glob.glob(pattern))
            if not matches:
                print(f"Warning: no files match '{pattern}'", file=sys.stderr)
            paths.extend(Path(m) for m in matches)
        else:
            paths.append(Path(pattern))
    return paths


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING, format="%(levelname)s: %(message)s"
    )

    if not args.inputs:
        from videoconverter.gui import run  # lazy: the CLI works without Tk

        run()
        return 0

    sources = expand_inputs(args.inputs)
    if not sources:
        return 1
    total = len(sources)

    def on_start(index: int, path: Path) -> None:
        print(f"[{index + 1}/{total}] {path.name}", file=sys.stderr)

    def on_progress(_index: int, fraction: float) -> None:
        print(f"\r    {fraction * 100:5.1f}%", end="", file=sys.stderr, flush=True)

    def on_done(_index: int, job: JobResult) -> None:
        print(f"\r    {job.status.value}: {job.summary}", file=sys.stderr)

    try:
        results = convert_batch(
            sources,
            args.output_dir,
            Quality(args.quality),
            mode=Mode.REENCODE if args.reencode else Mode.FAST,
            if_exists=IfExists.OVERWRITE if args.force else IfExists.RENAME,
            on_file_start=on_start,
            on_file_progress=on_progress,
            on_file_done=on_done,
            cancel_event=threading.Event(),
        )
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except OSError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    failed = sum(1 for r in results if r.status is not JobStatus.DONE)
    print(f"{len(results) - failed} converted, {failed} failed.", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
