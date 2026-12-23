"""아이 한 명의 사진·색인·답·분류 결과를 묶어 다룹니다.

화면(웹)과 명령줄이 모두 이 모듈을 거칩니다. 분류는 색인으로 몇 초 안에 끝나므로
답이 바뀌면 바로 다시 계산하고, 바뀐 게 없으면 저장해 둔 결과를 씁니다.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import numpy as np

from .face import labels as L
from .face.evaluate import accuracy
from .face.index import FaceIndex, IMAGE_EXTS, index_path, lab_dir, list_images, load_index
from .face.score import Params, Result, classify, report_ref_faces, score, topk_mean
from .face.seed import report_seed
from .settings import ChildProfile, Settings

# 사진 보기에서 답한 얼굴이 기준 얼굴(상위 5개 평균)과 이만큼 닮아야 기준에 더함
LABEL_REF_MIN = 0.5


@dataclass
class Classified:
    res: Result
    pred: np.ndarray          # 답을 반영한 최종 분류
    auto: np.ndarray          # 점수만으로 한 분류
    answered: np.ndarray      # 답으로 정해진 사진인가
    info: dict


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


class ChildData:
    def __init__(self, prof: ChildProfile):
        self.prof = prof
        self.root = prof.path
        self._lock = threading.RLock()
        self._idx: Optional[FaceIndex] = None
        self._idx_m = -1.0
        self._cache: dict = {}
        self._ref_cache: Optional[tuple] = None
        self._born: dict = {}

    # ---------- 색인 ----------

    @property
    def idx(self) -> FaceIndex:
        with self._lock:
            m = _mtime(index_path(self.root))
            if self._idx is None or m != self._idx_m:
                self._idx = load_index(self.root)
                self._idx_m = m
                self._cache.clear()
            return self._idx

    def photo_count(self) -> dict:
        n = {"albums": 0, "reports": 0, "videos": 0}
        for kind in ("albums", "reports"):
            d = self.root / kind
            if d.exists():
                for p in d.rglob("*"):
                    ext = p.suffix.lower()
                    if ext in IMAGE_EXTS:
                        n[kind] += 1
                    elif ext in (".mp4", ".mov", ".m4v"):
                        n["videos"] += 1
        return n

    def last_download(self) -> str:
        """마지막으로 받은 때 (ISO, 모르면 ""). 0.2.3 까지는 적어 두지 않아 사진 파일이 생긴 때로 대신함."""
        if self.prof.last_download:
            return self.prof.last_download
        if "born" not in self._born:
            born = 0.0
            for kind in ("albums", "reports"):
                for p in (self.root / kind).rglob("*"):
                    if p.suffix.lower() in IMAGE_EXTS:
                        st = p.stat()
                        # 고친 때(mtime)는 촬영일로 맞춰 두므로 만든 때를 봄. 만든 때가 없는 시스템이면 모름
                        born = max(born, getattr(st, "st_birthtime", st.st_ctime if os.name == "nt" else 0.0))
            self._born["born"] = datetime.fromtimestamp(born).isoformat(timespec="seconds") if born else ""
        return self._born["born"]

    # ---------- 새로 받은 사진 (따로 저장할 목록) ----------

    def _new_path(self) -> Path:
        return lab_dir(self.root) / "new_photos.json"

    def new_photos(self) -> list[str]:
        """따로 저장하기로 하고 아직 저장하지 못한 새 사진 (받다가 멈춘 경우 다음에 이어서)."""
        p = self._new_path()
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []

    def set_new_photos(self, rels: list[str]) -> None:
        p = self._new_path()
        if not rels:
            p.unlink(missing_ok=True)
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(sorted(set(rels)), ensure_ascii=False), encoding="utf-8")

    def unindexed(self) -> int:
        have = set(self.idx.files)
        return sum(1 for _, p in list_images(self.root) if p.relative_to(self.root).as_posix() not in have)

    # ---------- 기준 ----------

    def ref_dir_embeddings(self) -> tuple[np.ndarray, np.ndarray]:
        """(선택) 기준 얼굴 사진 폴더의 특징값: (우리 아이, 다른 사람)."""
        if not self.prof.ref_dir:
            z = np.zeros((0, 512), np.float32)
            return z, z
        from .face.refdir import embed_reference_dir

        emb, kinds = embed_reference_dir(Path(self.prof.ref_dir), lab_dir(self.root) / "refs_g100.npz")
        k = np.array(kinds)
        return emb[k == "pos"] if len(emb) else emb, emb[k == "neg"] if len(emb) else emb

    def seed(self) -> dict:
        key = ("seed", self._idx_m)
        if key not in self._cache:
            self._cache[key] = report_seed(self.idx)
        return self._cache[key]

    def use_report_seed(self) -> bool:
        s = self.seed()
        if self.prof.report_seed == "yes":
            return bool(s["faces"])
        if self.prof.report_seed == "no":
            return False
        return s["sure"]

    # ---------- 분류 ----------

    def _stamp(self, settings: Settings, honest: bool) -> tuple:
        return (self._idx_m, _mtime(L.labels_path(self.root)), _mtime(L.faces_path(self.root)),
                settings.high, settings.low, settings.min_face, self.prof.report_seed, self.prof.ref_dir, honest)

    @staticmethod
    def _trusted_pos(idx: FaceIndex, lp: list[int], fl: dict, exclude, base: np.ndarray, rp: list[int]) -> list[int]:
        """사진 보기에서 '우리 아이'라고 답한 얼굴 중 기준 얼굴과 이미 닮은 것만 기준에 더함.

        확인 필요 사진의 얼굴은 옆모습·흐린 얼굴이 많아, 그대로 기준에 넣으면 다른 아이의
        비슷한 얼굴까지 끌어올려 '확인 필요'가 오히려 늘어난다 (실측: 답 72장 뒤 71→101장,
        그중 정답 있는 62장 중 59장이 아이 없는 사진). 닮지 않은 얼굴도 그 사진의 답으로는
        그대로 쓰이고, 같은 사진의 다른 얼굴은 반 친구 얼굴로 쓰인다.
        얼굴 모아보기(격자)에서 고른 얼굴은 늘 기준에 넣는다.
        """
        if not lp:
            return lp
        grid, _ = L.labeled_faces(idx, {}, fl, exclude=exclude)
        grid = set(grid)
        R = [x for x in (base, idx.E[sorted(set(rp) | grid)] if (rp or grid) else None) if x is not None and len(x)]
        if not R:
            return lp
        R = np.vstack(R)
        photo = [j for j in set(lp) if j not in grid]
        if not photo:
            return lp
        sim = topk_mean(idx.E[photo] @ R.T, 5)
        keep = {j for j, s in zip(photo, sim) if s >= LABEL_REF_MIN}
        return [j for j in lp if j in grid or j in keep]

    def _all_reports(self, pred: np.ndarray) -> np.ndarray:
        """알림장은 우리 아이 앞으로 온 기록이라 얼굴로 거르지 않고 모두 '우리 아이'로.

        (실측: 알림장 1,309장 중 직접 확인한 37장이 모두 우리 아이였는데, 얼굴만 보면 18장을 놓침.)
        직접 '없어요'라고 답한 사진은 그 답을 따름. 알림장 속 아이가 우리 아이가 아니라고 답했으면 얼굴로 고름.
        """
        if self.prof.report_seed != "no":
            pred[np.array([k == "reports" for k in self.idx.kinds], dtype=bool)] = "has_child"
        return pred

    def classify(self, settings: Settings, *, honest: bool = False) -> Classified:
        """honest=True: 직접 단 답을 참고로 쓰지 않음 (정확도 재기용)."""
        with self._lock:
            idx = self.idx
            key = ("cls", self._stamp(settings, honest))
            if key in self._cache:
                return self._cache[key]
            p = Params(high=settings.high, low=settings.low, min_face=settings.min_face)
            labels, fl = L.load_labels(self.root), L.load_face_labels(self.root)
            ref_pos, ref_neg = self.ref_dir_embeddings()
            seed_faces = self.seed()["faces"] if self.use_report_seed() else []
            base = np.vstack([ref_pos, idx.E[seed_faces]]) if len(seed_faces) else ref_pos
            exclude = set(idx.files) if honest else set()
            lp, ln = L.labeled_faces(idx, labels, fl, exclude=exclude)
            rp = report_ref_faces(idx, base if len(base) else idx.E[sorted(set(lp))], p)
            lp = self._trusted_pos(idx, lp, fl, exclude, base, rp)
            lp2 = sorted(set(lp) | set(rp))
            ln2 = sorted(set(ln) - set(lp2))
            res = score(idx, base, p, neg_ref_emb=ref_neg, label_pos=lp2, label_neg=ln2)
            nf = idx.n_faces
            auto = self._all_reports(classify(res.photo_score, nf, p.high, p.low))
            pred = auto.copy()
            answered = np.zeros(len(idx.files), dtype=bool)
            if not honest:
                for i, rel in enumerate(idx.files):
                    t = L.decided(labels, fl, rel)
                    if t is not None:
                        pred[i] = "has_child" if t else ("no_child" if nf[i] else "no_face")
                        answered[i] = True
            info = dict(res.info, seed=len(seed_faces), report_refs=len(rp),
                        answered_faces=len(set(lp)), ready=bool(len(base) or lp))
            out = Classified(res, pred, auto, answered, info)
            # 오래된 결과는 버림 (기준값을 여러 번 바꿔도 메모리가 늘지 않게)
            for k in [k for k in self._cache if k[0] == "cls" and k[1][-1] == honest]:
                del self._cache[k]
            self._cache[key] = out
            return out

    def ready(self, settings: Settings) -> bool:
        return len(self.idx.files) > 0 and self.classify(settings).info["ready"]

    # ---------- 화면용 정리 ----------

    def summary(self, settings: Settings) -> dict:
        idx = self.idx
        c = self.classify(settings)
        counts = {k: 0 for k in ("has_child", "uncertain", "no_child", "no_face")}
        for v in c.pred:
            counts[v] += 1
        months: dict[str, list[int]] = {}
        for i, v in enumerate(c.pred):
            m = months.setdefault(idx.dates[i][:7], [0, 0])
            m[1] += 1
            if v == "has_child":
                m[0] += 1
        return {
            "counts": counts,
            "answered": int(c.answered.sum()),
            "months": [{"month": k, "child": v[0], "all": v[1]} for k, v in sorted(months.items())],
            "info": c.info,
        }

    def photos(self, settings: Settings, label: str, offset: int = 0, limit: int = 120) -> dict:
        idx = self.idx
        c = self.classify(settings)
        sel = [i for i in range(len(idx.files)) if c.pred[i] == label]
        sel.sort(key=lambda i: (idx.dates[i], idx.files[i]), reverse=True)
        items = []
        for i in sel[offset: offset + limit]:
            w, h = (int(v) for v in idx.sizes[i])
            items.append({"i": i, "date": idx.dates[i], "kind": idx.kinds[i], "w": w, "h": h,
                          "answered": bool(c.answered[i])})
        return {"total": len(sel), "items": items}

    def review_queue(self, settings: Settings, limit: Optional[int] = 200) -> list[dict]:
        idx = self.idx
        c = self.classify(settings)
        labels = L.load_labels(self.root)
        cand = [i for i in range(len(idx.files)) if c.pred[i] == "uncertain" and not c.answered[i]]
        cand.sort(key=lambda i: -np.nan_to_num(c.res.photo_score[i], nan=-9))
        return [self.photo_item(i, labels) for i in cand[:limit]]

    def photo_item(self, i: int, labels: Optional[dict] = None) -> dict:
        idx = self.idx
        labels = labels if labels is not None else L.load_labels(self.root)
        w, h = (int(v) for v in idx.sizes[i])
        faces = [[round(float(v), 1) for v in idx.bbox[j]] for j in idx.faces_of(i)]
        return {"i": i, "date": idx.dates[i], "w": w, "h": h, "faces": faces, "label": labels.get(idx.files[i])}

    def face_queue(self, settings: Settings, limit: int = 240) -> list[dict]:
        """더 정확하게: 우리 아이일 법한 얼굴부터 (아직 답하지 않은 것)."""
        idx = self.idx
        c = self.classify(settings)
        fl = L.load_face_labels(self.root)
        s = np.nan_to_num(c.res.face_score, nan=-9)
        best = c.res.best_face
        cand = [int(j) for i, j in enumerate(best) if j >= 0 and not c.answered[i] and s[j] >= settings.low - 0.08]
        cand = [j for j in cand if L.face_state(idx, fl, j) is None]
        cand.sort(key=lambda j: -s[j])
        return [{"j": j, "date": idx.dates[idx.face_img[j]]} for j in cand[:limit]]

    def answer_faces(self, pos: list[int], neg: list[int]) -> None:
        idx = self.idx
        ans = [(idx.files[idx.face_img[j]], idx.bbox[j].tolist(), "pos") for j in pos]
        ans += [(idx.files[idx.face_img[j]], idx.bbox[j].tolist(), "neg") for j in neg]
        L.add_face_answers(self.root, ans)

    def answer_photo(self, i: int, answer: str, face: Optional[int] = None, point=None) -> dict:
        if answer not in ("face", "none", "hidden", "skip", "clear"):
            raise ValueError("알 수 없는 답")
        idx = self.idx
        rel = idx.files[i]
        if answer == "clear":
            L.save_label(self.root, rel, None)
            return {}
        entry: dict = {"answer": answer}
        if answer == "face":
            js = idx.faces_of(i)
            entry["face"] = int(face)
            entry["bbox"] = [round(float(v), 1) for v in idx.bbox[js[int(face)]]]
        if answer == "hidden" and point:
            entry["point"] = [round(float(v), 1) for v in point]
        L.save_label(self.root, rel, entry)
        return entry

    def accuracy(self, settings: Settings) -> Optional[dict]:
        """답한 사진 기준 정확도 (답을 참고로 쓰지 않고 분류한 결과로)."""
        idx = self.idx
        labels, fl = L.load_labels(self.root), L.load_face_labels(self.root)
        truth = np.array([{True: 1, False: 0, None: -1}[L.photo_truth(labels, fl, f)] for f in idx.files])
        if (truth == 1).sum() < 10 or (truth == 0).sum() < 10:
            return None
        c = self.classify(settings, honest=True)
        return accuracy(c.auto, truth)

    def preview_thresholds(self, settings: Settings, high: float, low: float) -> dict:
        c = self.classify(settings)
        auto = self._all_reports(classify(c.res.photo_score, self.idx.n_faces, high, low))
        pred = np.where(c.answered, c.pred, auto)
        return {k: int((pred == k).sum()) for k in ("has_child", "uncertain", "no_child", "no_face")}

    def forget(self) -> None:
        """색인·답·캐시를 지움 (받은 사진은 그대로)."""
        import shutil

        with self._lock:
            shutil.rmtree(lab_dir(self.root), ignore_errors=True)
            self._idx = None
            self._cache.clear()


class Library:
    """설정에 있는 아이들의 ChildData 를 붙잡아 둠."""

    def __init__(self):
        self._lock = threading.Lock()
        self._kids: dict[str, ChildData] = {}

    def get(self, prof: ChildProfile) -> ChildData:
        with self._lock:
            cd = self._kids.get(prof.key)
            if cd is None or cd.root != prof.path:
                cd = ChildData(prof)
                self._kids[prof.key] = cd
            cd.prof = prof
            return cd
