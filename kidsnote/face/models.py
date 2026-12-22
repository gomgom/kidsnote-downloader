"""얼굴 찾기·얼굴 특징 모델.

InsightFace 의 antelopev2 묶음에서 두 파일만 씁니다.
    scrfd_10g_bnkps.onnx  얼굴 찾기 (SCRFD-10GF, 눈·코·입 위치 5점 포함)
    glintr100.onnx        얼굴 특징값 (ArcFace R100, 512차원)

insightface 파이썬 패키지는 쓰지 않습니다. 그 패키지는 설치할 때 CPU 판
onnxruntime 을 함께 깔아 GPU 판(onnxruntime-directml)과 충돌하기 때문입니다.
여기 있는 추론·정렬 코드는 insightface(MIT)의 scrfd.py, arcface_onnx.py,
face_align.py 를 필요한 만큼만 옮긴 것이고, 결과가 같도록 맞췄습니다.

모델 라이선스: InsightFace 가 배포하는 학습된 모델은 비상업 연구 용도로만
쓸 수 있습니다. 앱은 처음 실행 때 이 조건을 보여 주고 동의를 받은 뒤 받습니다.
"""

from __future__ import annotations

import hashlib
import shutil
import threading
import zipfile
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from ..settings import data_dir

MODEL_URL = "https://github.com/deepinsight/insightface/releases/download/v0.7/antelopev2.zip"
MODEL_ZIP_SHA256 = "8e182f14fc6e80b3bfa375b33eb6cff7ee05d8ef7633e738d1c89021dcf0c5c5"
MODEL_FILES = {
    "scrfd_10g_bnkps.onnx": "5838f7fe053675b1c7a08b633df49e7af5495cee0493c7dcf6697200b85b5b91",
    "glintr100.onnx": "4ab1d6435d639628a6f3e5008dd4f929edf4c4124b1a7169e1048f9fef534cdf",
}
MODEL_ZIP_BYTES = 360_662_982


def model_dir() -> Path:
    return data_dir() / "models" / "antelopev2"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def models_ready() -> bool:
    d = model_dir()
    return all((d / name).exists() for name in MODEL_FILES)


def _adopt_insightface_cache() -> bool:
    """예전에 insightface 로 받아 둔 모델이 있으면 복사해서 다시 받지 않음."""
    cache = Path("~/.insightface/models/antelopev2").expanduser()
    found = {}
    for name, digest in MODEL_FILES.items():
        hits = sorted(cache.rglob(name)) if cache.exists() else []
        if not hits or _sha256(hits[0]) != digest:
            return False
        found[name] = hits[0]
    d = model_dir()
    d.mkdir(parents=True, exist_ok=True)
    for name, src in found.items():
        shutil.copy2(src, d / name)
    return True


def ensure_models(
    progress: Optional[Callable[[int, int], None]] = None,
    cancel: Optional[threading.Event] = None,
) -> Path:
    """모델이 없으면 받습니다(약 360MB, 한 번만). 받은 파일은 SHA256 으로 확인."""
    import requests

    d = model_dir()
    if models_ready():
        return d
    if _adopt_insightface_cache():
        return d
    d.mkdir(parents=True, exist_ok=True)
    zpath = d.parent / "antelopev2.zip.part"
    with requests.get(MODEL_URL, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("Content-Length") or MODEL_ZIP_BYTES)
        got = 0
        h = hashlib.sha256()
        with open(zpath, "wb") as fh:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                if cancel is not None and cancel.is_set():
                    fh.close()
                    zpath.unlink(missing_ok=True)
                    raise InterruptedError("취소됨")
                fh.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if progress:
                    progress(got, total)
    if h.hexdigest() != MODEL_ZIP_SHA256:
        zpath.unlink(missing_ok=True)
        raise ValueError("받은 모델 파일이 원래 파일과 다릅니다. 다시 시도해 주세요.")
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            name = Path(info.filename).name
            if name in MODEL_FILES:
                with z.open(info) as src, open(d / name, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    zpath.unlink(missing_ok=True)
    for name, digest in MODEL_FILES.items():
        if _sha256(d / name) != digest:
            raise ValueError(f"{name} 확인 실패")
    return d


def providers() -> list[str]:
    import onnxruntime

    avail = onnxruntime.get_available_providers()
    for p in ("CUDAExecutionProvider", "DmlExecutionProvider"):
        if p in avail:
            return [p, "CPUExecutionProvider"]
    return ["CPUExecutionProvider"]


def _session(path: Path, prov: list[str]):
    import onnxruntime

    so = onnxruntime.SessionOptions()
    so.log_severity_level = 3
    # 그래픽카드 메모리가 모자라면 여는 데 실패함 → 다음 그래픽카드(내장 등) → CPU 순으로 넘어감.
    # onnxruntime 의 자동 대체는 끔: 한글 Windows 에선 깨진 오류를 찍고 바로 CPU 로 가 버림
    tries = [[(prov[0], {"device_id": i}), *prov[1:]] for i in range(2)] if prov[0] == "DmlExecutionProvider" else []
    for t in tries:
        try:
            return onnxruntime.InferenceSession(str(path), sess_options=so, providers=t, enable_fallback=0)
        except Exception:  # noqa: BLE001 - 메모리 부족·없는 장치 등 종류가 제각각(문구 디코드 오류 포함)
            continue
    return onnxruntime.InferenceSession(str(path), sess_options=so, providers=prov[-1:] if tries else prov)


# ---------- 얼굴 찾기 (SCRFD) ----------

class Detector:
    """SCRFD-10GF. insightface SCRFD.detect(img, input_size) 와 같은 결과."""

    def __init__(self, path: Path, prov: list[str], *, size: int = 1280, thresh: float = 0.5, nms: float = 0.4):
        # DirectML 은 이 모델을 640 이외 크기로 돌리면 Reshape 오류가 납니다
        # (onnxruntime-directml 1.24 에서 확인). 그때는 얼굴 찾기만 CPU 로 돌립니다.
        if prov[0] == "DmlExecutionProvider" and size != 640:
            prov = ["CPUExecutionProvider"]
        self.session = _session(path, prov)
        self.input_name = self.session.get_inputs()[0].name
        self.output_names = [o.name for o in self.session.get_outputs()]
        n = len(self.output_names)
        if n not in (9, 15):
            raise ValueError("눈·코·입 위치를 내는 SCRFD 모델이 아닙니다")
        self.fmc = 3 if n == 9 else 5
        self.strides = [8, 16, 32] if n == 9 else [8, 16, 32, 64, 128]
        self.num_anchors = 2 if n == 9 else 1
        self.size = (size, size)
        self.thresh = thresh
        self.nms_thresh = nms
        self._centers: dict = {}

    def _forward(self, img: np.ndarray):
        import cv2

        input_size = tuple(img.shape[0:2][::-1])
        blob = cv2.dnn.blobFromImage(img, 1.0 / 128.0, input_size, (127.5, 127.5, 127.5), swapRB=True)
        outs = self.session.run(self.output_names, {self.input_name: blob})
        h_in, w_in = blob.shape[2], blob.shape[3]
        scores_l, bboxes_l, kps_l = [], [], []
        for i, stride in enumerate(self.strides):
            scores = outs[i]
            bbox = outs[i + self.fmc] * stride
            kps = outs[i + self.fmc * 2] * stride
            h, w = h_in // stride, w_in // stride
            key = (h, w, stride)
            centers = self._centers.get(key)
            if centers is None:
                centers = np.stack(np.mgrid[:h, :w][::-1], axis=-1).astype(np.float32)
                centers = (centers * stride).reshape((-1, 2))
                if self.num_anchors > 1:
                    centers = np.stack([centers] * self.num_anchors, axis=1).reshape((-1, 2))
                if len(self._centers) < 100:
                    self._centers[key] = centers
            pos = np.where(scores >= self.thresh)[0]
            x1 = centers[:, 0] - bbox[:, 0]
            y1 = centers[:, 1] - bbox[:, 1]
            x2 = centers[:, 0] + bbox[:, 2]
            y2 = centers[:, 1] + bbox[:, 3]
            boxes = np.stack([x1, y1, x2, y2], axis=-1)
            pts = []
            for k in range(0, kps.shape[1], 2):
                pts.append(centers[:, k % 2] + kps[:, k])
                pts.append(centers[:, k % 2 + 1] + kps[:, k + 1])
            kp = np.stack(pts, axis=-1).reshape((-1, 5, 2))
            scores_l.append(scores[pos])
            bboxes_l.append(boxes[pos])
            kps_l.append(kp[pos])
        return scores_l, bboxes_l, kps_l

    def detect(self, img: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(n,5) [x1,y1,x2,y2,신뢰도], (n,5,2) 눈·코·입."""
        import cv2

        W, H = self.size
        im_ratio = float(img.shape[0]) / img.shape[1]
        if im_ratio > float(H) / W:
            new_h = H
            new_w = int(new_h / im_ratio)
        else:
            new_w = W
            new_h = int(new_w * im_ratio)
        scale = float(new_h) / img.shape[0]
        canvas = np.zeros((H, W, 3), dtype=np.uint8)
        canvas[:new_h, :new_w, :] = cv2.resize(img, (new_w, new_h))
        scores_l, bboxes_l, kps_l = self._forward(canvas)
        if sum(s.size for s in scores_l) == 0:
            return np.empty((0, 5), np.float32), np.empty((0, 5, 2), np.float32)
        scores = np.vstack(scores_l)
        order = scores.ravel().argsort()[::-1]
        boxes = np.vstack(bboxes_l) / scale
        kps = np.vstack(kps_l) / scale
        pre = np.hstack((boxes, scores)).astype(np.float32, copy=False)[order]
        kps = kps[order]
        # (insightface 1.0 은 여러 크기 결과를 합치며 한 번 더 정렬)
        order2 = pre[:, 4].argsort()[::-1]
        pre, kps = pre[order2], kps[order2]
        keep = self._nms(pre)
        return pre[keep], kps[keep].astype(np.float32)

    def _nms(self, dets: np.ndarray) -> list[int]:
        x1, y1, x2, y2, sc = dets[:, 0], dets[:, 1], dets[:, 2], dets[:, 3], dets[:, 4]
        areas = (x2 - x1 + 1) * (y2 - y1 + 1)
        order = sc.argsort()[::-1]
        keep = []
        while order.size > 0:
            i = order[0]
            keep.append(int(i))
            xx1 = np.maximum(x1[i], x1[order[1:]])
            yy1 = np.maximum(y1[i], y1[order[1:]])
            xx2 = np.minimum(x2[i], x2[order[1:]])
            yy2 = np.minimum(y2[i], y2[order[1:]])
            inter = np.maximum(0.0, xx2 - xx1 + 1) * np.maximum(0.0, yy2 - yy1 + 1)
            ovr = inter / (areas[i] + areas[order[1:]] - inter)
            order = order[np.where(ovr <= self.nms_thresh)[0] + 1]
        return keep


# ---------- 얼굴 정렬 + 특징값 (ArcFace) ----------

ARCFACE_DST = np.array(
    [[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]],
    dtype=np.float32,
)


def _umeyama(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """닮음 변환 추정 (scikit-image SimilarityTransform.estimate 와 같은 계산)."""
    src = src.astype(np.float64)
    dst = dst.astype(np.float64)
    num, dim = src.shape
    src_mean, dst_mean = src.mean(axis=0), dst.mean(axis=0)
    src_d, dst_d = src - src_mean, dst - dst_mean
    A = dst_d.T @ src_d / num
    d = np.ones((dim,), dtype=np.float64)
    if np.linalg.det(A) < 0:
        d[dim - 1] = -1
    T = np.eye(dim + 1, dtype=np.float64)
    U, S, V = np.linalg.svd(A)
    rank = np.linalg.matrix_rank(A)
    if rank == 0:
        return np.nan * T
    if rank == dim - 1:
        if np.linalg.det(U) * np.linalg.det(V) > 0:
            T[:dim, :dim] = U @ V
        else:
            s = d[dim - 1]
            d[dim - 1] = -1
            T[:dim, :dim] = U @ np.diag(d) @ V
            d[dim - 1] = s
    else:
        T[:dim, :dim] = U @ np.diag(d) @ V
    scale = 1.0 / src_d.var(axis=0).sum() * (S @ d)
    T[:dim, dim] = dst_mean - scale * (T[:dim, :dim] @ src_mean.T)
    T[:dim, :dim] *= scale
    return T


def norm_crop(img: np.ndarray, kps: np.ndarray, size: int = 112) -> np.ndarray:
    import cv2

    M = _umeyama(kps, ARCFACE_DST * (size / 112.0))[0:2, :]
    return cv2.warpAffine(img, M, (size, size), borderValue=0.0)


class Embedder:
    """glintr100. 원본과 좌우 반전의 특징값 합을 정규화해 씁니다."""

    def __init__(self, path: Path, prov: list[str]):
        self.session = _session(path, prov)
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name

    def _feat(self, crop: np.ndarray) -> np.ndarray:
        import cv2

        blob = cv2.dnn.blobFromImages([crop], 1.0 / 127.5, (112, 112), (127.5, 127.5, 127.5), swapRB=True)
        return self.session.run([self.output_name], {self.input_name: blob})[0][0]

    def embed(self, img: np.ndarray, kps: np.ndarray) -> np.ndarray:
        """(n,5,2) -> (n,512). DirectML 은 한 번에 한 장만 돌아가서 한 장씩."""
        import cv2

        out = []
        for k in kps:
            c = norm_crop(img, k)
            out.append(self._feat(c) + self._feat(cv2.flip(c, 1)))
        f = np.vstack(out) if out else np.zeros((0, 512), np.float32)
        f /= np.linalg.norm(f, axis=1, keepdims=True) + 1e-9
        return f.astype(np.float32)


def load_models(det_size: int = 1280) -> tuple[Detector, Embedder, str]:
    d = model_dir()
    prov = providers()
    det = Detector(d / "scrfd_10g_bnkps.onnx", prov, size=det_size)
    emb = Embedder(d / "glintr100.onnx", prov)
    return det, emb, prov[0]


def imread(path: Path):
    """한글 경로도 읽히게 바이트로 읽어 디코드."""
    import cv2

    data = np.fromfile(str(path), dtype=np.uint8)
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)
