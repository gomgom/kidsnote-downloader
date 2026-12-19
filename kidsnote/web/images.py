"""화면에 보낼 사진: 썸네일(캐시), 크게 보기, 얼굴 조각."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Optional

from ..face.index import lab_dir
from ..face.models import imread
from ..library import ChildData

THUMB = 360
PHOTO = 1600
BIG = 4096      # 크게 확대할 때 (원본 해상도에 가깝게)
FACE = 200


def _jpeg(img, quality: int = 86) -> Optional[bytes]:
    import cv2

    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return buf.tobytes() if ok else None


def _fit(img, size: int):
    import cv2

    h, w = img.shape[:2]
    s = size / max(h, w)
    if s >= 1:
        return img
    return cv2.resize(img, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)


def thumb(cd: ChildData, i: int) -> Optional[bytes]:
    rel = cd.idx.files[i]
    key = hashlib.sha1(rel.encode("utf-8")).hexdigest()[:16]
    p = lab_dir(cd.root) / "thumbs" / f"{key}.jpg"
    if p.exists():
        return p.read_bytes()
    img = imread(cd.root / rel)
    if img is None:
        return None
    data = _jpeg(_fit(img, THUMB), 82)
    if data:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return data


def photo(cd: ChildData, i: int, big: bool = False) -> Optional[bytes]:
    img = imread(cd.root / cd.idx.files[i])
    return None if img is None else _jpeg(_fit(img, BIG if big else PHOTO), 92 if big else 88)


def face(cd: ChildData, j: int) -> Optional[bytes]:
    import cv2

    idx = cd.idx
    img = imread(cd.root / idx.files[idx.face_img[j]])
    if img is None:
        return None
    x1, y1, x2, y2 = idx.bbox[j]
    m = 0.35 * max(x2 - x1, y2 - y1)
    h, w = img.shape[:2]
    c = img[max(0, int(y1 - m)):min(h, int(y2 + m)), max(0, int(x1 - m)):min(w, int(x2 + m))]
    if c.size == 0:
        return None
    interp = cv2.INTER_AREA if c.shape[0] > FACE else cv2.INTER_CUBIC
    return _jpeg(cv2.resize(c, (FACE, FACE), interpolation=interp), 88)


def file_path(cd: ChildData, i: int) -> Path:
    return cd.root / cd.idx.files[i]
