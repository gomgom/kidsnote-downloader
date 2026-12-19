"""처음 기준 얼굴 정하기 — 기준 사진이 없어도 시작할 수 있게.

알림장은 우리 아이 앞으로 온 기록이라, 알림장 사진 속 얼굴을 닮은 것끼리 묶으면
가장 큰 묶음이 거의 확실히 우리 아이입니다. (2026-12 시험: 알림장 얼굴 1,670개에서
가장 큰 묶음 1,212개, 겹치지 않는 다음 묶음 74개. 고른 40개가 모두 우리 아이.
이것만으로 시작해도 앨범 아이 사진 283장 중 249장을 맞히고 잘못 고른 사진 1장.)

앨범만 있으면 반 친구들 묶음과 섞여 자동으로는 안 됩니다(가장 큰 묶음에서도
우리 아이는 17%). 그때는 얼굴 대표들을 보여 주고 부모가 직접 고릅니다.
"""

from __future__ import annotations

import numpy as np

from .index import FaceIndex

MAX_FACES = 3000          # 묶을 때 쓰는 얼굴 수 상한 (메모리)


def _subsample(js: np.ndarray, n: int) -> np.ndarray:
    if len(js) <= n:
        return js
    return js[np.linspace(0, len(js) - 1, n).astype(int)]


def _greedy_clusters(E: np.ndarray, t: float, n_clusters: int) -> list[np.ndarray]:
    """닮은 얼굴이 가장 많은 얼굴을 중심으로 묶고, 묶인 얼굴은 빼고 반복."""
    S = E @ E.T
    left = np.ones(len(E), dtype=bool)
    out = []
    for _ in range(n_clusters):
        if not left.any():
            break
        cnt = ((S > t) & left[None, :]).sum(1) * left
        pk = int(np.argmax(cnt))
        mem = np.nonzero((S[pk] > t) & left)[0]
        if len(mem) == 0:
            break
        left[mem] = False
        out.append(mem)
    return out


def report_seed(idx: FaceIndex, *, n: int = 40, t: float = 0.5) -> dict:
    """알림장 얼굴의 가장 큰 묶음에서 기준 얼굴 n개.

    반환 {"faces": [얼굴 번호...], "size": 묶음 크기, "next": 다음 묶음 크기, "sure": 자동으로 써도 되나}
    """
    rep = np.array([idx.kinds[i] == "reports" for i in idx.face_img], dtype=bool)
    if not rep.any():
        return {"faces": [], "size": 0, "next": 0, "sure": False}
    for min_px in (90, 60, 40):
        R = np.nonzero(rep & (idx.face_size >= min_px))[0]
        if len(R) >= 40:
            break
    R = _subsample(R, MAX_FACES)
    if len(R) < 5:
        return {"faces": [], "size": 0, "next": 0, "sure": False}
    E = idx.E[R]
    clusters = _greedy_clusters(E, t, 2)
    big = clusters[0]
    nxt = len(clusters[1]) if len(clusters) > 1 else 0
    cen = E[big].mean(0)
    cen /= np.linalg.norm(cen) + 1e-9
    order = np.argsort(-(E @ cen))
    faces = [int(R[k]) for k in order[:n]]
    sure = len(big) >= 15 and len(big) >= 3 * max(nxt, 1)
    return {"faces": faces, "size": int(len(big)), "next": int(nxt), "sure": bool(sure)}


def preview_faces(idx: FaceIndex, faces: list[int], n: int = 12) -> list[int]:
    """기준 얼굴 중 여러 달에 고르게 n개 (화면에 '이 아이 맞나요?'로 보여 줄 것)."""
    by_month: dict[str, list[int]] = {}
    for j in faces:
        by_month.setdefault(idx.dates[idx.face_img[j]][:7], []).append(j)
    out: list[int] = []
    months = sorted(by_month)
    while len(out) < n and any(by_month.values()):
        for m in months:
            if by_month[m] and len(out) < n:
                out.append(by_month[m].pop(0))
    return out


def pick_candidates(idx: FaceIndex, *, n: int = 36, t: float = 0.55, min_px: float = 80) -> list[int]:
    """앨범만 있을 때: 자주 나오는 얼굴 묶음의 대표들 (큰 묶음부터).

    부모가 이 중 우리 아이를 고르면, 그 얼굴들과 닮은 얼굴을 더 보여 주는 식으로 이어갑니다.
    """
    js = np.nonzero(idx.face_size >= min_px)[0]
    if len(js) < n:
        js = np.nonzero(idx.face_size >= 40)[0]
    js = _subsample(js, MAX_FACES)
    if not len(js):
        return []
    E = idx.E[js]
    out = []
    for mem in _greedy_clusters(E, t, n):
        cen = E[mem].mean(0)
        cen /= np.linalg.norm(cen) + 1e-9
        out.append(int(js[mem[int(np.argmax(E[mem] @ cen))]]))
    return out
