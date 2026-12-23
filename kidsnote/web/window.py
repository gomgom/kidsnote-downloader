"""화면 창 — Edge(없으면 Chrome)의 '앱 창'으로 열고 프로그램과 함께 닫습니다.

- 앱 창: 주소창·탭이 없는 따로 된 창. 이 프로그램 전용 브라우저 프로필(data/browser)을 써서
  평소 쓰는 브라우저와 섞이지 않고, 그래서 프로그램이 이 창만 골라 닫을 수 있습니다.
- 검은 창(시작.bat)을 닫거나 프로그램이 어떻게 끝나든 Windows '작업 개체'가 앱 창도 함께 닫습니다.
- 앱 창을 닫으면 프로그램도 끝납니다 (받는 중이면 다 받은 뒤에).
- Edge·Chrome 을 못 찾으면 예전처럼 기본 브라우저 탭으로 엽니다.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Callable, Optional

from ..settings import data_dir

_job = None   # 작업 개체 핸들 — 프로그램이 끝나야 닫히도록 계속 붙잡아 둠


def find_browser() -> Optional[str]:
    """Edge 를 먼저, 없으면 Chrome."""
    if sys.platform != "win32":
        return None
    found: dict[str, list[Path]] = {"msedge.exe": [], "chrome.exe": []}
    sub = {"msedge.exe": "Microsoft/Edge/Application", "chrome.exe": "Google/Chrome/Application"}
    for env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            for exe, rel in sub.items():
                found[exe].append(Path(base) / rel / exe)
    try:
        import winreg

        for exe in found:
            for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                        found[exe].append(Path(winreg.QueryValue(k, None)))
                except OSError:
                    pass
    except ImportError:
        pass
    for exe in ("msedge.exe", "chrome.exe"):
        for p in found[exe]:
            if p.is_file():
                return str(p)
    return None


def _close_with_me(proc: subprocess.Popen) -> None:
    """이 프로그램(파이썬)이 끝나면 proc 도 끝나게: KILL_ON_JOB_CLOSE 작업 개체에 넣음."""
    global _job
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
    k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Io(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("Read", "Write", "Other", "ReadT", "WriteT", "OtherT")]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("Io", Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    job = k32.CreateJobObjectW(None, None)
    if not job:
        return
    info = Extended()
    info.Basic.LimitFlags = 0x2000                     # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        return
    if k32.AssignProcessToJobObject(job, int(proc._handle)):   # type: ignore[attr-defined]
        _job = job


def open_window(url: str, on_closed: Optional[Callable[[], None]] = None, attach: bool = True) -> bool:
    """앱 창으로 열면 True. 못 열면 기본 브라우저 탭으로 열고 False.

    attach=False: 이미 켜진 프로그램의 창을 다시 열 때. 이 (곧 끝날) 프로세스에 창을 묶지 않음.
    """
    exe = find_browser()
    if exe:
        prof = data_dir() / "browser"
        prof.mkdir(parents=True, exist_ok=True)
        args = [exe, f"--app={url}", f"--user-data-dir={prof}", "--no-first-run",
                "--no-default-browser-check", "--disable-sync", "--start-maximized"]
        try:
            t0 = time.time()
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, close_fds=True)
        except OSError:
            proc = None
        if proc is not None and not attach:
            return True
        if proc is not None:
            try:
                _close_with_me(proc)
            except Exception:  # noqa: BLE001 — 함께 닫기가 안 돼도 창은 연다
                pass

            def watch() -> None:
                proc.wait()
                # 같은 프로필 창이 이미 떠 있으면 새 프로세스는 거기에 넘겨주고 바로 끝남 → 닫힌 게 아님
                if time.time() - t0 > 5 and on_closed:
                    on_closed()

            threading.Thread(target=watch, daemon=True, name="window-watch").start()
            return True
    webbrowser.open(url)
    return False


# ---------- 폴더 창을 앞으로 (Windows) ----------

def _user32():
    import ctypes
    from ctypes import wintypes

    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    u.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    u.IsWindowVisible.argtypes = u.IsIconic.argtypes = u.SetForegroundWindow.argtypes = (wintypes.HWND,)
    u.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
    u.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                               ctypes.c_int, wintypes.UINT)
    return u


def explorer_windows() -> dict[int, str]:
    """열려 있는 탐색기 창 {창 번호: 제목}, 앞에 있는 것부터."""
    import ctypes
    from ctypes import wintypes

    u = _user32()
    out: dict[int, str] = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        buf = ctypes.create_unicode_buffer(512)
        u.GetClassNameW(hwnd, buf, 512)
        if buf.value == "CabinetWClass" and u.IsWindowVisible(hwnd):
            u.GetWindowTextW(hwnd, buf, 512)
            out[int(hwnd)] = buf.value
        return True

    u.EnumWindows(each, 0)
    return out


def pick_window(path: Path, before: dict[int, str], now: dict[int, str]) -> Optional[int]:
    """방금 연 폴더의 창. 새로 생긴 창이 먼저, 없으면 같은 폴더 이름이 제목인 창(이미 열려 있던 것)."""
    def same(title: str) -> bool:
        return any(title == n or title.startswith(n + " - ") for n in (path.name, str(path)))

    named = [h for h, t in now.items() if same(t)]
    return next((h for h in named if h not in before), None) or next(iter(named), None)


def raise_explorer(path: Path, before: dict[int, str], timeout: float = 4.0) -> bool:
    u = _user32()
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(0.2)
        now = explorer_windows()
        hwnd = pick_window(path, before, now)
        # 이미 있던 창이면 새 창이 뜨는 중일 수 있어 잠깐 더 기다려 봄
        if hwnd is None or (hwnd in before and time.time() - t0 < 1.0):
            continue
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)                       # SW_RESTORE
        flags = 0x0001 | 0x0002 | 0x0040                # 크기·자리 그대로, 보이게
        u.SetWindowPos(hwnd, -1, 0, 0, 0, 0, flags)     # 맨 앞으로 올렸다가
        u.SetWindowPos(hwnd, -2, 0, 0, 0, 0, flags)     # '항상 위'는 바로 풂
        u.SetForegroundWindow(hwnd)
        return True
    return False
