# -*- coding: utf-8 -*-
"""Quanta v3.0 — FastAPI OpenAPI Tool Bridge (facade)."""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from google.genai import types  # noqa: F401

from .openapi_bridge_constants import (
    ATOMIC_HANDLED_ROUTES,
    _DOMAIN_TO_SERVICES,
    _default_service_urls,
)
from .openapi_bridge_exec import _OpenAPIBridgeRuntimeMixin
from .openapi_bridge_schema import (
    OpenAPIToolSpec,
    _canonical_path_for_dedup,
    _cosine,
    _has_unsafe_body_schema,
    _humanize_http_error,
    _is_atomic_handled_route,
    _json_schema_to_genai_schema,
    _l2_normalize,
    _path_preference_score,
    _resolve_schema_ref,
    _strip_accents,
    _tokenize_text,
)

logger = logging.getLogger("quizgen.ai.quanta_v3.openapi_bridge")


class OpenAPIToolBridge(_OpenAPIBridgeRuntimeMixin):
    """Adapter quét OpenAPI của FastAPI microservices và thực thi các endpoint gắn tag `quanta_tool`."""

    def __init__(
        self,
        service_urls: Optional[Dict[str, str]] = None,
        ttl_seconds: float = 300.0,
        discovery_timeout: float = 2.0,
        exec_timeout: float = 10.0,
    ) -> None:
        self.service_urls: Dict[str, str] = dict(service_urls) if service_urls is not None else _default_service_urls()
        self.ttl_seconds = float(ttl_seconds)
        self.discovery_timeout = float(discovery_timeout)
        self.exec_timeout = float(exec_timeout)
        self._tools: Dict[str, OpenAPIToolSpec] = {}
        self._raw_schemas: Dict[str, Dict[str, Any]] = {}
        self._tool_embeddings: Dict[str, List[float]] = {}
        self._last_refresh_ts: float = 0.0
        self._embed_fail_ts: float = 0.0

    def _is_cache_valid(self) -> bool:
        return self._last_refresh_ts > 0.0 and (time.monotonic() - self._last_refresh_ts) < self.ttl_seconds

    def get_tool_spec(self, tool_name: str) -> Optional[OpenAPIToolSpec]:
        return self._tools.get((tool_name or "").strip())

    def parse_openapi_document(
        self,
        service_name: str,
        base_url: str,
        openapi_doc: Dict[str, Any],
    ) -> Dict[str, OpenAPIToolSpec]:
        """Trích xuất toàn bộ operations có tag `quanta_tool` từ 1 JSON OpenAPI và khử trùng lặp đường dẫn kép."""
        discovered: Dict[str, OpenAPIToolSpec] = {}
        if not isinstance(openapi_doc, dict):
            return discovered
        paths = openapi_doc.get("paths") or {}
        components = openapi_doc.get("components") or {}
        if not isinstance(paths, dict):
            return discovered

        seen_canonical: Dict[Tuple[Any, ...], str] = {}
        seen_signature: Dict[Tuple[Any, ...], str] = {}

        for raw_path, path_item in paths.items():
            if not isinstance(path_item, dict):
                continue
            path_level_params = path_item.get("parameters") if isinstance(path_item.get("parameters"), list) else []
            for method_name, op in path_item.items():
                method_u = str(method_name).upper()
                if method_u not in ("GET", "POST", "PUT", "PATCH", "DELETE") or not isinstance(op, dict):
                    continue
                tags = [str(t).strip().lower() for t in (op.get("tags") or [])]
                if "quanta_tool" not in tags:
                    continue

                canon_path = _canonical_path_for_dedup(service_name, str(raw_path))
                if _is_atomic_handled_route(service_name, method_u, str(raw_path), canon_path):
                    continue

                op_id = str(op.get("operationId") or f"{method_u.lower()}_{raw_path}").strip()
                safe_op_id = "".join(ch if (ch.isalnum() or ch in ("_", "-", ".")) else "_" for ch in op_id).strip("_")
                tool_name = f"api.{service_name}.{safe_op_id}"[:63]

                path_params: List[str] = []
                query_params: List[str] = []
                properties: Dict[str, Dict[str, Any]] = {}
                required: List[str] = []

                all_params = list(path_level_params) + list(op.get("parameters") or [])
                for p in all_params:
                    if not isinstance(p, dict):
                        continue
                    pname = str(p.get("name") or "").strip()
                    pin = str(p.get("in") or "query").strip().lower()
                    if not pname or pin in ("header", "cookie"):
                        continue
                    p_schema = _resolve_schema_ref(p.get("schema") or {"type": "string"}, components)
                    if p.get("description") and not p_schema.get("description"):
                        p_schema = {**p_schema, "description": p["description"]}
                    properties[pname] = p_schema
                    if pin == "path":
                        path_params.append(pname)
                        if pname not in required:
                            required.append(pname)
                    elif pin == "query":
                        query_params.append(pname)
                        if p.get("required") and pname not in required:
                            required.append(pname)

                has_body = False
                req_body = op.get("requestBody")
                if isinstance(req_body, dict):
                    content = req_body.get("content") or {}
                    json_ct = content.get("application/json") if isinstance(content, dict) else None
                    if isinstance(json_ct, dict) and isinstance(json_ct.get("schema"), dict):
                        has_body = True
                        if _has_unsafe_body_schema(json_ct["schema"], components):
                            continue
                        body_schema = _resolve_schema_ref(json_ct["schema"], components)
                        candidate_bodies: List[Dict[str, Any]] = []
                        if isinstance(body_schema.get("properties"), dict):
                            candidate_bodies.append(body_schema)
                        elif isinstance(body_schema.get("anyOf"), list):
                            for branch in body_schema["anyOf"]:
                                resolved_br = _resolve_schema_ref(branch, components)
                                if isinstance(resolved_br.get("properties"), dict):
                                    candidate_bodies.append(resolved_br)
                                elif resolved_br.get("type") == "array" and isinstance(resolved_br.get("items"), dict):
                                    item_br = _resolve_schema_ref(resolved_br["items"], components)
                                    if isinstance(item_br.get("properties"), dict):
                                        candidate_bodies.append(item_br)
                        for cb in candidate_bodies:
                            for bk, bv in (cb.get("properties") or {}).items():
                                if isinstance(bv, dict) and str(bk) not in properties:
                                    properties[str(bk)] = _resolve_schema_ref(bv, components)
                            for req_k in cb.get("required") or []:
                                if str(req_k) not in required:
                                    required.append(str(req_k))

                summary_str = str(op.get("summary") or "").strip()
                desc_str = str(op.get("description") or summary_str).strip()
                spec = OpenAPIToolSpec(
                    tool_name=tool_name,
                    service_name=service_name,
                    base_url=base_url.rstrip("/"),
                    method=method_u,
                    path=str(raw_path),
                    summary=summary_str,
                    description=desc_str,
                    path_params=path_params,
                    query_params=query_params,
                    properties=properties,
                    required=required,
                    has_body=has_body,
                )

                # Khử trùng lặp dual-path (ví dụ `/documents/{id}` vs `/{id}`, `/profile` vs `/auth/profile`, `/progress/{id}` vs `/documents/{id}/progress`)
                canon_key = (method_u, canon_path)
                path_nouns = frozenset(
                    seg.lower() for seg in canon_path.split("/") if seg and not seg.startswith("{")
                )
                sig_key = (
                    (
                        method_u,
                        path_nouns,
                        summary_str.lower(),
                        tuple(sorted(properties.keys())),
                        tuple(sorted(path_params)),
                    )
                    if summary_str
                    else None
                )
                dup_name = seen_canonical.get(canon_key) or (seen_signature.get(sig_key) if sig_key else None)
                if dup_name and dup_name in discovered:
                    prev_spec = discovered[dup_name]
                    if _path_preference_score(spec.path) < _path_preference_score(prev_spec.path):
                        discovered.pop(dup_name, None)
                    else:
                        continue

                discovered[tool_name] = spec
                seen_canonical[canon_key] = tool_name
                if sig_key is not None:
                    seen_signature[sig_key] = tool_name
        return discovered




_DEFAULT_BRIDGE: Optional[OpenAPIToolBridge] = None


def get_openapi_bridge() -> OpenAPIToolBridge:
    global _DEFAULT_BRIDGE
    if _DEFAULT_BRIDGE is None:
        _DEFAULT_BRIDGE = OpenAPIToolBridge()
    return _DEFAULT_BRIDGE
