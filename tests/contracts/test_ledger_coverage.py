# -*- coding: utf-8 -*-
"""Static AST Contract Gate for the 2 Quanta Ledgers (V3_TOOLS <-> OpenAPI <-> FastAPI Services)."""

from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = ROOT / "services" / "ai-service"
RAG_ROOT = ROOT / "services" / "rag-service"
for _p in (str(AI_ROOT), str(RAG_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from src.copilot_router import DOMAINS  # noqa: E402
from src.quanta_router_engine import _PURE_WRITE_TOOLS  # noqa: E402
from src.quanta_v3.openapi_bridge import ATOMIC_HANDLED_ROUTES, _canonical_path_for_dedup  # noqa: E402
from src.quanta_v3.tools_catalog import V3_TOOLS, WRITE_TOOL_NAMES  # noqa: E402

SERVICE_DIRS: Dict[str, str] = {
    "auth": "auth-service", "document": "document-service", "exam": "exam-service",
    "payment": "payment-service", "support": "support-service", "student": "student-service", "ai": "ai-service",
}
VALID_EXEMPT_REASONS: Set[str] = {
    "auth_public", "admin_staff_only", "worker_internal", "binary_or_stream",
    "webhook", "workspace_sync", "chat_runtime", "student_only", "legacy_export_alias", "external_bridge",
}

_ATOMIC_SPEC: Dict[str, Dict[Tuple[str, str], Tuple[Tuple[str, Optional[str]], ...]]] = {
    "auth": {
        ("GET", "/me"): (("billing.read", "get_profile"),), ("PUT", "/profile"): (("account.manage", "update_profile"),),
        ("GET", "/preferences"): (("billing.read", "list_prefs"),), ("PUT", "/preferences"): (("account.manage", "set_prefs"),),
        ("POST", "/revoke-other-sessions"): (("account.manage", "revoke_sessions"),),
        ("GET", "/users/lookup"): (("qgroup.findContacts", None), ("qgroup.friend", "send_request")),
        ("GET", "/users/search"): (("qgroup.findContacts", "lecturers"),),
    },
    "document": {
        ("GET", "/documents"): (("doc.list", None),),
        ("GET", "/documents/{document_id}"): (("doc.list", None), ("doc.manage", "preview")),
        ("GET", "/documents/{document_id}/chapters"): (("doc.readPages", None),),
        ("GET", "/documents/{document_id}/chunks"): (("doc.readPages", None),),
        ("PATCH", "/documents/{document_id}"): (("doc.manage", "update"),), ("PUT", "/documents/{document_id}"): (("doc.manage", "update"),),
        ("DELETE", "/documents/{document_id}"): (("doc.manage", "delete"),),
        ("POST", "/documents/{document_id}/share"): (("doc.manage", "share"),), ("POST", "/documents/{document_id}/share-email"): (("doc.manage", "share_email"),),
        ("POST", "/documents/{document_id}/retry"): (("doc.manage", "retry"),), ("POST", "/documents/retry/{document_id}"): (("doc.manage", "retry"),),
        ("POST", "/{document_id}/retry-scan"): (("doc.manage", "retry"),), ("POST", "/{document_id}/confirm-ocr"): (("doc.manage", "confirm_ocr"),),
        ("POST", "/{document_id}/cancel"): (("doc.manage", "cancel_ocr"),), ("POST", "/{document_id}/analyze-metadata"): (("doc.manage", "analyze_metadata"),),
        ("POST", "/{document_id}/reprocess"): (("doc.manage", "reprocess"),), ("POST", "/documents/{document_id}/approve"): (("doc.manage", "approve_hod"),),
        ("GET", "/dashboard/summary"): (("doc.list", "dashboard_summary"),), ("GET", "/upload-guard-status"): (("doc.list", "upload_guard"),),
        ("GET", "/{document_id}/preflight"): (("doc.list", "preflight"),), ("GET", "/{document_id}/progress"): (("doc.list", "progress"),),
        ("GET", "/{document_id}/versions"): (("doc.list", "versions"),),
        ("POST", "/{document_id}/set-default-version"): (("doc.manage", "set_default_version"),), ("POST", "/{document_id}/report"): (("doc.manage", "report"),),
        ("POST", "/{document_id}/appeal"): (("doc.manage", "appeal"),),
        ("GET", "/{document_id}/moderation-evidence"): (("doc.list", None), ("doc.manage", "preview")),
        ("POST", "/{document_id}/resolve-similar"): (("doc.manage", "resolve_similar"),),
        ("GET", "/forum/posts"): (("forum.listPosts", None),),
        ("POST", "/forum/posts"): (("forum.managePost", "create"),), ("PUT", "/forum/posts/{post_id}"): (("forum.managePost", "edit"),),
        ("DELETE", "/forum/posts/{post_id}"): (("forum.managePost", "delete"),), ("POST", "/forum/posts/{post_id}/like"): (("forum.managePost", "like"),),
        ("POST", "/forum/posts/{post_id}/bookmark"): (("forum.managePost", "bookmark"),),
        ("POST", "/forum/posts/{post_id}/comments"): (("forum.managePost", "comment"),),
        ("PUT", "/forum/posts/{post_id}/comments/{comment_id}"): (("forum.managePost", "edit_comment"),),
        ("DELETE", "/forum/posts/{post_id}/comments/{comment_id}"): (("forum.managePost", "delete_comment"),),
        ("GET", "/friend-requests"): (("qgroup.findContacts", "requests"),), ("POST", "/friend-requests"): (("qgroup.friend", "send_request"),),
        ("DELETE", "/friend-requests/{req_id}"): (("qgroup.friend", "cancel_request"),),
        ("POST", "/friend-requests/{req_id}/respond"): (("qgroup.friend", "respond_request"),),
        ("POST", "/friends/unfriend"): (("qgroup.friend", "unfriend"),), ("POST", "/friends/open-dm"): (("qgroup.chatManage", None),), ("GET", "/qgroups"): (("qgroup.findContacts", None),),
        ("POST", "/qgroups"): (("qgroup.group", "create"),), ("DELETE", "/qgroups/{group_id}"): (("qgroup.group", "disband"),),
        ("POST", "/qgroups/{group_id}/messages"): (("qgroup.sendMessage", None),),
        ("DELETE", "/qgroups/{group_id}/messages"): (("qgroup.chatManage", "clear_messages"),),
        ("POST", "/qgroups/{group_id}/messages/{message_id}/pin"): (("qgroup.chatManage", "pin_message"),),
        ("POST", "/qgroups/{group_id}/messages/{message_id}/recall"): (("qgroup.chatManage", "recall_message"),),
        ("POST", "/qgroups/{group_id}/messages/{message_id}/reaction"): (("qgroup.chatManage", "react_message"),),
        ("DELETE", "/qgroups/{group_id}/messages/{message_id}"): (("qgroup.chatManage", "delete_message"),),
        ("PATCH", "/qgroups/{group_id}/messages/{message_id}"): (("qgroup.chatManage", "edit_message"),),
        ("POST", "/qgroups/{group_id}/members"): (("qgroup.group", "add_member"),), ("PATCH", "/qgroups/{group_id}"): (("qgroup.group", "update"),),
        ("POST", "/qgroups/{group_id}/kick-member"): (("qgroup.group", "kick_member"),), ("POST", "/qgroups/{group_id}/transfer-owner"): (("qgroup.group", "transfer_owner"),),
        ("POST", "/qgroups/{group_id}/disband"): (("qgroup.group", "disband"),), ("POST", "/qgroups/{group_id}/leave"): (("qgroup.group", "leave"),),
        ("POST", "/qgroups/{group_id}/join-by-code"): (("qgroup.group", "join"),), ("POST", "/qgroups/{group_id}/respond-join-request"): (("qgroup.group", "respond_join"),),
        ("POST", "/qgroups/{group_id}/settings"): (("qgroup.group", "update"),), ("POST", "/qgroups/{group_id}/read"): (("qgroup.chatManage", "mark_read"),),
        ("GET", "/qgroups/invitations"): (("qgroup.findContacts", "requests"),), ("GET", "/qgroups/preview/{code_or_id}"): (("qgroup.findContacts", "preview"),),
        ("POST", "/qgroups/invitations/{inv_id}/respond"): (("qgroup.group", "respond_invitation"),),
    },
    "student": {
        ("POST", "/student/groups"): (("studyGroup.manage", "create_group"),), ("GET", "/student/groups/lecturer"): (("studyGroup.list", "lecturer"),),
        ("GET", "/student/groups/my"): (("studyGroup.list", "my"),), ("GET", "/student/groups/public"): (("studyGroup.list", "public"),),
        ("GET", "/student/groups/preview/{join_code}"): (("studyGroup.list", "preview"),),
        ("POST", "/student/groups/join"): (("studyGroup.manage", "join_group"),), ("POST", "/student/groups/join-as-lecturer"): (("studyGroup.manage", "join_as_lecturer"),),
        ("PUT", "/student/groups/{group_id}"): (("studyGroup.manage", "update_group"),), ("DELETE", "/student/groups/{group_id}"): (("studyGroup.manage", "delete_group"),),
        ("POST", "/student/groups/{group_id}/leave"): (("studyGroup.manage", "leave_group"),), ("POST", "/student/groups/{group_id}/invite-lecturer"): (("studyGroup.manage", "invite_lecturer"),),
        ("GET", "/student/groups/{group_id}/members"): (("studyGroup.list", "members"),), ("POST", "/student/groups/{group_id}/members/{member_id}/action"): (("studyGroup.manage", "member_action"),),
        ("GET", "/student/groups/{group_id}/announcements"): (("studyGroup.list", "announcements"),), ("POST", "/student/groups/{group_id}/announcements"): (("studyGroup.manage", "post_announcement"),),
        ("GET", "/student/groups/{group_id}/messages"): (("studyGroup.list", "messages"),), ("POST", "/student/groups/{group_id}/messages"): (("studyGroup.manage", "send_message"),),
        ("POST", "/student/groups/{group_id}/messages/{message_id}/pin"): (("studyGroup.manage", "pin_message"),),
        ("POST", "/student/groups/{group_id}/messages/{message_id}/react"): (("studyGroup.manage", "react_message"),),
        ("PUT", "/student/groups/{group_id}/messages/{message_id}"): (("studyGroup.manage", "edit_message"),),
        ("DELETE", "/student/groups/{group_id}/messages/{message_id}"): (("studyGroup.manage", "delete_message"),),
        ("POST", "/student/assignments"): (("studyGroup.manage", "assign_exam"),), ("GET", "/student/assignments/lecturer-alerts"): (("studyGroup.list", "alerts"),),
        ("GET", "/student/assignments/group/{group_id}"): (("studyGroup.list", "assignments"),), ("POST", "/student/assignments/{assignment_id}/toggle-close"): (("studyGroup.manage", "toggle_close_assignment"),),
        ("DELETE", "/student/assignments/{assignment_id}"): (("studyGroup.manage", "delete_assignment"),), ("GET", "/student/assignments/{assignment_id}/analytics"): (("studyGroup.list", "analytics"),),
        ("GET", "/student/assignments/{assignment_id}/live-monitor"): (("studyGroup.list", "live_monitor"),), ("GET", "/student/attempts/{attempt_id}/review"): (("studyGroup.list", "attempt_review"),),
        ("POST", "/student/attempts/{attempt_id}/lock"): (("studyGroup.manage", "lock_attempt"),), ("POST", "/student/attempts/{attempt_id}/grade-manual"): (("studyGroup.manage", "grade_manual"),),
    },
    "exam": {
        ("GET", "/questions"): (("exam.list", None),), ("GET", "/bank"): (("exam.list", None),), ("POST", "/questions"): (("exam.reviewAction", "create_question"),),
        ("GET", "/questions/{question_id}"): (("exam.list", None),), ("PUT", "/questions/{question_id}"): (("exam.reviewAction", "patch_question"),),
        ("GET", "/questions/{question_id}/audit-logs"): (("exam.list", "audit_logs"),), ("GET", "/audit-logs/questions"): (("exam.list", "audit_logs"),),
        ("PATCH", "/questions/{question_id}/status"): (("exam.reviewAction", "approve"), ("exam.reviewAction", "reject")),
        ("POST", "/questions/{question_id}/review"): (("exam.reviewAction", "approve"), ("exam.reviewAction", "reject")),
        ("POST", "/questions/batch-approve"): (("exam.reviewAction", "approve_all"),), ("POST", "/generate-variants"): (("exam.reviewAction", "generate_variants"),),
        ("POST", "/export/unified"): (("exam.export", None),), ("POST", "/export"): (("exam.export", None),), ("POST", "/exams/export"): (("exam.export", None),),
        ("POST", "/export/omr"): (("exam.export", None),), ("POST", "/exams/export/omr"): (("exam.export", None),),
        ("GET", "/exams"): (("exam.list", None),), ("GET", "/api/v1/exams"): (("exam.list", None),),
        ("GET", "/exams/analytics"): (("exam.list", "analytics"),), ("GET", "/analytics/bloom"): (("exam.list", "bloom"),),
        ("GET", "/questions/statistics/bloom"): (("exam.list", "bloom"),), ("GET", "/analytics/dashboard"): (("exam.list", "dashboard"),),
        ("GET", "/activities"): (("exam.list", "activities"),), ("GET", "/subjects"): (("exam.list", "subjects"),),
        ("GET", "/exams/{exam_id}"): (("exam.list", None),), ("GET", "/api/v1/exams/{exam_id}"): (("exam.list", None),),
        ("DELETE", "/exams/{exam_id}"): (("exam.reviewAction", "delete_exam"),), ("DELETE", "/api/v1/exams/{exam_id}"): (("exam.reviewAction", "delete_exam"),),
    },
    "payment": {
        ("GET", "/plans"): (("billing.read", "list_plans"),), ("GET", "/subscription/my"): (("billing.read", "my_subscription"),),
        ("GET", "/orders/history"): (("billing.read", "order_history"),), ("GET", "/orders/{order_id}/status"): (("billing.read", "order_status"),),
        ("POST", "/orders/{order_id}/auto-detect"): (("payment.manage", "auto_detect"),),
        ("POST", "/vouchers/validate"): (("payment.manage", "validate_voucher"),), ("POST", "/orders/create"): (("payment.manage", "create_order"),),
    },
    "support": {
        ("POST", "/tickets"): (("support.prepareTicket", None),), ("GET", "/tickets"): (("billing.read", "list_tickets"),),
        ("GET", "/tickets/{ticket_id}"): (("billing.read", "ticket_detail"),), ("GET", "/unread-count"): (("billing.read", "support_unread"),),
        ("POST", "/tickets/{ticket_id}/messages"): (("support.prepareTicket", "reply"),), ("PATCH", "/tickets/{ticket_id}/status"): (("support.prepareTicket", "update_status"),),
        ("POST", "/tickets/{ticket_id}/feedback"): (("support.prepareTicket", "feedback"),),
        ("GET", "/faq/categories"): (("billing.read", "faq"),), ("GET", "/faq/articles"): (("billing.read", "faq"),),
        ("GET", "/faq/articles/{article_slug}"): (("billing.read", "faq"),), ("POST", "/faq/articles/{article_id}/vote"): (("support.prepareTicket", "faq_vote"),),
        ("POST", "/ai/auto-suggest"): (("support.prepareTicket", "auto_suggest"),),
    },
}
ATOMIC_ROUTE_TO_TOOL_ACTIONS: Dict[Tuple[str, str, str], Tuple[Tuple[str, Optional[str]], ...]] = {
    (svc, meth, path): specs for svc, m in _ATOMIC_SPEC.items() for (meth, path), specs in m.items()
}

_EXEMPT_SPEC: Dict[str, Dict[str, Tuple[Tuple[str, str], ...]]] = {
    "auth": {
        "auth_public": (
            ("POST", "/register/send-otp"), ("POST", "/register/verify-otp"), ("POST", "/register"), ("POST", "/login"),
            ("POST", "/refresh"), ("POST", "/logout"), ("GET", "/universities"), ("GET", "/faculties"),
            ("POST", "/google"), ("POST", "/google/complete-role"), ("POST", "/forgot-password"), ("POST", "/reset-password"), ("POST", "/change-password"), ("GET", "/users/avatars"),
            ("GET", "/moodle-institutions"), ("GET", "/auth/moodle-institutions"),
        ),
        "admin_staff_only": (("POST", "/users/{user_id}/reset-password"),),
    },
    "document": {
        "binary_or_stream": (
            ("POST", "/upload"), ("GET", "/images/{file_name}"), ("POST", "/questions/upload-image"),
            ("GET", "/{document_id}/download"), ("GET", "/{document_id}/stream"), ("GET", "/{document_id}/quarantine-preview"), ("POST", "/upload/chunk/init"),
            ("POST", "/upload/chunk/{upload_id}/complete"), ("POST", "/upload/chunk/{upload_id}/{chunk_index}"),
            ("DELETE", "/upload/chunk/{upload_id}"), ("POST", "/upload/r2/init"), ("POST", "/upload/r2/complete"), ("GET", "/forum/stream"), ("POST", "/forum/upload"),
            ("GET", "/forum/attachments/{file_name}"), ("POST", "/documents/qgroups/upload-attachment"), ("GET", "/documents/qgroups/attachments/{filename}"),
        ),
        "admin_staff_only": (
            ("POST", "/reprocess-corrupted/start"), ("POST", "/reprocess-rag/start"), ("GET", "/reprocess-corrupted/status"),
            ("POST", "/reprocess-corrupted/cancel"), ("GET", "/operational/diagnostics"),
            ("POST", "/reprocess-corrupted"), ("GET", "/reports"), ("POST", "/reports/{report_id}/resolve"),
        ),
        "worker_internal": (
            ("POST", "/{document_id}/increment-usage"), ("POST", "/worker/heartbeat"), ("POST", "/worker/claim"),
            ("GET", "/worker/jobs/{job_id}/bundle/download"), ("POST", "/worker/jobs/{job_id}/submit"), ("POST", "/worker/jobs/{job_id}/fail"),
        ),
        "legacy_export_alias": (("POST", "/qgroups/invitations"), ("DELETE", "/qgroups/invitations/{inv_id}")),
    },
    "exam": {
        "legacy_export_alias": (("POST", "/export/word"), ("POST", "/export/pdf"), ("POST", "/export/omr"), ("POST", "/export/bundle"), ("POST", "/export/qti")),
        "workspace_sync": (("POST", "/api/v1/exams/save"), ("GET", "/exams/workspace/sync"), ("PUT", "/exams/workspace/sync")),
        "binary_or_stream": (("GET", "/exams/{exam_id}/download"), ("POST", "/export/moodle-xml"), ("POST", "/exams/export/moodle-xml"), ("POST", "/api/v1/exams/export/moodle-xml")),
        "external_bridge": (("POST", "/exams/moodle/courses"), ("POST", "/api/v1/exams/moodle/courses"), ("POST", "/exams/moodle/connect-credentials"), ("POST", "/api/v1/exams/moodle/connect-credentials"), ("POST", "/exams/moodle/push"), ("POST", "/api/v1/exams/moodle/push")),
    },
    "payment": {
        "admin_staff_only": (("POST", "/plans"), ("DELETE", "/plans/{plan_id}"), ("PUT", "/plans/{plan_id}"), ("POST", "/plans/{plan_id}")),
        "webhook": (("POST", "/orders/{order_id}/confirm"), ("POST", "/webhook")),
    },
    "support": {
        "auth_public": (("POST", "/tickets/account-unlock-request"),),
        "binary_or_stream": (("POST", "/tickets/{ticket_id}/attachments"), ("GET", "/attachments/{file_name}")),
    },
    "student": {
        "student_only": (
            ("POST", "/student/assignments/{assignment_id}/start"), ("PUT", "/student/attempts/{attempt_id}/save"),
            ("DELETE", "/student/attempts/{attempt_id}"), ("POST", "/student/attempts/{attempt_id}/submit"),
            ("GET", "/student/attempts/my"), ("GET", "/student/social/directory"), ("GET", "/student/social/overview"),
            ("POST", "/student/social/friends/request"), ("POST", "/student/social/friends/respond"),
            ("DELETE", "/student/social/friends/request/{request_id}"), ("DELETE", "/student/social/friends/{partner_email}"),
            ("GET", "/student/social/dm/{partner_email}/messages"), ("POST", "/student/social/dm/{partner_email}/messages"),
            ("PUT", "/student/social/dm/{partner_email}/messages/{message_id}"), ("POST", "/student/social/dm/{partner_email}/messages/{message_id}/pin"),
            ("POST", "/student/social/dm/{partner_email}/messages/{message_id}/react"), ("DELETE", "/student/social/dm/{partner_email}/messages/{message_id}"),
            ("DELETE", "/student/social/dm/{partner_email}/clear"), ("POST", "/student/social/upload"),
            ("GET", "/student/social/uploads/{stored_name}"), ("GET", "/student/ai/history"), ("DELETE", "/student/ai/history"), ("POST", "/student/ai/chat"),
        ),
        "binary_or_stream": (("POST", "/student/assignments/parse-uploaded-exam"), ("GET", "/student/assignments/media/{draft_id}/{filename}")),
    },
    "ai": {
        "chat_runtime": (
            ("GET", "/presets"), ("GET", "/token-quota"), ("GET", "/history"), ("GET", "/jobs/{job_id}"),
            ("POST", "/jobs/{job_id}/cancel"), ("POST", "/ai/jobs/{job_id}/cancel"),
            ("GET", "/jobs/{job_id}/questions"), ("GET", "/ai/jobs/{job_id}/questions"),
            ("DELETE", "/history/{job_id}"), ("DELETE", "/ai/history/{job_id}"),
            ("POST", "/generate"), ("POST", "/generate-async"), ("POST", "/regenerate-question/{question_id}"),
            ("POST", "/chat"), ("POST", "/chat/stream"), ("GET", "/chat/history"), ("DELETE", "/chat/history"),
            ("GET", "/chat/memory"), ("PUT", "/chat/memory"), ("DELETE", "/chat/memory"), ("POST", "/chat/feedback"),
        ),
        "binary_or_stream": (("GET", "/chat/uploads/{filename}"), ("GET", "/chat/exports/{filename}"), ("POST", "/chat/export-docx")),
        "admin_staff_only": (
            ("GET", "/observatory/overview"), ("GET", "/observatory/traces"), ("GET", "/observatory/traces/export"),
            ("POST", "/observatory/traces/{trace_id}/freeze"), ("POST", "/observatory/traces/{trace_id}/resolve"),
            ("GET", "/observatory/episodes"), ("GET", "/observatory/episodes/export"),
            ("POST", "/observatory/episodes/{episode_id}/revoke"), ("POST", "/observatory/episodes/{episode_id}/restore"),
            ("GET", "/observatory/gate"), ("GET", "/observatory/evolution"), ("POST", "/observatory/evolution"),
            ("GET", "/quanta/engine-info"),
        ),
    },
}
EXEMPT_SERVICE_ROUTES: Dict[Tuple[str, str, str], str] = {
    (svc, meth, path): reason for svc, by_r in _EXEMPT_SPEC.items() for reason, pairs in by_r.items() for meth, path in pairs
}


def _cstr(node: ast.AST) -> Optional[str]:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _norm_path(prefix: str, raw: str) -> str:
    p = "/" + ((prefix.rstrip("/") + "/" + raw.lstrip("/")) if prefix else raw).lstrip("/")
    return p.rstrip("/") if len(p) > 1 else p


def _collect_service_routes() -> Tuple[Dict[Tuple[str, str, str], Dict[str, Any]], Dict[str, Dict[str, ast.ClassDef]]]:
    routes: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    models_by_svc: Dict[str, Dict[str, ast.ClassDef]] = {}
    for svc, svc_dir in SERVICE_DIRS.items():
        svc_models: Dict[str, ast.ClassDef] = {}
        for pyf in sorted((ROOT / "services" / svc_dir / "src").rglob("*.py")):
            if "__pycache__" in pyf.parts or "tests" in pyf.parts:
                continue
            tree = ast.parse(pyf.read_text(encoding="utf-8"))
            prefix, rtags = "", []
            for n in tree.body:
                if isinstance(n, ast.ClassDef):
                    svc_models[n.name] = n
                elif isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == "APIRouter":
                    for kw in n.value.keywords:
                        if kw.arg == "prefix":
                            prefix = _cstr(kw.value) or ""
                        elif kw.arg == "tags" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            rtags = [_cstr(e) for e in kw.value.elts if _cstr(e)]
            for n in ast.walk(tree):
                if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for d in n.decorator_list:
                    if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and isinstance(d.func.value, ast.Name) and d.func.value.id in ("app", "router")):
                        continue
                    meth = d.func.attr.upper()
                    if meth not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                        continue
                    raw_p = _cstr(d.args[0]) if d.args else None
                    tags = list(rtags)
                    for kw in d.keywords:
                        if kw.arg == "path" and raw_p is None:
                            raw_p = _cstr(kw.value)
                        elif kw.arg == "tags" and isinstance(kw.value, (ast.List, ast.Tuple)):
                            tags = [_cstr(e) for e in kw.value.elts if _cstr(e)]
                    full_p = _norm_path(prefix, raw_p or "")
                    if full_p.startswith(("/admin", "/internal")) or "/admin/" in full_p or "/internal/" in full_p or full_p == "/health":
                        continue
                    routes[(svc, meth, full_p)] = {"file": str(pyf.relative_to(ROOT)).replace("\\", "/"), "line": d.lineno, "fn": f"{pyf.name}:{n.name}", "tags": tags, "node": n}
        models_by_svc[svc] = svc_models
    return routes, models_by_svc


def _ann_is_unsafe(ann: Optional[ast.AST], models: Dict[str, ast.ClassDef], depth: int = 0) -> bool:
    if ann is None:
        return False
    s = ast.unparse(ann)
    if s in ("Request", "Any") or s.startswith(("Dict", "dict")) or (depth == 0 and s.startswith(("List", "list"))):
        return True
    if s.startswith(("List[", "list[", "Optional[", "Sequence[")):
        inner = s[s.find("[") + 1 : -1].split(",")[0].strip()
        if depth >= 1 and (inner in models or inner.startswith(("Dict", "dict", "List", "list"))):
            return True
        if inner in models:
            return _ann_is_unsafe(ast.Name(id=inner), models, depth)
    if s in models:
        return depth >= 2 or any(isinstance(st, ast.AnnAssign) and _ann_is_unsafe(st.annotation, models, depth + 1) for st in models[s].body)
    return False


class TestLedgerCoverage(unittest.TestCase):
    """Strict 2-ledger & schema gate across all 7 backend services."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.routes, cls.models = _collect_service_routes()

    def test_atomic_handled_routes_exist_and_have_actions(self) -> None:
        issues: List[str] = []
        for svc, pairs in ATOMIC_HANDLED_ROUTES.items():
            for meth, path in pairs:
                canon = _canonical_path_for_dedup(svc, path)
                matches = [k for k in self.routes if k[0] == svc and k[1] == meth and (k[2] == path or _canonical_path_for_dedup(svc, k[2]) == canon)]
                if not matches:
                    issues.append(f"PHANTOM:{svc} {meth} {path}")
                elif (svc, meth, path) not in ATOMIC_ROUTE_TO_TOOL_ACTIONS and not any((svc, meth, m[2]) in ATOMIC_ROUTE_TO_TOOL_ACTIONS for m in matches):
                    issues.append(f"BLOCKED_NO_ACTION:{svc} {meth} {path}")
        for key, specs in ATOMIC_ROUTE_TO_TOOL_ACTIONS.items():
            for t_name, _act in specs:
                if t_name not in V3_TOOLS:
                    issues.append(f"UNKNOWN_TOOL:{key}->{t_name}")
        self.assertEqual(issues, [], f"ATOMIC_HANDLED_ROUTES integrity issues ({len(issues)}): {issues}")

    def test_openapi_quanta_tool_routes_pass_schema_guard(self) -> None:
        unsafe: List[str] = []
        skip = {"db", "user_id", "current_user", "current_user_info", "user_info", "user", "actor", "background_tasks"}
        for (svc, meth, path), info in self.routes.items():
            if "quanta_tool" not in info["tags"]:
                continue
            canon = _canonical_path_for_dedup(svc, path)
            handled = ATOMIC_HANDLED_ROUTES.get(svc, set())
            if (meth, path) in handled or any(h[0] == meth and _canonical_path_for_dedup(svc, h[1]) == canon for h in handled):
                continue
            if meth in ("POST", "PUT", "PATCH"):
                for a in info["node"].args.args:
                    if a.arg not in skip and _ann_is_unsafe(a.annotation, self.models[svc], depth=0):
                        unsafe.append(f"{svc} {meth} {path} arg={a.arg}:{ast.unparse(a.annotation) if a.annotation else 'None'}")
        self.assertEqual(unsafe, [], f"OpenAPI quanta_tool routes failing 422 body shield: {unsafe}")

    def test_no_orphan_lecturer_routes_across_services(self) -> None:
        covered_fns: Set[Tuple[str, str, str]] = set()
        for (svc, meth, path), info in self.routes.items():
            canon = _canonical_path_for_dedup(svc, path)
            handled = ATOMIC_HANDLED_ROUTES.get(svc, set())
            is_atomic = (meth, path) in handled or any(h[0] == meth and _canonical_path_for_dedup(svc, h[1]) == canon for h in handled)
            exempt_reason = EXEMPT_SERVICE_ROUTES.get((svc, meth, path))
            if exempt_reason is not None:
                self.assertIn(exempt_reason, VALID_EXEMPT_REASONS)
            if is_atomic or ("quanta_tool" in info["tags"]) or exempt_reason:
                covered_fns.add((svc, meth, info["fn"]))
        orphans = [
            f"{svc} {meth} {path} ({info['file']}:L{info['line']})"
            for (svc, meth, path), info in sorted(self.routes.items())
            if (svc, meth, info["fn"]) not in covered_fns
        ]
        self.assertEqual(orphans, [], f"Orphan lecturer routes ({len(orphans)}): {orphans}")

    def test_v3_tool_schema_executor_enum_parity(self) -> None:
        self.assertEqual(len(V3_TOOLS), 23)
        self.assertEqual(len(DOMAINS), 7)
        self.assertEqual(_PURE_WRITE_TOOLS, WRITE_TOOL_NAMES | {"qgroup.setMute"})
        mismatches: List[str] = []
        exec_dir = AI_ROOT / "src/quanta_v3/executors"
        acc_txt = "\n".join(p.read_text(encoding="utf-8") for p in sorted(exec_dir.glob("account_exec*.py")))
        doc_txt = "\n".join(p.read_text(encoding="utf-8") for p in sorted(exec_dir.glob("docs_exec*.py")))
        soc_txt = "\n".join(p.read_text(encoding="utf-8") for p in sorted(exec_dir.glob("social_exec*.py")))
        sg_txt = (exec_dir / "study_group_exec.py").read_text(encoding="utf-8")
        alias_match = re.search(r"_PROFILE_FIELD_ALIASES\b[^=]*=\s*\{([^}]+)\}", acc_txt)
        if "email" in (V3_TOOLS["account.manage"]["schema"].properties or {}) and (not alias_match or '"email":' not in alias_match.group(1)):
            mismatches.append("account.manage: schema has 'email' missing in _PROFILE_FIELD_ALIASES")
        if "shareWith" in (V3_TOOLS["doc.manage"]["schema"].properties or {}) and "shareWith" not in doc_txt:
            mismatches.append("doc.manage: schema has 'shareWith' unread in docs_exec.py")
        if "groupName" in (V3_TOOLS["qgroup.group"]["schema"].properties or {}) and 'for k in ("name", "description"' in soc_txt:
            mismatches.append("qgroup.group: update op ignores schema 'groupName'")
        if "message" in (V3_TOOLS["qgroup.friend"]["schema"].properties or {}) and not re.search(r"exec_qgroup_friend[\s\S]+args\.get\(['\"]message['\"]", soc_txt):
            mismatches.append("qgroup.friend: schema has 'message' unread in exec_qgroup_friend")
        if "plan_code" in (V3_TOOLS["payment.manage"]["schema"].properties or {}) and "plan_code" not in acc_txt.split('if action == "validate_voucher"')[1].split('# action == "create_order"')[0]:
            mismatches.append("payment.manage: validate_voucher ignores schema 'plan_code'")
        sg_props = set((V3_TOOLS["studyGroup.manage"]["schema"].properties or {}).keys())
        for req_sg in ("openAt", "closeAt", "isPinned", "isArchived"):
            if req_sg in sg_txt and req_sg not in sg_props:
                mismatches.append(f"studyGroup.manage: executor reads '{req_sg}' missing in V3_TOOLS schema")
        fc_props = set((V3_TOOLS["qgroup.findContacts"]["schema"].properties or {}).keys())
        if "keyword" not in fc_props or "extract_search_query" not in soc_txt:
            mismatches.append("qgroup.findContacts: schema 'keyword' alias or extract_search_query missing")
        ex_gen_props = set((V3_TOOLS["exam.generate"]["schema"].properties or {}).keys())
        exam_exec_txt = "\n".join(p.read_text(encoding="utf-8") for p in sorted(exec_dir.glob("exam_exec*.py")))
        for req_ex in ("questionCount", "mcqCount", "essayCount", "matchingCount", "sections", "know", "understand", "apply", "analyze"):
            if req_ex not in ex_gen_props or req_ex not in exam_exec_txt:
                mismatches.append(f"exam.generate: '{req_ex}' schema/executor parity missing")
        if "sidebar-logout-btn" not in V3_TOOLS["account.manage"]["description"]:
            mismatches.append("account.manage: schema must distinguish revoke_sessions from sidebar-logout-btn")
        if "sgrp-" not in V3_TOOLS["qgroup.group"]["description"]:
            mismatches.append("qgroup.group: schema must explicitly exclude sgrp-*")
        self.assertEqual(mismatches, [], f"Schema-executor parity mismatches: {mismatches}")


if __name__ == "__main__":
    unittest.main()
