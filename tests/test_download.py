"""키즈노트 받기 — 가짜 응답으로 (실제 네트워크 없음)."""

import threading

import pytest

from kidsnote.source.download import Cancelled, Downloader


class FakeResp:
    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size):
        yield self.body


class FakeSession:
    def __init__(self):
        self.calls = []
        self.lock = threading.Lock()

    def get(self, url, stream=True, timeout=30):
        with self.lock:
            self.calls.append(url)
        if "broken" in url:
            raise OSError("연결 실패")
        return FakeResp(url.encode())


def item(date, n, text="오늘은 블록 놀이를 했어요"):
    return {"date_written": f"{date}T10:00:00", "content": text,
            "attached_images": [{"original": f"https://img.example/{date}/{k}.jpg"} for k in range(n)]}


def test_downloads_into_date_folders_and_skips_existing(tmp_path):
    s = FakeSession()
    feed = [item("2026-12-01", 2), item("2026-11-30", 1)]
    st = Downloader(s).download_feed(feed, tmp_path)
    assert (st.items, st.images, st.new, st.failed) == (2, 3, 3, 0)
    assert len(list((tmp_path / "2026-12-01").glob("*.jpg"))) == 2
    assert st.first_date == "2026-11-30" and st.last_date == "2026-12-01"

    # 다시 받으면 이미 있는 건 건너뛰고, 글도 두 번 쓰지 않음
    st2 = Downloader(s).download_feed(feed, tmp_path)
    assert (st2.new, st2.skipped) == (0, 3)
    txt = (tmp_path / "2026-12-01" / "2026-12-01-contents.txt").read_text(encoding="utf-8")
    assert txt.count("블록 놀이") == 1
    assert len(s.calls) == 3


def test_new_only_stops_after_old_items(tmp_path):
    s = FakeSession()
    old = [item(f"2026-10-{d:02d}", 1) for d in range(20, 10, -1)]
    Downloader(s).download_feed(old, tmp_path)
    s.calls.clear()

    seen = []

    def feed():
        for it in [item("2026-12-02", 2)] + old:
            seen.append(it["date_written"])
            yield it

    st = Downloader(s).download_feed(feed(), tmp_path, new_only=True)
    assert st.new == 2
    assert len(seen) == 1 + 3          # 새 항목 + 연달아 받은 3개에서 멈춤


def test_one_failure_does_not_stop_the_rest(tmp_path):
    s = FakeSession()
    feed = [{"date": "2026-12-03", "images": ["https://img.example/a.jpg", "https://img.example/broken.jpg"]}]
    st = Downloader(s).download_feed(feed, tmp_path)
    assert (st.new, st.failed) == (1, 1)
    assert not list(tmp_path.rglob("*.part"))


def test_cancel(tmp_path):
    ev = threading.Event()
    ev.set()
    with pytest.raises(Cancelled):
        Downloader(FakeSession()).download_feed([item("2026-12-01", 1)], tmp_path, cancel=ev)


def test_stop_from_progress_does_not_fetch_the_rest(tmp_path):
    """받는 중에 '멈추기'를 누르면(진행 알림에서 멈춤 신호) 남은 사진을 더 받지 않는다."""
    import time

    class Slow(FakeSession):
        def get(self, url, stream=True, timeout=30):
            time.sleep(0.02)
            return super().get(url, stream, timeout)

    class Stop(Exception):
        pass

    cancel = threading.Event()

    def progress(stage, done, total, s):
        if stage == "받기" and done >= 3:
            cancel.set()
            raise Stop()           # 실제 작업(jobs.report)처럼 진행 알림에서 멈춤

    s = Slow()
    with pytest.raises(Stop):
        Downloader(s, concurrency=2).download_feed([item("2026-12-01", 200)], tmp_path, progress=progress, cancel=cancel)
    assert len(s.calls) < 20       # 200장을 다 돌지 않음
