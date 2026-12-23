"""웹 화면 서버 — 이 컴퓨터 안에서만 열립니다.

보안
    - 127.0.0.1 에만 엽니다. 다른 컴퓨터에서는 접속할 수 없습니다.
    - 실행할 때마다 새 열쇠(token)를 만들어 브라우저 주소에 한 번 붙여 보내고,
      쿠키(HttpOnly, SameSite=Strict)로 바꿔 둡니다. 열쇠 없는 요청은 거절합니다.
      그래서 같은 컴퓨터에서 연 다른 웹페이지가 몰래 요청해도 통하지 않습니다.
    - Host 헤더가 127.0.0.1:<포트> / localhost:<포트> 가 아니면 거절합니다(DNS 리바인딩 차단).
    - 무언가를 바꾸는 요청은 POST + application/json 만 받습니다.
    - 사진은 밖으로 보내지 않습니다. 밖으로 나가는 연결은 키즈노트와 모델 받기뿐입니다.
"""

from __future__ import annotations

import json
import mimetypes
import os
import secrets
import subprocess
import sys
import threading
import urllib.parse
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

from .. import __version__
from ..settings import data_dir
from .api import Api, ApiError

STATIC = Path(__file__).parent / "static"
COOKIE = "kn_t"


class Handler(BaseHTTPRequestHandler):
    server_version = "kidsnote"
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    @property
    def app(self) -> "App":
        return self.server.app  # type: ignore[attr-defined]

    # ----- 응답 -----

    def _send(self, code: int, body: bytes, ctype: str, extra: Optional[dict] = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                         "connect-src 'self'; frame-ancestors 'none'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _text(self, code: int, msg: str):
        self._send(code, msg.encode("utf-8"), "text/plain; charset=utf-8")

    # ----- 검사 -----

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").lower()
        return host in self.app.hosts

    def _authed(self) -> bool:
        c = SimpleCookie(self.headers.get("Cookie") or "")
        tok = c.get(COOKIE)
        return bool(tok) and secrets.compare_digest(tok.value, self.app.token)

    # ----- GET -----

    def do_GET(self):
        if not self._host_ok():
            return self._text(403, "forbidden")
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/":
            t = (q.get("t") or [""])[0]
            if t and secrets.compare_digest(t, self.app.token):
                return self._send(302, b"", "text/plain", {
                    "Location": "/",
                    "Set-Cookie": f"{COOKIE}={self.app.token}; HttpOnly; SameSite=Strict; Path=/",
                })
            if not self._authed():
                return self._send(401, LOCKED.encode("utf-8"), "text/html; charset=utf-8")
            return self._static("index.html")
        if u.path.startswith("/static/"):
            return self._static(u.path[len("/static/"):])
        if u.path == "/api/ping":
            return self._json({"ok": self._authed(), "version": __version__})
        if not self._authed():
            return self._text(401, "다시 열어 주세요")
        if u.path == "/api/events":
            return self._events()
        if u.path.startswith("/img/"):
            return self._image(u.path, q)
        try:
            return self._json(self.app.api.get(u.path, {k: v[0] for k, v in q.items()}))
        except ApiError as e:
            return self._json({"error": str(e)}, e.code)
        except Exception as e:  # noqa: BLE001
            return self._json({"error": f"오류: {e}"}, 500)

    def do_HEAD(self):
        return self.do_GET()

    def _static(self, rel: str):
        p = (STATIC / rel).resolve()
        if STATIC.resolve() not in p.parents or not p.is_file():
            return self._text(404, "not found")
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        if p.suffix == ".js":
            ctype = "text/javascript"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        return self._send(200, p.read_bytes(), ctype)

    def _image(self, path: str, q: dict):
        from . import images

        parts = path.strip("/").split("/")   # img/<key>/<thumb|photo|face|file>/<n>
        if len(parts) != 4:
            return self._text(404, "not found")
        _, key, what, n = parts
        try:
            cd = self.app.api.child(key)
            n = int(n)
            if what == "face":
                if not 0 <= n < len(cd.idx.face_img):
                    raise IndexError
                data = images.face(cd, n)
            else:
                if not 0 <= n < len(cd.idx.files):
                    raise IndexError
                data = images.thumb(cd, n) if what == "thumb" else images.photo(cd, n) if what == "photo" \
                    else images.photo(cd, n, big=True) if what == "big" else None
        except (ApiError, ValueError, IndexError):
            return self._text(404, "not found")
        if data is None:
            return self._text(404, "not found")
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, max-age=600")
        self.end_headers()
        self.wfile.write(data)

    def _events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        jobs = self.app.api.jobs
        v = -1
        try:
            while not self.app.stopping.is_set():
                if v != jobs.version:
                    v = jobs.version
                    msg = json.dumps({"jobs": jobs.snapshot(), "v": v}, ensure_ascii=False)
                    self.wfile.write(f"data: {msg}\n\n".encode("utf-8"))
                else:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
                jobs.wait(v, timeout=15.0)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        self.close_connection = True

    # ----- POST -----

    def do_POST(self):
        if not self._host_ok():
            return self._text(403, "forbidden")
        origin = self.headers.get("Origin")
        if origin and origin.lower() not in self.app.origins:
            return self._text(403, "forbidden")
        if not self._authed():
            return self._text(401, "다시 열어 주세요")
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._text(415, "json only")
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1_000_000:
            return self._text(413, "too large")
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self._json({"error": "잘못된 요청"}, 400)
        try:
            return self._json(self.app.api.post(self.path, body))
        except ApiError as e:
            return self._json({"error": str(e)}, e.code)
        except Exception as e:  # noqa: BLE001
            return self._json({"error": f"오류: {e}"}, 500)


LOCKED = """<!doctype html><html lang="ko"><meta charset="utf-8"><title>키즈노트 다운로더</title>
<body style="font-family:system-ui,sans-serif;background:#FBF7F1;color:#3B2F2A;display:grid;place-items:center;height:100vh;margin:0">
<div style="max-width:420px;text-align:center;padding:24px"><h1 style="font-size:22px">다시 열어 주세요</h1>
<p>보안을 위해 이 화면은 프로그램이 열어 준 창에서만 열려요.<br>
<b>시작.bat</b>을 다시 실행하면 새 창이 열려요.</p></div></body></html>"""


class App:
    def __init__(self, port: int = 0):
        self.token = secrets.token_urlsafe(24)
        self.stopping = threading.Event()
        self.api = Api(self)
        self.httpd = _bind(port)
        self.httpd.app = self  # type: ignore[attr-defined]
        self.port = self.httpd.server_address[1]
        self.hosts = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        self.origins = {f"http://{h}" for h in self.hosts}

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?t={self.token}"

    def serve(self, open_browser: bool = True) -> None:
        _write_running(self)
        print(f"키즈노트 다운로더 {__version__} — 화면 주소: http://127.0.0.1:{self.port}/", flush=True)
        if not open_browser:
            print(f"열 주소: {self.url}", flush=True)
        print("이 창을 닫으면 프로그램이 끝나요.", flush=True)
        if open_browser:
            from .window import open_window

            if open_window(self.url, on_closed=self._window_closed):
                print("화면 창을 닫아도 프로그램이 끝나요.", flush=True)
        try:
            self.httpd.serve_forever(poll_interval=0.5)
        except KeyboardInterrupt:
            pass
        finally:
            self.stopping.set()
            self.api.jobs.touch()
            self.httpd.server_close()
            _clear_running(self)


    def _window_closed(self) -> None:
        """앱 창을 닫으면 프로그램도 끝냄. 받기 같은 일이 남았으면 끝난 뒤에."""
        if self.stopping.is_set():
            return
        if self.api.jobs.busy():
            print("화면을 닫았어요. 하던 일이 끝나면 프로그램도 끝나요. (지금 끝내려면 이 창을 닫아 주세요)", flush=True)
            while self.api.jobs.busy() and not self.stopping.is_set():
                time.sleep(2)
        else:
            print("화면을 닫아서 프로그램을 끝낼게요.", flush=True)
        self.httpd.shutdown()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def _bind(port: int) -> _Server:
    tries = [port] if port else list(range(8765, 8790)) + [0]
    last = None
    for p in tries:
        try:
            return _Server(("127.0.0.1", p), Handler)
        except OSError as e:
            last = e
    raise last  # type: ignore[misc]


# ----- 두 번 실행하면 열려 있는 창을 다시 엶 -----

def _running_file() -> Path:
    return data_dir() / "running.json"


def _write_running(app: App) -> None:
    p = _running_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"port": app.port, "token": app.token, "pid": os.getpid()}), encoding="utf-8")


def _clear_running(app: App) -> None:
    try:
        d = json.loads(_running_file().read_text(encoding="utf-8"))
        if d.get("pid") == os.getpid():
            _running_file().unlink()
    except (OSError, ValueError):
        pass


def already_running() -> Optional[str]:
    """이미 켜진 프로그램이 있으면 그 주소."""
    import urllib.request

    try:
        d = json.loads(_running_file().read_text(encoding="utf-8"))
        req = urllib.request.Request(f"http://127.0.0.1:{d['port']}/api/ping",
                                     headers={"Cookie": f"{COOKIE}={d['token']}"})
        with urllib.request.urlopen(req, timeout=2) as r:
            if json.loads(r.read()).get("ok"):
                return f"http://127.0.0.1:{d['port']}/?t={d['token']}"
    except Exception:  # noqa: BLE001
        return None
    return None


def open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        from .window import explorer_windows, raise_explorer

        before = explorer_windows()
        os.startfile(str(path))  # noqa: S606 - 로컬 폴더 열기
        # 화면을 꽉 채운 앱 창 뒤에 열려 안 열린 것처럼 보이던 문제 → 앞으로 가져옴
        threading.Thread(target=raise_explorer, args=(path, before), daemon=True, name="raise-folder").start()
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
