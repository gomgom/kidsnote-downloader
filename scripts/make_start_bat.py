"""시작.bat 을 ASCII + CRLF 로 다시 만듦. 사용: python scripts/make_start_bat.py 시작.bat (uv 버전을 올릴 때 UV_SHA256 도 함께)"""
import sys
from pathlib import Path

UV_VERSION = "0.12.4"
UV_SHA256 = "4f3b7d63cd81fca0da5a655d973d20affca89ce6e5f9a29fd0183cc4204a7639"

ps = (
    "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; "
    "[Net.ServicePointManager]::SecurityProtocol='Tls12'; "
    "$d=Join-Path $env:APP 'tools'; $z=Join-Path $d 'uv.zip'; "
    "$u='https://github.com/astral-sh/uv/releases/download/'+$env:UV_VERSION+'/uv-x86_64-pc-windows-msvc.zip'; "
    "Invoke-WebRequest -UseBasicParsing -Uri $u -OutFile $z; "
    "$h=(Get-FileHash -Algorithm SHA256 $z).Hash.ToLower(); "
    "if ($h -ne $env:UV_SHA256) { Remove-Item $z; Write-Host 'uv checksum mismatch'; exit 2 }; "
    "Expand-Archive -Force $z (Join-Path $d 'uv'); Remove-Item $z"
)

lines = [
    "@echo off",
    "rem Kids Note Downloader launcher. Keep this file ASCII-only (messages live in scripts\\msg).",
    "setlocal",
    "chcp 65001 >nul",
    'cd /d "%~dp0"',
    "title Kids Note Downloader",
    "",
    'set "APP=%~dp0"',
    f'set "UV_VERSION={UV_VERSION}"',
    f'set "UV_SHA256={UV_SHA256}"',
    'set "UV=%APP%tools\\uv\\uv.exe"',
    "rem Everything (uv, Python, packages) stays inside this folder.",
    'set "UV_PYTHON_INSTALL_DIR=%APP%tools\\python"',
    'set "UV_CACHE_DIR=%APP%tools\\cache"',
    'set "UV_PYTHON_PREFERENCE=only-managed"',
    'set "UV_PYTHON=3.12"',
    "",
    'if exist "%UV%" goto sync',
    'type "%APP%scripts\\msg\\first.txt"',
    'if not exist "%APP%tools" mkdir "%APP%tools"',
    f'powershell -NoProfile -ExecutionPolicy Bypass -Command "{ps}"',
    "if errorlevel 1 goto fail",
    "",
    ":sync",
    'type "%APP%scripts\\msg\\sync.txt"',
    '"%UV%" sync --frozen --no-dev',
    "if errorlevel 1 goto fail",
    'if "%~1"=="" cls',
    '"%APP%.venv\\Scripts\\python.exe" -m kidsnote %*',
    "if errorlevel 1 goto fail",
    "exit /b 0",
    "",
    ":fail",
    'type "%APP%scripts\\msg\\fail.txt"',
    "pause",
    "exit /b 1",
]
text = "\r\n".join(lines) + "\r\n"
text.encode("ascii")
Path(sys.argv[1]).write_bytes(text.encode("ascii"))
print("ok", len(text))
