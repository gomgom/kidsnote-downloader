"""얼굴 색인 — 사진마다 얼굴을 한 번만 찾아 특징값과 함께 저장.

분류·답하기·정확도 계산이 모두 이 색인을 씁니다. 기준값을 바꾸거나 답을
더해도 얼굴을 다시 찾지 않고 몇 초 안에 다시 계산됩니다. 새로 받은 사진만
추가로 처리합니다.

저장 위치: <아이 폴더>/.facelab/index.npz
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import numpy as np

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
INDEX_VERSION = 1
MODEL = "g100"   # glintr100 특징값 (옛 색인의 'g100' 과 같음)


def lab_dir(root: Path) -> Path:
    return Path(root) / ".facelab"


def index_path(root: Path) -> Path:
    return lab_dir(root) / "index.npz"


@dataclass
class FaceIndex:
    files: list[str]          # 아이 폴더 기준 상대 경로 (슬래시)
    kinds: list[str]          # albums / reports
    dates: list[str]          # YYYY-MM-DD
    sizes: np.ndarray         # (n_img, 2) 원본 가로·세로
    face_img: np.ndarray      # (n_face,) 얼굴이 있는 사진 번호
    bbox: np.ndarray          # (n_face, 4)
    kps: np.ndarray           # (n_face, 5, 2)
    det: np.ndarray           # (n_face,) 찾기 신뢰도
    emb: dict[str, np.ndarray]

    @property
    def E(self) -> np.ndarray:
        return self.emb[MODEL]

    @property
    def face_size(self) -> np.ndarray:
        w = self.bbox[:, 2] - self.bbox[:, 0]
        h = self.bbox[:, 3] - self.bbox[:, 1]
        return np.minimum(w, h)

    @property
    def n_faces(self) -> np.ndarray:
        return np.bincount(self.face_img, minlength=len(self.files))

    def faces_of(self, img_i: int) -> np.ndarray:
        return np.nonzero(self.face_img == img_i)[0]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        meta = {"version": INDEX_VERSION, "files": self.files, "kinds": self.kinds, "dates": self.dates}
        arrays = {
            "meta": np.frombuffer(json.dumps(meta, ensure_ascii=False).encode("utf-8"), dtype=np.uint8),
            "sizes": self.sizes, "face_img": self.face_img, "bbox": self.bbox,
            "kps": self.kps, "det": self.det,
        }
        for k, v in self.emb.items():
            arrays[f"emb_{k}"] = v
        tmp = path.with_name(path.stem + ".tmp.npz")
        np.savez_compressed(tmp, **arrays)
        tmp.replace(path)

    @classmethod
    def load(cls, path: Path) -> "FaceIndex":
        with np.load(path) as z:
            meta = json.loads(bytes(z["meta"]).decode("utf-8"))
            emb = {k[4:]: z[k] for k in z.files if k.startswith("emb_")}
            return cls(files=meta["files"], kinds=meta["kinds"], dates=meta["dates"], sizes=z["sizes"],
                       face_img=z["face_img"], bbox=z["bbox"], kps=z["kps"], det=z["det"], emb=emb)

    @classmethod
    def empty(cls) -> "FaceIndex":
        return cls([], [], [], np.zeros((0, 2), np.int32), np.zeros(0, np.int32), np.zeros((0, 4), np.float32),
                   np.zeros((0, 5, 2), np.float32), np.zeros(0, np.float32), {MODEL: np.zeros((0, 512), np.float32)})


def list_images(root: Path, kinds=("albums", "reports")) -> list[tuple[str, Path]]:
    out = []
    for kind in kinds:
        d = Path(root) / kind
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if p.suffix.lower() in IMAGE_EXTS and ".facelab" not in p.parts:
                out.append((kind, p))
    return out


def date_of(path: Path) -> str:
    for part in reversed(path.parts[:-1]):
        if len(part) == 10 and part[4] == "-" and part[7] == "-":
            return part
    return "0000-00-00"


Progress = Callable[[int, int, float], None]   # (한 장수, 전체, 남은 초)


def build_index(
    root: Path,
    *,
    det_size: int = 1280,
    progress: Optional[Progress] = None,
    cancel: Optional[threading.Event] = None,
    save_every: int = 300,
) -> FaceIndex:
    """root(=아이 폴더) 아래 albums·reports 사진을 색인. 이미 한 사진은 그대로 둡니다.

    중간에 멈춰도 그때까지 한 것은 저장되어 다음에 이어서 합니다.
    """
    from .models import imread, load_models

    root = Path(root)
    out = index_path(root)
    items = list_images(root)
    alive = {p.relative_to(root).as_posix() for _, p in items}

    files, kinds, dates, sizes = [], [], [], []
    face_img, bboxes, kpss, dets, embs = [], [], [], [], []
    done: set[str] = set()
    if out.exists():
        try:
            old = FaceIndex.load(out)
        except Exception:  # noqa: BLE001 - 손상되면 처음부터
            old = None
        if old is not None and MODEL in old.emb:
            for i, rel in enumerate(old.files):
                if rel not in alive:
                    continue
                ni = len(files)
                files.append(rel)
                kinds.append(old.kinds[i])
                dates.append(old.dates[i])
                sizes.append(tuple(old.sizes[i]))
                js = old.faces_of(i)
                for j in js:
                    face_img.append(ni)
                    bboxes.append(old.bbox[j])
                    dets.append(old.det[j])
                    kpss.append(old.kps[j])
                if len(js):
                    embs.append(old.emb[MODEL][js])
                done.add(rel)
    todo = [(k, p) for k, p in items if p.relative_to(root).as_posix() not in done]

    def snapshot() -> FaceIndex:
        return FaceIndex(
            files=list(files), kinds=list(kinds), dates=list(dates),
            sizes=np.asarray(sizes, dtype=np.int32).reshape(-1, 2),
            face_img=np.asarray(face_img, dtype=np.int32),
            bbox=np.asarray(bboxes, dtype=np.float32).reshape(-1, 4),
            kps=np.asarray(kpss, dtype=np.float32).reshape(-1, 5, 2),
            det=np.asarray(dets, dtype=np.float32),
            emb={MODEL: np.vstack(embs) if embs else np.zeros((0, 512), np.float32)},
        )

    if not todo:
        idx = snapshot()
        if len(idx.files) != len(done) or not out.exists():
            idx.save(out)
        if progress:
            progress(0, 0, 0.0)
        return idx

    det, emb, _ = load_models(det_size)
    t0 = time.time()
    for n, (kind, path) in enumerate(todo, 1):
        if cancel is not None and cancel.is_set():
            snapshot().save(out)
            raise InterruptedError("취소됨")
        img = imread(path)
        if img is not None:
            i = len(files)
            files.append(path.relative_to(root).as_posix())
            kinds.append(kind)
            dates.append(date_of(path))
            sizes.append((img.shape[1], img.shape[0]))
            b, k = det.detect(img)
            if len(b):
                embs.append(emb.embed(img, k))
                for j in range(len(b)):
                    face_img.append(i)
                    bboxes.append(b[j, :4])
                    dets.append(b[j, 4])
                    kpss.append(k[j])
        if n % save_every == 0:
            snapshot().save(out)
        if progress:
            el = time.time() - t0
            progress(n, len(todo), el / n * (len(todo) - n))
    idx = snapshot()
    idx.save(out)
    return idx


def load_index(root: Path) -> FaceIndex:
    p = index_path(root)
    return FaceIndex.load(p) if p.exists() else FaceIndex.empty()
