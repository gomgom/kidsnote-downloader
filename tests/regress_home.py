"""(직접 실행) 예전에 받아 둔 우리 집 데이터로 새 엔진의 숫자를 확인.

    python tests/regress_home.py <아이 폴더> [기준 사진 폴더]

사진은 열어 보지 않고 숫자만 출력합니다. 앨범 사진 기준.
"""

import sys
import time
from pathlib import Path

import numpy as np

from kidsnote.face import labels as L
from kidsnote.library import ChildData
from kidsnote.settings import ChildProfile, Settings


def run(name: str, prof: ChildProfile) -> None:
    t0 = time.time()
    cd = ChildData(prof)
    idx = cd.idx
    st = Settings()
    c = cd.classify(st, honest=True)
    labels, fl = L.load_labels(cd.root), L.load_face_labels(cd.root)
    alb = np.array([k == "albums" for k in idx.kinds])
    truth = np.array([{True: 1, False: 0, None: -1}[L.photo_truth(labels, fl, f)] for f in idx.files])
    pred, y = c.auto[alb], truth[alb]
    has, unc = pred == "has_child", pred == "uncertain"
    print(f"{name:28s} 있음 {has.sum():4d}  맞음 {(has & (y == 1)).sum():3d}/{(y == 1).sum()}  "
          f"놓침 {((~has) & (~unc) & (y == 1)).sum():2d}  잘못 {(has & (y == 0)).sum():2d}  "
          f"확인필요 {unc.sum():3d}({(unc & (y == 1)).sum()})  기준 {c.info['refs']}  {time.time() - t0:.1f}초")


root = sys.argv[1]
ref = sys.argv[2] if len(sys.argv) > 2 else None
if ref:
    run("기준 사진 + 알림장", ChildProfile("a", "a", root, ref_dir=ref, report_seed="no"))
run("알림장 묶음만", ChildProfile("b", "b", root, report_seed="yes"))
if ref:
    run("기준 사진 + 알림장 묶음", ChildProfile("c", "c", root, ref_dir=ref, report_seed="yes"))
