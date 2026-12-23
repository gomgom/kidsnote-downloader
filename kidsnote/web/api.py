"""화면이 부르는 기능들 (JSON)."""

from __future__ import annotations

import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from .. import __version__
from ..face import models
from ..library import ChildData, Library
from ..secret import clear_session, load_session, save_session
from ..settings import CONSENT_VERSION, ChildProfile, Settings, data_dir, safe_name
from .jobs import Job, JobError, Jobs

if TYPE_CHECKING:
    from .server import App


def _log_err(what: str, e: Exception) -> None:
    """자세한 오류 원문(영어일 수 있음)은 화면 대신 검은 창에 남긴다 — 문제 알릴 때 쓰도록."""
    print(f"[{what} 실패] {type(e).__name__}: {e}", flush=True)


class ApiError(Exception):
    def __init__(self, msg: str, code: int = 400):
        super().__init__(msg)
        self.code = code


class Api:
    def __init__(self, app: "App"):
        self.app = app
        self.settings = Settings.load()
        self.lib = Library()
        self.jobs = Jobs()
        self._client = None
        self._client_lock = threading.Lock()
        self._kids_cache: Optional[list] = None
        self._new_dir: dict[str, Path] = {}     # 아이마다 마지막으로 따로 저장한 새 사진 폴더
        self.demo = bool(os.environ.get("KIDSNOTE_DEMO"))
        sess = load_session()
        # 0.2.2 까지는 session_id 만 저장해 다시 켜면 로그인이 풀려 있었음 → 그런 파일은 쓰지 않고 다시 로그인하게
        self._remember = bool(sess and sess.get("cookies"))
        if self._remember:
            self._client = self._new_client()
            self._client.restore_cookies(sess["cookies"])

    # ---------- 공통 ----------

    def child(self, key: str) -> ChildData:
        try:
            return self.lib.get(self.settings.child(key))
        except KeyError:
            raise ApiError("목록에 없는 아이예요", 404) from None

    def _new_client(self):
        if self.demo:
            from ..demo import DemoClient

            return DemoClient()
        from ..source.client import KidsNoteClient

        return KidsNoteClient()

    def _need_client(self):
        if self._client is None:
            raise ApiError("키즈노트에 로그인해 주세요", 401)
        return self._client

    # ---------- 라우팅 ----------

    def get(self, path: str, q: dict) -> dict:
        if path == "/api/state":
            return self.state()
        if path == "/api/kidsnote/children":
            return self.kidsnote_children()
        m = re.fullmatch(r"/api/child/([^/]+)/(\w+)", path)
        if m:
            key, what = m.groups()
            cd = self.child(key)
            st = self.settings
            if what == "summary":
                return self.summary(cd)
            if what == "photos":
                return cd.photos(st, q.get("label", "has_child"), int(q.get("offset", 0)), int(q.get("limit", 120)))
            if what == "seed":
                return self.seed(cd)
            if what == "candidates":
                from ..face.seed import pick_candidates

                return {"items": [{"j": j} for j in pick_candidates(cd.idx)]}
            if what == "facequeue":
                return {"items": cd.face_queue(st)}
            if what == "review":
                return {"items": cd.review_queue(st, limit=None if q.get("all") else 200)}
            if what == "photo":
                return cd.photo_item(int(q["i"]))
            if what == "accuracy":
                return {"accuracy": cd.accuracy(st)}
            if what == "preview":
                return cd.preview_thresholds(st, float(q["high"]), float(q["low"]))
        raise ApiError("찾을 수 없는 주소예요", 404)

    def post(self, path: str, b: dict) -> dict:
        if path == "/api/consent":
            self.settings.consent = CONSENT_VERSION
            self.settings.save()
            return self.state()
        if path == "/api/models":
            return self.start_models()
        if path == "/api/login":
            return self.login(b)
        if path == "/api/login/session":
            return self.login_session(b)
        if path == "/api/logout":
            self._client = None
            self._kids_cache = None
            clear_session()
            self.settings.kidsnote_user = ""
            self.settings.save()
            return self.state()
        if path == "/api/children":
            return self.add_children(b)
        if path == "/api/children/link":
            return self.link_folder(b)
        if path == "/api/settings":
            return self.update_settings(b)
        if path == "/api/open":
            return self.open(b)
        m = re.fullmatch(r"/api/jobs/(\d+)/cancel", path)
        if m:
            return {"ok": self.jobs.cancel(int(m.group(1)))}
        m = re.fullmatch(r"/api/child/([^/]+)/(\w+)", path)
        if m:
            key, what = m.groups()
            cd = self.child(key)
            if what == "download":
                return self.start_download(cd, b)
            if what == "index":
                return self.start_index(cd)
            if what == "seed":
                if b.get("answer") not in ("yes", "no"):
                    raise ApiError("잘못된 선택이에요")
                cd.prof.report_seed = b["answer"]
                self.settings.save()
                return self.summary(cd)
            if what == "faces":
                n = len(cd.idx.face_img)
                pos = [int(j) for j in b.get("pos", [])]
                neg = [int(j) for j in b.get("neg", [])]
                if any(not 0 <= j < n for j in pos + neg):
                    raise ApiError("찾을 수 없는 얼굴이에요")
                cd.answer_faces(pos, neg)
                return self.summary(cd)
            if what == "label":
                i = int(b["i"])
                if not 0 <= i < len(cd.idx.files):
                    raise ApiError("찾을 수 없는 사진이에요")
                # 저장만 하고 바로 돌려줌. 다시 분류(0.5초 남짓)는 화면이 뒤에서 review 를 다시 불러 할 때 함
                return {"ok": True, "entry": cd.answer_photo(i, b.get("answer", ""), b.get("face"), b.get("point"))}
            if what == "export":
                return self.start_export(cd, b)
            if what == "rename":
                name = str(b.get("name", "")).strip()[:30]
                if not name:
                    raise ApiError("이름을 적어 주세요")
                cd.prof.name = name
                self.settings.save()
                return self.state()
            if what == "callstyle":
                style = str(b.get("style", ""))
                if style not in ("given", "full"):
                    raise ApiError("지원하지 않는 설정이에요")
                cd.prof.call_style = style
                self.settings.save()
                return self.state()
            if what == "remove":
                if self.jobs.busy(key):
                    raise ApiError("진행 중인 작업이 끝난 뒤에 삭제해 주세요")
                self.settings.children = [c for c in self.settings.children if c.key != key]
                self.settings.save()
                return self.state()
            if what == "forget":
                if self.jobs.busy(key):
                    raise ApiError("진행 중인 작업이 끝난 뒤에 지워 주세요")
                cd.forget()
                return self.state()
        raise ApiError("찾을 수 없는 주소예요", 404)

    # ---------- 상태 ----------

    def state(self) -> dict:
        st = self.settings
        kids = []
        for c in st.children:
            cd = self.lib.get(c)
            idx = cd.idx
            kids.append({
                "key": c.key, "name": c.name, "call_style": c.call_style, "root": c.root, "kidsnote_id": c.kidsnote_id,
                "indexed": len(idx.files), "faces": int(len(idx.face_img)),
                "has_reports": any(k == "reports" for k in idx.kinds),
                "report_seed": c.report_seed,
                "ready": bool(len(idx.files)) and cd.classify(st).info["ready"],
            })
        return {
            "version": __version__,
            "consent": st.consent == CONSENT_VERSION,
            "models_ready": self.demo or models.models_ready(),
            "demo": self.demo,
            "logged_in": self._client is not None,
            "kidsnote_user": st.kidsnote_user,
            "children": kids,
            "settings": {"high": st.high, "low": st.low, "export_dir": str(st.export_root()),
                         "new_folder": st.new_folder,
                         "data_dir": str(data_dir())},
            "jobs": self.jobs.snapshot(),
        }

    def summary(self, cd: ChildData) -> dict:
        st = self.settings
        out = cd.summary(st)
        out["name"] = cd.prof.name
        out["key"] = cd.prof.key
        out["indexed"] = len(cd.idx.files)
        out["unindexed"] = cd.unindexed() if not self.jobs.busy(cd.prof.key) else 0
        out["report_seed"] = cd.prof.report_seed
        out["last_download"] = cd.last_download()
        return out

    def seed(self, cd: ChildData) -> dict:
        from ..face.seed import preview_faces

        s = cd.seed()
        return {"state": cd.prof.report_seed, "sure": s["sure"], "size": s["size"], "next": s["next"],
                "preview": [{"j": j} for j in preview_faces(cd.idx, s["faces"])]}

    # ---------- 키즈노트 ----------

    def login(self, b: dict) -> dict:
        from ..source.client import AuthError, KidsNoteError

        user, pw = str(b.get("username", "")).strip(), str(b.get("password", ""))
        if not user or not pw:
            raise ApiError("아이디와 비밀번호를 적어 주세요")
        c = self._new_client()
        try:
            c.login(user, pw)
            kids = c.get_children()
        except AuthError as e:
            _log_err("로그인", e)
            raise ApiError("로그인하지 못했어요. 아이디·비밀번호를 확인해 주세요.", 401) from None
        except KidsNoteError as e:
            _log_err("로그인", e)
            raise ApiError("키즈노트에 연결하지 못했어요. 인터넷 연결을 확인하고 잠시 뒤 다시 해 주세요.", 502) from None
        return self._logged_in(c, user, kids, bool(b.get("remember", True)))

    def login_session(self, b: dict) -> dict:
        from ..source.client import AuthError, KidsNoteError

        sid = str(b.get("session_id", "")).strip()
        if not re.fullmatch(r"[A-Za-z0-9._\-]{8,200}", sid):
            raise ApiError("올바른 session_id 형식이 아니에요. 다시 복사해 붙여 넣어 주세요.")
        c = self._new_client()
        c.set_session_id(sid)
        try:
            kids = c.get_children()
        except (AuthError, KidsNoteError) as e:
            _log_err("session_id 로그인", e)
            raise ApiError("이 값으로는 로그인하지 못했어요. 다시 확인해 주세요.", 401) from None
        return self._logged_in(c, "", kids, bool(b.get("remember", True)))

    def _logged_in(self, c, user: str, kids: list, remember: bool) -> dict:
        with self._client_lock:
            self._client = c
            self._kids_cache = [{"id": k.id, "name": k.name} for k in kids]
        self._remember = bool(remember and c.session_id)
        if self._remember:
            save_session(c.cookies(), user)
        else:
            clear_session()
        self.settings.kidsnote_user = user
        self.settings.save()
        return {"children": self._kids_cache, "state": self.state()}

    def kidsnote_children(self) -> dict:
        from ..source.client import AuthError, KidsNoteError

        c = self._need_client()
        if self._kids_cache is None:
            try:
                self._kids_cache = [{"id": k.id, "name": k.name} for k in c.get_children()]
            except AuthError:
                self._client = None
                clear_session()
                raise ApiError("로그인이 풀렸어요. 다시 로그인해 주세요", 401) from None
            except KidsNoteError as e:
                _log_err("아이 목록", e)
                raise ApiError("키즈노트에 연결하지 못했어요. 인터넷 연결을 확인하고 잠시 뒤 다시 해 주세요.", 502) from None
        added = {c.kidsnote_id for c in self.settings.children}
        return {"children": [dict(k, added=k["id"] in added) for k in self._kids_cache]}

    def add_children(self, b: dict) -> dict:
        kids = {k["id"]: k for k in (self._kids_cache or [])}
        for cid in b.get("ids", []):
            k = kids.get(int(cid))
            if not k:
                raise ApiError("이 계정에 없는 아이예요")
            key = str(k["id"])
            try:
                self.settings.child(key)
                continue
            except KeyError:
                pass
            root = data_dir() / "children" / f"{k['id']}_{safe_name(k['name'])}"
            self.settings.upsert_child(ChildProfile(key=key, name=k["name"], root=str(root), kidsnote_id=k["id"]))
        self.settings.save()
        return self.state()

    def link_folder(self, b: dict) -> dict:
        """예전에 받아 둔 폴더(albums/, reports/ 가 든 폴더)를 연결."""
        p = Path(str(b.get("path", "")).strip().strip('"'))
        if not p.is_absolute() or not p.is_dir():
            raise ApiError("폴더를 찾지 못했어요. 전체 경로를 적어 주세요")
        if not ((p / "albums").is_dir() or (p / "reports").is_dir()):
            raise ApiError("입력한 폴더 안에 albums나 reports 폴더가 있어야 해요")
        name = str(b.get("name", "")).strip()[:30] or p.name
        m = re.match(r"(\d+)_", p.name)
        kid = int(m.group(1)) if m else None
        key = str(kid) if kid else f"local-{abs(hash(str(p))) % 10**8}"
        ref = b.get("ref_dir")
        prof = ChildProfile(key=key, name=name, root=str(p), kidsnote_id=kid,
                            ref_dir=str(ref) if ref and Path(ref).is_dir() else None)
        self.settings.upsert_child(prof)
        self.settings.save()
        return self.state()

    # ---------- 일 ----------

    def start_models(self) -> dict:
        if self.settings.consent != CONSENT_VERSION:
            raise ApiError("먼저 안내에 동의해 주세요")
        if self.demo:
            return {"job": None}

        def run(job: Job) -> dict:
            self.jobs.report(job, "얼굴 모델 받는 중", 0, models.MODEL_ZIP_BYTES)
            models.ensure_models(progress=lambda got, tot: self.jobs.report(job, None, got, tot),
                                 cancel=job.cancel)
            return {"ok": True}

        return {"job": self.jobs.submit("models", "얼굴 모델 받기", run).as_dict()}

    def start_download(self, cd: ChildData, b: dict) -> dict:
        client = self._need_client()
        if cd.prof.kidsnote_id is None:
            raise ApiError("키즈노트 계정으로 추가한 아이만 사진을 받을 수 있어요")
        kinds = [k for k in ("reports", "albums") if b.get(k, True)]
        new_only = bool(b.get("new_only", True))
        cid = cd.prof.kidsnote_id
        separate = bool(b.get("separate", False))
        if "separate" in b and separate != self.settings.new_folder:
            self.settings.new_folder = separate
            self.settings.save()
        started = datetime.now()

        def run(job: Job) -> dict:
            from ..source.client import AuthError, KidsNoteError

            try:
                result = fetch(job)
                if self._remember and self._client is client:   # 받는 동안 바뀐 쿠키까지 저장
                    save_session(client.cookies(), self.settings.kidsnote_user)
                return result
            except AuthError:
                # 키즈노트가 세션을 끝냄(오래됐거나 다른 곳에서 다시 로그인 등) → 저장한 세션도 지우고 다시 로그인하게
                if self._client is client:
                    self._client = None
                    self._kids_cache = None
                    clear_session()
                raise JobError("키즈노트 로그인이 풀렸어요. 다시 로그인한 뒤 받아 주세요. 받은 사진은 그대로 있어요.", "login") from None
            except KidsNoteError as e:
                _log_err("사진 받기", e)
                raise JobError("키즈노트에 연결하지 못했어요. 인터넷 연결을 확인하고 잠시 뒤 다시 받아 주세요.") from None

        def finish(job: Job, stats: dict) -> dict:
            cd.prof.last_download = datetime.now().isoformat(timespec="seconds")
            self.settings.save()
            stats["index"] = self._index(job, cd)
            if separate:
                from ..export import export_new

                r = export_new(self.settings, cd, cd.new_photos(), started)
                cd.set_new_photos([])
                if r["dir"]:
                    self._new_dir[cd.prof.key] = Path(r["dir"])
                stats["new_folder"] = r
            return stats

        def remember_new(files: list[Path]) -> None:
            """끝까지 못 가고 멈춰도 다음 '새 사진 받기'에서 이어서 따로 저장하게 적어 둠."""
            if separate and files:
                cd.set_new_photos(cd.new_photos() + [p.relative_to(cd.root).as_posix() for p in files])

        def fetch(job: Job) -> dict:
            from ..source.download import Downloader

            if self.demo:
                from ..demo import fake_download

                got: list[Path] = []
                try:
                    stats = fake_download(lambda st, d, t: self.jobs.report(job, st, d, t), job.cancel, cid, cd.root,
                                          kinds, got)
                finally:
                    remember_new(got)
                return finish(job, stats)
            stats = {}
            dl = Downloader(client.session)
            try:
                for kind in kinds:
                    label = "알림장" if kind == "reports" else "앨범"
                    items = client.iter_reports(cid) if kind == "reports" else client.iter_albums(cid)

                    def prog(stage, done, total, s, label=label):
                        if stage == "목록":
                            self.jobs.report(job, f"{label} 목록 확인하는 중 · {s.items}개", 0, 0)
                        else:
                            self.jobs.report(job, f"{label} 받는 중", done, total)

                    s = dl.download_feed(items, cd.root / kind, new_only=new_only, progress=prog, cancel=job.cancel)
                    stats[kind] = s.as_dict()
            finally:
                remember_new(dl.new_files)
            return finish(job, stats)

        return {"job": self.jobs.submit("download", f"{cd.prof.call_name} 사진 받기", run, child=cd.prof.key).as_dict()}

    def _index(self, job: Job, cd: ChildData) -> dict:
        from ..face.index import build_index

        if self.demo:
            from ..demo import fake_index

            out = fake_index(lambda st, d, t, eta=None: self.jobs.report(job, st, d, t, eta), job.cancel,
                             cd.prof.kidsnote_id, cd.root)
            cd.classify(self.settings)
            return out
        if not models.models_ready():
            self.jobs.report(job, "얼굴 모델 받는 중", 0, models.MODEL_ZIP_BYTES)
            models.ensure_models(progress=lambda got, tot: self.jobs.report(job, None, got, tot), cancel=job.cancel)
        self.jobs.report(job, "얼굴 찾는 중", 0, 0)
        t0 = time.time()
        idx = build_index(cd.root, progress=lambda n, tot, eta: self.jobs.report(job, "얼굴 찾는 중", n, tot, eta),
                          cancel=job.cancel)
        cd.classify(self.settings)   # 화면이 바로 쓰게 미리 계산
        return {"photos": len(idx.files), "faces": int(len(idx.face_img)), "seconds": round(time.time() - t0)}

    def start_index(self, cd: ChildData) -> dict:
        return {"job": self.jobs.submit("index", f"{cd.prof.call_name} 얼굴 찾기",
                                        lambda job: self._index(job, cd), child=cd.prof.key).as_dict()}

    def start_export(self, cd: ChildData, b: dict) -> dict:
        from ..export import export

        def run(job: Job) -> dict:
            self.jobs.report(job, "폴더에 저장하는 중", 0, 0)
            return export(self.settings, cd, include_reports=bool(b.get("include_reports", True)),
                          include_uncertain=bool(b.get("include_uncertain", True)),
                          progress=lambda n, t: self.jobs.report(job, None, n, t), cancel=job.cancel)

        return {"job": self.jobs.submit("export", f"{cd.prof.call_name} 폴더로 저장", run, child=cd.prof.key).as_dict()}

    # ---------- 설정 ----------

    def update_settings(self, b: dict) -> dict:
        st = self.settings
        if "high" in b or "low" in b:
            high = float(b.get("high", st.high))
            low = float(b.get("low", st.low))
            if not (-0.5 <= low <= high <= 0.5):
                raise ApiError("분류 기준이 올바르지 않아요")
            st.high, st.low = round(high, 3), round(low, 3)
        if "export_dir" in b:
            d = str(b["export_dir"]).strip().strip('"')
            if d and not Path(d).is_absolute():
                raise ApiError("폴더의 전체 경로를 적어 주세요")
            st.export_dir = d
        st.save()
        return self.state()

    def open(self, b: dict) -> dict:
        from ..export import target_dir
        from .server import open_folder

        what = b.get("what")
        if what == "export":
            open_folder(target_dir(self.settings, self.child(str(b.get("key")))))
        elif what == "export_root":
            open_folder(self.settings.export_root())
        elif what == "new":
            d = self._new_dir.get(str(b.get("key")))
            if d is None:
                raise ApiError("열 수 없는 폴더예요")
            open_folder(d)
        elif what == "child":
            open_folder(self.child(str(b.get("key"))).root)
        elif what == "data":
            open_folder(data_dir())
        elif what in ("repo", "issues"):
            # 정해 둔 주소만 엶 (화면이 아무 주소나 열게 하지 않음)
            import webbrowser

            from .. import REPO_URL

            webbrowser.open(REPO_URL + ("/issues" if what == "issues" else ""))
        else:
            raise ApiError("열 수 없는 폴더예요")
        return {"ok": True}
