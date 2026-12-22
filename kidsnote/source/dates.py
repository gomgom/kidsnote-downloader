"""받은 사진에 촬영일이 없으면 알림장·앨범 날짜로 채우기.

키즈노트 사진 가운데 일부(우리 집 앨범은 5장에 1장꼴)는 처음부터 촬영일(EXIF)이 없습니다.
그런 사진을 구글 포토 같은 곳에 올리면 '올린 날'로 들어가 버려서, 비어 있을 때만
알림장·앨범 날짜를 촬영일로 넣습니다.

  - 이미 촬영일이 있는 사진은 건드리지 않습니다(그 날짜가 가장 정확).
  - 그림 데이터는 그대로 두고 EXIF 머리 부분만 덧붙입니다. 원래 EXIF 내용도 그대로 남습니다.
  - 파일은 제자리에서 고쳐 씁니다. '폴더로 저장'이 만든 하드링크도 같이 바뀝니다.
  - 파일 수정 날짜도 촬영일로 맞춥니다(탐색기 날짜순 정렬용).
"""

from __future__ import annotations

import os
import re
import struct
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional

KST = timezone(timedelta(hours=9))
NOON = (12, 0, 0)      # 시간을 모를 때 넣는 시각

_TAG_EXIF_IFD = 0x8769
_TAG_ORIGINAL = 36867       # DateTimeOriginal
_TAG_DIGITIZED = 36868      # DateTimeDigitized
_TAG_OFFSET_ORIGINAL = 0x9011   # OffsetTimeOriginal
_ASCII, _LONG = 2, 4
_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?)?\s*(Z|[+-]\d{2}:?\d{2})?$")
_FOLDER_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


# ---------- 키즈노트 항목의 날짜·시간 ----------

def parse_when(value) -> Optional[tuple[datetime, bool]]:
    """'2026-04-17', '2026-04-17T10:29:32.1+09:00' 같은 값 → (한국 시각, 시간이 있었나)."""
    m = _DATE_RE.match(str(value or "").strip())
    if not m:
        return None
    y, mo, d, hh, mm, ss, tz = m.groups()
    if hh is None:
        return datetime(int(y), int(mo), int(d), *NOON), False
    t = datetime(int(y), int(mo), int(d), int(hh), int(mm), int(ss or 0))
    if tz:
        off = timezone.utc if tz == "Z" else timezone(
            (1 if tz[0] == "+" else -1) * timedelta(hours=int(tz[1:3]), minutes=int(tz[-2:])))
        t = t.replace(tzinfo=off).astimezone(KST).replace(tzinfo=None)
    return t, True


def item_when(item: dict, date: str, fields: Iterable[str]) -> datetime:
    """폴더 날짜(date)와 같은 날인 칸 가운데 시간이 있는 것을 쓰고, 없으면 그날 정오."""
    present = [f for f in fields if item.get(f)]
    for f in present:
        got = parse_when(item[f])
        # 앨범은 폴더 날짜가 created(UTC)에서 나와 한국 시각으론 다음 날일 수 있음 → 그 칸의 시각이 맞음
        if got and got[1] and (f == present[0] or got[0].strftime("%Y-%m-%d") == date):
            return got[0]
    folder = folder_when(date)
    return folder or datetime(1970, 1, 1, *NOON)


def folder_when(name: str) -> Optional[datetime]:
    m = _FOLDER_RE.match(name)
    return datetime(int(m[1]), int(m[2]), int(m[3]), *NOON) if m else None


# ---------- JPEG EXIF ----------

def _segments(data: bytes):
    """JPEG 머리 부분의 (표식, 시작, 끝) — 그림 데이터(SOS) 앞까지만."""
    if data[:2] != b"\xff\xd8":
        return None
    out, i = [], 2
    while i + 4 <= len(data) and data[i] == 0xFF:
        marker = data[i + 1]
        if marker in (0xD9, 0xDA):
            break
        (ln,) = struct.unpack(">H", data[i + 2:i + 4])
        out.append((marker, i, i + 2 + ln))
        i += 2 + ln
    return out


def _find_exif(data: bytes, segs):
    for marker, a, b in segs:
        if marker == 0xE1 and data[a + 4:a + 10] == b"Exif\x00\x00":
            return a, b
    return None


def _read_ifd(t: bytes, e: str, off: int):
    (n,) = struct.unpack(e + "H", t[off:off + 2])
    entries = [t[off + 2 + 12 * k: off + 14 + 12 * k] for k in range(n)]
    (nxt,) = struct.unpack(e + "I", t[off + 2 + 12 * n: off + 6 + 12 * n])
    return entries, nxt


def _tag(entry: bytes, e: str) -> int:
    return struct.unpack(e + "H", entry[:2])[0]


def _ascii(entry: bytes, e: str, t: bytes) -> str:
    _, typ, cnt = struct.unpack(e + "HHI", entry[:8])
    raw = entry[8:8 + cnt] if cnt <= 4 else t[struct.unpack(e + "I", entry[8:12])[0]:][:cnt]
    return raw.rstrip(b"\x00").decode("ascii", "replace") if typ == _ASCII else ""


def read_taken(path: Path) -> Optional[datetime]:
    """사진의 촬영일(EXIF DateTimeOriginal). 없거나 JPEG 가 아니면 None."""
    try:
        with open(path, "rb") as f:
            head = f.read(1 << 17)
        segs = _segments(head)
        found = segs and _find_exif(head, segs)
        if not found:
            return None
        t = head[found[0] + 10:found[1]]
        e = "<" if t[:2] == b"II" else ">"
        (first,) = struct.unpack(e + "I", t[4:8])
        ifd0, _ = _read_ifd(t, e, first)
        ptr = next((x for x in ifd0 if _tag(x, e) == _TAG_EXIF_IFD), None)
        if ptr is None:
            return None
        sub, _ = _read_ifd(t, e, struct.unpack(e + "I", ptr[8:12])[0])
        ent = next((x for x in sub if _tag(x, e) == _TAG_ORIGINAL), None)
        if ent is None:
            return None
        return datetime.strptime(_ascii(ent, e, t)[:19], "%Y:%m:%d %H:%M:%S")
    except (OSError, ValueError, struct.error):
        return None


def _entry(e: str, tag: int, typ: int, count: int, value: bytes) -> bytes:
    return struct.pack(e + "HHI", tag, typ, count) + value


def _with_dates(tiff: bytes, when: datetime) -> bytes:
    """원래 TIFF 는 그대로 두고 뒤에 새 IFD0·Exif IFD 를 덧붙여 촬영일을 넣음.
    원래 값들이 가리키는 위치(제조사 정보·썸네일 등)가 하나도 움직이지 않아 안전함."""
    e = "<" if tiff[:2] == b"II" else ">"
    (first,) = struct.unpack(e + "I", tiff[4:8])
    ifd0, nxt0 = _read_ifd(tiff, e, first)
    ptr = next((x for x in ifd0 if _tag(x, e) == _TAG_EXIF_IFD), None)
    sub = _read_ifd(tiff, e, struct.unpack(e + "I", ptr[8:12])[0])[0] if ptr else []
    has_digitized = any(_tag(x, e) == _TAG_DIGITIZED for x in sub)
    keep = [x for x in sub if _tag(x, e) not in (_TAG_ORIGINAL, _TAG_OFFSET_ORIGINAL)]

    out = bytearray(tiff)
    if len(out) % 2:
        out += b"\x00"
    stamp = when.strftime("%Y:%m:%d %H:%M:%S").encode() + b"\x00"   # 20바이트
    stamp_at = len(out)
    out += stamp
    offset = b"+09:00\x00\x00"                                         # 7바이트 + 짝수 맞춤
    offset_at = len(out)
    out += offset

    new = [_entry(e, _TAG_ORIGINAL, _ASCII, 20, struct.pack(e + "I", stamp_at)),
           _entry(e, _TAG_OFFSET_ORIGINAL, _ASCII, 7, struct.pack(e + "I", offset_at))]
    if not has_digitized:
        new.append(_entry(e, _TAG_DIGITIZED, _ASCII, 20, struct.pack(e + "I", stamp_at)))
    sub_entries = sorted(keep + new, key=lambda x: _tag(x, e))
    sub_at = len(out)
    out += struct.pack(e + "H", len(sub_entries)) + b"".join(sub_entries) + struct.pack(e + "I", 0)

    ptr_entry = _entry(e, _TAG_EXIF_IFD, _LONG, 1, struct.pack(e + "I", sub_at))
    ifd0_entries = sorted([x for x in ifd0 if _tag(x, e) != _TAG_EXIF_IFD] + [ptr_entry], key=lambda x: _tag(x, e))
    ifd0_at = len(out)
    out += struct.pack(e + "H", len(ifd0_entries)) + b"".join(ifd0_entries) + struct.pack(e + "I", nxt0)
    out[4:8] = struct.pack(e + "I", ifd0_at)
    return bytes(out)


def _new_tiff(when: datetime) -> bytes:
    head = b"MM\x00\x2a" + struct.pack(">I", 8)
    return _with_dates(head + struct.pack(">H", 0) + struct.pack(">I", 0), when)


def add_taken(data: bytes, when: datetime) -> Optional[bytes]:
    """촬영일이 없는 JPEG 바이트에 촬영일을 넣은 새 바이트. 넣을 수 없으면 None."""
    segs = _segments(data)
    if segs is None:
        return None
    found = _find_exif(data, segs)
    if found:
        a, b = found
        tiff = _with_dates(data[a + 10:b], when)
        start, end = a, b
    else:
        tiff = _new_tiff(when)
        # JFIF(APP0)가 맨 앞에 있으면 그 뒤에, 아니면 SOI 바로 뒤에
        start = end = segs[0][2] if segs and segs[0][0] == 0xE0 else 2
    body = b"Exif\x00\x00" + tiff
    if len(body) + 2 > 0xFFFF:
        return None
    return data[:start] + b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body + data[end:]


def _set_mtime(path: Path, when: datetime) -> None:
    ts = when.timestamp()
    st = path.stat()
    if abs(st.st_mtime - ts) > 1:
        os.utime(path, (st.st_atime, ts))


def stamp(path: Path, when: datetime) -> str:
    """촬영일이 없으면 넣고, 파일 날짜를 촬영일에 맞춤.
    돌려주는 값: 'filled'(넣음) / 'had'(원래 있음) / 'other'(JPEG 아님·넣지 못함, 파일 날짜만)."""
    try:
        taken = read_taken(path) if path.suffix.lower() in (".jpg", ".jpeg") else None
        if taken is not None:
            _set_mtime(path, taken)
            return "had"
        result = "other"
        if path.suffix.lower() in (".jpg", ".jpeg"):
            data = path.read_bytes()
            new = add_taken(data, when)
            if new is not None:
                with open(path, "r+b") as f:     # 제자리에 써서 하드링크도 같이 바뀌게
                    f.write(new)
                    f.truncate()
                result = "filled"
        _set_mtime(path, when)
        return result
    except (OSError, ValueError, struct.error):
        return "other"


def fill_folder(root: Path) -> dict:
    """이미 받아 둔 사진 전체를 날짜 폴더 이름(그날 정오)으로 채움. 같은 시각으로 겹치지 않게 1초씩 띄움."""
    counts = {"filled": 0, "had": 0, "other": 0}
    for day in sorted(p for p in Path(root).rglob("*") if p.is_dir()):
        base = folder_when(day.name)
        if base is None:
            continue
        files = sorted(p for p in day.iterdir() if p.is_file() and not p.name.endswith((".txt", ".part")))
        for k, p in enumerate(files):
            counts[stamp(p, base + timedelta(seconds=k))] += 1
    return counts


if __name__ == "__main__":
    import sys

    for arg in sys.argv[1:]:
        print(arg, fill_folder(Path(arg)))
