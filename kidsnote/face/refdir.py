"""(선택) 기준 얼굴 사진 폴더 — 예전 방식에서 쓰던 우리 아이 얼굴 사진 모음.

폴더 안 사진마다 가장 큰 얼굴 하나의 특징값을 씁니다. negative/ 아래 사진은
'다른 사람'으로 씁니다. 결과는 캐시에 저장해 폴더가 바뀔 때만 다시 계산합니다.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .index import IMAGE_EXTS


def embed_reference_dir(ref_dir: Path, cache: Path) -> tuple[np.ndarray, list[str]]:
    ref_dir = Path(ref_dir)
    files = sorted(p for p in ref_dir.rglob("*") if p.suffix.lower() in IMAGE_EXTS) if ref_dir.exists() else []
    sig = [f"{p.relative_to(ref_dir).as_posix()}|{p.stat().st_mtime_ns}" for p in files]
    if cache.exists():
        with np.load(cache) as z:
            meta = json.loads(bytes(z["meta"]).decode("utf-8"))
            if meta.get("sig") == sig and meta.get("model") == "g100":
                return z["emb"], meta["kinds"]
    if not files:
        return np.zeros((0, 512), np.float32), []

    from .models import Detector, Embedder, imread, model_dir, providers

    prov = providers()
    det = Detector(model_dir() / "scrfd_10g_bnkps.onnx", prov, size=640, thresh=0.4)
    rec = Embedder(model_dir() / "glintr100.onnx", prov)
    embs, kinds = [], []
    for p in files:
        img = imread(p)
        if img is None:
            continue
        b, k = det.detect(img)
        if not len(b):
            continue
        j = int(np.argmax((b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])))
        embs.append(rec.embed(img, k[j:j + 1])[0])
        kinds.append("neg" if "negative" in p.relative_to(ref_dir).parts else "pos")
    emb = np.asarray(embs, dtype=np.float32).reshape(-1, 512)
    meta = {"sig": sig, "model": "g100", "kinds": kinds}
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, emb=emb,
                        meta=np.frombuffer(json.dumps(meta, ensure_ascii=False).encode("utf-8"), dtype=np.uint8))
    return emb, kinds
