"""우리 아이 점수 — "우리 아이와 닮은 정도 − 반 친구들과 닮은 정도".

유아들은 서로 닮아 보이고 단체사진 얼굴은 작아서, 기준 얼굴과 닮은 정도만
보면 다른 아이도 꽤 높게 나옵니다. 그래서 반 친구 얼굴을 자동으로 모아
'반 친구보다 우리 아이에 얼마나 더 가까운가'로 판단합니다.

    1. 기준 얼굴: 알림장 묶음(seed) / 기준 사진 폴더 / 직접 '우리 아이'라고 답한 얼굴
       + 알림장 사진에서 달마다 기준과 확실히 닮은 얼굴 5개 (아이가 자라는 것 반영)
    2. 우리 아이 점수 = 기준 얼굴 중 가장 닮은 5개의 평균
    3. 반 친구 얼굴 = 우리 아이가 확실한 사진의 다른 얼굴 + 기준과 아주 다른 큰 얼굴
                      + 직접 '아님'이라고 답한 얼굴
    4. 최종 점수 = 우리 아이 점수 − 반 친구 중 가장 닮은 10개의 평균
    5. 사진 점수 = 그 사진에서 가장 높은 얼굴. high 이상 '있음', low 미만 '없음', 사이 '확인 필요'

기본값은 2026년 4~12월 한 반의 앨범 4,315장(우리 아이 사진 283장)에서 고른 값입니다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .index import FaceIndex


@dataclass
class Params:
    topk: int = 5                # 기준 얼굴 중 가장 닮은 k개 평균 = 우리 아이 점수
    neg_topk: int = 10           # 반 친구 얼굴 중 가장 닮은 k개 평균 = 반 친구 점수
    min_face: float = 24         # 이보다 작은 얼굴(짧은 변 px)은 판단하지 않음
    sure_thresh: float = 0.55    # 우리 아이가 확실한 얼굴 (반 친구 모으기에 씀)
    sure_min_face: float = 60
    neg_low: float = 0.20        # 우리 아이 점수가 이 미만인 큰 얼굴 = 다른 사람
    report_refs: int = 5         # 알림장에서 달마다 기준에 더할 얼굴 수 (0 = 끔)
    report_thresh: float = 0.60
    high: float = 0.06           # 이 이상 -> 있음
    low: float = -0.03           # 이 미만 -> 없음, 사이 -> 확인 필요


@dataclass
class Result:
    photo_score: np.ndarray       # (n_img,) 사진 점수 (판단할 얼굴이 없으면 nan)
    face_score: np.ndarray        # (n_face,) 최종 점수
    face_pos: np.ndarray          # (n_face,) 우리 아이 점수
    best_face: np.ndarray         # (n_img,) 가장 높은 얼굴 번호 (-1 = 없음)
    info: dict = field(default_factory=dict)


LABELS = ("has_child", "uncertain", "no_child", "no_face")


def topk_mean(sims: np.ndarray, k: int) -> np.ndarray:
    """(n, m) -> (n,) 행마다 상위 k개 평균."""
    if sims.shape[1] == 0:
        return np.full(sims.shape[0], -1.0, dtype=np.float32)
    k = min(k, sims.shape[1])
    return np.partition(sims, -k, axis=1)[:, -k:].mean(axis=1)


def best_per_photo(idx: FaceIndex, s: np.ndarray, usable: np.ndarray) -> np.ndarray:
    n_img = idx.sizes.shape[0]
    best = np.full(n_img, -1, dtype=int)
    best_v = np.full(n_img, -np.inf)
    for j in np.nonzero(usable)[0]:
        i = idx.face_img[j]
        if s[j] > best_v[i]:
            best_v[i] = s[j]
            best[i] = j
    return best


def report_ref_faces(idx: FaceIndex, ref_emb: np.ndarray, p: Params) -> list[int]:
    """알림장 사진에서 달마다 기준과 가장 확실히 닮은 얼굴(사진당 하나)."""
    if p.report_refs <= 0 or not len(ref_emb) or not len(idx.face_img):
        return []
    s = topk_mean(idx.E @ ref_emb.T, p.topk)
    ok = (np.array([idx.kinds[i] == "reports" for i in idx.face_img])
          & (idx.face_size >= p.sure_min_face) & (s >= p.report_thresh))
    best = best_per_photo(idx, np.where(ok, s, -9), ok)
    by_month: dict[str, list[int]] = {}
    for i, j in enumerate(best):
        if j >= 0:
            by_month.setdefault(idx.dates[i][:7], []).append(int(j))
    out = []
    for js in by_month.values():
        js.sort(key=lambda j: -s[j])
        out += js[: p.report_refs]
    return out


def score(idx: FaceIndex, ref_emb: np.ndarray, p: Params, *,
          neg_ref_emb: Optional[np.ndarray] = None,
          label_pos=(), label_neg=()) -> Result:
    E = idx.E
    n_face = E.shape[0]
    size = idx.face_size
    usable = size >= p.min_face

    lp = np.asarray(sorted(set(label_pos)), dtype=int)
    P = [x for x in (ref_emb, E[lp] if lp.size else None) if x is not None and len(x)]
    if not P or n_face == 0:
        nan = np.full(idx.sizes.shape[0], np.nan, np.float32)
        return Result(nan, np.full(n_face, np.nan), np.full(n_face, -1.0),
                      np.full(idx.sizes.shape[0], -1, int), {"refs": 0})
    PE = np.vstack(P)
    s_pos = topk_mean(E @ PE.T, p.topk)
    added = np.zeros(n_face, dtype=bool)
    added[lp] = True

    # 반 친구 얼굴
    best = best_per_photo(idx, s_pos, usable)
    confident = np.zeros(idx.sizes.shape[0], dtype=bool)
    for i, j in enumerate(best):
        if j >= 0 and s_pos[j] >= p.sure_thresh:
            confident[i] = True
    neg_mask = confident[idx.face_img]
    neg_mask[best[best >= 0]] = False          # 우리 아이 본인은 빼고
    neg_mask &= size >= p.sure_min_face * 0.5
    neg_mask |= (s_pos < p.neg_low) & (size >= p.sure_min_face)
    ln = np.asarray(sorted(set(label_neg)), dtype=int)
    neg_mask[ln] = True
    neg_mask &= ~added
    N = [E[neg_mask]]
    if neg_ref_emb is not None and len(neg_ref_emb):
        N.append(neg_ref_emb)
    NE = np.vstack(N)
    if NE.shape[0]:
        sims_n = E @ NE.T
        own = np.nonzero(neg_mask)[0]
        sims_n[own, np.arange(own.size)] = -1.0   # 자기 자신은 빼야 공정
        s = s_pos - topk_mean(sims_n, p.neg_topk)
    else:
        s = s_pos.copy()
    s = np.where(usable, s, np.nan)

    best = best_per_photo(idx, np.nan_to_num(s, nan=-9), usable)
    photo = np.full(idx.sizes.shape[0], np.nan, dtype=np.float32)
    ok = best >= 0
    photo[ok] = s[best[ok]]
    return Result(photo, s, s_pos, best, {"refs": int(PE.shape[0]), "classmates": int(NE.shape[0])})


def classify(photo_score: np.ndarray, n_faces: np.ndarray, high: float, low: float) -> np.ndarray:
    out = np.empty(photo_score.shape[0], dtype=object)
    for i, (v, n) in enumerate(zip(photo_score, n_faces)):
        if n == 0:
            out[i] = "no_face"
        elif np.isnan(v):
            out[i] = "uncertain"       # 얼굴이 모두 너무 작음
        elif v >= high:
            out[i] = "has_child"
        elif v < low:
            out[i] = "no_child"
        else:
            out[i] = "uncertain"
    return out
