"""얼굴 모델 열기 — 그래픽카드가 안 되면 다음 장치, 마지막은 CPU."""

from pathlib import Path

import onnxruntime
import pytest

from kidsnote.face.models import _session

DML = ["DmlExecutionProvider", "CPUExecutionProvider"]


@pytest.mark.parametrize("broken, used", [(set(), 0), ({0}, 1), ({0, 1}, "cpu")])
def test_next_device_when_gpu_is_full(monkeypatch, broken, used):
    def fake(path, sess_options, providers, enable_fallback=1):
        if isinstance(providers[0], tuple):
            assert enable_fallback == 0
            dev = providers[0][1]["device_id"]
            if dev in broken:
                raise UnicodeDecodeError("utf-8", b"\xb8", 0, 1, "invalid start byte")
            return dev
        assert providers == ["CPUExecutionProvider"]
        return "cpu"

    monkeypatch.setattr(onnxruntime, "InferenceSession", fake)
    assert _session(Path("m.onnx"), DML) == used
