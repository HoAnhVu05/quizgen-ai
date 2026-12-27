# -*- coding: utf-8 -*-
"""Async discovery, semantic ranking, and HTTP execution mixin for OpenAPIToolBridge."""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple
from urllib.parse import quote

import httpx
from google.genai import types

from .openapi_bridge_constants import _DOMAIN_TO_SERVICES
from .openapi_bridge_schema import (
    OpenAPIToolSpec,
    _cosine,
    _humanize_http_error,
    _json_schema_to_genai_schema,
    _l2_normalize,
    _strip_accents,
    _tokenize_text,
)

logger = logging.getLogger("quizgen.ai.quanta_v3.openapi_bridge")


class _OpenAPIBridgeRuntimeMixin:
    async def discover_tools(self, force_refresh: bool = False) -> Dict[str, OpenAPIToolSpec]:
        """Quét `/openapi.json` từ các service đã cấu hình; cache theo TTL và chịu lỗi khi service offline."""
        if not force_refresh and self._is_cache_valid():
            return dict(self._tools)

        new_tools: Dict[str, OpenAPIToolSpec] = {}
        new_schemas: Dict[str, Dict[str, Any]] = {}

        async with httpx.AsyncClient(timeout=self.discovery_timeout) as client:
            for svc_name, base_url in self.service_urls.items():
                try:
                    resp = await client.get(f"{base_url}/openapi.json")
                    if resp.status_code != 200:
                        continue
                    doc = resp.json()
                    if isinstance(doc, dict):
                        new_schemas[svc_name] = doc
                        parsed = self.parse_openapi_document(svc_name, base_url, doc)
                        new_tools.update(parsed)
                except Exception as exc:
                    logger.debug("[OpenAPIBridge] Skip offline service %s (%s): %s", svc_name, base_url, exc)
                    continue

        self._tools = new_tools
        self._raw_schemas = new_schemas
        self._tool_embeddings = {}
        self._last_refresh_ts = time.monotonic()
        return dict(self._tools)

    async def _embed_texts(self, texts: List[str], mode: str = "query") -> Optional[List[List[float]]]:
        if not texts:
            return []
        if (time.monotonic() - self._embed_fail_ts) < 20.0:
            return None
        rag_url = (
            self.service_urls.get("rag")
            or os.getenv("RAG_SERVICE_URL", "http://rag-service:8003" if os.path.exists("/.dockerenv") else "http://127.0.0.1:8003")
        ).rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                resp = await client.post(f"{rag_url}/embed", json={"texts": texts, "mode": mode})
                if resp.status_code != 200:
                    self._embed_fail_ts = time.monotonic()
                    return None
                data = resp.json() or {}
                embs = data.get("embeddings") or []
                if isinstance(embs, list) and len(embs) == len(texts):
                    self._embed_fail_ts = 0.0
                    return embs
        except Exception as exc:
            logger.debug("[OpenAPIBridge] RAG /embed unavailable, fallback to lexical: %s", exc)
        self._embed_fail_ts = time.monotonic()
        return None

    DEFAULT_EMBED_MIN_SCORE = 0.45
    DEFAULT_LEX_MIN_SCORE = 0.15

    async def select_relevant_tools(
        self,
        query: str,
        top_k: int = 5,
        domains: Optional[List[str]] = None,
        min_score: Optional[float] = None,
    ) -> List[OpenAPIToolSpec]:
        """Chọn tối đa `top_k` OpenAPI tools đạt ngưỡng `min_score` bằng ONNX embedding (fallback token overlap)."""
        if not self._is_cache_valid():
            await self.discover_tools()
        all_specs = list(self._tools.values())
        if not all_specs:
            return []

        cap = max(1, int(top_k or 5))
        candidates = all_specs
        if domains and "general" not in domains and "general_admin" not in domains:
            allowed_svcs: Set[str] = set()
            for dom in domains:
                allowed_svcs.update(_DOMAIN_TO_SERVICES.get(dom, set()))
            if allowed_svcs:
                filtered = [s for s in all_specs if s.service_name in allowed_svcs]
                if filtered:
                    candidates = filtered

        clean_q = (query or "").strip()
        if not clean_q:
            return candidates[:cap]

        def _spec_doc_text(s: OpenAPIToolSpec) -> str:
            return f"{s.tool_name} {s.method} {s.path} {s.summary} {s.description}".strip()

        missing_specs = [s for s in candidates if s.tool_name not in self._tool_embeddings]
        if missing_specs:
            doc_texts = [_spec_doc_text(s) for s in missing_specs]
            doc_vecs = await self._embed_texts(doc_texts, mode="passage")
            if doc_vecs and len(doc_vecs) == len(missing_specs):
                for s, v in zip(missing_specs, doc_vecs):
                    self._tool_embeddings[s.tool_name] = _l2_normalize(v)

        if all(s.tool_name in self._tool_embeddings for s in candidates):
            q_vecs = await self._embed_texts([clean_q], mode="query")
            if q_vecs and len(q_vecs) == 1:
                q_vec = _l2_normalize(q_vecs[0])
                emb_thresh = self.DEFAULT_EMBED_MIN_SCORE if min_score is None else float(min_score)
                scored = [
                    (_cosine(q_vec, self._tool_embeddings[s.tool_name]), s)
                    for s in candidates
                ]
                scored = [item for item in scored if item[0] >= emb_thresh]
                scored.sort(key=lambda item: item[0], reverse=True)
                return [s for _score, s in scored[:cap]]

        # Lexical fallback khi rag-service ngoại tuyến
        q_tokens = _tokenize_text(clean_q)
        q_norm = _strip_accents(clean_q)
        lex_thresh = self.DEFAULT_LEX_MIN_SCORE if min_score is None else float(min_score)
        lex_scored: List[Tuple[float, OpenAPIToolSpec]] = []
        for s in candidates:
            doc_s = _spec_doc_text(s)
            d_tokens = _tokenize_text(doc_s)
            overlap = len(q_tokens & d_tokens) / max(1, len(q_tokens)) if q_tokens else 0.0
            d_norm = _strip_accents(doc_s)
            phrase_bonus = 0.35 if (q_norm and q_norm in d_norm) else 0.0
            total_score = overlap + phrase_bonus
            if total_score >= lex_thresh:
                lex_scored.append((total_score, s))
        lex_scored.sort(key=lambda item: item[0], reverse=True)
        return [s for _score, s in lex_scored[:cap]]

    def list_discovered_tools(self) -> List[Dict[str, Any]]:
        return [spec.to_metadata() for spec in self._tools.values()]

    def to_genai_declarations(
        self,
        specs: Optional[Iterable[OpenAPIToolSpec]] = None,
    ) -> List[types.FunctionDeclaration]:
        decls: List[types.FunctionDeclaration] = []
        target_specs = list(specs) if specs is not None else list(self._tools.values())
        for spec in target_specs:
            comps = (self._raw_schemas.get(spec.service_name) or {}).get("components") or {}
            props = {
                k: _json_schema_to_genai_schema(v, comps)
                for k, v in spec.properties.items()
            }
            params_schema = (
                types.Schema(
                    type=types.Type.OBJECT,
                    properties=props,
                    required=[r for r in spec.required if r in props],
                )
                if props
                else None
            )
            decls.append(
                types.FunctionDeclaration(
                    name=spec.tool_name,
                    description=(spec.description or spec.summary or f"Gọi {spec.method} {spec.path}")[:500],
                    parameters=params_schema,
                )
            )
        return decls

    async def execute_tool(
        self,
        tool_name: str,
        args: Optional[Dict[str, Any]],
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Thực thi 1 OpenAPI `quanta_tool` với header xác thực nội bộ và trả về kết quả chuẩn hóa."""
        if not self._is_cache_valid():
            await self.discover_tools()
        spec = self._tools.get(tool_name)
        if spec is None:
            return {"ok": False, "id": "", "items": [], "url": "", "error": f"OPENAPI_TOOL_NOT_FOUND:{tool_name}"}

        raw_args = dict(args or {})
        url_path = spec.path
        for p_name in spec.path_params:
            if p_name not in raw_args:
                return {"ok": False, "id": "", "items": [], "url": "", "error": f"MISSING_PATH_PARAM:{p_name}"}
            val = quote(str(raw_args.pop(p_name)), safe="")
            url_path = url_path.replace(f"{{{p_name}}}", val)

        query: Dict[str, Any] = {}
        for q_name in spec.query_params:
            if q_name in raw_args and raw_args[q_name] is not None:
                query[q_name] = raw_args.pop(q_name)

        ctx = context or {}
        headers: Dict[str, str] = {}
        gw_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
        if gw_secret:
            headers["X-Internal-Gateway-Secret"] = gw_secret
        auth_hdr = str(ctx.get("authorization") or ctx.get("_authHeader") or "").strip()
        if auth_hdr:
            headers["Authorization"] = auth_hdr
        uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
        if uid:
            headers["X-User-Id"] = uid
        uemail = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip()
        if uemail:
            headers["X-User-Email"] = uemail
        urole = str(ctx.get("role") or ctx.get("userRole") or "").strip()
        if urole:
            headers["X-User-Role"] = urole
        uname = str(ctx.get("userName") or ctx.get("user_name") or "").strip()
        if spec.has_body:
            if uemail:
                for ek in ("userEmail", "user_email"):
                    if ek in spec.properties and not str(raw_args.get(ek) or "").strip():
                        raw_args[ek] = uemail
            if uid:
                for ik in ("userId", "user_id"):
                    if ik in spec.properties and not str(raw_args.get(ik) or "").strip():
                        raw_args[ik] = uid
            if uname and "userName" in spec.properties and not str(raw_args.get("userName") or "").strip():
                raw_args["userName"] = uname

        full_url = f"{spec.base_url}{url_path}"
        try:
            async with httpx.AsyncClient(timeout=self.exec_timeout) as client:
                req_kwargs: Dict[str, Any] = {"headers": headers, "params": query or None}
                if spec.has_body or (spec.method in ("POST", "PUT", "PATCH") and raw_args):
                    req_kwargs["json"] = raw_args
                resp = await client.request(spec.method, full_url, **req_kwargs)
        except Exception as exc:
            return {
                "ok": False,
                "id": "",
                "items": [],
                "url": "",
                "error": f"SERVICE_UNAVAILABLE:{spec.service_name}:{exc}",
            }

        try:
            data = resp.json()
        except Exception:
            data = {"text": resp.text}

        if resp.status_code >= 400:
            detail = data.get("detail") if isinstance(data, dict) else str(data)
            err_code, friendly_hint = _humanize_http_error(resp.status_code, detail, spec)
            return {
                "ok": False,
                "status_code": resp.status_code,
                "id": "",
                "items": [],
                "url": "",
                "error": err_code,
                "hint": friendly_hint,
                "data": data,
            }

        items = data if isinstance(data, list) else (data.get("items") if isinstance(data, dict) and isinstance(data.get("items"), list) else [])
        item_id = str(data.get("id") or "") if isinstance(data, dict) else ""
        item_url = str(data.get("downloadUrl") or data.get("url") or "") if isinstance(data, dict) else ""
        return {
            "ok": True,
            "status_code": resp.status_code,
            "id": item_id,
            "items": items,
            "url": item_url,
            "error": "",
            "data": data,
        }
