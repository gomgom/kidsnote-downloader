"""앱 폴더·데이터 폴더·설정 파일.

데이터 폴더(기본: 앱 폴더 안 data/) 구조
    data/
      settings.json          설정 (아이 목록, 기준값, 동의 여부)
      session.bin            키즈노트 로그인 유지 정보 (Windows 암호화, 비밀번호는 저장 안 함)
      models/antelopev2/     얼굴 모델 (처음 한 번 받음)
      children/<id>_<이름>/  아이마다 받은 사진
          albums/<날짜>/…    앨범
          reports/<날짜>/…   알림장
          .facelab/          얼굴 색인·답 (index.npz, labels.json, faces.json)

아이 폴더는 다른 곳(예: 예전에 받아 둔 폴더)을 가리킬 수도 있습니다.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

CONSENT_VERSION = "2026-12"
_lock = threading.Lock()


def app_home() -> Path:
    """앱 폴더: 소스에서 실행하면 저장소 맨 위."""
    env = os.environ.get("KIDSNOTE_HOME")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    env = os.environ.get("KIDSNOTE_DATA")
    return Path(env).resolve() if env else app_home() / "data"


@dataclass
class ChildProfile:
    key: str                     # 고유 이름 (키즈노트 아이 번호 또는 'local-…')
    name: str                    # 화면에 쓰는 이름
    root: str                    # 사진 폴더 (albums/, reports/ 가 들어 있음)
    kidsnote_id: Optional[int] = None
    # 알림장 묶음 자동 기준: 'ask'(아직 안 물음) / 'yes'(맞다고 함) / 'no'(아니라고 함)
    report_seed: str = "ask"
    ref_dir: Optional[str] = None  # (선택) 기준 얼굴 사진 폴더 — 옛 방식에서 옮겨 온 경우
    # 화면에서 부르는 방식: 'given'(성 떼고 '자람이') / 'full'(성까지 '김자람')
    call_style: str = "given"
    last_download: str = ""        # 마지막으로 끝까지 받은 때 (ISO)

    @property
    def path(self) -> Path:
        return Path(self.root)

    @property
    def call_name(self) -> str:
        """화면에서 부르는 이름 — ui.js callName 과 같은 규칙('자람이' / '김자람')."""
        n = self.name or ""
        if self.call_style == "full":
            return n
        if len(n) == 3 and all("가" <= ch <= "힣" for ch in n):
            n = n[1:]   # 한글 세 글자면 첫 글자를 성으로 봄
        c = ord(n[-1]) if n else 0
        return n + "이" if 0xAC00 <= c <= 0xD7A3 and (c - 0xAC00) % 28 else n


@dataclass
class Settings:
    consent: str = ""
    children: list[ChildProfile] = field(default_factory=list)
    high: float = 0.06
    low: float = -0.03
    min_face: float = 24
    export_dir: str = ""
    new_folder: bool = False     # '새 사진 받기'에서 새로 받은 사진을 따로 저장 (마지막 선택을 기억)
    kidsnote_user: str = ""      # 화면에 보여 줄 로그인 아이디 (비밀번호 아님)

    # ----- 저장 -----

    @staticmethod
    def path() -> Path:
        return data_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        p = cls.path()
        if not p.exists():
            return cls()
        raw = json.loads(p.read_text(encoding="utf-8"))
        kids = [ChildProfile(**c) for c in raw.pop("children", [])]
        for k in kids:
            k.root = _from_stored(k.root)
        known = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
        return cls(children=kids, **known)

    def save(self) -> None:
        with _lock:
            p = self.path()
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            d = asdict(self)
            for c in d["children"]:
                c["root"] = _to_stored(c["root"])
            tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(p)

    # ----- 아이 -----

    def child(self, key: str) -> ChildProfile:
        for c in self.children:
            if c.key == key:
                return c
        raise KeyError(key)

    def upsert_child(self, prof: ChildProfile) -> ChildProfile:
        for i, c in enumerate(self.children):
            if c.key == prof.key:
                self.children[i] = prof
                return prof
        self.children.append(prof)
        return prof

    def export_root(self) -> Path:
        if self.export_dir:
            return Path(self.export_dir)
        if os.environ.get("KIDSNOTE_DEMO"):          # 둘러보기는 진짜 결과 폴더를 건드리지 않음
            return data_dir() / "결과"
        return app_home() / "결과"


def _to_stored(root: str) -> str:
    """데이터 폴더 안의 사진 폴더는 상대 경로로 저장 — 프로그램 폴더를 통째로 옮겨도 이어지게."""
    try:
        return Path(root).resolve().relative_to(data_dir()).as_posix()
    except ValueError:
        return root   # 밖에 연결한 폴더는 그대로


def _from_stored(root: str) -> str:
    p = Path(root)
    if not p.is_absolute():
        return str(data_dir() / p)
    # 예전 버전은 절대 경로로 저장했음: 폴더를 옮겨 끊겼으면 지금 데이터 폴더의 같은 자리로 잇기
    if not p.exists() and p.parent.name == "children" and (data_dir() / "children" / p.name).is_dir():
        return str(data_dir() / "children" / p.name)
    return root


def safe_name(name: str) -> str:
    bad = '<>:"/\\|?*'
    out = "".join("_" if ch in bad or ord(ch) < 32 else ch for ch in name).strip(" .")
    return out or "아이"
