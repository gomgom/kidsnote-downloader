"""촬영일 채우기 — 그림은 가짜로 만들어 시험."""

import os
import struct
from datetime import datetime

import cv2
import numpy as np

from kidsnote.source.dates import add_taken, fill_folder, item_when, parse_when, read_taken, stamp
from kidsnote.source.download import Downloader


def jpeg() -> bytes:
    img = np.zeros((24, 32, 3), np.uint8)
    img[:, :16] = (40, 120, 200)
    return cv2.imencode(".jpg", img)[1].tobytes()


def with_exif(data: bytes, *, original: str = "") -> bytes:
    """제조사(8바이트라 바깥 위치를 가리킴)·방향, 원하면 촬영일까지 든 EXIF 를 넣은 JPEG (little-endian)."""
    e = "<"
    make = b"samsung\x00"
    n0 = 3 if original else 2
    ifd0_at = 8
    after0 = ifd0_at + 2 + 12 * n0 + 4
    make_at = after0
    sub_at = make_at + len(make)
    ent0 = [struct.pack(e + "HHII", 0x010F, 2, len(make), make_at),
            struct.pack(e + "HHI", 0x0112, 3, 1) + struct.pack(e + "HH", 6, 0)]
    tail = make
    if original:
        ent0.append(struct.pack(e + "HHII", 0x8769, 4, 1, sub_at))
        val_at = sub_at + 2 + 12 + 4
        tail += struct.pack(e + "H", 1) + struct.pack(e + "HHII", 36867, 2, 20, val_at) + struct.pack(e + "I", 0)
        tail += original.encode() + b"\x00"
    tiff = b"II*\x00" + struct.pack(e + "I", ifd0_at) + struct.pack(e + "H", n0) + b"".join(ent0) + struct.pack(e + "I", 0) + tail
    body = b"Exif\x00\x00" + tiff
    return data[:2] + b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body + data[2:]


def pixels(data: bytes):
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


WHEN = datetime(2026, 4, 17, 12, 0, 0)


def test_adds_date_to_photo_without_exif_and_keeps_picture(tmp_path):
    raw = jpeg()
    new = add_taken(raw, WHEN)
    p = tmp_path / "a.jpg"
    p.write_bytes(new)
    assert read_taken(p) == WHEN
    assert np.array_equal(pixels(new), pixels(raw))


def test_keeps_existing_exif_fields_when_adding_date(tmp_path):
    raw = with_exif(jpeg())
    p = tmp_path / "b.jpg"
    p.write_bytes(raw)
    assert read_taken(p) is None
    assert stamp(p, WHEN) == "filled"
    data = p.read_bytes()
    assert read_taken(p) == WHEN
    assert b"samsung\x00" in data
    assert np.array_equal(pixels(data), pixels(raw))
    assert abs(p.stat().st_mtime - WHEN.timestamp()) < 2
    # 두 번 해도 그대로
    assert stamp(p, datetime(2020, 1, 1)) == "had"
    assert p.read_bytes() == data


def test_never_touches_a_real_taken_date(tmp_path):
    raw = with_exif(jpeg(), original="2026:04:15 09:30:00")
    p = tmp_path / "c.jpg"
    p.write_bytes(raw)
    assert stamp(p, WHEN) == "had"
    assert p.read_bytes() == raw
    assert abs(p.stat().st_mtime - datetime(2026, 4, 15, 9, 30).timestamp()) < 2


def test_hard_link_in_export_folder_sees_the_date(tmp_path):
    p = tmp_path / "d.jpg"
    p.write_bytes(jpeg())
    link = tmp_path / "link.jpg"
    os.link(p, link)
    stamp(p, WHEN)
    assert read_taken(link) == WHEN


def test_reads_time_from_kidsnote_fields():
    assert parse_when("2026-04-17") == (WHEN, False)
    assert parse_when("2026-04-17T01:02:03Z") == (datetime(2026, 4, 17, 10, 2, 3), True)
    assert parse_when("2026-04-17T10:02:03.123456+09:00") == (datetime(2026, 4, 17, 10, 2, 3), True)
    item = {"date_written": "2026-04-17", "created": "2026-04-17T08:15:00+09:00"}
    assert item_when(item, "2026-04-17", ("date_written", "created")) == datetime(2026, 4, 17, 8, 15)
    # 시간이 다른 날을 가리키면(늦게 올린 글) 쓰지 않고 그날 정오
    late = {"date_written": "2026-04-17", "created": "2026-04-19T08:15:00+09:00"}
    assert item_when(late, "2026-04-17", ("date_written", "created")) == WHEN
    # 앨범: UTC 날짜로 만든 폴더라도 시각은 한국 시각 그대로
    album = {"created": "2026-04-17T23:10:00.123456Z"}
    assert item_when(album, "2026-04-17", ("date_written", "created")) == datetime(2026, 4, 18, 8, 10)


def test_fill_folder_uses_folder_date(tmp_path):
    day = tmp_path / "albums" / "2026-04-17"
    day.mkdir(parents=True)
    (day / "x.jpg").write_bytes(jpeg())
    (day / "y.jpg").write_bytes(with_exif(jpeg(), original="2026:04:16 18:00:00"))
    (day / "2026-04-17-contents.txt").write_text("글", encoding="utf-8")
    assert fill_folder(tmp_path) == {"filled": 1, "had": 1, "other": 0}
    assert read_taken(day / "x.jpg").date() == WHEN.date()


class JpegSession:
    def get(self, url, stream=True, timeout=30):
        body = jpeg()

        class R:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def raise_for_status(self):
                pass

            def iter_content(self, chunk_size):
                yield body
        return R()


def test_download_fills_new_photos_with_item_time(tmp_path):
    feed = [{"date_written": "2026-04-17", "created": "2026-04-17T15:40:00+09:00",
             "attached_images": [{"original": f"https://img.example/{k}.jpg"} for k in range(2)]}]
    Downloader(JpegSession()).download_feed(feed, tmp_path)
    got = sorted(read_taken(p) for p in (tmp_path / "2026-04-17").glob("*.jpg"))
    assert got == [datetime(2026, 4, 17, 15, 40, 0), datetime(2026, 4, 17, 15, 40, 1)]
