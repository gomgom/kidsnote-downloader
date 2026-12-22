"""KidsNote API 클라이언트.

인증 -> 자녀 목록 -> 알림장/앨범 피드 페이지네이션을 담당합니다.

엔드포인트/인증 방식은 공개 리버스 엔지니어링 구현
(karolistamutis/kidsnoter) 및 원본(isnow890/kids_note_downloader)에서
관측된 값 기준입니다.

인증 방식 (중요)
    - 로그인: POST /api/web/login  (JSON: username/password/remember_me)
      응답 본문의 "session_id" 값을 쿠키로 설정하는 '세션 쿠키' 방식.
      (Authorization 헤더 방식이 아님)
    - 자동 로그인이 캡차/2FA 로 막히면, 브라우저 로그인 후 DevTools 의
      쿠키에서 session_id 값을 복사해 화면의 '세션 값 붙여넣기'에 넣으세요.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Iterator, Optional

import requests
from requests.cookies import create_cookie

BASE_URL = "https://www.kidsnote.com"
SESSION_COOKIE_DOMAIN = ".kidsnote.com"
USER_COOKIE_DOMAIN = "www.kidsnote.com"

# 저장했다가 되살릴 쿠키 항목
COOKIE_KEYS = ("name", "value", "domain", "path", "secure", "expires")

# 관측된 엔드포인트
LOGIN_PATH = "/api/web/login"
ME_PATH = "/api/v1/me/info"
REPORTS_PATH = "/api/v1_2/children/{child_id}/reports/"   # 알림장
ALBUMS_PATH = "/api/v1_2/children/{child_id}/albums"      # 앨범

# reports / albums 응답 형태 (관측):
#   {"count": N, "next": "<page number|null>", "previous": ..., "results": [...]}
#   주의: next 는 전체 URL 이 아니라 '다음 페이지 번호' 문자열.


class KidsNoteError(RuntimeError):
    pass


class AuthError(KidsNoteError):
    pass


@dataclass
class Child:
    id: int
    name: str
    raw: dict = field(default_factory=dict, repr=False)


class KidsNoteClient:
    def __init__(
        self,
        *,
        timeout: int = 30,
        max_retries: int = 5,
        page_size: int = 100,
        user_agent: str = "Mozilla/5.0 kidsnote-downloader/0.2 (+personal backup)",
    ) -> None:
        self.timeout = timeout
        self.max_retries = max_retries
        self.page_size = page_size
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": user_agent,
                "Accept": "application/json",
            }
        )
        self._authed = False

    # ---------- 인증 ----------

    def set_session_id(self, session_id: str, username: Optional[str] = None) -> None:
        """DevTools 에서 복사한 session_id 쿠키를 직접 주입 (폴백)."""
        self.session.cookies.set("session_id", session_id.strip(), domain=SESSION_COOKIE_DOMAIN)
        if username:
            self.session.cookies.set("current_user", username, domain=USER_COOKIE_DOMAIN)
        self._authed = True

    @property
    def session_id(self) -> Optional[str]:
        return next((c.value for c in self.session.cookies if c.name == "session_id"), None)

    def cookies(self) -> list[dict]:
        """로그인을 이어 쓰는 데 필요한 쿠키 전부. session_id 하나만으로는 다음 실행 때 401 이 남."""
        return [{k: getattr(c, k) for k in COOKIE_KEYS} for c in self.session.cookies]

    def restore_cookies(self, cookies: list[dict]) -> None:
        for c in cookies:
            self.session.cookies.set_cookie(create_cookie(**{k: c[k] for k in COOKIE_KEYS if k in c}))
        self._authed = self.session_id is not None

    def login(self, username: str, password: str) -> None:
        """아이디/비밀번호 자동 로그인.

        POST /api/web/login → 응답 본문의 session_id 를 쿠키로 설정.
        캡차/2FA 로 막히면 set_session_id() 를 사용하세요.
        """
        url = BASE_URL + LOGIN_PATH
        resp = self._request(
            "POST",
            url,
            json={"username": username, "password": password, "remember_me": True},
            headers={"Content-Type": "application/json"},
            _needs_auth=False,
            _raise_4xx=False,  # 로그인 실패 본문(err_code)을 직접 처리
        )
        data = _safe_json(resp)

        if resp.status_code >= 400:
            err = data.get("err_code") or data.get("detail") or resp.status_code
            raise AuthError(f"로그인 실패: {err}")

        session_id = data.get("session_id")
        if not session_id:
            # 일부 응답은 Set-Cookie 로 세션을 심을 수 있음
            if self.session.cookies.get("session_id"):
                self._authed = True
                return
            raise AuthError(
                "로그인 응답에 session_id 가 없습니다. "
                "'세션 값 붙여넣기'로 로그인해 주세요."
            )

        self.set_session_id(session_id, username=username)

    # ---------- 자녀 ----------

    def get_children(self) -> list[Child]:
        resp = self._request("GET", BASE_URL + ME_PATH)
        data = _safe_json(resp)
        # 관측: 최상위 "children" 배열 (또는 data["user"]["children"])
        raw_children = (
            data.get("children")
            or (data.get("user") or {}).get("children")
            or []
        )
        children: list[Child] = []
        for c in raw_children:
            cid = c.get("id")
            name = c.get("name") or c.get("nickname") or str(cid)
            if cid is not None:
                children.append(Child(id=int(cid), name=name, raw=c))
        return children

    # ---------- 피드 ----------

    def iter_reports(self, child_id: int) -> Iterator[dict]:
        """알림장(활동기록) 항목을 페이지네이션하며 순회."""
        yield from self._iter_paginated(REPORTS_PATH.format(child_id=child_id))

    def iter_albums(self, child_id: int) -> Iterator[dict]:
        """앨범 항목을 페이지네이션하며 순회."""
        yield from self._iter_paginated(ALBUMS_PATH.format(child_id=child_id))

    def _iter_paginated(self, path: str) -> Iterator[dict]:
        base = BASE_URL + path
        params: dict = {"page_size": self.page_size}
        url = base
        while True:
            resp = self._request("GET", url, params=params)
            data = _safe_json(resp)
            results = data.get("results") if isinstance(data, dict) else None
            if results is None:
                results = data if isinstance(data, list) else [data]
            yield from results

            nxt = data.get("next") if isinstance(data, dict) else None
            if not nxt:
                break
            nxt = str(nxt)
            if nxt.startswith("http"):
                # 표준 DRF: next 가 전체 URL
                url, params = nxt, None
            else:
                # 관측된 KidsNote: next 가 페이지 번호
                url = base
                params = {"page": nxt, "page_size": self.page_size}

    # ---------- HTTP (재시도/백오프) ----------

    def _request(
        self,
        method: str,
        url: str,
        *,
        _needs_auth: bool = True,
        _raise_4xx: bool = True,
        **kwargs,
    ) -> requests.Response:
        if _needs_auth and not self._authed:
            raise AuthError("인증되지 않았습니다. login() 또는 set_session_id() 먼저 호출하세요.")

        kwargs.setdefault("timeout", self.timeout)
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                resp = self.session.request(method, url, **kwargs)
            except requests.RequestException as exc:
                last_exc = exc
            else:
                if resp.status_code in (401, 403):
                    raise AuthError(
                        f"인증 실패({resp.status_code}). 세션이 만료됐거나 권한이 없습니다."
                    )
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_exc = KidsNoteError(f"HTTP {resp.status_code}")
                else:
                    if _raise_4xx:
                        resp.raise_for_status()
                    return resp
            # 지수 백오프 + 지터
            time.sleep(min(2 ** attempt, 30) + _jitter())
        raise KidsNoteError(f"요청 실패({self.max_retries}회 재시도): {url}") from last_exc


def _jitter() -> float:
    import random

    return random.uniform(0, 0.5)


def _safe_json(resp: requests.Response) -> dict:
    try:
        return resp.json()
    except ValueError as exc:  # HTML 로그인 페이지 등이 돌아온 경우
        raise KidsNoteError(
            "JSON 이 아닌 응답을 받았습니다 (로그인 필요/차단 가능성). "
            "다시 로그인해 주세요."
        ) from exc
