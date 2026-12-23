"""분류 결과를 폴더로 저장.

    <저장 위치>/<아이 이름>/우리 아이/2026-04-20_75847ffa_img.jpg
    <저장 위치>/<아이 이름>/확인 필요/…

같은 드라이브면 하드링크(디스크를 더 쓰지 않음, 지워도 원본은 남음), 아니면 복사.
원본 사진은 건드리지 않습니다. 이 기능이 만든 파일만 목록(.kidsnote-export.json)에
적어 두고, 다시 저장할 때 분류가 바뀐 파일만 빼거나 더합니다. 사용자가 그 폴더에
직접 넣은 파일은 지우지 않습니다.

새로 받은 사진만 따로 저장하면(export_new) 받은 날짜·시간 폴더가 생깁니다. 이 폴더는
그때 모습 그대로 두고, 다시 저장할 때 건드리지 않습니다.
    <저장 위치>/<아이 이름>/2026-12-23 14-30/우리 아이/…
"""

from __future__ import annotations

import json
import os
import shutil
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from .library import ChildData
from .settings import Settings, safe_name

FOLDERS = {"has_child": "우리 아이", "uncertain": "확인 필요"}
MANIFEST = ".kidsnote-export.json"


def target_dir(settings: Settings, cd: ChildData) -> Path:
    return settings.export_root() / safe_name(cd.prof.name)


def _place(src: Path, dst: Path) -> str:
    try:
        os.link(src, dst)
        return "link"
    except OSError:
        shutil.copy2(src, dst)
        return "copy"


def _name(idx, i: int) -> str:
    tag = "알림장_" if idx.kinds[i] == "reports" else ""
    return f"{idx.dates[i]}_{tag}{Path(idx.files[i]).name}"


def _up_to_date(dst: Path, src: Path) -> bool:
    try:
        return dst.exists() and (os.path.samefile(dst, src) or dst.stat().st_size == src.stat().st_size)
    except OSError:
        return False


def export(settings: Settings, cd: ChildData, *, include_reports: bool = True,
           include_uncertain: bool = True,
           progress: Optional[Callable[[int, int], None]] = None,
           cancel: Optional[threading.Event] = None) -> dict:
    idx = cd.idx
    c = cd.classify(settings)
    out = target_dir(settings, cd)
    out.mkdir(parents=True, exist_ok=True)
    man_path = out / MANIFEST
    old = json.loads(man_path.read_text(encoding="utf-8")) if man_path.exists() else {"files": []}
    old_set = set(old.get("files", []))

    want: dict[str, Path] = {}
    for i, rel in enumerate(idx.files):
        label = c.pred[i]
        if label not in FOLDERS or (label == "uncertain" and not include_uncertain):
            continue
        if idx.kinds[i] == "reports" and not include_reports:
            continue
        src = cd.root / rel
        want[f"{FOLDERS[label]}/{_name(idx, i)}"] = src

    removed = 0
    for rel in sorted(old_set - set(want)):
        p = out / rel
        if p.exists():
            p.unlink()
            removed += 1
    for sub in FOLDERS.values():
        (out / sub).mkdir(exist_ok=True)

    added = linked = copied = 0
    todo = [(k, v) for k, v in want.items() if not _up_to_date(out / k, v)]
    for n, (rel, src) in enumerate(todo, 1):
        if cancel is not None and cancel.is_set():
            break
        (out / rel).unlink(missing_ok=True)   # 복사본이 원본과 달라졌으면(촬영일 채움 등) 새로 놓음
        how = _place(src, out / rel)
        added += 1
        linked += how == "link"
        copied += how == "copy"
        if progress:
            progress(n, len(todo))
    done = sorted(k for k in want if (out / k).exists())
    man_path.write_text(json.dumps({"files": done}, ensure_ascii=False, indent=0), encoding="utf-8")
    counts = {name: sum(1 for k in done if k.startswith(name + "/")) for name in FOLDERS.values()}
    return {"dir": str(out), "added": added, "removed": removed, "linked": linked, "copied": copied,
            "counts": counts}


def export_new(settings: Settings, cd: ChildData, rels: list[str], when: datetime) -> dict:
    """새로 받은 사진 중 우리 아이·확인 필요 사진만 받은 날짜·시간 폴더에. 담을 게 없으면 폴더를 만들지 않음."""
    idx = cd.idx
    pred = cd.classify(settings).pred
    new = set(rels)
    out = target_dir(settings, cd) / when.strftime("%Y-%m-%d %H-%M")
    counts = {name: 0 for name in FOLDERS.values()}
    photos = 0
    for i, rel in enumerate(idx.files):
        if rel not in new:
            continue
        photos += 1
        if pred[i] not in FOLDERS:
            continue
        sub = FOLDERS[pred[i]]
        src, dst = cd.root / rel, out / sub / _name(idx, i)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not _up_to_date(dst, src):
            dst.unlink(missing_ok=True)
            _place(src, dst)
        counts[sub] += 1
    return {"dir": str(out) if any(counts.values()) else "", "photos": photos, "counts": counts}
