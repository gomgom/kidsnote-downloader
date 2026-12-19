"""화면 서버의 문단속 — 열쇠(token), Host, Origin, JSON."""

import http.client
import json
import threading

import pytest

from kidsnote.web.server import App


@pytest.fixture
def app(data_home):
    a = App(port=0)
    t = threading.Thread(target=a.httpd.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    t.start()
    yield a
    a.stopping.set()
    a.api.jobs.touch()
    a.httpd.shutdown()
    a.httpd.server_close()


def req(app, method, path, *, host=None, cookie=True, body=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", app.port, timeout=5)
    h = {"Host": host or f"127.0.0.1:{app.port}"}
    if cookie:
        h["Cookie"] = f"kn_t={app.token}"
    if body is not None:
        h["Content-Type"] = "application/json"
        body = json.dumps(body).encode()
    h.update(headers or {})
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    data = r.read()
    c.close()
    return r, data


def test_token_sets_cookie_once(app):
    r, _ = req(app, "GET", f"/?t={app.token}", cookie=False)
    assert r.status in (302, 303)
    assert "HttpOnly" in r.getheader("Set-Cookie") and "SameSite=Strict" in r.getheader("Set-Cookie")
    r, _ = req(app, "GET", "/?t=wrong", cookie=False)
    assert r.status == 401


def test_api_needs_cookie(app):
    assert req(app, "GET", "/api/state", cookie=False)[0].status == 401
    r, data = req(app, "GET", "/api/state")
    assert r.status == 200 and "children" in json.loads(data)


def test_foreign_host_rejected(app):
    # DNS 리바인딩: 다른 이름으로 들어오면 열쇠가 있어도 거절
    assert req(app, "GET", "/api/state", host=f"evil.example:{app.port}")[0].status in (400, 403, 421)


def test_post_rules(app):
    # 다른 사이트에서 보낸 요청
    r, _ = req(app, "POST", "/api/consent", body={}, headers={"Origin": "https://evil.example"})
    assert r.status == 403
    # JSON 이 아닌 폼 전송
    r, _ = req(app, "POST", "/api/consent", headers={"Content-Type": "text/plain"})
    assert r.status in (400, 415)
    # 열쇠 없음
    assert req(app, "POST", "/api/consent", body={}, cookie=False)[0].status == 401
    # 정상
    r, data = req(app, "POST", "/api/consent", body={}, headers={"Origin": f"http://127.0.0.1:{app.port}"})
    assert r.status == 200


def test_static_and_traversal(app):
    r, data = req(app, "GET", "/static/theme.css")
    assert r.status == 200 and b"--bg" in data
    assert req(app, "GET", "/static/../server.py")[0].status in (400, 403, 404)
    assert req(app, "GET", "/static/%2e%2e/server.py")[0].status in (400, 403, 404)


def test_security_headers(app):
    r, _ = req(app, "GET", "/api/state")
    assert "default-src 'self'" in (r.getheader("Content-Security-Policy") or "")


def test_expired_login_during_download_asks_to_log_in_again(app, data_home):
    """받는 중 키즈노트가 401을 주면: 쉬운 말 + 로그인 화면으로, 저장한 세션도 지움."""
    import time

    from kidsnote.secret import load_session, save_session
    from kidsnote.settings import ChildProfile
    from kidsnote.source.client import AuthError

    class Expired:
        session = None

        def iter_reports(self, cid):
            raise AuthError("인증 실패(401). 세션이 만료됐거나 권한이 없습니다.")
            yield

        iter_albums = iter_reports

    api = app.api
    save_session("old-session", "")
    api._client = Expired()
    root = data_home / "children" / "1_자람"
    api.settings.upsert_child(ChildProfile(key="1", name="자람", root=str(root), kidsnote_id=1))
    job = api.start_download(api.child("1"), {"new_only": True})["job"]
    for _ in range(50):
        j = api.jobs.get(job["id"])
        if j.state in ("done", "failed", "cancelled"):
            break
        time.sleep(0.05)
    assert j.state == "failed" and j.action == "login"
    assert "다시 로그인" in j.error and "401" not in j.error
    assert api._client is None and load_session() is None
