# Bundled FFmpeg

`ffmpeg.exe` is **not** committed to git (see `.gitignore`). To build the `.exe`:

1. Download a Windows build of FFmpeg that includes `libx264`, e.g. the *release essentials*
   build from <https://www.gyan.dev/ffmpeg/builds/>.
2. Copy `bin\ffmpeg.exe` into this folder.
3. Copy the build's license file here as `LICENSE.txt` (it is added to the package).
4. Run `scripts\build_exe.ps1`.

The same folder is also used when running from source, so you don't need FFmpeg on `PATH`.

> Builds that include libx264 are GPL-licensed. See `THIRD_PARTY_NOTICES.md` before
> distributing the `.exe`.
