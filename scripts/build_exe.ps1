<#
.SYNOPSIS
  Builds the Windows executable with PyInstaller, bundling FFmpeg.

.PARAMETER OneFile
  Build a single VideoConverter.exe. It is simpler to hand out, but slower to start because it
  unpacks the bundled FFmpeg on every launch. Default: a folder, zipped for distribution.
#>
param([switch]$OneFile)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path "vendor\ffmpeg\ffmpeg.exe")) {
    throw "Missing vendor\ffmpeg\ffmpeg.exe - see vendor\ffmpeg\README.md"
}

python -m pip install -e ".[build]"

$piArgs = @(
    "--noconfirm", "--clean", "--windowed",
    "--name", "VideoConverter",
    "--paths", "src",
    "--add-binary", "vendor\ffmpeg\ffmpeg.exe;ffmpeg",
    "--add-data", "LICENSE;.",
    "--add-data", "THIRD_PARTY_NOTICES.md;."
)
if (Test-Path "vendor\ffmpeg\LICENSE.txt") {
    $piArgs += @("--add-data", "vendor\ffmpeg\LICENSE.txt;ffmpeg")
}
$piArgs += $(if ($OneFile) { "--onefile" } else { "--onedir" })

python -m PyInstaller @piArgs packaging\launcher.py

if (-not $OneFile) {
    Compress-Archive -Path "dist\VideoConverter\*" -DestinationPath "dist\VideoConverter-win64.zip" -Force
    Write-Host "Done: dist\VideoConverter-win64.zip"
} else {
    Write-Host "Done: dist\VideoConverter.exe"
}
