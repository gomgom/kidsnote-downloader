"""답한 사진으로 정확도 재기.

정확도는 공정하게 재려고 답을 참고로 쓰지 않고 계산한 분류(honest)로 잽니다.
"""

from __future__ import annotations

import numpy as np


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
