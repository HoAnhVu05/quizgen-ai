import json
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select

from ..database import get_db, DATABASE_URL
from ..models import AdminAuditLogDB, AdminConfigDB
from ..shared import (
    BASE_DIR,
    DOC_DB_PATH,
    is_postgres_active,
    get_auth_connection,
    get_doc_connection,
    get_exam_connection,
    get_payment_connection,
)
from shared.db_compat import open_db_connection, read_social_store, write_social_store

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
    try:
        if is_postgres_active():
            cols = {
                str(r[0]).lower()
                for r in conn.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = 'users'"
                ).fetchall()
            }
        else:
            cols = {str(r[1]).lower() for r in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "custom_permissions_json" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN custom_permissions_json TEXT")
            conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass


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
        row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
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
                datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S"),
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
        cur = conn.execute("UPDATE user_tokens SET revoked = TRUE WHERE id = ? AND user_id = ?", (token_id, user_id))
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
    return read_social_store(path)


def _write_json_list(path: str, data: List[Dict[str, Any]]):
    write_social_store(path, data)


@router.get("/moderation/overview")
def get_moderation_overview():
    docs: List[Dict[str, Any]] = []
    d_conn = get_doc_connection()
    if d_conn:
        with d_conn:
            for dr in d_conn.execute(
                "SELECT id, user_id, name, total_pages, status, is_shared, sharing_scope, is_approved, "
                "lineage_id, version_number, is_active_version, created_at "
                "FROM documents WHERE COALESCE(status, 'ready') NOT IN ("
                "'screening', 'awaiting_ocr_confirm', 'awaiting_lineage_confirm', 'cancelled', 'quarantined', 'appealing', 'rejected_final'"
                ") "
                "ORDER BY created_at DESC LIMIT 50"
            ).fetchall():
                docs.append(dict(dr))
    return {
        "status": "success",
        "documents": docs,
    }


@router.post("/moderation/documents/{doc_id}/action")
def moderate_document(doc_id: str, req: ModerationActionRequest, db: Session = Depends(get_db)):
    safe_doc_id = (doc_id or "").strip()
    if not safe_doc_id or not re.fullmatch(r"[A-Za-z0-9._-]+", safe_doc_id) or ".." in safe_doc_id:
        raise HTTPException(status_code=400, detail="Mã định danh tài liệu không hợp lệ.")

    d_conn = open_db_connection(
        DOC_DB_PATH,
        search_path="documents,social,auth,public",
        database_url=DATABASE_URL,
        readonly=False,
    )
    if not d_conn:
        raise HTTPException(status_code=500, detail="Không thể kết nối CSDL tài liệu.")

    if req.action not in ("approve", "unapprove", "delete"):
        d_conn.close()
        raise HTTPException(status_code=400, detail="Hành động không hợp lệ.")

    with d_conn:
        row = d_conn.execute("SELECT id, name FROM documents WHERE id = ?", (safe_doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
        doc_name = row["name"]
        if req.action == "approve":
            d_conn.execute(
                "UPDATE documents SET is_approved = 1, is_shared = 1, "
                "sharing_scope = CASE WHEN COALESCE(sharing_scope, 'private') IN ('', 'private') THEN 'department' ELSE sharing_scope END, "
                "approved_by = ? WHERE id = ?",
                (req.actor_email or "Admin", safe_doc_id),
            )
            d_conn.commit()
        elif req.action == "unapprove":
            d_conn.execute(
                "UPDATE documents SET is_approved = 0, is_shared = 0, sharing_scope = 'private' WHERE id = ?",
                (safe_doc_id,),
            )
            d_conn.commit()
        elif req.action == "delete":
            deleted_via_service = False
            doc_svc_url = os.getenv("DOCUMENT_SERVICE_URL", "http://127.0.0.1:8002").rstrip("/")
            if "document-service" in doc_svc_url and not os.path.exists("/.dockerenv"):
                doc_svc_url = "http://127.0.0.1:8002"
            headers: Dict[str, str] = {
                "X-User-Id": "usr-adm-quizgen",
                "X-User-Role": "admin",
                "X-User-Email": req.actor_email or "quizgen.ai.team@gmail.com",
            }
            gw_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
            if gw_secret:
                headers["X-Internal-Gateway-Secret"] = gw_secret
            try:
                with httpx.Client(timeout=15.0) as client:
                    resp = client.delete(f"{doc_svc_url}/documents/{safe_doc_id}", headers=headers)
                    if resp.status_code == 200:
                        deleted_via_service = True
            except Exception:
                deleted_via_service = False

            if not deleted_via_service:
                meta_row = d_conn.execute(
                    "SELECT lineage_id, is_active_version FROM documents WHERE id = ?",
                    (safe_doc_id,),
                ).fetchone()
                eff_lineage = (meta_row["lineage_id"] if meta_row and meta_row["lineage_id"] else safe_doc_id)
                was_active = bool(meta_row and int(meta_row["is_active_version"] or 0) == 1)
                d_conn.execute("DELETE FROM document_chunks WHERE document_id = ?", (safe_doc_id,))
                d_conn.execute("DELETE FROM document_chapters WHERE document_id = ?", (safe_doc_id,))
                d_conn.execute("DELETE FROM documents WHERE id = ?", (safe_doc_id,))
                if was_active and eff_lineage:
                    next_sib = d_conn.execute(
                        "SELECT id FROM documents WHERE (lineage_id = ? OR id = ?) AND LOWER(COALESCE(status, '')) = 'ready' "
                        "ORDER BY COALESCE(version_number, 1) DESC, created_at DESC LIMIT 1",
                        (eff_lineage, eff_lineage),
                    ).fetchone()
                    if next_sib:
                        d_conn.execute(
                            "UPDATE documents SET is_active_version = CASE WHEN id = ? THEN 1 ELSE 0 END "
                            "WHERE lineage_id = ? OR id = ?",
                            (next_sib["id"], eff_lineage, eff_lineage),
                        )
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
    year: int = Query(datetime.now(timezone.utc).replace(tzinfo=None).year),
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
            for r in p_conn.execute("SELECT amount_vnd, bank_reference, paid_at, created_at FROM orders WHERE status = 'COMPLETED'").fetchall():
                if str(r["bank_reference"] or "").upper().startswith("ADMIN_"):
                    continue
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
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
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
