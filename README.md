# videoconverter

Batch-convert `.mov` videos to `.mp4` on Windows. Add many files, press **Convert**.

- **Fast by default:** video and audio that MP4 can already hold (H.264, HEVC, AAC, MP3, …) are
  copied without re-encoding, so conversion takes seconds and loses no quality. Only streams that
  don't fit (for example ProRes video or PCM audio) are re-encoded.
- **Three quality presets** (high / balanced / small), used only when video has to be re-encoded.
- **Never overwrites:** if `clip.mp4` exists, the new file is saved as `clip (1).mp4`.
- Minimal GUI, plus a command line. Python standard library only; powered by
  [FFmpeg](https://ffmpeg.org/).

## For users

Download `VideoConverter-win64.zip` from the Releases page, unzip, and run `VideoConverter.exe`.
Nothing else needs to be installed.

## Run from source

Requires Python 3.10+ (with Tkinter) and FFmpeg (bundled copy in `vendor\ffmpeg`, on `PATH`, or
set `VIDEOCONVERTER_FFMPEG`).

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
videoconverter                      # opens the GUI
```

Command line:

```powershell
videoconverter clip.mov
videoconverter *.mov -o D:\out -q high
videoconverter clip.mov --reencode   # always re-encode video
videoconverter clip.mov --force      # overwrite instead of "(1)" renaming
```

## Build the `.exe`

1. Put `ffmpeg.exe` (and its license) in `vendor\ffmpeg` — see `vendor\ffmpeg\README.md`.
2. Run:

```powershell
.\scripts\build_exe.ps1             # folder + dist\VideoConverter-win64.zip
.\scripts\build_exe.ps1 -OneFile    # single exe (slower to start)
```

Before publishing a release, read `THIRD_PARTY_NOTICES.md` about FFmpeg's license.

## Development

```powershell
ruff check .
pytest
```

```
src/videoconverter/
  models.py      enums, errors, result types
  ffmpeg.py      locate FFmpeg, inspect files, decide copy vs re-encode, build commands
  converter.py   convert one file (atomic output, progress, cancel)
  batch.py       convert many files with callbacks
  cli.py         command line; launches the GUI when no files are given
  gui.py         Tkinter UI; work runs in a background thread
tests/           pytest (FFmpeg integration tests are skipped when FFmpeg is missing)
```

## License

MIT. FFmpeg is licensed separately; see `THIRD_PARTY_NOTICES.md`.
