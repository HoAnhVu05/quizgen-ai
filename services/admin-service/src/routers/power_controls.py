import json
import os
import uuid
from datetime import datetime
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select

from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB
from ..shared import (
    BASE_DIR,
    get_auth_connection,
    get_doc_connection,
    get_exam_connection,
    get_payment_connection,
)

router = APIRouter()

FORUM_POSTS_PATH = os.path.join(BASE_DIR, "document-service", "data", "forum_posts.json")
QGROUPS_PATH = os.path.join(BASE_DIR, "document-service", "data", "qgroups.json")

PERMISSION_CATALOG = [
    {"key": "upload_textbook", "label": "Tải lên giáo trình & lập chỉ mục RAG", "category": "Học liệu"},
    {"key": "ai_generate_questions", "label": "Sinh câu hỏi bằng AI (7 dạng bài)", "category": "AI & Sinh đề"},
    {"key": "use_pro_ai_models", "label": "Sử dụng mô hình AI nâng cao (Pro / Sonnet)", "category": "AI & Sinh đề"},
    {"key": "export_docx_pdf", "label": "Xuất đề thi DOCX / PDF OMR", "category": "Xuất bản"},
    {"key": "export_qti", "label": "Xuất gói QTI (Canvas / Moodle LMS)", "category": "Xuất bản"},
    {"key": "approve_department_exam", "label": "Phê duyệt đề thi chính thức cấp Bộ môn", "category": "Kiểm duyệt"},
    {"key": "forum_post", "label": "Đăng bài & chia sẻ lên Diễn đàn học thuật", "category": "Cộng đồng"},
    {"key": "qgroup_create_manage", "label": "Tạo & quản lý nhóm học thuật Q-Group", "category": "Cộng đồng"},
    {"key": "admin_manage_users", "label": "Quản lý tài khoản, khóa/mở & đặt mật khẩu", "category": "Quản trị"},
    {"key": "admin_manage_finance", "label": "Duyệt đơn VietQR, xem VAT & tạo Voucher", "category": "Quản trị"},
]

DEFAULT_ROLE_PERMISSIONS: Dict[str, Dict[str, bool]] = {
    "lecturer": {
        "upload_textbook": True,
        "ai_generate_questions": True,
        "use_pro_ai_models": False,
        "export_docx_pdf": True,
        "export_qti": False,
        "approve_department_exam": False,
        "forum_post": True,
        "qgroup_create_manage": True,
        "admin_manage_users": False,
        "admin_manage_finance": False,
    },
    "head_of_department": {
        "upload_textbook": True,
        "ai_generate_questions": True,
        "use_pro_ai_models": True,
        "export_docx_pdf": True,
        "export_qti": True,
        "approve_department_exam": True,
        "forum_post": True,
        "qgroup_create_manage": True,
        "admin_manage_users": False,
        "admin_manage_finance": False,
    },
    "admin": {p["key"]: True for p in PERMISSION_CATALOG},
}


class RbacMatrixUpdateRequest(BaseModel):
    matrix: Dict[str, Dict[str, bool]]
    actor_email: Optional[str] = None


class UserPermissionsUpdateRequest(BaseModel):
    custom_permissions: Dict[str, Optional[bool]]
    custom_quota_exams: Optional[int] = None
    custom_quota_storage_mb: Optional[int] = None
    actor_email: Optional[str] = None


class ModerationActionRequest(BaseModel):
    action: str
    reason: Optional[str] = None
    actor_email: Optional[str] = None


class CreateVoucherRequest(BaseModel):
    code: str
    discount_percent: int
    max_uses: int = 50
    expires_at: Optional[str] = None
    description: Optional[str] = ""
    actor_email: Optional[str] = None


def _ensure_auth_custom_perm_column(conn):
    cols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
    if "custom_permissions_json" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN custom_permissions_json TEXT")
        conn.commit()


def _ensure_vouchers_table(conn):
    conn.execute(
        """CREATE TABLE IF NOT EXISTS vouchers (
            id TEXT PRIMARY KEY,
            code TEXT UNIQUE NOT NULL,
            discount_percent INTEGER NOT NULL,
            max_uses INTEGER DEFAULT 50,
            used_count INTEGER DEFAULT 0,
            expires_at TEXT,
            is_active INTEGER DEFAULT 1,
            description TEXT,
            created_at TEXT
        )"""
    )
    conn.commit()


def _load_rbac_matrix(db: Session) -> Dict[str, Dict[str, bool]]:
    row = db.execute(select(AdminConfigDB).filter_by(key="rbac_role_permissions")).scalar_one_or_none()
    matrix = json.loads(json.dumps(DEFAULT_ROLE_PERMISSIONS))
    if row and row.value:
        try:
            saved = json.loads(row.value)
            for role_key, perms in saved.items():
                if role_key in matrix and isinstance(perms, dict):
                    matrix[role_key].update({k: bool(v) for k, v in perms.items()})
        except Exception:
            pass
    # Admin always keeps admin powers
    matrix["admin"] = {p["key"]: True for p in PERMISSION_CATALOG}
    return matrix


@router.get("/rbac/matrix")
def get_rbac_matrix(db: Session = Depends(get_db)):
    return {
        "status": "success",
        "catalog": PERMISSION_CATALOG,
        "matrix": _load_rbac_matrix(db),
    }


@router.put("/rbac/matrix")
def update_rbac_matrix(req: RbacMatrixUpdateRequest, db: Session = Depends(get_db)):
    matrix = _load_rbac_matrix(db)
    for role_key in ("lecturer", "head_of_department"):
        if role_key in req.matrix and isinstance(req.matrix[role_key], dict):
            matrix[role_key].update({k: bool(v) for k, v in req.matrix[role_key].items()})
    matrix["admin"] = {p["key"]: True for p in PERMISSION_CATALOG}

    row = db.execute(select(AdminConfigDB).filter_by(key="rbac_role_permissions")).scalar_one_or_none()
    if row:
        row.value = json.dumps(matrix, ensure_ascii=False)
        row.updated_at = datetime.utcnow()
    else:
        db.add(AdminConfigDB(
            key="rbac_role_permissions",
            value=json.dumps(matrix, ensure_ascii=False),
            description="Ma trận phân quyền chi tiết theo vai trò (RBAC)",
        ))
    db.add(AdminAuditLogDB(
        actor_email=req.actor_email or "quizgen.ai.team@gmail.com",
        action="ADMIN_UPDATE_RBAC_MATRIX",
        detail="Quản trị viên đã cập nhật ma trận phân quyền chi tiết theo vai trò.",
        severity="warning",
    ))
    db.commit()
    return {"status": "success", "matrix": matrix}


@router.get("/users/{user_id}/permissions")
def get_user_permissions(user_id: str, db: Session = Depends(get_db)):
    matrix = _load_rbac_matrix(db)
    with get_auth_connection() as conn:
        _ensure_auth_custom_perm_column(conn)
        u = conn.execute(
            "SELECT id, email, role, custom_permissions_json, custom_quota_exams, custom_quota_storage_mb FROM users WHERE id = ? OR lower(email) = ?",
            (user_id, user_id.lower()),
        ).fetchone()
        if not u:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
        custom_perms: Dict[str, Any] = {}
        if u["custom_permissions_json"]:
            try:
                custom_perms = json.loads(u["custom_permissions_json"])
            except Exception:
                pass
        role = u["role"] or "lecturer"
        base_perms = matrix.get(role, matrix["lecturer"])
        effective = {k: (custom_perms[k] if k in custom_perms and custom_perms[k] is not None else v) for k, v in base_perms.items()}
        return {
            "status": "success",
            "userId": u["id"],
            "email": u["email"],
            "role": role,
            "catalog": PERMISSION_CATALOG,
            "rolePermissions": base_perms,
            "customPermissions": custom_perms,
            "effectivePermissions": effective,
            "customQuotaExams": u["custom_quota_exams"],
            "customQuotaStorageMb": u["custom_quota_storage_mb"],
        }


@router.put("/users/{user_id}/permissions")
def update_user_permissions(user_id: str, req: UserPermissionsUpdateRequest, db: Session = Depends(get_db)):
    clean_custom = {k: v for k, v in req.custom_permissions.items() if v is not None}
    with get_auth_connection() as conn:
        _ensure_auth_custom_perm_column(conn)
        u = conn.execute("SELECT id, email FROM users WHERE id = ? OR lower(email) = ?", (user_id, user_id.lower())).fetchone()
        if not u:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
        conn.execute(
            "UPDATE users SET custom_permissions_json = ?, custom_quota_exams = ?, custom_quota_storage_mb = ?, updated_at = ? WHERE id = ?",
            (
                json.dumps(clean_custom, ensure_ascii=False),
                req.custom_quota_exams,
                req.custom_quota_storage_mb,
                datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
                u["id"],
            ),
        )
        conn.commit()
        target_email = u["email"]

    db.add(AdminAuditLogDB(
        actor_email=req.actor_email or "quizgen.ai.team@gmail.com",
        action="ADMIN_UPDATE_USER_PERMISSIONS",
        detail=f"Cập nhật quyền riêng ({len(clean_custom)} ngoại lệ) cho tài khoản {target_email}.",
        severity="warning",
    ))
    db.commit()
    return {"status": "success", "message": f"Đã lưu quyền tùy biến cho {target_email}.", "customPermissions": clean_custom}


@router.post("/users/{user_id}/revoke-session/{token_id}")
def revoke_single_user_session(user_id: str, token_id: str, db: Session = Depends(get_db)):
    with get_auth_connection() as conn:
        cur = conn.execute("UPDATE user_tokens SET revoked = 1 WHERE id = ? AND user_id = ?", (token_id, user_id))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên đăng nhập.")
    db.add(AdminAuditLogDB(
        actor_email="quizgen.ai.team@gmail.com",
        action="ADMIN_REVOKE_SINGLE_SESSION",
        detail=f"Thu hồi phiên đăng nhập {token_id} của user {user_id}.",
        severity="warning",
    ))
    db.commit()
    return {"status": "success", "message": "Đã đăng xuất thiết bị này từ xa."}


def _read_json_list(path: str) -> List[Dict[str, Any]]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_json_list(path: str, data: List[Dict[str, Any]]):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


@router.get("/moderation/overview")
def get_moderation_overview():
    posts = _read_json_list(FORUM_POSTS_PATH)
    qgroups = _read_json_list(QGROUPS_PATH)
    docs: List[Dict[str, Any]] = []
    d_conn = get_doc_connection()
    if d_conn:
        with d_conn:
            for dr in d_conn.execute(
                "SELECT id, user_id, name, total_pages, status, is_shared, sharing_scope, is_approved, created_at FROM documents ORDER BY created_at DESC LIMIT 50"
            ).fetchall():
                docs.append(dict(dr))
    return {
        "status": "success",
        "forumPosts": posts[:50],
        "qgroups": [
            {
                "id": g.get("id"),
                "code": g.get("code"),
                "name": g.get("name"),
                "department": g.get("department"),
                "ownerEmail": g.get("ownerEmail"),
                "ownerName": g.get("ownerName"),
                "memberCount": len(g.get("members") or []),
                "messageCount": len(g.get("messages") or []),
                "isLocked": bool(g.get("isLocked", False)),
            }
            for g in qgroups[:50]
        ],
        "documents": docs,
    }


@router.post("/moderation/forum/{post_id}/action")
def moderate_forum_post(post_id: str, req: ModerationActionRequest, db: Session = Depends(get_db)):
    posts = _read_json_list(FORUM_POSTS_PATH)
    idx = next((i for i, p in enumerate(posts) if str(p.get("id")) == post_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết Diễn đàn.")

    title = posts[idx].get("title") or post_id
    if req.action == "delete":
        posts.pop(idx)
    elif req.action == "pin":
        posts[idx]["isPinned"] = True
    elif req.action == "unpin":
        posts[idx]["isPinned"] = False
    elif req.action == "hide":
        posts[idx]["isHidden"] = True
    elif req.action == "unhide":
        posts[idx]["isHidden"] = False
    else:
        raise HTTPException(status_code=400, detail="Hành động không hợp lệ.")

    _write_json_list(FORUM_POSTS_PATH, posts)
    db.add(AdminAuditLogDB(
        actor_email=req.actor_email or "quizgen.ai.team@gmail.com",
        action=f"ADMIN_MODERATE_FORUM_{req.action.upper()}",
        detail=f"Kiểm duyệt bài viết '{title}' ({req.action}). {req.reason or ''}".strip(),
        severity="critical" if req.action == "delete" else "warning",
    ))
    db.commit()
    return {"status": "success", "message": f"Đã thực hiện '{req.action}' trên bài viết."}


@router.post("/moderation/qgroups/{group_id}/action")
def moderate_qgroup(group_id: str, req: ModerationActionRequest, db: Session = Depends(get_db)):
    qgroups = _read_json_list(QGROUPS_PATH)
    idx = next((i for i, g in enumerate(qgroups) if str(g.get("id")) == group_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm Q-Group.")

    gname = qgroups[idx].get("name") or group_id
    if req.action == "delete":
        qgroups.pop(idx)
    elif req.action == "lock":
        qgroups[idx]["isLocked"] = True
    elif req.action == "unlock":
        qgroups[idx]["isLocked"] = False
    else:
        raise HTTPException(status_code=400, detail="Hành động không hợp lệ.")

    _write_json_list(QGROUPS_PATH, qgroups)
    db.add(AdminAuditLogDB(
        actor_email=req.actor_email or "quizgen.ai.team@gmail.com",
        action=f"ADMIN_MODERATE_QGROUP_{req.action.upper()}",
        detail=f"Kiểm duyệt nhóm Q-Group '{gname}' ({req.action}).",
        severity="critical" if req.action == "delete" else "warning",
    ))
    db.commit()
    return {"status": "success", "message": f"Đã thực hiện '{req.action}' trên nhóm {gname}."}


@router.post("/moderation/documents/{doc_id}/action")
def moderate_document(doc_id: str, req: ModerationActionRequest, db: Session = Depends(get_db)):
    d_conn = get_doc_connection()
    if not d_conn:
        raise HTTPException(status_code=500, detail="Không thể kết nối CSDL tài liệu.")
    with d_conn:
        row = d_conn.execute("SELECT id, name FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
        doc_name = row["name"]
        if req.action == "approve":
            d_conn.execute("UPDATE documents SET is_approved = 1, is_shared = 1, approved_by = ? WHERE id = ?", (req.actor_email or "Admin", doc_id))
        elif req.action == "unapprove":
            d_conn.execute("UPDATE documents SET is_approved = 0, is_shared = 0 WHERE id = ?", (doc_id,))
        elif req.action == "delete":
            d_conn.execute("DELETE FROM document_chunks WHERE document_id = ?", (doc_id,))
            d_conn.execute("DELETE FROM document_chapters WHERE document_id = ?", (doc_id,))
            d_conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        else:
            raise HTTPException(status_code=400, detail="Hành động không hợp lệ.")
        d_conn.commit()

    db.add(AdminAuditLogDB(
        actor_email=req.actor_email or "quizgen.ai.team@gmail.com",
        action=f"ADMIN_MODERATE_DOC_{req.action.upper()}",
        detail=f"Kiểm duyệt giáo trình '{doc_name}' ({req.action}).",
        severity="critical" if req.action == "delete" else "info",
    ))
    db.commit()
    return {"status": "success", "message": f"Đã thực hiện '{req.action}' đối với giáo trình '{doc_name}'."}


@router.get("/finance/vat-report")
def get_vat_12_months_report(
    year: int = Query(datetime.utcnow().year),
    vat_rate: Optional[float] = Query(None),
    db: Session = Depends(get_db),
):
    if vat_rate is None:
        row = db.execute(select(AdminConfigDB).filter_by(key="system_master_config")).scalar_one_or_none()
        vat_rate = 8.0
        if row and row.value:
            try:
                vat_rate = float(json.loads(row.value).get("vat_rate_percent", 8.0))
            except Exception:
                pass

    months = [
        {"month": m, "label": f"Tháng {m:02d}/{year}", "ordersCount": 0, "grossVnd": 0, "netVnd": 0, "vatVnd": 0}
        for m in range(1, 13)
    ]
    p_conn = get_payment_connection()
    if p_conn:
        with p_conn:
            for r in p_conn.execute("SELECT amount_vnd, paid_at, created_at FROM orders WHERE status = 'COMPLETED'").fetchall():
                dt_str = str(r["paid_at"] or r["created_at"] or "")
                try:
                    dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00")).replace(tzinfo=None)
                except Exception:
                    continue
                if dt.year == year:
                    m_idx = dt.month - 1
                    gross = int(r["amount_vnd"] or 0)
                    net = round(gross / (1 + vat_rate / 100.0)) if vat_rate > 0 else gross
                    vat_amt = gross - net
                    months[m_idx]["ordersCount"] += 1
                    months[m_idx]["grossVnd"] += gross
                    months[m_idx]["netVnd"] += net
                    months[m_idx]["vatVnd"] += vat_amt

    return {
        "status": "success",
        "year": year,
        "vatRatePercent": vat_rate,
        "totalGrossVnd": sum(x["grossVnd"] for x in months),
        "totalNetVnd": sum(x["netVnd"] for x in months),
        "totalVatVnd": sum(x["vatVnd"] for x in months),
        "totalOrders": sum(x["ordersCount"] for x in months),
        "months": months,
    }


@router.get("/finance/vouchers")
def list_vouchers():
    p_conn = get_payment_connection()
    if not p_conn:
        return {"status": "success", "vouchers": []}
    with p_conn:
        _ensure_vouchers_table(p_conn)
        rows = p_conn.execute("SELECT * FROM vouchers ORDER BY created_at DESC").fetchall()
        return {"status": "success", "vouchers": [dict(r) for r in rows]}


@router.post("/finance/vouchers")
def create_voucher(req: CreateVoucherRequest, db: Session = Depends(get_db)):
    clean_code = req.code.strip().upper()
    if not clean_code or req.discount_percent <= 0 or req.discount_percent > 100:
        raise HTTPException(status_code=400, detail="Mã voucher hoặc % giảm giá (1-100%) không hợp lệ.")
    p_conn = get_payment_connection()
    if not p_conn:
        raise HTTPException(status_code=500, detail="Không thể kết nối payment.db.")
    vid = f"vch-{uuid.uuid4().hex[:8]}"
    now_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    with p_conn:
        _ensure_vouchers_table(p_conn)
        if p_conn.execute("SELECT id FROM vouchers WHERE code = ?", (clean_code,)).fetchone():
            raise HTTPException(status_code=400, detail=f"Mã {clean_code} đã tồn tại.")
        p_conn.execute(
            "INSERT INTO vouchers (id, code, discount_percent, max_uses, used_count, expires_at, is_active, description, created_at) VALUES (?, ?, ?, ?, 0, ?, 1, ?, ?)",
            (vid, clean_code, req.discount_percent, req.max_uses, req.expires_at, req.description or "", now_str),
        )
        p_conn.commit()
    db.add(AdminAuditLogDB(
        actor_email=req.actor_email or "quizgen.ai.team@gmail.com",
        action="ADMIN_CREATE_VOUCHER",
        detail=f"Phát hành mã ưu đãi {clean_code} (-{req.discount_percent}%, tối đa {req.max_uses} lượt).",
        severity="info",
    ))
    db.commit()
    return {"status": "success", "code": clean_code}


@router.delete("/finance/vouchers/{voucher_id}")
def delete_voucher(voucher_id: str, db: Session = Depends(get_db)):
    p_conn = get_payment_connection()
    if not p_conn:
        raise HTTPException(status_code=500, detail="Không thể kết nối payment.db.")
    with p_conn:
        _ensure_vouchers_table(p_conn)
        p_conn.execute("DELETE FROM vouchers WHERE id = ? OR code = ?", (voucher_id, voucher_id))
        p_conn.commit()
    db.add(AdminAuditLogDB(
        actor_email="quizgen.ai.team@gmail.com",
        action="ADMIN_DELETE_VOUCHER",
        detail=f"Thu hồi mã ưu đãi {voucher_id}.",
        severity="warning",
    ))
    db.commit()
    return {"status": "success"}
