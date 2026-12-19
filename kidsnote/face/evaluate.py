"""답한 사진으로 정확도 재기, 기준값 제안.

정확도는 공정하게 재려고 답을 참고로 쓰지 않고 계산한 분류(honest)로 잽니다.
"""

from __future__ import annotations

import numpy as np

QUANTILES = 160


def accuracy(pred: np.ndarray, truth: np.ndarray) -> dict:
    """pred: 분류 이름, truth: 1(있음)/0(없음)/-1(모름) — 사진마다."""
    pos, neg = truth == 1, truth == 0
    has = pred == "has_child"
    unc = pred == "uncertain"
    return {
        "answered_pos": int(pos.sum()),
        "answered_neg": int(neg.sum()),
        "right": int((has & pos).sum()),          # 우리 아이 사진을 '있음'으로
        "wrong": int((has & neg).sum()),          # 아닌 사진을 '있음'으로
        "missed": int((~has & ~unc & pos).sum()),  # 우리 아이 사진을 '없음'으로
        "unsure_pos": int((unc & pos).sum()),
        "picked": int(has.sum()),
        "unsure": int(unc.sum()),
    }


def suggest_thresholds(score: np.ndarray, truth: np.ndarray, *, max_wrong_rate: float = 0.005,
                       max_missed_rate: float = 0.02, min_answers: int = 30) -> dict | None:
    """답이 충분하면 기준값 제안.

    high: '있음' 중 잘못 고른 사진이 우리 아이 사진의 0.5% 이하가 되는 가장 낮은 값
    low : '없음'으로 보내 놓치는 우리 아이 사진이 2% 이하가 되는 가장 높은 값
    """
    ok = ~np.isnan(score)
    s, t = score[ok], truth[ok]
    sp, sn = s[t == 1], s[t == 0]
    if len(sp) < min_answers or len(sn) < min_answers:
        return None
    cands = np.unique(np.quantile(s[t >= 0], np.linspace(0, 1, QUANTILES)))
    allowed_wrong = max(1, int(max_wrong_rate * len(sp)))
    allowed_missed = max(1, int(max_missed_rate * len(sp)))
    high = next((float(c) for c in cands if (sn >= c).sum() <= allowed_wrong), float(cands[-1]))
    low = next((float(c) for c in cands[::-1] if (sp < c).sum() <= allowed_missed), float(cands[0]))
    low = min(low, high)
    return {"high": round(high, 3), "low": round(low, 3), "answered_pos": int(len(sp)), "answered_neg": int(len(sn))}
