# -*- coding: utf-8 -*-
"""Schema conversion, deduplication & error humanization helpers for OpenAPI Bridge."""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from google.genai import types

from .openapi_bridge_constants import ATOMIC_HANDLED_ROUTES

def _is_atomic_handled_route(service_name: str, method_u: str, raw_path: str, canon_path: str) -> bool:
    routes = ATOMIC_HANDLED_ROUTES.get((service_name or "").strip().lower())
    if not routes:
        return False
    norm_raw = "/" + (raw_path or "").strip().lstrip("/")
    if len(norm_raw) > 1:
        norm_raw = norm_raw.rstrip("/")
    return (method_u, norm_raw) in routes or (method_u, canon_path) in routes


def _has_unsafe_body_schema(
    schema: Any,
    components: Dict[str, Any],
    depth: int = 0,
    visited: Optional[Set[str]] = None,
) -> bool:
    """Chặn body dạng mảng gốc hoặc object lồng nhau >1 cấp / mảng chứa object (ngăn 422)."""
    if not isinstance(schema, dict):
        return False
    if isinstance(schema.get("$ref"), str) and schema["$ref"].startswith("#/components/schemas/"):
        ref_name = schema["$ref"].split("/")[-1]
        seen = set(visited or set())
        if ref_name in seen:
            return False
        seen.add(ref_name)
        target = (components.get("schemas") or {}).get(ref_name)
        return _has_unsafe_body_schema(target, components, depth=depth, visited=seen) if isinstance(target, dict) else False

    resolved = _resolve_schema_ref(schema, components)
    if isinstance(resolved.get("anyOf"), list):
        branches = [b for b in resolved["anyOf"] if isinstance(b, dict) and b.get("type") != "null"]
        return any(_has_unsafe_body_schema(b, components, depth=depth, visited=visited) for b in branches)

    ptype = str(resolved.get("type") or "").lower()
    if ptype == "array":
        if depth == 0:
            return True
        items = _resolve_schema_ref(resolved.get("items") or {}, components)
        if isinstance(items.get("anyOf"), list):
            items_branches = [b for b in items["anyOf"] if isinstance(b, dict) and b.get("type") != "null"]
            if any(
                str(_resolve_schema_ref(b, components).get("type") or "").lower() in ("object", "array")
                or isinstance(_resolve_schema_ref(b, components).get("properties"), dict)
                for b in items_branches
            ):
                return True
        itype = str(items.get("type") or "").lower()
        if itype in ("object", "array") or isinstance(items.get("properties"), dict):
            return True
        return False

    if ptype == "object" or isinstance(resolved.get("properties"), dict):
        if depth >= 2:
            return True
        props = resolved.get("properties")
        if isinstance(props, dict):
            for pv in props.values():
                if isinstance(pv, dict) and _has_unsafe_body_schema(pv, components, depth=depth + 1, visited=visited):
                    return True
    return False


def _strip_accents(s: str) -> str:
    nfd = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d").strip()


def _tokenize_text(s: str) -> Set[str]:
    cleaned = re.sub(r"[^a-z0-9]+", " ", _strip_accents(s))
    return {t for t in cleaned.split() if len(t) >= 2}


def _l2_normalize(vec: Sequence[float]) -> List[float]:
    norm = math.sqrt(sum(float(x) * float(x) for x in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [float(x) / norm for x in vec]


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(float(x) * float(y) for x, y in zip(a, b))


def _humanize_http_error(
    status_code: int,
    detail: Any,
    spec: Optional["OpenAPIToolSpec"] = None,
) -> Tuple[str, str]:
    """Chuẩn hóa lỗi HTTP 4xx/5xx từ microservice thành mã gọn + gợi ý tiếng Việt sạch (không lộ dict Pydantic thô)."""
    action_lbl = (spec.summary or spec.path) if spec else "dịch vụ hệ thống"
    if isinstance(detail, list):
        fields: List[str] = []
        for item in detail:
            if not isinstance(item, dict):
                continue
            loc = item.get("loc")
            if isinstance(loc, (list, tuple)) and loc:
                leaf = str(loc[-1]).strip()
                if leaf and leaf not in ("body", "query", "path") and leaf not in fields:
                    fields.append(leaf)
        field_tag = ",".join(fields[:4]) or "payload"
        err_code = f"HTTP_{status_code}:VALIDATION_ERROR:{field_tag}"
        field_vi = f" (thiếu hoặc sai trường: {', '.join(fields[:4])})" if fields else ""
        hint = (
            f"Yêu cầu gửi tới '{action_lbl}' chưa đủ hoặc chưa đúng thông tin cần thiết{field_vi}. "
            "Thầy/Cô vui lòng bổ sung rõ chi tiết hoặc kiểm tra lại thao tác tương ứng ạ."
        )
        return err_code, hint

    if isinstance(detail, dict):
        msg_raw = str(detail.get("message") or detail.get("error") or detail.get("detail") or "").strip()
    else:
        msg_raw = str(detail or "").strip()
    compact_detail = re.sub(r"\s+", " ", msg_raw)[:140]
    err_code = f"HTTP_{status_code}:{compact_detail}" if compact_detail else f"HTTP_{status_code}"
    if status_code == 404:
        hint = f"Không tìm thấy dữ liệu hoặc chức năng phù hợp cho '{action_lbl}'."
    elif status_code in (401, 403):
        hint = "Tài khoản chưa có quyền thực hiện thao tác này hoặc phiên đăng nhập cần làm mới."
    elif status_code == 422 or status_code == 400:
        hint = (
            f"Dữ liệu đầu vào cho '{action_lbl}' chưa đầy đủ hoặc chưa đúng định dạng. "
            "Thầy/Cô vui lòng cung cấp thêm thông tin cụ thể ạ."
        )
    else:
        hint = f"Dịch vụ xử lý '{action_lbl}' tạm thời gặp trục trặc (mã {status_code}). Thầy/Cô vui lòng thử lại sau ít phút ạ."
    return err_code, hint


def _canonical_path_for_dedup(service_name: str, raw_path: str) -> str:
    path = "/" + (raw_path or "").strip().lstrip("/")
    if len(path) > 1:
        path = path.rstrip("/")
    prefixes = {
        service_name.lower(),
        f"{service_name.lower()}s",
        "auth",
        "documents",
        "exams",
        "payments",
        "support",
        "rag",
    }
    parts = [p for p in path.split("/") if p]
    if parts and parts[0].lower() in prefixes:
        rest = "/".join(parts[1:])
        return f"/{rest}" if rest else "/"
    return path


def _path_preference_score(path: str) -> Tuple[int, int, int]:
    """Điểm ưu tiên (thấp hơn = tốt hơn) khi loại bỏ đường dẫn trùng handler."""
    p = (path or "/").strip()
    is_root = 1 if p == "/" else 0
    starts_with_param = 1 if p.startswith("/{") else 0
    return (is_root + starts_with_param, len(p.split("/")), len(p))


@dataclass
class OpenAPIToolSpec:
    """Đặc tả 1 tool được phát hiện tự động từ FastAPI OpenAPI schema."""

    tool_name: str
    service_name: str
    base_url: str
    method: str
    path: str
    summary: str = ""
    description: str = ""
    path_params: List[str] = field(default_factory=list)
    query_params: List[str] = field(default_factory=list)
    properties: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    required: List[str] = field(default_factory=list)
    has_body: bool = False

    def to_metadata(self) -> Dict[str, Any]:
        return {
            "toolName": self.tool_name,
            "serviceName": self.service_name,
            "method": self.method,
            "path": self.path,
            "description": self.description or self.summary,
            "pathParams": list(self.path_params),
            "queryParams": list(self.query_params),
            "properties": dict(self.properties),
            "required": list(self.required),
            "hasBody": self.has_body,
        }


def _resolve_schema_ref(
    schema: Any,
    components: Dict[str, Any],
    visited: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    if not isinstance(schema, dict):
        return {}
    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
        name = ref.split("/")[-1]
        seen = set(visited or set())
        if name in seen:
            return {}
        seen.add(name)
        target = (components.get("schemas") or {}).get(name)
        if isinstance(target, dict):
            return _resolve_schema_ref(target, components, seen)
        return {}
    if "allOf" in schema and isinstance(schema["allOf"], list):
        merged_props: Dict[str, Any] = {}
        merged_req: List[str] = []
        for sub in schema["allOf"]:
            resolved = _resolve_schema_ref(sub, components, visited)
            merged_props.update(resolved.get("properties") or {})
            merged_req.extend(resolved.get("required") or [])
        return {**schema, "type": "object", "properties": merged_props, "required": merged_req}
    return schema


def _json_schema_to_genai_schema(prop: Dict[str, Any], components: Dict[str, Any], depth: int = 0) -> types.Schema:
    T = types.Type
    resolved = _resolve_schema_ref(prop, components)
    desc = str(resolved.get("description") or resolved.get("title") or "")[:240]
    ptype = str(resolved.get("type") or "").lower()
    if not ptype and "anyOf" in resolved and isinstance(resolved["anyOf"], list):
        for opt in resolved["anyOf"]:
            if isinstance(opt, dict) and opt.get("type") != "null":
                sub_schema = _json_schema_to_genai_schema(opt, components, depth)
                if desc and not sub_schema.description:
                    sub_schema.description = desc
                return sub_schema
    if ptype == "integer":
        return types.Schema(type=T.INTEGER, description=desc)
    if ptype == "number":
        return types.Schema(type=T.NUMBER, description=desc)
    if ptype == "boolean":
        return types.Schema(type=T.BOOLEAN, description=desc)
    if ptype == "array" and depth < 3:
        items_spec = resolved.get("items") if isinstance(resolved.get("items"), dict) else {"type": "string"}
        return types.Schema(
            type=T.ARRAY,
            items=_json_schema_to_genai_schema(items_spec, components, depth + 1),
            description=desc,
        )
    if ptype == "object" and depth < 3 and isinstance(resolved.get("properties"), dict):
        sub_props = {
            str(k): _json_schema_to_genai_schema(v, components, depth + 1)
            for k, v in resolved["properties"].items()
            if isinstance(v, dict)
        }
        return types.Schema(
            type=T.OBJECT,
            properties=sub_props,
            required=[str(r) for r in (resolved.get("required") or []) if str(r) in sub_props],
            description=desc,
        )
    return types.Schema(type=T.STRING, description=desc)
