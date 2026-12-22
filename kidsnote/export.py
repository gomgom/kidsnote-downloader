"""분류 결과를 폴더로 저장.

    <저장 위치>/<아이 이름>/우리 아이/2026-04-20_75847ffa_img.jpg
    <저장 위치>/<아이 이름>/확인 필요/…

같은 드라이브면 하드링크(디스크를 더 쓰지 않음, 지워도 원본은 남음), 아니면 복사.
원본 사진은 건드리지 않습니다. 이 기능이 만든 파일만 목록(.kidsnote-export.json)에
적어 두고, 다시 저장할 때 분류가 바뀐 파일만 빼거나 더합니다. 사용자가 그 폴더에
직접 넣은 파일은 지우지 않습니다.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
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
        name = f"{idx.dates[i]}_{src.name}"
        if idx.kinds[i] == "reports":
            name = f"{idx.dates[i]}_알림장_{src.name}"
        want[f"{FOLDERS[label]}/{name}"] = src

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
