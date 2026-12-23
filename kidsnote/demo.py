"""둘러보기(데모) — 진짜 사진·키즈노트 계정 없이 모든 화면을 써 볼 수 있게.

그림으로 그린 가짜 사진(사람 얼굴이 아닌 동그란 캐릭터)과 가짜 얼굴 특징값을 만듭니다.
로그인은 아무 아이디·비밀번호나 통과하고, '받기'는 미리 만든 그림을 복사하는 흉내만 냅니다.
README 화면 사진과 화면 다듬기에 씁니다.
"""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from .settings import app_home

HARD = 0.15
LOOKALIKE = 0.9
HARD_NOISE = 7.0
DEMO_KIDS = [(1001, "자람"), (1002, "도담")]
SEED = 7


def demo_dir(path: Optional[str] = None) -> Path:
    return Path(path) if path else app_home() / "data-demo"


def prepare_demo(path: Optional[str] = None) -> Path:
    d = demo_dir(path)
    src = d / "_source"
    if not (src / "done").exists():
        shutil.rmtree(src, ignore_errors=True)
        _generate(src)
        (src / "done").write_text("ok", encoding="utf-8")
    return d


# ---------- 그림 만들기 ----------

PALETTE = [(198, 225, 241), (214, 236, 220), (247, 226, 205), (236, 222, 244), (250, 240, 200), (225, 232, 245)]
HAIR = [(60, 70, 110), (40, 40, 50), (70, 100, 160), (30, 60, 90), (90, 120, 170), (50, 50, 80),
        (100, 80, 60), (20, 30, 40), (80, 90, 140), (60, 50, 40), (110, 110, 150), (40, 70, 120), (70, 70, 70)]


def _draw_face(img, cx, cy, r, person, rng):
    import cv2

    skin = (178, 205, 240)
    cv2.circle(img, (cx, cy), r, skin, -1, cv2.LINE_AA)
    hair = (80, 120, 232) if person == 0 else HAIR[person % len(HAIR)]
    cv2.ellipse(img, (cx, cy - r // 6), (r, int(r * 0.85)), 0, 180, 360, hair, -1, cv2.LINE_AA)
    if person == 0:  # 우리 아이: 살구색 머리핀
        cv2.circle(img, (cx + int(r * 0.6), cy - int(r * 0.75)), max(3, r // 5), (110, 149, 232), -1, cv2.LINE_AA)
    e = max(2, r // 9)
    for dx in (-0.38, 0.38):
        cv2.circle(img, (cx + int(dx * r), cy + r // 8), e, (50, 47, 59), -1, cv2.LINE_AA)
    cv2.ellipse(img, (cx, cy + int(r * 0.42)), (max(3, r // 4), max(2, r // 7)), 0, 0, 180, (60, 80, 180),
                max(1, r // 18), cv2.LINE_AA)
    cv2.circle(img, (cx - int(0.6 * r), cy + int(0.35 * r)), max(2, r // 7), (170, 170, 245), -1, cv2.LINE_AA)
    cv2.circle(img, (cx + int(0.6 * r), cy + int(0.35 * r)), max(2, r // 7), (170, 170, 245), -1, cv2.LINE_AA)


def _scene(rng, W=1200, H=900):
    import cv2

    a, b = PALETTE[rng.integers(len(PALETTE))], PALETTE[rng.integers(len(PALETTE))]
    t = np.linspace(0, 1, H)[:, None, None]
    img = (np.array(a)[None, None, :] * (1 - t) + np.array(b)[None, None, :] * t).repeat(W, axis=1)
    img = img.astype(np.uint8)
    for _ in range(int(rng.integers(2, 5))):  # 바닥·나무 같은 큰 모양
        c = tuple(int(v) for v in rng.integers(150, 235, 3))
        cv2.ellipse(img, (int(rng.integers(0, W)), int(rng.integers(H // 2, H + 200))),
                    (int(rng.integers(200, 500)), int(rng.integers(80, 220))), 0, 0, 360, c, -1, cv2.LINE_AA)
    return img


@dataclass
class _Face:
    person: int
    box: tuple
    kps: np.ndarray


def _generate(out: Path) -> None:
    import cv2

    rng = np.random.default_rng(SEED)
    kid_center = rng.normal(size=512)
    kid_center /= np.linalg.norm(kid_center)
    centers = rng.normal(size=(14, 512))
    centers /= np.linalg.norm(centers, axis=1, keepdims=True)
    meta = {}
    for kid_i, (kid_id, _name) in enumerate(DEMO_KIDS):
        me = 0
        root = out / f"{kid_id}"
        records = []
        truth = {}
        days = [f"2026-{m:02d}-{d:02d}" for m in range(4, 13) for d in (3, 9, 14, 21, 27)]
        for kind, n in (("albums", 150), ("reports", 45)):
            for k in range(n):
                date = days[int(rng.integers(len(days)))]
                img = _scene(rng)
                faces = []
                if kind == "reports":
                    people = [me] + ([int(rng.integers(1, 13))] if rng.random() < 0.3 else [])
                else:
                    cnt = int(rng.choice([0, 1, 2, 3, 4, 6, 8], p=[.06, .18, .2, .2, .16, .12, .08]))
                    pool = list(rng.choice(np.arange(1, 13), size=max(cnt, 1), replace=False))
                    if cnt and rng.random() < 0.42:
                        pool[0] = me
                    people = pool[:cnt]
                for p in people:
                    r = int(rng.integers(26, 70) if len(people) > 3 else rng.integers(60, 150))
                    cx, cy = int(rng.integers(r + 10, 1200 - r - 10)), int(rng.integers(r + 10, 900 - r - 10))
                    if any(abs(cx - f.box[0] - f.box[2] / 2) < r * 1.6 and abs(cy - f.box[1] - f.box[3] / 2) < r * 1.6
                           for f in faces):
                        continue
                    _draw_face(img, cx, cy, r, int(p) + kid_i * 20 * (p == 0), rng)
                    box = (cx - r, cy - r, 2 * r, 2 * r)
                    kps = np.array([[cx - .38 * r, cy + r / 8], [cx + .38 * r, cy + r / 8], [cx, cy + .25 * r],
                                    [cx - .25 * r, cy + .42 * r], [cx + .25 * r, cy + .42 * r]], np.float32)
                    faces.append(_Face(int(p), box, kps))
                d = root / kind / date
                d.mkdir(parents=True, exist_ok=True)
                name = f"{rng.integers(16**8):08x}_img.jpg"
                cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tofile(str(d / name))
                rel = f"{kind}/{date}/{name}"
                embs = []
                for f in faces:
                    # 작은 얼굴·옆모습(일부)은 흐릿하게, 1번 친구는 우리 아이와 조금 닮게 → '확인 필요'가 생김
                    noise = 0.75 if f.box[2] >= 100 else 1.25
                    if rng.random() < HARD:
                        noise = float(rng.uniform(3.0, HARD_NOISE))
                    me_c = centers[0] * (1 if kid_i == 0 else -1)
                    who = me_c if f.person == 0 else centers[f.person]
                    if f.person == 1:
                        who = LOOKALIKE * me_c + centers[1]
                    v = 0.6 * kid_center + who + noise * rng.normal(size=512) / np.sqrt(512)
                    embs.append(v / np.linalg.norm(v))
                truth[rel] = any(f.person == 0 for f in faces)
                records.append({"rel": rel, "kind": kind, "date": date,
                                "faces": [[f.box[0], f.box[1], f.box[0] + f.box[2], f.box[1] + f.box[3]] for f in faces],
                                "kps": [f.kps.tolist() for f in faces], "emb": [e.tolist() for e in embs]})
        (root / "records.json").write_text(json.dumps(records), encoding="utf-8")
        (root / "truth.json").write_text(json.dumps(truth), encoding="utf-8")   # 시험용 정답
        meta[kid_id] = len(records)
    (out / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


# ---------- 가짜 키즈노트 ----------

@dataclass
class _Kid:
    id: int
    name: str


class DemoClient:
    def __init__(self):
        import requests

        self.session = requests.Session()
        self.session_id = "demo-session"

    def login(self, username: str, password: str) -> None:
        time.sleep(0.6)

    def cookies(self) -> list[dict]:
        return [{"name": "session_id", "value": self.session_id}]

    def restore_cookies(self, cookies: list[dict]) -> None:
        pass

    def set_session_id(self, session_id: str, username: Optional[str] = None) -> None:
        pass

    def get_children(self):
        return [_Kid(i, n) for i, n in DEMO_KIDS]


def fake_download(report, cancel, kid_id: int, root: Path, kinds: list[str],
                  got: Optional[list] = None) -> dict:
    src = demo_dir(str(root.parent.parent)) / "_source" / str(kid_id)
    stats = {}
    for kind in kinds:
        files = sorted((src / kind).rglob("*.jpg"))
        label = "알림장" if kind == "reports" else "앨범"
        new = 0
        for n, f in enumerate(files, 1):
            if cancel.is_set():
                raise InterruptedError("취소됨")
            dst = root / f.relative_to(src)
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dst)
                new += 1
                if got is not None:
                    got.append(dst)
                time.sleep(0.01)
            report(f"{label} 받는 중", n, len(files))
        stats[kind] = {"items": len(files), "images": len(files), "videos": 0, "new": new, "skipped": len(files) - new,
                       "failed": 0}
    return stats


def fake_index(report, cancel, kid_id: int, root: Path) -> dict:
    from .face.index import FaceIndex, index_path

    src = demo_dir(str(root.parent.parent)) / "_source" / str(kid_id)
    recs = json.loads((src / "records.json").read_text(encoding="utf-8"))
    recs = [r for r in recs if (root / r["rel"]).exists()]
    files, kinds, dates, sizes, fi, bb, kp, dt, em = [], [], [], [], [], [], [], [], []
    for n, r in enumerate(recs, 1):
        if cancel.is_set():
            raise InterruptedError("취소됨")
        i = len(files)
        files.append(r["rel"])
        kinds.append(r["kind"])
        dates.append(r["date"])
        sizes.append((1200, 900))
        for b, k, e in zip(r["faces"], r["kps"], r["emb"]):
            fi.append(i)
            bb.append(b)
            kp.append(k)
            dt.append(0.9)
            em.append(e)
        if n % 10 == 0:
            time.sleep(0.03)
            report("얼굴 찾는 중", n, len(recs), (len(recs) - n) * 0.003)
    idx = FaceIndex(files, kinds, dates, np.array(sizes, np.int32).reshape(-1, 2), np.array(fi, np.int32),
                    np.array(bb, np.float32).reshape(-1, 4), np.array(kp, np.float32).reshape(-1, 5, 2),
                    np.array(dt, np.float32), {"g100": np.array(em, np.float32).reshape(-1, 512)})
    idx.save(index_path(root))
    return {"photos": len(files), "faces": len(fi), "seconds": 1}
