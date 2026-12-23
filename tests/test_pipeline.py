"""우리 아이 고르기 전체 흐름 — 둘러보기용 가짜 사진·가짜 특징값으로 (모델 없음).

가짜 자료에는 정답(truth.json)이 있어서 '잘못 고른 사진'을 셀 수 있습니다.
"""

import json
import os
import threading

import numpy as np
import pytest

from kidsnote import demo
from kidsnote.export import export
from kidsnote.face.seed import report_seed
from kidsnote.library import Library
from kidsnote.settings import ChildProfile, Settings


@pytest.fixture(scope="module")
def demo_kid(tmp_path_factory):
    base = tmp_path_factory.mktemp("demo")
    old = os.environ.get("KIDSNOTE_DATA")
    os.environ["KIDSNOTE_DATA"] = str(base)
    try:
        demo.prepare_demo(str(base))
        kid, name = demo.DEMO_KIDS[0]
        root = base / "children" / f"{kid}_{name}"
        demo.fake_download(lambda *a: None, threading.Event(), kid, root, ["albums", "reports"])
        demo.fake_index(lambda *a: None, threading.Event(), kid, root)
        truth = json.loads((base / "_source" / str(kid) / "truth.json").read_text(encoding="utf-8"))
        yield base, ChildProfile(key=str(kid), name=name, root=str(root), kidsnote_id=kid), truth
    finally:
        if old is None:
            os.environ.pop("KIDSNOTE_DATA", None)
        else:
            os.environ["KIDSNOTE_DATA"] = old


def _metrics(cd, pred, truth):
    m = {"right": 0, "wrong": 0, "missed": 0, "unsure": 0}
    for i, rel in enumerate(cd.idx.files):
        y, p = truth[rel], pred[i]
        if p == "has_child":
            m["right" if y else "wrong"] += 1
        elif p == "uncertain":
            m["unsure"] += 1
        elif y:
            m["missed"] += 1
    return m


def test_report_seed_finds_the_child(demo_kid):
    base, prof, truth = demo_kid
    cd = Library().get(prof)
    s = report_seed(cd.idx)
    assert s["sure"]
    faces = s["faces"]
    # 묶음 얼굴이 나온 사진은 모두 우리 아이가 나온 사진
    assert all(truth[cd.idx.files[cd.idx.face_img[j]]] for j in faces)


def test_classify_without_answers(demo_kid):
    base, prof, truth = demo_kid
    st = Settings.load()
    prof.report_seed = "yes"
    cd = Library().get(prof)
    c = cd.classify(st, honest=True)
    m = _metrics(cd, c.auto, truth)
    n_child = sum(truth.values())
    assert m["wrong"] <= 1
    assert m["right"] >= 0.85 * n_child
    assert c.info["ready"]


def test_answers_change_result_and_export(demo_kid, tmp_path):
    base, prof, truth = demo_kid
    st = Settings.load()
    st.export_dir = str(tmp_path / "out")
    prof.report_seed = "yes"
    cd = Library().get(prof)
    before = cd.classify(st)
    unsure = [i for i, p in enumerate(before.pred) if p == "uncertain"]
    for i in unsure:
        cd.answer_photo(i, "none")
    after = cd.classify(st)
    assert all(after.pred[i] == "no_child" for i in unsure)

    r = export(st, cd, include_uncertain=True)
    n_has = int(np.sum(after.pred == "has_child"))
    assert r["counts"]["우리 아이"] == n_has
    assert r["linked"] + r["copied"] == r["added"]
    # 다시 저장하면 더할 것 없음, 답을 바꾸면 그 파일만 빠짐
    assert export(st, cd)["added"] == 0
    first = [i for i, p in enumerate(after.pred) if p == "has_child"][0]
    cd.answer_photo(first, "none")
    r2 = export(st, cd)
    now = cd.classify(st)
    assert r2["removed"] >= 1
    assert r2["counts"]["우리 아이"] == int(np.sum(now.pred == "has_child")) < n_has
    out = tmp_path / "out" / prof.name / "우리 아이"
    gone = f"{cd.idx.dates[first]}_{(cd.root / cd.idx.files[first]).name}"
    assert not (out / gone).exists()
    # 원본은 그대로
    assert (cd.root / cd.idx.files[first]).exists()


def test_forget_clears_answers(demo_kid):
    base, prof, truth = demo_kid
    cd = Library().get(prof)
    cd.answer_photo(0, "skip")
    cd.forget()
    assert not (cd.root / ".facelab" / "labels.json").exists()


def test_unlike_answered_face_is_not_a_reference():
    """사진 보기에서 '우리 아이'라고 답했어도 기준 얼굴과 닮지 않은 얼굴(옆모습·흐림)은
    기준에 넣지 않는다. 넣으면 다른 아이의 비슷한 얼굴까지 '확인 필요'로 끌어올린다."""
    from types import SimpleNamespace

    from kidsnote.library import ChildData

    rng = np.random.default_rng(0)
    me = rng.normal(size=512)
    me /= np.linalg.norm(me)
    other = rng.normal(size=512)
    other -= other @ me * me
    other /= np.linalg.norm(other)
    like = me + 0.3 * other
    like /= np.linalg.norm(like)
    idx = SimpleNamespace(E=np.vstack([like, other]).astype(np.float32), files=[])
    base = np.vstack([me] * 5).astype(np.float32)
    assert ChildData._trusted_pos(idx, [0, 1], {}, set(), base, []) == [0]
    # 기준이 아무것도 없으면 (고른 얼굴만으로 시작) 그대로 둔다
    assert ChildData._trusted_pos(idx, [0, 1], {}, set(), np.zeros((0, 512), np.float32), []) == [0, 1]


def test_child_folder_survives_moving_the_data_folder(tmp_path, monkeypatch):
    """프로그램(데이터) 폴더를 통째로 옮겨도 아이 사진 폴더가 이어져야 한다."""
    old, new = tmp_path / "old" / "data", tmp_path / "new" / "data"
    (old / "children" / "1_자람").mkdir(parents=True)
    monkeypatch.setenv("KIDSNOTE_DATA", str(old))
    st = Settings(children=[ChildProfile(key="1", name="자람", root=str(old / "children" / "1_자람")),
                            ChildProfile(key="2", name="도담", root=str(tmp_path / "밖에 둔 폴더"))])
    st.save()
    saved = json.loads((old / "settings.json").read_text(encoding="utf-8"))
    assert saved["children"][0]["root"] == "children/1_자람"      # 안쪽은 상대 경로
    assert saved["children"][1]["root"] == str(tmp_path / "밖에 둔 폴더")   # 밖은 그대로
    (tmp_path / "new").mkdir()
    old.rename(new)
    monkeypatch.setenv("KIDSNOTE_DATA", str(new))
    kid = Settings.load().child("1")
    assert kid.path == new / "children" / "1_자람"


def test_old_absolute_child_folder_is_repaired(tmp_path, monkeypatch):
    """예전 버전처럼 절대 경로로 저장돼 있고 폴더를 옮겼으면, 지금 데이터 폴더의 같은 자리로 잇는다."""
    data = tmp_path / "data"
    (data / "children" / "1_자람").mkdir(parents=True)
    monkeypatch.setenv("KIDSNOTE_DATA", str(data))
    gone = tmp_path / "예전 자리" / "data" / "children" / "1_자람"
    (data / "settings.json").write_text(json.dumps({"children": [{"key": "1", "name": "자람", "root": str(gone)}]}),
                                        encoding="utf-8")
    assert Settings.load().child("1").path == data / "children" / "1_자람"


def test_export_new_puts_only_new_photos_in_dated_folder(demo_kid, tmp_path):
    from datetime import datetime

    from kidsnote.export import export_new

    base, prof, truth = demo_kid
    if not (base / "children" / f"{prof.kidsnote_id}_{prof.name}" / ".facelab" / "index.npz").exists():
        demo.fake_index(lambda *a: None, threading.Event(), prof.kidsnote_id, prof.path)
    st = Settings(export_dir=str(tmp_path / "out"))
    prof.report_seed = "yes"
    cd = Library().get(prof)
    pred = cd.classify(st).pred
    mine = [f for f, p in zip(cd.idx.files, pred) if p == "has_child"][:3]
    other = [f for f, p in zip(cd.idx.files, pred) if p == "no_child"][:2]
    export(st, cd)
    main = tmp_path / "out" / prof.name / "우리 아이"
    n_main = len(list(main.iterdir()))
    r = export_new(st, cd, mine + other, datetime(2026, 12, 23, 14, 30))
    d = tmp_path / "out" / prof.name / "2026-12-23 14-30"
    assert r["dir"] == str(d) and r["photos"] == 5
    assert len(list((d / "우리 아이").iterdir())) == 3 and not (d / "확인 필요").exists()
    # 전체 폴더도, 나중에 다시 저장해도 서로 건드리지 않음
    export(st, cd)
    assert len(list(main.iterdir())) == n_main and len(list((d / "우리 아이").iterdir())) == 3
    # 담을 사진이 없으면 폴더를 만들지 않음
    r = export_new(st, cd, other, datetime(2026, 12, 24, 9, 0))
    assert r["dir"] == "" and r["photos"] == 2
    assert not (tmp_path / "out" / prof.name / "2026-12-24 09-00").exists()


def test_new_photo_list_waits_for_next_time(tmp_path):
    from kidsnote.library import ChildData

    cd = ChildData(ChildProfile(key="1", name="자람", root=str(tmp_path)))
    assert cd.new_photos() == [] and cd.last_download() == ""
    cd.set_new_photos(["albums/b.jpg", "albums/a.jpg", "albums/b.jpg"])
    assert cd.new_photos() == ["albums/a.jpg", "albums/b.jpg"]
    cd.set_new_photos([])
    assert cd.new_photos() == []


def test_pick_window_prefers_new_then_same_folder():
    from pathlib import Path

    from kidsnote.web.window import pick_window

    p = Path("C:/x/data")
    before = {1: "database - 파일 탐색기", 2: "data - 파일 탐색기"}
    assert pick_window(p, before, before) == 2
    assert pick_window(p, before, {**before, 3: "data - 파일 탐색기"}) == 3
    assert pick_window(p, {}, {1: "database - 파일 탐색기"}) is None


def test_reports_are_all_ours_unless_answered_no(demo_kid):
    base, prof, truth = demo_kid
    demo.fake_index(lambda *a: None, threading.Event(), prof.kidsnote_id, prof.path)
    st = Settings()
    prof.report_seed = "yes"
    cd = Library().get(prof)
    rep = [i for i, k in enumerate(cd.idx.kinds) if k == "reports"]
    cd.answer_photo(rep[0], "none")
    c = cd.classify(st)
    assert c.pred[rep[0]] == "no_child" and all(c.pred[i] == "has_child" for i in rep[1:])
    assert cd.preview_thresholds(st, 0.5, 0.5)["has_child"] >= len(rep) - 1     # 기준을 옮겨도 그대로
    cd.answer_photo(rep[0], "clear")
    # 알림장 속 아이가 우리 아이가 아니라고 했으면 얼굴로 고름
    prof.report_seed = "no"
    assert not cd.classify(st).info["ready"] and "has_child" not in set(cd.classify(st).pred)
