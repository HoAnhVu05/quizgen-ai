# -*- coding: utf-8 -*-
"""
Lightweight NSFW Image Scorer (ONNX Runtime CPU, 0 token API).

Hỗ trợ tự động cả 2 kiến trúc ONNX phổ biến mà không phụ thuộc Pillow/PyTorch trong `rag-service`:
1. NudeNet YOLOv8 (`320n.onnx`): shape `(1, 4 + num_classes, N)` — bắt chính xác vùng lộ nhạy cảm.
2. Classifier nhị phân kiểu ViT (`normal` vs `nsfw`): shape `(1, 2)` hoặc `(B, 2)`.

Mặc định model được lưu vào `/app/data/models/nudenet_320n.onnx` (hoặc `./data/models/...` khi chạy local),
giới hạn `intra_op_num_threads=1` để bảo vệ CPU trên server nhỏ.
"""

from __future__ import annotations

import base64
import logging
import os
import threading
import time
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]

try:
    import onnxruntime as ort
except ImportError:  # pragma: no cover
    ort = None  # type: ignore[assignment]

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]

logger = logging.getLogger("rag-service.nsfw_scorer")

_NUDENET_V3_LABELS: List[str] = [
    "FEMALE_GENITALIA_COVERED",
    "FACE_FEMALE",
    "BUTTOCKS_EXPOSED",
    "FEMALE_BREAST_EXPOSED",
    "FEMALE_GENITALIA_EXPOSED",
    "MALE_BREAST_EXPOSED",
    "ANUS_EXPOSED",
    "FEET_EXPOSED",
    "BELLY_COVERED",
    "FEET_COVERED",
    "ARMPITS_COVERED",
    "ARMPITS_EXPOSED",
    "FACE_MALE",
    "BELLY_EXPOSED",
    "MALE_GENITALIA_EXPOSED",
    "ANUS_COVERED",
    "FEMALE_BREAST_COVERED",
    "BUTTOCKS_COVERED",
]

_HIGH_RISK_EXPOSED_LABELS = {
    "BUTTOCKS_EXPOSED",
    "FEMALE_BREAST_EXPOSED",
    "FEMALE_GENITALIA_EXPOSED",
    "ANUS_EXPOSED",
    "MALE_GENITALIA_EXPOSED",
}

_DEFAULT_MODEL_URL = (
    "https://api.github.com/repos/notAI-tech/NudeNet/releases/assets/176831997"
)
_FALLBACK_RELEASE_API = "https://api.github.com/repos/notAI-tech/NudeNet/releases/tags/v3.4-weights"


def _resolve_model_path() -> Path:
    custom = os.getenv("NSFW_ONNX_MODEL_PATH", "").strip()
    if custom:
        return Path(custom)
    if os.path.exists("/app/data"):
        return Path("/app/data/models/nudenet_320n.onnx")
    return Path("./data/models/nudenet_320n.onnx")


class NsfwOnnxScorer:
    """Thread-safe lazy ONNX Runtime session for ultra-lightweight NSFW image pre-screening."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._infer_lock = threading.Lock()
        self._session: Any = None
        self._input_name: str = ""
        self._input_hw: Tuple[int, int] = (320, 320)
        self._is_nchw: bool = True
        self._labels: List[str] = list(_NUDENET_V3_LABELS)
        self._retry_after_ts: float = 0.0
        self._cooldown_sec: float = float(os.getenv("NSFW_ONNX_RETRY_COOLDOWN_SEC", "60.0"))
        self._available: bool = False

    def _ensure_model_file(self, model_path: Path) -> bool:
        if model_path.exists() and model_path.stat().st_size > 1_000_000:
            return True
        allow_dl = os.getenv("ENABLE_NSFW_ONNX_DOWNLOAD", "true").strip().lower() in ("1", "true", "yes")
        if not allow_dl or httpx is None:
            return False
        url = os.getenv("NSFW_ONNX_MODEL_URL", _DEFAULT_MODEL_URL).strip()
        if not url:
            return False
        tmp_path = model_path.with_suffix(".tmp")
        try:
            model_path.parent.mkdir(parents=True, exist_ok=True)
            dl_headers = {
                "User-Agent": "QuizGen-NSFW-Downloader/1.0",
                "Accept": "application/octet-stream",
            }
            with httpx.Client(timeout=45.0, follow_redirects=True) as client:
                resp = client.get(url, headers=dl_headers)
                if resp.status_code != 200 or len(resp.content) < 1_000_000 or resp.content[:8].lstrip().startswith((b"<", b"{")):
                    try:
                        rel_res = client.get(_FALLBACK_RELEASE_API, headers={"User-Agent": "QuizGen-NSFW-Downloader/1.0"})
                        if rel_res.status_code == 200:
                            assets = (rel_res.json() or {}).get("assets") or []
                            match_asset = next((a for a in assets if str(a.get("name") or "").endswith("320n.onnx")), None)
                            if match_asset and match_asset.get("url"):
                                resp = client.get(str(match_asset["url"]), headers=dl_headers)
                    except Exception:
                        pass
                if resp.status_code != 200 or len(resp.content) < 1_000_000 or resp.content[:8].lstrip().startswith((b"<", b"{")):
                    logger.warning("[NSFW-ONNX] Download failed HTTP %s from %s", resp.status_code, url)
                    return False
                tmp_path.write_bytes(resp.content)
            tmp_path.replace(model_path)
            logger.info("[NSFW-ONNX] Cached model to %s (%d bytes)", model_path, model_path.stat().st_size)
            return True
        except Exception as exc:
            logger.warning("[NSFW-ONNX] Model auto-download skipped: %s", exc)
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except Exception:
                pass
            return False

    def _init_session(self) -> bool:
        if self._session is not None:
            return True
        if ort is None or np is None:
            return False
        with self._lock:
            if self._session is not None:
                return True
            if time.monotonic() < self._retry_after_ts:
                return False
            model_path = _resolve_model_path()
            if not self._ensure_model_file(model_path):
                self._available = False
                self._retry_after_ts = time.monotonic() + self._cooldown_sec
                return False
            try:
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 1
                opts.inter_op_num_threads = 1
                opts.log_severity_level = 3
                sess = ort.InferenceSession(
                    str(model_path),
                    sess_options=opts,
                    providers=["CPUExecutionProvider"],
                )
                inp = sess.get_inputs()[0]
                shape = list(inp.shape or [])
                if len(shape) == 4:
                    if shape[1] in (1, 3):
                        self._is_nchw = True
                        h = int(shape[2]) if isinstance(shape[2], int) and shape[2] > 0 else 320
                        w = int(shape[3]) if isinstance(shape[3], int) and shape[3] > 0 else 320
                    else:
                        self._is_nchw = False
                        h = int(shape[1]) if isinstance(shape[1], int) and shape[1] > 0 else 320
                        w = int(shape[2]) if isinstance(shape[2], int) and shape[2] > 0 else 320
                    self._input_hw = (h, w)
                self._input_name = inp.name
                self._session = sess
                self._available = True
                self._retry_after_ts = 0.0
                logger.info("[NSFW-ONNX] Loaded %s input=%s size=%s", model_path.name, self._input_name, self._input_hw)
                return True
            except Exception as exc:
                logger.warning("[NSFW-ONNX] Failed creating ONNX session: %s", exc)
                self._session = None
                self._available = False
                self._retry_after_ts = time.monotonic() + self._cooldown_sec
                return False

    def _decode_rgb_tensor(self, rgb_b64_zlib: str, width: int, height: int) -> Optional[Any]:
        if np is None or not rgb_b64_zlib or not (1 <= width <= 2048) or not (1 <= height <= 2048):
            return None
        try:
            raw_compressed = base64.b64decode(rgb_b64_zlib)
            expected = width * height * 3
            max_len = min(12 * 1024 * 1024, expected + 64)
            decomp = zlib.decompressobj()
            raw = decomp.decompress(raw_compressed, max_len)
            if decomp.unconsumed_tail or len(raw) != expected:
                return None
            arr = np.frombuffer(raw, dtype=np.uint8).reshape((height, width, 3))
            th, tw = self._input_hw
            if (height, width) != (th, tw):
                # Nearest resize bằng NumPy thuần tránh phải cài Pillow trong rag-service
                y_idx = (np.arange(th) * (height / th)).astype(np.int32)
                x_idx = (np.arange(tw) * (width / tw)).astype(np.int32)
                arr = arr[y_idx[:, None], x_idx[None, :]]
            flt = arr.astype(np.float32) / 255.0
            if self._is_nchw:
                flt = np.transpose(flt, (2, 0, 1))
            return np.expand_dims(flt, axis=0)
        except Exception:
            return None

    def _score_single_output(self, out_arr: Any) -> Tuple[float, List[str]]:
        if np is None or out_arr is None:
            return 0.0, []
        arr = np.asarray(out_arr, dtype=np.float32)
        if arr.ndim == 3:
            # YOLOv8 ONNX output: (1, 4+C, N) or (1, N, 4+C)
            mat = arr[0]
            if mat.shape[0] < mat.shape[1] and mat.shape[0] <= 64:
                cls_scores = mat[4:, :]
            else:
                cls_scores = mat[:, 4:].T
            if cls_scores.shape[0] == 0:
                return 0.0, []
            max_per_cls = cls_scores.max(axis=1)
            best_score = 0.0
            hits: List[str] = []
            for idx, val in enumerate(max_per_cls.tolist()):
                label = self._labels[idx] if idx < len(self._labels) else f"CLS_{idx}"
                if label in _HIGH_RISK_EXPOSED_LABELS:
                    s_val = float(val)
                    if s_val > best_score:
                        best_score = s_val
                    if s_val >= 0.30:
                        hits.append(f"{label}:{s_val:.2f}")
            return round(min(1.0, max(0.0, best_score)), 4), hits

        if arr.ndim == 2 and arr.shape[-1] == 2:
            # Binary classifier logits/probs: [normal, nsfw]
            logits = arr[0]
            if float(logits.max()) > 1.0 or float(logits.min()) < 0.0:
                exp_v = np.exp(logits - logits.max())
                probs = exp_v / max(1e-9, float(exp_v.sum()))
            else:
                probs = logits
            nsfw_prob = float(probs[1])
            return round(min(1.0, max(0.0, nsfw_prob)), 4), ([f"NSFW_CLS:{nsfw_prob:.2f}"] if nsfw_prob >= 0.35 else [])

        return 0.0, []

    def score_batch(self, items: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not self._init_session():
            return {
                "engine": "unavailable",
                "scores": {},
                "labels": {},
            }
        sess = self._session
        input_name = self._input_name
        if sess is None or not input_name:
            return {
                "engine": "unavailable",
                "scores": {},
                "labels": {},
            }
        scores: Dict[str, float] = {}
        labels: Dict[str, List[str]] = {}
        for item in items:
            img_id = str(item.get("id") or "")
            if not img_id:
                continue
            try:
                w = int(item.get("w") or 0)
                h = int(item.get("h") or 0)
            except (TypeError, ValueError):
                scores[img_id] = 0.0
                continue
            tensor = self._decode_rgb_tensor(
                str(item.get("rgb_b64_zlib") or item.get("rgbB64Zlib") or ""),
                w,
                h,
            )
            if tensor is None:
                scores[img_id] = 0.0
                continue
            try:
                with self._infer_lock:
                    outs = sess.run(None, {input_name: tensor})
                sc, dets = self._score_single_output(outs[0] if outs else None)
                scores[img_id] = sc
                if dets:
                    labels[img_id] = dets
            except Exception as exc:
                logger.warning("[NSFW-ONNX] Inference warning for %s: %s", img_id, exc)
                scores[img_id] = 0.0
        return {
            "engine": "nudenet_onnx",
            "scores": scores,
            "labels": labels,
        }


nsfw_scorer = NsfwOnnxScorer()
