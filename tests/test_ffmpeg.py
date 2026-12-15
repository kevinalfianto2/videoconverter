from pathlib import Path

import pytest

from videoconverter import ffmpeg
from videoconverter.models import FFmpegNotFoundError, MediaInfo, Mode, Quality, StreamPlan

PROBE_TEXT = """\
Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'a.mov':
  Duration: 00:01:02.50, start: 0.000000, bitrate: 5000 kb/s
  Stream #0:0[0x1](und): Video: h264 (High) (avc1 / 0x31637661), yuv420p, 1920x1080, 30 fps (default)
  Stream #0:1[0x2](und): Audio: pcm_s16le (sowt / 0x74776F73), 48000 Hz, stereo, s16 (default)
  Stream #0:2[0x3](und): Data: none (tmcd / 0x64636D74)
"""


def test_parse_media_info():
    info = ffmpeg.parse_media_info(PROBE_TEXT)
    assert info == MediaInfo(62.5, "h264", ("pcm_s16le",))


def test_parse_media_info_garbage_is_unknown():
    assert not ffmpeg.parse_media_info("nothing useful").is_known


@pytest.mark.parametrize(
    ("line", "expected"),
    [("out_time_us=2500000\n", 2.5), ("out_time_us=N/A\n", None), ("frame=10\n", None)],
)
def test_parse_progress_seconds(line, expected):
    assert ffmpeg.parse_progress_seconds(line) == expected


class TestPlanStreams:
    def test_fast_copies_compatible_video_and_converts_pcm_audio(self):
        plan = ffmpeg.plan_streams(MediaInfo(1, "h264", ("pcm_s16le",)), Mode.FAST)
        assert (plan.copy_video, plan.copy_audio) == (True, False)

    def test_fast_copies_everything_when_compatible(self):
        plan = ffmpeg.plan_streams(MediaInfo(1, "hevc", ("aac",)), Mode.FAST)
        assert (plan.copy_video, plan.copy_audio) == (True, True)

    def test_incompatible_video_is_reencoded(self):
        plan = ffmpeg.plan_streams(MediaInfo(1, "prores", ("aac",)), Mode.FAST)
        assert plan.copy_video is False

    def test_reencode_mode_never_copies_video(self):
        plan = ffmpeg.plan_streams(MediaInfo(1, "h264", ("aac",)), Mode.REENCODE)
        assert plan.copy_video is False

    def test_unknown_input_reencodes_everything(self):
        plan = ffmpeg.plan_streams(MediaInfo(), Mode.FAST)
        assert (plan.copy_video, plan.copy_audio) == (False, False)


class TestBuildCommand:
    src, dst = Path("in.mov"), Path("out.mp4.part")

    def test_copy_has_no_libx264(self):
        cmd = ffmpeg.build_command("ffmpeg", self.src, self.dst, StreamPlan(True, True, "h264"), Quality.HIGH)
        assert cmd[cmd.index("-c:v") + 1] == "copy"
        assert cmd[cmd.index("-c:a") + 1] == "copy"
        assert "libx264" not in cmd

    def test_hevc_copy_is_tagged_for_apple_players(self):
        cmd = ffmpeg.build_command("ffmpeg", self.src, self.dst, StreamPlan(True, True, "hevc"), Quality.HIGH)
        assert cmd[cmd.index("-tag:v") + 1] == "hvc1"

    def test_reencode_uses_quality_crf(self):
        cmd = ffmpeg.build_command("ffmpeg", self.src, self.dst, StreamPlan(False, False), Quality.SMALL)
        assert cmd[cmd.index("-crf") + 1] == "28"
        assert cmd[cmd.index("-c:a") + 1] == "aac"
        assert cmd[-1] == str(self.dst)


def test_find_ffmpeg_env_override_must_exist(monkeypatch, tmp_path):
    monkeypatch.setenv(ffmpeg.ENV_FFMPEG, str(tmp_path / "missing.exe"))
    with pytest.raises(FFmpegNotFoundError):
        ffmpeg.find_ffmpeg()


def test_find_ffmpeg_not_found_message(monkeypatch):
    monkeypatch.delenv(ffmpeg.ENV_FFMPEG, raising=False)
    monkeypatch.setattr(ffmpeg, "_bundled_dirs", lambda: [])
    monkeypatch.setattr(ffmpeg.shutil, "which", lambda _name: None)
    with pytest.raises(FFmpegNotFoundError, match="vendor"):
        ffmpeg.find_ffmpeg()
