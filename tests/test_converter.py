import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from videoconverter import converter
from videoconverter.models import (
    ConversionCancelledError,
    IfExists,
    Mode,
)


def test_default_output_path_swaps_extension():
    assert converter.default_output_path("a/b/clip.MOV") == Path("a/b/clip.mp4")


def test_unique_path_numbers_collisions(tmp_path):
    target = tmp_path / "clip.mp4"
    assert converter.unique_path(target) == target
    target.write_bytes(b"x")
    assert converter.unique_path(target) == tmp_path / "clip (1).mp4"
    (tmp_path / "clip (1).mp4").write_bytes(b"x")
    assert converter.unique_path(target) == tmp_path / "clip (2).mp4"


def test_rejects_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        converter.convert(tmp_path / "nope.mov")


def test_rejects_wrong_input_extension(tmp_path):
    bad = tmp_path / "clip.avi"
    bad.write_bytes(b"x")
    with pytest.raises(ValueError, match=".mov"):
        converter.convert(bad)


def test_rejects_wrong_output_extension(tmp_path):
    src = tmp_path / "clip.mov"
    src.write_bytes(b"x")
    with pytest.raises(ValueError, match=".mp4"):
        converter.convert(src, tmp_path / "out.mkv")


def test_error_mode_refuses_existing_output(tmp_path):
    src = tmp_path / "clip.mov"
    src.write_bytes(b"x")
    (tmp_path / "clip.mp4").write_bytes(b"old")
    with pytest.raises(FileExistsError):
        converter.convert(src, if_exists=IfExists.ERROR)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg not installed")
class TestWithFFmpeg:
    @pytest.fixture
    def make_mov(self, tmp_path):
        def _make(name: str, vcodec: str, acodec: str) -> Path:
            path = tmp_path / name
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=1:size=160x120:rate=10",
                 "-f", "lavfi", "-i", "sine=duration=1", "-c:v", vcodec, "-c:a", acodec,
                 "-shortest", str(path)],
                check=True,
            )
            return path
        return _make

    def test_fast_mode_copies_video_and_converts_pcm_audio(self, make_mov):
        src = make_mov("a.mov", "libx264", "pcm_s16le")
        seen: list[float] = []
        result = converter.convert(src, on_progress=seen.append)
        assert result.copied_video and not result.copied_audio
        assert result.output.stat().st_size > 0
        assert not result.output.with_name(result.output.name + ".part").exists()
        assert seen[-1] == 1.0

    def test_fast_mode_copies_everything_when_compatible(self, make_mov):
        result = converter.convert(make_mov("b.mov", "libx264", "aac"))
        assert result.copied_video and result.copied_audio

    def test_incompatible_video_falls_back_to_reencode(self, make_mov):
        result = converter.convert(make_mov("c.mov", "prores", "aac"))
        assert not result.copied_video and result.output.stat().st_size > 0

    def test_reencode_mode(self, make_mov):
        result = converter.convert(make_mov("d.mov", "libx264", "aac"), mode=Mode.REENCODE)
        assert not result.copied_video

    def test_existing_output_is_renamed_not_overwritten(self, make_mov):
        src = make_mov("e.mov", "libx264", "aac")
        first = converter.convert(src)
        second = converter.convert(src)
        assert first.output.name == "e.mp4"
        assert second.output.name == "e (1).mp4"

    def test_cancel_leaves_no_files(self, make_mov):
        src = make_mov("f.mov", "libx264", "aac")
        event = threading.Event()
        event.set()
        with pytest.raises(ConversionCancelledError):
            converter.convert(src, cancel_event=event)
        assert not list(src.parent.glob("*.mp4*"))
