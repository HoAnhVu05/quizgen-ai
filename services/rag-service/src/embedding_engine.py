# -*- coding: utf-8 -*-
"""
Hardware-Safe Multilingual ONNX Embedding Engine for QuizGen AI (`rag-service`):
- Primary: `Xenova/multilingual-e5-small` (`onnx/model_int8.onnx` ~113 MB + `tokenizer.json`), 384-dim L2-normalized.
  Supports 100 languages (Vietnamese, English, CJK, European...) and cross-lingual retrieval.
  Automatically applies required `"query: "` / `"passage: "` asymmetric prefixes.
- Fallback: `AcceleratedONNXMiniLM` (`all-MiniLM-L6-v2` 384-dim) if offline or disabled via env.
"""

from __future__ import annotations

import logging
import os
import threading
from functools import cached_property
from typing import Any, List, Sequence, Tuple

import numpy as np
from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2

logger = logging.getLogger("quizgen.rag.embedding")

E5_DEFAULT_REPO = os.getenv("RAG_E5_REPO", "Xenova/multilingual-e5-small")
E5_DEFAULT_ONNX = os.getenv("RAG_E5_ONNX_FILE", "onnx/model_int8.onnx")
E5_MODEL_DISPLAY_NAME = "intfloat/multilingual-e5-small-onnx-int8"


def _resolve_hf_cache_dir() -> str:
    env_dir = (os.getenv("HF_HOME") or os.getenv("RAG_MODEL_CACHE_DIR") or "").strip()
    if env_dir:
        return env_dir
    app_data = "/app/data"
    if os.path.isdir(app_data) and os.access(app_data, os.W_OK):
        return os.path.join(app_data, "hf_cache")
    return os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub")


class AcceleratedONNXMiniLM(ONNXMiniLM_L6_V2):
    """ONNX MiniLM fallback with safe CPU thread caps."""

    @cached_property
    def _session(self) -> Any:
        self._download_model_if_not_exists()
        so = self.ort.SessionOptions()
        so.log_severity_level = 3
        so.graph_optimization_level = self.ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        cpu_cores = os.cpu_count() or 4
        so.intra_op_num_threads = min(3, max(2, cpu_cores // 4))
        so.inter_op_num_threads = 1
        so.execution_mode = self.ort.ExecutionMode.ORT_SEQUENTIAL

        return self.ort.InferenceSession(
            os.path.join(self.DOWNLOAD_PATH, self.EXTRACTED_FOLDER_NAME, "model.onnx"),
            providers=self._preferred_providers,
            sess_options=so,
        )

    def encode_queries(self, texts: Sequence[str]) -> List[List[float]]:
        raw = self(list(texts))
        return [v.tolist() if hasattr(v, "tolist") else list(v) for v in raw]

    def encode_passages(self, texts: Sequence[str]) -> List[List[float]]:
        raw = self(list(texts))
        return [v.tolist() if hasattr(v, "tolist") else list(v) for v in raw]


class MultilingualE5SmallONNX:
    """
    Persistent ONNX INT8 `multilingual-e5-small` (384-dim, max 512 tokens, 100 languages).
    Uses hardware-safe ONNX Runtime thread limits and separate query/passage prefixes.
    """

    def __init__(
        self,
        repo_id: str = E5_DEFAULT_REPO,
        onnx_file: str = E5_DEFAULT_ONNX,
        max_length: int = 512,
    ) -> None:
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        cache_dir = _resolve_hf_cache_dir()
        os.makedirs(cache_dir, exist_ok=True)
        local_only = os.getenv("RAG_OFFLINE_ONLY", "").strip().lower() in ("1", "true", "yes")

        model_path = hf_hub_download(
            repo_id=repo_id,
            filename=onnx_file,
            cache_dir=cache_dir,
            local_files_only=local_only,
        )
        tok_path = hf_hub_download(
            repo_id=repo_id,
            filename="tokenizer.json",
            cache_dir=cache_dir,
            local_files_only=local_only,
        )

        so = ort.SessionOptions()
        so.log_severity_level = 3
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        so.enable_mem_pattern = False
        so.enable_cpu_mem_arena = False
        cpu_cores = os.cpu_count() or 4
        so.intra_op_num_threads = min(3, max(2, cpu_cores // 4))
        so.inter_op_num_threads = 1
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL

        self._session = ort.InferenceSession(
            model_path,
            providers=["CPUExecutionProvider"],
            sess_options=so,
        )
        self._input_names = {inp.name for inp in self._session.get_inputs()}
        self._tokenizer = Tokenizer.from_file(tok_path)
        self._tokenizer.enable_truncation(max_length=max_length)
        self._tokenizer.enable_padding()
        self._tok_lock = threading.Lock()
        self._infer_lock = threading.Lock()

    def _encode_prefixed(self, texts: Sequence[str], prefix: str, batch_size: int = 6) -> List[List[float]]:
        items = [str(t or "").strip() for t in texts]
        if not items:
            return []

        prefixed = [
            t if (t.startswith("query:") or t.startswith("passage:")) else f"{prefix}{t}"
            for t in items
        ]

        all_vecs: List[List[float]] = []
        for start in range(0, len(prefixed), batch_size):
            batch = prefixed[start : start + batch_size]
            with self._tok_lock:
                encs = self._tokenizer.encode_batch(batch)
            ids = np.array([e.ids for e in encs], dtype=np.int64)
            mask = np.array([e.attention_mask for e in encs], dtype=np.int64)

            feeds: dict[str, Any] = {}
            if "input_ids" in self._input_names:
                feeds["input_ids"] = ids
            if "attention_mask" in self._input_names:
                feeds["attention_mask"] = mask
            if "token_type_ids" in self._input_names:
                feeds["token_type_ids"] = np.zeros_like(ids, dtype=np.int64)

            with self._infer_lock:
                token_embs = self._session.run(None, feeds)[0]

            mask_exp = np.expand_dims(mask, -1).astype(np.float32)
            summed = (token_embs * mask_exp).sum(axis=1)
            counts = np.clip(mask_exp.sum(axis=1), 1e-9, None)
            pooled = summed / counts
            norms = np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)
            normalized = (pooled / norms).astype(np.float32)
            all_vecs.extend(normalized.tolist())
            del encs, ids, mask, feeds, token_embs, mask_exp, summed, counts, pooled, norms, normalized

        return all_vecs

    def encode_queries(self, texts: Sequence[str]) -> List[List[float]]:
        return self._encode_prefixed(texts, "query: ")

    def encode_passages(self, texts: Sequence[str]) -> List[List[float]]:
        return self._encode_prefixed(texts, "passage: ")

    def __call__(self, input: Sequence[str]) -> List[List[float]]:  # noqa: A002
        return self.encode_passages(input)


def create_embedding_engine() -> Tuple[Any, str]:
    """Initialize multilingual-e5-small ONNX INT8 if enabled/available, else fallback to MiniLM."""
    backend = (os.getenv("RAG_EMBEDDING_BACKEND") or "e5-small").strip().lower()
    if backend not in ("minilm", "all-minilm-l6-v2"):
        try:
            engine = MultilingualE5SmallONNX()
            _ = engine.encode_queries(["warmup query"])
            logger.info("[EmbeddingEngine] Initialized %s (384-dim, 100 languages).", E5_MODEL_DISPLAY_NAME)
            return engine, E5_MODEL_DISPLAY_NAME
        except Exception as e:
            logger.warning("[EmbeddingEngine] Could not load multilingual-e5-small (%s); falling back to MiniLM.", e)

    fallback = AcceleratedONNXMiniLM()
    _ = fallback(["warmup query"])
    logger.info("[EmbeddingEngine] Initialized fallback all-MiniLM-L6-v2 (384-dim).")
    return fallback, "all-MiniLM-L6-v2"
