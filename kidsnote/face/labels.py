"""직접 단 답 — 사진 답(labels.json)과 얼굴 답(faces.json).

labels.json  {사진: {"answer": face|hidden|none|skip, "face": n, "bbox": [..], "point": [..]}}
    face   : 그 얼굴이 우리 아이 (같은 사진의 다른 얼굴은 다른 사람)
    hidden : 우리 아이가 있지만 얼굴이 안 보임 / 찾지 못한 얼굴
    none   : 우리 아이 없음
    skip   : 모르겠음
faces.json   {사진: {"pos": [bbox...], "neg": [bbox...]}}   얼굴 격자에서 고른 답

얼굴은 번호 대신 위치(bbox)로 저장해 색인을 다시 만들어도 다시 찾을 수 있습니다.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Optional

import numpy as np

from .index import FaceIndex, lab_dir

_lock = threading.Lock()


def _read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _write(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=0), encoding="utf-8")
    tmp.replace(p)


def labels_path(root: Path) -> Path:
    return lab_dir(root) / "labels.json"


def faces_path(root: Path) -> Path:
    return lab_dir(root) / "faces.json"


def load_labels(root: Path) -> dict:
    return _read(labels_path(root))


def load_face_labels(root: Path) -> dict:
    return _read(faces_path(root))


def save_label(root: Path, rel: str, entry: Optional[dict]) -> None:
    with _lock:
        labels = load_labels(root)
        if entry is None:
            labels.pop(rel, None)
        else:
            labels[rel] = entry
        _write(labels_path(root), labels)


def add_face_answers(root: Path, answers: list[tuple[str, list[float], str]]) -> None:
    """[(사진, bbox, 'pos'|'neg')] 를 저장. 같은 얼굴의 이전 답은 바꿈."""
    with _lock:
        fl = load_face_labels(root)
        for rel, b, kind in answers:
            e = fl.setdefault(rel, {"pos": [], "neg": []})
            for k in ("pos", "neg"):
                e[k] = [x for x in e.get(k, []) if iou(b, x) <= 0.5]
            e[kind].append([round(float(v), 1) for v in b])
        _write(faces_path(root), fl)


def iou(a, b) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def face_state(idx: FaceIndex, fl: dict, j: int) -> Optional[str]:
    e = fl.get(idx.files[idx.face_img[j]])
    if not e:
        return None
    b = idx.bbox[j]
    if any(iou(b, x) > 0.5 for x in e.get("pos", [])):
        return "pos"
    if any(iou(b, x) > 0.5 for x in e.get("neg", [])):
        return "neg"
    return None


def labeled_faces(idx: FaceIndex, labels: dict, face_labels: dict,
                  exclude: frozenset | set = frozenset()) -> tuple[list[int], list[int]]:
    """답을 얼굴 번호로: (우리 아이 얼굴들, 다른 사람 얼굴들)."""
    pos_of = {f: i for i, f in enumerate(idx.files)}
    pos, neg = [], []
    for rel, e in face_labels.items():
        if rel in exclude or rel not in pos_of:
            continue
        faces = idx.faces_of(pos_of[rel])
        for kind, out in (("pos", pos), ("neg", neg)):
            for b in e.get(kind, []):
                ious = [iou(idx.bbox[j], b) for j in faces]
                if ious and max(ious) > 0.5:
                    out.append(int(faces[int(np.argmax(ious))]))
    for rel, lab in labels.items():
        if rel in exclude or rel not in pos_of:
            continue
        faces = idx.faces_of(pos_of[rel])
        ans = lab.get("answer")
        if ans == "none":
            neg.extend(int(j) for j in faces)
        elif ans == "face" and lab.get("bbox"):
            ious = [iou(idx.bbox[j], lab["bbox"]) for j in faces]
            if ious and max(ious) > 0.5:
                jj = int(faces[int(np.argmax(ious))])
                pos.append(jj)
                neg.extend(int(j) for j in faces if j != jj)
    return pos, neg


# ---------- 사진 단위 정답 ----------

def truth_of(labels: dict, rel: str) -> Optional[bool]:
    lab = labels.get(rel)
    if not lab or lab.get("answer") == "skip":
        return None
    return lab["answer"] in ("face", "hidden")


def photo_truth(labels: dict, face_labels: dict, rel: str) -> Optional[bool]:
    """정확도 계산용 정답. 얼굴 격자에서 '아님'만 받은 사진은 '없음'으로 봄."""
    t = truth_of(labels, rel)
    e = face_labels.get(rel)
    if e:
        if e.get("pos"):
            return True
        if e.get("neg") and t is None:
            return False
    return t


def decided(labels: dict, face_labels: dict, rel: str) -> Optional[bool]:
    """분류에 그대로 쓸 답. 격자의 '아님'은 얼굴 하나에 대한 답이라 사진을 '없음'으로 두지 않음."""
    t = photo_truth(labels, face_labels, rel)
    if t is False and truth_of(labels, rel) is None:
        return None
    return t
