# -*- coding: utf-8 -*-
"""
Quanta v3.0 — FastAPI OpenAPI Tool Bridge (`openapi_bridge.py`):
- Tự động quét `/openapi.json` từ các microservice cấu hình qua biến môi trường
  (`EXAM_SERVICE_URL`, `DOCUMENT_SERVICE_URL`, `RAG_SERVICE_URL`, ...).
- Lọc các endpoint gắn tag `"quanta_tool"`, cache schema theo TTL, giải `$ref` từ `components.schemas`.
- Chuyển đổi parameters & requestBody thành metadata tool + `google.genai.types.FunctionDeclaration`.
- Thực thi HTTP async không chặn (`httpx.AsyncClient`), chuyển tiếp `Authorization`, `X-User-Id`,
  `X-Internal-Gateway-Secret`, fallback an toàn khi service ngoại tuyến.
"""

from __future__ import annotations

import logging
import math
import os
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple
from urllib.parse import quote

from google.genai import types
import httpx

logger = logging.getLogger("quizgen.ai.quanta_v3.openapi_bridge")


def _default_service_urls() -> Dict[str, str]:
    in_docker = os.path.exists("/.dockerenv")
    defaults = {
        "auth": ("AUTH_SERVICE_URL", "auth-service", 8001),
        "document": ("DOCUMENT_SERVICE_URL", "document-service", 8002),
        "rag": ("RAG_SERVICE_URL", "rag-service", 8003),
        "exam": ("EXAM_SERVICE_URL", "exam-service", 8005),
        "payment": ("PAYMENT_SERVICE_URL", "payment-service", 8007),
        "support": ("SUPPORT_SERVICE_URL", "support-service", 8008),
        "student": ("STUDENT_SERVICE_URL", "student-service", 8009),
    }
    urls: Dict[str, str] = {}
    for svc, (env_var, docker_host, port) in defaults.items():
        default_url = f"http://{docker_host}:{port}" if in_docker else f"http://127.0.0.1:{port}"
        val = os.getenv(env_var, default_url).strip().rstrip("/")
        if val:
            urls[svc] = val
    return urls


_DOMAIN_TO_SERVICES: Dict[str, Set[str]] = {
    "docs_generate": {"document", "rag"},
    "review_bank_export": {"exam", "document"},
    "qgroup": {"document", "auth"},
    "forum": {"document"},
    "study_groups": {"student", "exam"},
    "billing_support": {"support", "payment", "auth"},
    "general": {"auth", "document", "rag", "exam", "payment", "support", "student"},
    # 5->7 compatibility aliases
    "qgroup_forum": {"document", "auth"},
    "general_admin": {"auth", "document", "rag", "exam", "payment", "support", "student"},
}

# Các endpoint đã có Atomic Tool chuẩn hóa xử lý đầy đủ RBAC / disambiguation / confirm gate;
# loại khỏi OpenAPI Bridge theo từng service để tránh gọi trùng hoặc sinh lỗi 422.
ATOMIC_HANDLED_ROUTES: Dict[str, Set[Tuple[str, str]]] = {
    "auth": {
        ("GET", "/me"),
        ("PUT", "/profile"),
        ("GET", "/preferences"),
        ("PUT", "/preferences"),
        ("POST", "/revoke-other-sessions"),
        ("GET", "/users/lookup"),
        ("GET", "/users/search"),
    },
    "document": {
        ("GET", "/documents"),
        ("GET", "/"),
        ("GET", "/documents/{document_id}"),
        ("GET", "/{document_id}"),
        ("GET", "/documents/{document_id}/chapters"),
        ("GET", "/{document_id}/chapters"),
        ("GET", "/documents/{document_id}/chunks"),
        ("GET", "/{document_id}/chunks"),
        ("PATCH", "/documents/{document_id}"),
        ("PATCH", "/{document_id}"),
        ("PUT", "/documents/{document_id}"),
        ("PUT", "/{document_id}"),
        ("DELETE", "/documents/{document_id}"),
        ("DELETE", "/{document_id}"),
        ("POST", "/documents/{document_id}/share"),
        ("POST", "/{document_id}/share"),
        ("POST", "/documents/{document_id}/share-email"),
        ("POST", "/{document_id}/share-email"),
        ("POST", "/documents/{document_id}/retry"),
        ("POST", "/documents/retry/{document_id}"),
        ("POST", "/{document_id}/retry-scan"),
        ("POST", "/documents/{document_id}/retry-scan"),
        ("POST", "/{document_id}/confirm-ocr"),
        ("POST", "/documents/{document_id}/confirm-ocr"),
        ("POST", "/{document_id}/cancel"),
        ("POST", "/documents/{document_id}/cancel"),
        ("POST", "/{document_id}/analyze-metadata"),
        ("POST", "/documents/{document_id}/analyze-metadata"),
        ("POST", "/{document_id}/reprocess"),
        ("POST", "/documents/{document_id}/reprocess"),
        ("POST", "/documents/{document_id}/approve"),
        ("GET", "/dashboard/summary"),
        ("GET", "/documents/dashboard/summary"),
        ("GET", "/upload-guard-status"),
        ("GET", "/documents/upload-guard-status"),
        ("GET", "/{document_id}/preflight"),
        ("GET", "/documents/{document_id}/preflight"),
        ("GET", "/{document_id}/progress"),
        ("GET", "/documents/{document_id}/progress"),
        ("GET", "/{document_id}/versions"),
        ("GET", "/documents/{document_id}/versions"),
        ("POST", "/{document_id}/set-default-version"),
        ("POST", "/documents/{document_id}/set-default-version"),
        ("POST", "/{document_id}/report"),
        ("POST", "/documents/{document_id}/report"),
        ("POST", "/{document_id}/appeal"),
        ("POST", "/documents/{document_id}/appeal"),
        ("POST", "/{document_id}/resolve-similar"),
        ("POST", "/documents/{document_id}/resolve-similar"),
        ("GET", "/forum/posts"),
        ("GET", "/documents/forum/posts"),
        ("POST", "/forum/posts"),
        ("POST", "/documents/forum/posts"),
        ("PUT", "/forum/posts/{post_id}"),
        ("PUT", "/documents/forum/posts/{post_id}"),
        ("DELETE", "/forum/posts/{post_id}"),
        ("DELETE", "/documents/forum/posts/{post_id}"),
        ("POST", "/forum/posts/{post_id}/like"),
        ("POST", "/documents/forum/posts/{post_id}/like"),
        ("POST", "/forum/posts/{post_id}/bookmark"),
        ("POST", "/documents/forum/posts/{post_id}/bookmark"),
        ("POST", "/forum/posts/{post_id}/comments"),
        ("POST", "/documents/forum/posts/{post_id}/comments"),
        ("PUT", "/forum/posts/{post_id}/comments/{comment_id}"),
        ("PUT", "/documents/forum/posts/{post_id}/comments/{comment_id}"),
        ("DELETE", "/forum/posts/{post_id}/comments/{comment_id}"),
        ("DELETE", "/documents/forum/posts/{post_id}/comments/{comment_id}"),
        ("GET", "/friend-requests"),
        ("GET", "/documents/friend-requests"),
        ("POST", "/friend-requests"),
        ("POST", "/documents/friend-requests"),
        ("DELETE", "/friend-requests/{req_id}"),
        ("DELETE", "/documents/friend-requests/{req_id}"),
        ("POST", "/friend-requests/{req_id}/respond"),
        ("POST", "/documents/friend-requests/{req_id}/respond"),
        ("POST", "/friends/unfriend"),
        ("POST", "/documents/friends/unfriend"),
        ("GET", "/qgroups"),
        ("GET", "/documents/qgroups"),
        ("POST", "/qgroups"),
        ("POST", "/documents/qgroups"),
        ("DELETE", "/qgroups/{group_id}"),
        ("DELETE", "/documents/qgroups/{group_id}"),
        ("POST", "/qgroups/{group_id}/messages"),
        ("POST", "/documents/qgroups/{group_id}/messages"),
        ("DELETE", "/qgroups/{group_id}/messages"),
        ("DELETE", "/documents/qgroups/{group_id}/messages"),
        ("POST", "/qgroups/{group_id}/messages/{message_id}/pin"),
        ("POST", "/documents/qgroups/{group_id}/messages/{message_id}/pin"),
        ("POST", "/qgroups/{group_id}/messages/{message_id}/recall"),
        ("POST", "/documents/qgroups/{group_id}/messages/{message_id}/recall"),
        ("POST", "/qgroups/{group_id}/messages/{message_id}/reaction"),
        ("POST", "/documents/qgroups/{group_id}/messages/{message_id}/reaction"),
        ("DELETE", "/qgroups/{group_id}/messages/{message_id}"),
        ("DELETE", "/documents/qgroups/{group_id}/messages/{message_id}"),
        ("PATCH", "/qgroups/{group_id}/messages/{message_id}"),
        ("PATCH", "/documents/qgroups/{group_id}/messages/{message_id}"),
        ("POST", "/qgroups/{group_id}/members"),
        ("POST", "/documents/qgroups/{group_id}/members"),
        ("PATCH", "/qgroups/{group_id}"),
        ("PATCH", "/documents/qgroups/{group_id}"),
        ("POST", "/qgroups/{group_id}/kick-member"),
        ("POST", "/documents/qgroups/{group_id}/kick-member"),
        ("POST", "/qgroups/{group_id}/transfer-owner"),
        ("POST", "/documents/qgroups/{group_id}/transfer-owner"),
        ("POST", "/qgroups/{group_id}/disband"),
        ("POST", "/documents/qgroups/{group_id}/disband"),
        ("POST", "/qgroups/{group_id}/leave"),
        ("POST", "/documents/qgroups/{group_id}/leave"),
        ("POST", "/qgroups/{group_id}/join-by-code"),
        ("POST", "/documents/qgroups/{group_id}/join-by-code"),
        ("POST", "/qgroups/{group_id}/respond-join-request"),
        ("POST", "/documents/qgroups/{group_id}/respond-join-request"),
        ("POST", "/qgroups/{group_id}/settings"),
        ("POST", "/documents/qgroups/{group_id}/settings"),
        ("POST", "/qgroups/{group_id}/read"),
        ("POST", "/documents/qgroups/{group_id}/read"),
        ("GET", "/qgroups/invitations"),
        ("GET", "/documents/qgroups/invitations"),
        ("GET", "/qgroups/preview/{code_or_id}"),
        ("GET", "/documents/qgroups/preview/{code_or_id}"),
        ("POST", "/qgroups/invitations/{inv_id}/respond"),
        ("POST", "/documents/qgroups/invitations/{inv_id}/respond"),
    },
    "student": {
        ("POST", "/student/groups"),
        ("GET", "/student/groups/lecturer"),
        ("GET", "/student/groups/my"),
        ("GET", "/student/groups/public"),
        ("GET", "/student/groups/preview/{join_code}"),
        ("POST", "/student/groups/join"),
        ("POST", "/student/groups/join-as-lecturer"),
        ("PUT", "/student/groups/{group_id}"),
        ("DELETE", "/student/groups/{group_id}"),
        ("POST", "/student/groups/{group_id}/leave"),
        ("POST", "/student/groups/{group_id}/invite-lecturer"),
        ("GET", "/student/groups/{group_id}/members"),
        ("POST", "/student/groups/{group_id}/members/{member_id}/action"),
        ("GET", "/student/groups/{group_id}/announcements"),
        ("POST", "/student/groups/{group_id}/announcements"),
        ("GET", "/student/groups/{group_id}/messages"),
        ("POST", "/student/groups/{group_id}/messages"),
        ("POST", "/student/groups/{group_id}/messages/{message_id}/pin"),
        ("POST", "/student/groups/{group_id}/messages/{message_id}/react"),
        ("PUT", "/student/groups/{group_id}/messages/{message_id}"),
        ("DELETE", "/student/groups/{group_id}/messages/{message_id}"),
        ("POST", "/student/assignments"),
        ("GET", "/student/assignments/lecturer-alerts"),
        ("GET", "/student/assignments/group/{group_id}"),
        ("POST", "/student/assignments/{assignment_id}/toggle-close"),
        ("DELETE", "/student/assignments/{assignment_id}"),
        ("GET", "/student/assignments/{assignment_id}/analytics"),
        ("GET", "/student/assignments/{assignment_id}/live-monitor"),
        ("GET", "/student/attempts/{attempt_id}/review"),
        ("POST", "/student/attempts/{attempt_id}/lock"),
        ("POST", "/student/attempts/{attempt_id}/grade-manual"),
    },
    "exam": {
        ("GET", "/questions"),
        ("GET", "/bank"),
        ("POST", "/questions"),
        ("GET", "/questions/{question_id}"),
        ("GET", "/questions/{question_id}/audit-logs"),
        ("GET", "/audit-logs/questions"),
        ("PUT", "/questions/{question_id}"),
        ("PATCH", "/questions/{question_id}/status"),
        ("POST", "/questions/{question_id}/review"),
        ("POST", "/questions/batch-approve"),
        ("POST", "/generate-variants"),
        ("POST", "/export/unified"),
        ("POST", "/export"),
        ("POST", "/exams/export"),
        ("POST", "/export/omr"),
        ("POST", "/exams/export/omr"),
        ("GET", "/exams"),
        ("GET", "/api/v1/exams"),
        ("GET", "/exams/analytics"),
        ("GET", "/analytics/bloom"),
        ("GET", "/questions/statistics/bloom"),
        ("GET", "/analytics/dashboard"),
        ("GET", "/activities"),
        ("GET", "/subjects"),
        ("GET", "/exams/{exam_id}"),
        ("GET", "/api/v1/exams/{exam_id}"),
        ("DELETE", "/exams/{exam_id}"),
        ("DELETE", "/api/v1/exams/{exam_id}"),
    },
    "payment": {
        ("GET", "/plans"),
        ("GET", "/subscription/my"),
        ("GET", "/orders/history"),
        ("GET", "/orders/{order_id}/status"),
        ("POST", "/orders/{order_id}/auto-detect"),
        ("POST", "/vouchers/validate"),
        ("POST", "/orders/create"),
    },
    "support": {
        ("POST", "/tickets"),
        ("GET", "/tickets"),
        ("GET", "/tickets/{ticket_id}"),
        ("GET", "/unread-count"),
        ("POST", "/tickets/{ticket_id}/messages"),
        ("PATCH", "/tickets/{ticket_id}/status"),
        ("POST", "/tickets/{ticket_id}/feedback"),
        ("GET", "/faq/categories"),
        ("GET", "/faq/articles"),
        ("GET", "/faq/articles/{article_slug}"),
        ("POST", "/faq/articles/{article_id}/vote"),
        ("POST", "/ai/auto-suggest"),
    },
}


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


class OpenAPIToolBridge:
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


_DEFAULT_BRIDGE: Optional[OpenAPIToolBridge] = None


def get_openapi_bridge() -> OpenAPIToolBridge:
    global _DEFAULT_BRIDGE
    if _DEFAULT_BRIDGE is None:
        _DEFAULT_BRIDGE = OpenAPIToolBridge()
    return _DEFAULT_BRIDGE
