"""키즈노트 알림장·앨범을 날짜별 폴더로 내려받기.

원작(isnow890/kids_note_downloader)의 규칙을 잇습니다.
  - 날짜별 폴더 (<날짜>/…), 본문 글은 <날짜>-contents.txt
  - 이미 받은 파일은 건너뜀 (몇 번이고 다시 실행해도 안전)
  - 파일 이름 앞에 주소의 짧은 해시를 붙여 이름 충돌을 막음

화면에서 진행률을 보여 주고 멈출 수 있게 콜백과 취소 신호를 받습니다.
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable, Iterator, Optional
from urllib.parse import urlparse

import requests

from .dates import item_when, stamp

DATE_FIELDS = ("date_written", "created", "modified", "date", "uploaded")
IMAGE_FIELDS = ("attached_images", "images", "attached_image")
VIDEO_FIELDS = ("attached_video", "video", "attached_videos")
TEXT_FIELDS = ("content", "text", "memo", "title")

# '새 것만' 받을 때: 이미 다 받아 둔 항목이 연달아 이만큼 나오면 그 뒤(더 옛날)는 보지 않음
NEW_ONLY_STOP_AFTER = 3


class Cancelled(InterruptedError):
    pass


@dataclass
class DownloadStats:
    items: int = 0
    images: int = 0
    videos: int = 0
    new: int = 0
    skipped: int = 0
    failed: int = 0
    first_date: str = ""
    last_date: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


Progress = Callable[[str, int, int, DownloadStats], None]  # (단계, 한 것, 전체, 통계)


class Downloader:
    def __init__(self, session: requests.Session, *, concurrency: int = 3, timeout: int = 30) -> None:
        self.session = session
        self.concurrency = max(1, concurrency)
        self.timeout = timeout
        self.new_files: list[Path] = []     # 이번에 새로 받은 파일 (멈추거나 끊겨도 그때까지 받은 것)

    def download_feed(
        self,
        items: Iterable[dict],
        out_dir: Path,
        *,
        new_only: bool = False,
        progress: Optional[Progress] = None,
        cancel: Optional[threading.Event] = None,
    ) -> DownloadStats:
        stats = DownloadStats()
        out_dir.mkdir(parents=True, exist_ok=True)
        jobs: list[tuple[str, Path]] = []
        when_of: dict[Path, datetime] = {}
        streak = 0
        for item in items:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            stats.items += 1
            date = _pick_date(item)
            stats.first_date = min(stats.first_date or date, date)
            stats.last_date = max(stats.last_date, date)
            day_dir = out_dir / date
            images = [(u, day_dir / _filename_for(u)) for u in _iter_media_urls(item, IMAGE_FIELDS)]
            videos = [(u, day_dir / _filename_for(u)) for u in _iter_media_urls(item, VIDEO_FIELDS)]
            stats.images += len(images)
            stats.videos += len(videos)
            # 촬영일이 없는 사진은 이 글의 날짜·시간으로 채움. 같은 글 사진끼리는 1초씩 띄워 순서를 지킴
            base = item_when(item, date, DATE_FIELDS)
            for k, (_, d) in enumerate(images + videos):
                when_of[d] = base + timedelta(seconds=k)
            todo = [(u, d) for u, d in images + videos if not _have(d)]
            stats.skipped += len(images) + len(videos) - len(todo)
            for _, d in images + videos:
                if _have(d):
                    stamp(d, when_of[d])
            day_dir.mkdir(parents=True, exist_ok=True)
            _save_text(item, day_dir, date)
            jobs += todo
            if progress:
                progress("목록", stats.items, 0, stats)
            if new_only:
                streak = streak + 1 if (images or videos) and not todo else 0
                if streak >= NEW_ONLY_STOP_AFTER:
                    break

        done = 0
        total = len(jobs)
        if progress:
            progress("받기", 0, total, stats)
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            futures = [pool.submit(self._download_one, url, dest, cancel, when_of.get(dest)) for url, dest in jobs]
            try:
                for fut in as_completed(futures):
                    try:
                        fut.result()
                        stats.new += 1
                    except Cancelled:
                        raise
                    except Exception:  # noqa: BLE001 - 한 장 실패는 기록하고 계속
                        stats.failed += 1
                    done += 1
                    if progress:
                        progress("받기", done, total, stats)   # 멈추기를 누르면 여기서도 멈춤 신호가 남
            except BaseException:
                # 멈출 때는 아직 시작 안 한 사진을 모두 빼서, 남은 사진을 다 돌고 나서야 멈추지 않게
                for f in futures:
                    f.cancel()
                raise
        return stats

    def _download_one(self, url: str, dest: Path, cancel: Optional[threading.Event],
                      when: Optional[datetime] = None) -> None:
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        tmp = dest.with_suffix(dest.suffix + ".part")
        with self.session.get(url, stream=True, timeout=self.timeout) as resp:
            resp.raise_for_status()
            with open(tmp, "wb") as fh:
                for chunk in resp.iter_content(chunk_size=1 << 16):
                    if cancel is not None and cancel.is_set():
                        fh.close()
                        tmp.unlink(missing_ok=True)
                        raise Cancelled()
                    if chunk:
                        fh.write(chunk)
        os.replace(tmp, dest)
        self.new_files.append(dest)
        if when is not None:
            stamp(dest, when)


# ---------- 도움 함수 ----------

def _have(dest: Path) -> bool:
    return dest.exists() and dest.stat().st_size > 0


def _pick_date(item: dict) -> str:
    for f in DATE_FIELDS:
        val = item.get(f)
        if val:
            m = re.match(r"(\d{4}-\d{2}-\d{2})", str(val))
            return m.group(1) if m else (_sanitize(str(val))[:10] or "unknown")
    return "unknown_date"


def _iter_media_urls(item: dict, fields: tuple[str, ...]) -> Iterator[str]:
    for f in fields:
        val = item.get(f)
        if not val:
            continue
        for entry in val if isinstance(val, list) else [val]:
            url = _best_url(entry)
            if url:
                yield url


def _best_url(entry) -> Optional[str]:
    """이미지·영상 항목에서 가장 큰 화질의 주소."""
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        for key in ("original", "high", "source_url", "url", "large", "medium"):
            if entry.get(key):
                return entry[key]
    return None


def _filename_for(url: str) -> str:
    base = _sanitize(os.path.basename(urlparse(url).path) or "file")
    if "." not in base:
        base += ".jpg"
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    return f"{digest}_{base}"


def _save_text(item: dict, day_dir: Path, date: str) -> None:
    """본문 글을 날짜 파일에 덧붙임. 이미 들어 있는 글은 다시 쓰지 않음."""
    for f in TEXT_FIELDS:
        text = item.get(f)
        if not text:
            continue
        text = str(text).strip()
        path = day_dir / f"{date}-contents.txt"
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        if text not in old:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(text + "\n\n")
        return


_SANITIZE_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _sanitize(name: str) -> str:
    return _SANITIZE_RE.sub("_", name).strip()
