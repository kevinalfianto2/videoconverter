import threading
from pathlib import Path

from videoconverter import batch
from videoconverter.models import ConversionCancelledError, ConversionError, ConversionResult


def _fake_convert(sources_to_fail=()):
    def fake(source, destination=None, *_a, on_progress=None, cancel_event=None, **_k):
        if Path(source).name in sources_to_fail:
            raise ConversionError("boom\nlast line")
        if on_progress:
            on_progress(1.0)
        return ConversionResult(destination or Path(source).with_suffix(".mp4"), True, True)
    return fake


def test_one_failure_does_not_stop_the_batch(monkeypatch):
    monkeypatch.setattr(batch, "convert", _fake_convert({"b.mov"}))
    done: list[int] = []
    results = batch.convert_batch(
        ["a.mov", "b.mov", "c.mov"], on_file_done=lambda i, _j: done.append(i)
    )
    assert [r.status for r in results] == [
        batch.JobStatus.DONE, batch.JobStatus.FAILED, batch.JobStatus.DONE
    ]
    assert results[1].summary == "last line"
    assert done == [0, 1, 2]


def test_output_dir_is_created_and_used(monkeypatch, tmp_path):
    monkeypatch.setattr(batch, "convert", _fake_convert())
    out = tmp_path / "new" / "folder"
    results = batch.convert_batch(["x/a.mov"], out)
    assert out.is_dir()
    assert results[0].result.output == out / "a.mp4"


def test_cancel_before_start_converts_nothing(monkeypatch):
    monkeypatch.setattr(batch, "convert", _fake_convert())
    event = threading.Event()
    event.set()
    assert batch.convert_batch(["a.mov"], cancel_event=event) == []


def test_cancel_during_file_stops_the_batch(monkeypatch):
    def cancelling(*_a, **_k):
        raise ConversionCancelledError("x")
    monkeypatch.setattr(batch, "convert", cancelling)
    results = batch.convert_batch(["a.mov", "b.mov"])
    assert [r.status for r in results] == [batch.JobStatus.CANCELLED]
