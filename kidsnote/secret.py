"""키즈노트 로그인 유지 정보 저장.

비밀번호는 저장하지 않습니다. 로그인하면 받는 세션 값만 저장하고, Windows 에서는
DPAPI(현재 Windows 사용자만 풀 수 있는 암호화)로 감쌉니다. 다른 OS 에서는
파일 권한을 사용자 전용으로 둡니다.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Optional

from .settings import data_dir


def _path() -> Path:
    return data_dir() / "session.bin"


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class _Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _blob(data: bytes) -> _Blob:
        buf = ctypes.create_string_buffer(data, len(data))
        return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))

    def _protect(data: bytes) -> bytes:
        out = _Blob()
        if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(_blob(data)), "kidsnote", None, None, None, 0, ctypes.byref(out)
        ):
            raise OSError("암호화 실패")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)

    def _unprotect(data: bytes) -> bytes:
        out = _Blob()
        if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(_blob(data)), None, None, None, None, 0, ctypes.byref(out)
        ):
            raise OSError("복호화 실패")
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)
else:  # pragma: no cover - Windows 밖에서는 권한만
    def _protect(data: bytes) -> bytes:
        return data

    def _unprotect(data: bytes) -> bytes:
        return data


def save_session(session_id: str, username: str = "") -> None:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps({"session_id": session_id, "username": username}).encode("utf-8")
    p.write_bytes(_protect(raw))
    if sys.platform != "win32":  # pragma: no cover
        os.chmod(p, 0o600)


def load_session() -> Optional[dict]:
    p = _path()
    if not p.exists():
        return None
    try:
        return json.loads(_unprotect(p.read_bytes()).decode("utf-8"))
    except (OSError, ValueError):
        return None


def clear_session() -> None:
    _path().unlink(missing_ok=True)
