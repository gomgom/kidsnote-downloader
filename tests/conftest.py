import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture
def data_home(tmp_path, monkeypatch):
    """데이터 폴더를 임시 폴더로 돌림 (진짜 data/ 는 건드리지 않음)."""
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setenv("KIDSNOTE_DATA", str(d))
    monkeypatch.delenv("KIDSNOTE_DEMO", raising=False)
    return d
