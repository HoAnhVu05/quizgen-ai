import os
import time
import uuid
import sqlite3
import httpx
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import select, desc, or_

from ..database import get_db, SessionLocal
from ..models import AdminAuditLogDB, AdminConfigDB
from ..auth import get_current_admin
from ..shared import (
    BASE_DIR,
    AUTH_DB_PATH,
    DOC_DB_PATH,
    EXAM_DB_PATH,
    PAYMENT_DB_PATH,
    ROOT_ADMIN_EMAIL,
    SERVICES_CONFIG,
    is_postgres_active,
    get_from_analytics_cache,
    set_to_analytics_cache,
    get_auth_connection,
    get_doc_connection,
    get_exam_connection,
    get_payment_connection,
    LockUserRequest,
    UpdateUserRoleRequest,
    CreateUserRequest,
    UpdatePinRequest,
    VerifyPinRequest,
    CreateAuditLogRequest,
    UpdateThemeRequest,
    GrantPlanRequest,
    BulkGrantPlanRequest,
    BulkLockUsersRequest,
    BulkUnlockUsersRequest,
    ImportUserItem,
    ImportUsersBatchRequest,
    AdminResetPasswordRequest,
)

router = APIRouter()


def _ensure_user_columns(conn):
    """Đảm bảo bảng users có đủ các cột gói cước và xóa mềm (an toàn transaction cho cả PostgreSQL và SQLite)."""
    try:
        if is_postgres_active():
            existing_cols = {
                str(r[0]).lower()
                for r in conn.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = 'users'"
                ).fetchall()
            }
        else:
            existing_cols = {str(r[1]).lower() for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        existing_cols = set()

    for col in [
        "plan_tier VARCHAR(30) DEFAULT 'free'",
        "plan_expires_at TIMESTAMP",
        "custom_quota_exams INTEGER",
        "custom_quota_storage_mb INTEGER",
        "deleted_at TIMESTAMP",
        "deleted_by VARCHAR(100)",
        "delete_reason TEXT",
        "verification_status VARCHAR(30) DEFAULT 'approved'",
        "proof_file_url TEXT",
        "proof_file_name VARCHAR(255)",
        "proof_note TEXT",
        "reject_reason TEXT",
        "reviewed_by VARCHAR(100)",
        "reviewed_at TIMESTAMP",
    ]:
        col_name = col.split()[0].lower()
        if existing_cols and col_name in existing_cols:
            continue
        try:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col}")
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass

    try:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS user_role_profiles (
                id VARCHAR(64) PRIMARY KEY,
                user_id VARCHAR(50) NOT NULL,
                portal_scope VARCHAR(20) NOT NULL,
                scoped_user_id VARCHAR(64) UNIQUE NOT NULL,
                full_name VARCHAR(100) NOT NULL DEFAULT '',
                academic_title VARCHAR(20) DEFAULT '',
                staff_id VARCHAR(60) DEFAULT '',
                academic_position VARCHAR(120) DEFAULT '',
                university VARCHAR(150) NOT NULL DEFAULT '',
                faculty VARCHAR(160) DEFAULT '',
                department VARCHAR(150) NOT NULL DEFAULT '',
                phone_number VARCHAR(32) DEFAULT '',
                office_room VARCHAR(80) DEFAULT '',
                primary_subjects VARCHAR(240) DEFAULT '',
                research_interests VARCHAR(300) DEFAULT '',
                bio TEXT DEFAULT '',
                avatar_url TEXT,
                created_at TIMESTAMP,
                updated_at TIMESTAMP
            )"""
        )
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass


_ROLE_PROFILE_FIELDS = (
    "full_name",
    "academic_title",
    "staff_id",
    "academic_position",
    "university",
    "faculty",
    "department",
    "phone_number",
    "office_room",
    "primary_subjects",
    "research_interests",
    "bio",
    "avatar_url",
)


def _sync_role_profiles_on_switch(conn, user_id: str, old_role: str, new_role: str, now_str: str) -> None:
    """Bảo toàn hồ sơ tư cách cũ và nạp/khởi tạo lười hồ sơ tư cách mới hoàn toàn độc lập."""
    _ensure_user_columns(conn)
    old_scope = "student" if (old_role or "").strip().lower() == "student" else "staff"
    new_scope = "student" if (new_role or "").strip().lower() == "student" else "staff"

    row = conn.execute(
        "SELECT id, full_name, academic_title, staff_id, academic_position, university, faculty, department, "
        "phone_number, office_room, primary_subjects, research_interests, bio, avatar_url "
        "FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if not row:
        return

    # 1. Lưu snapshot hồ sơ của tư cách cũ trước khi chuyển
    old_prof = conn.execute(
        "SELECT id FROM user_role_profiles WHERE user_id = ? AND portal_scope = ?",
        (user_id, old_scope),
    ).fetchone()
    if old_prof:
        conn.execute(
            "UPDATE user_role_profiles SET full_name=?, academic_title=?, staff_id=?, academic_position=?, "
            "university=?, faculty=?, department=?, phone_number=?, office_room=?, primary_subjects=?, "
            "research_interests=?, bio=?, avatar_url=?, updated_at=? WHERE id=?",
            (
                row["full_name"] or "",
                row["academic_title"] or "",
                row["staff_id"] or "",
                row["academic_position"] or "",
                row["university"] or "",
                row["faculty"] or "",
                row["department"] or "",
                row["phone_number"] or "",
                row["office_room"] or "",
                row["primary_subjects"] or "",
                row["research_interests"] or "",
                row["bio"] or "",
                row["avatar_url"] or "",
                now_str,
                old_prof["id"],
            ),
        )
    else:
        conn.execute(
            "INSERT INTO user_role_profiles (id, user_id, portal_scope, scoped_user_id, full_name, academic_title, "
            "staff_id, academic_position, university, faculty, department, phone_number, office_room, "
            "primary_subjects, research_interests, bio, avatar_url, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"prof-{user_id}-{old_scope}"[:64],
                user_id,
                old_scope,
                user_id,
                row["full_name"] or "",
                row["academic_title"] or "",
                row["staff_id"] or "",
                row["academic_position"] or "",
                row["university"] or "",
                row["faculty"] or "",
                row["department"] or "",
                row["phone_number"] or "",
                row["office_room"] or "",
                row["primary_subjects"] or "",
                row["research_interests"] or "",
                row["bio"] or "",
                row["avatar_url"] or "",
                now_str,
                now_str,
            ),
        )

    if old_scope == new_scope:
        return

    # 2. Nạp hoặc khởi tạo lười hồ sơ tư cách mới với scoped_user_id tách biệt hoàn toàn
    new_prof = conn.execute(
        "SELECT full_name, academic_title, staff_id, academic_position, university, faculty, department, "
        "phone_number, office_room, primary_subjects, research_interests, bio, avatar_url "
        "FROM user_role_profiles WHERE user_id = ? AND portal_scope = ?",
        (user_id, new_scope),
    ).fetchone()
    if new_prof:
        target_vals = dict(new_prof)
    else:
        suffix = "__stu" if new_scope == "student" else "__staff"
        target_vals = {
            "full_name": row["full_name"] or "",
            "academic_title": "Sinh viên" if new_scope == "student" else "TS.",
            "staff_id": "",
            "academic_position": "",
            "university": row["university"] or "",
            "faculty": "",
            "department": "",
            "phone_number": "",
            "office_room": "",
            "primary_subjects": "",
            "research_interests": "",
            "bio": "",
            "avatar_url": "",
        }
        conn.execute(
            "INSERT INTO user_role_profiles (id, user_id, portal_scope, scoped_user_id, full_name, academic_title, "
            "staff_id, academic_position, university, faculty, department, phone_number, office_room, "
            "primary_subjects, research_interests, bio, avatar_url, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"prof-{user_id}-{new_scope}"[:64],
                user_id,
                new_scope,
                f"{user_id}{suffix}"[:64],
                target_vals["full_name"],
                target_vals["academic_title"],
                "",
                "",
                target_vals["university"],
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                now_str,
                now_str,
            ),
        )

    # 3. Chiếu hồ sơ mới lên users để giao diện và truy vấn tương thích ngược hiển thị đúng tư cách mới
    conn.execute(
        "UPDATE users SET full_name=?, academic_title=?, staff_id=?, academic_position=?, university=?, "
        "faculty=?, department=?, phone_number=?, office_room=?, primary_subjects=?, research_interests=?, "
        "bio=?, avatar_url=?, updated_at=? WHERE id=?",
        (
            target_vals.get("full_name") or "",
            target_vals.get("academic_title") or "",
            target_vals.get("staff_id") or "",
            target_vals.get("academic_position") or "",
            target_vals.get("university") or "",
            target_vals.get("faculty") or "",
            target_vals.get("department") or "",
            target_vals.get("phone_number") or "",
            target_vals.get("office_room") or "",
            target_vals.get("primary_subjects") or "",
            target_vals.get("research_interests") or "",
            target_vals.get("bio") or "",
            target_vals.get("avatar_url") or "",
            now_str,
            user_id,
        ),
    )


def _auto_unlock_expired_users(conn) -> None:
    """Tự động mở khóa các tài khoản tạm khóa đã hết hạn trong auth.db (so sánh chuẩn UTC)."""
    now_iso = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    rows = conn.execute(
        "SELECT id, locked_until FROM users WHERE lock_type='temporary' AND locked_until IS NOT NULL AND COALESCE(status, 'active') != 'deleted' AND (status='locked' OR is_active=FALSE)"
    ).fetchall()
    for row in rows:
        raw_until = str(row["locked_until"] or "").strip()
        if not raw_until:
            continue
        norm_until = raw_until.replace("T", " ").rstrip("Z")[:19]
        if norm_until <= now_iso:
            conn.execute(
                """UPDATE users SET
                   status='active', is_active=TRUE, lock_type=NULL, lock_reason=NULL,
                   locked_until=NULL, locked_at=NULL, updated_at=?
                   WHERE id=?""",
                (now_iso, row["id"]),
            )
    conn.commit()


def _normalize_locked_until_utc(raw_val: Optional[str]) -> Optional[str]:
    """Chuẩn hóa chuỗi locked_until từ client về định dạng UTC 'YYYY-MM-DD HH:MM:SS' và kiểm tra phải ở tương lai."""
    if not raw_val or not raw_val.strip():
        return None
    cleaned = raw_val.strip()
    try:
        iso = cleaned.replace(" ", "T")
        if iso.endswith("Z"):
            iso = iso[:-1] + "+00:00"
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        raise HTTPException(status_code=400, detail="Định dạng thời gian mở khóa không hợp lệ.")
    if dt <= datetime.now(timezone.utc).replace(tzinfo=None):
        raise HTTPException(status_code=400, detail="Thời gian tự động mở khóa phải lớn hơn thời điểm hiện tại.")
    return dt.strftime("%Y-%m-%d %H:%M:%S")


@router.get("/users")
def list_real_users(
    role: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None)
):
    """Lấy danh sách người dùng thực tế 100% từ auth.db kèm trạng thái khóa / xóa mềm chi tiết"""
    with get_auth_connection() as conn:
        _auto_unlock_expired_users(conn)

        _ensure_user_columns(conn)

        sql = "SELECT id, email, full_name, academic_title, university, department, role, is_active, status, lock_type, lock_reason, locked_until, locked_at, deleted_at, deleted_by, delete_reason, created_at, plan_tier, plan_expires_at, custom_quota_exams, custom_quota_storage_mb, verification_status, proof_file_url, proof_file_name, proof_note, reject_reason FROM users WHERE 1=1"
        params = []

        if role and role != "all":
            sql += " AND role = ?"
            params.append(role)
        if status and status != "all":
            if status == "deleted":
                sql += " AND status = 'deleted'"
            elif status == "pending_approval":
                sql += " AND (status = 'pending_approval' OR verification_status = 'pending')"
            elif status == "locked":
                sql += " AND COALESCE(status, 'active') != 'deleted' AND (status = 'locked' OR is_active = FALSE)"
            else:
                sql += " AND (status = 'active' OR status IS NULL) AND is_active = TRUE"
        if search:
            s = f"%{search.strip()}%"
            sql += " AND (full_name LIKE ? OR email LIKE ? OR department LIKE ?)"
            params.extend([s, s, s])

        sql += " ORDER BY created_at DESC"
        rows = conn.execute(sql, params).fetchall()

        role_labels = {
            "admin": "Quản trị Hệ thống",
            "head_of_department": "Trưởng bộ môn",
            "lecturer": "Giảng viên",
            "student": "Học sinh / Sinh viên",
        }

        result = []
        for r in rows:
            u_status = r["status"] or ("active" if r["is_active"] else "locked")
            u_role = r["role"] or "lecturer"
            result.append({
                "id": r["id"],
                "email": r["email"],
                "fullName": r["full_name"],
                "academicTitle": r["academic_title"] or ("Sinh viên" if u_role == "student" else "TS."),
                "university": r["university"] or "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
                "department": r["department"] or "Khoa Công nghệ Thông tin",
                "role": u_role,
                "roleLabel": role_labels.get(u_role, "Giảng viên"),
                "status": u_status,
                "isActive": bool(r["is_active"]),
                "lockType": r["lock_type"],
                "lockReason": r["lock_reason"],
                "lockedUntil": r["locked_until"],
                "lockedAt": r["locked_at"],
                "deletedAt": r["deleted_at"],
                "deletedBy": r["deleted_by"],
                "deleteReason": r["delete_reason"],
                "createdAt": r["created_at"] or "Chưa rõ",
                "planTier": r["plan_tier"] or "free",
                "planExpiresAt": r["plan_expires_at"],
                "customQuotaExams": r["custom_quota_exams"],
                "customQuotaStorageMb": r["custom_quota_storage_mb"],
                "verificationStatus": r["verification_status"] or "approved",
                "proofFileUrl": r["proof_file_url"] or "",
                "proofFileName": r["proof_file_name"] or "",
                "proofNote": r["proof_note"] or "",
                "rejectReason": r["reject_reason"] or "",
            })
        return result

@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_real_user(req: CreateUserRequest, db: Session = Depends(get_db)):
    """Tạo tài khoản người dùng thực tế trực tiếp vào auth.db"""
    clean_email = req.email.strip().lower()
    clean_actor = (req.actor_email or "").strip().lower()

    if req.role == "admin" and clean_actor != ROOT_ADMIN_EMAIL:
        raise HTTPException(
            status_code=403,
            detail="Chỉ tài khoản Quản trị viên chính gốc (quizgen.ai.team@gmail.com) mới có quyền khởi tạo tài khoản vai trò Admin."
        )

    with get_auth_connection() as conn:
        _ensure_user_columns(conn)
        existing = conn.execute("SELECT id, status FROM users WHERE lower(email) = ?", (clean_email,)).fetchone()
        if existing:
            if existing["status"] == "deleted":
                raise HTTPException(
                    status_code=400,
                    detail="Email này thuộc tài khoản đã bị xóa mềm và đang nằm trong Thùng rác. Vui lòng vào mục 'Đã xóa (Thùng rác)' để Khôi phục tài khoản cùng toàn bộ dữ liệu cũ."
                )
            raise HTTPException(status_code=400, detail="Tài khoản email này đã tồn tại.")

        # Mã hóa mật khẩu tạm thời
        import bcrypt
        pwd_bytes = (req.password or "Admin@123456").encode('utf-8')[:72]
        pwd_hash = bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode('utf-8')

        uid = f"usr-{req.role[:3]}-{int(time.time())}"
        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            """INSERT INTO users 
               (id, email, password_hash, full_name, academic_title, university, department, role, is_active, status, created_at, updated_at) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, TRUE, ?, ?, ?)""",
            (
                uid, clean_email, pwd_hash, req.full_name.strip(), req.academic_title or "TS.",
                req.university or "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
                req.department or "Khoa Công nghệ Thông tin", req.role or "lecturer",
                "active", now_str, now_str
            )
        )
        conn.commit()

    # Ghi nhận Audit Log
    db.add(AdminAuditLogDB(
        actor_email="quizgen.ai.team@gmail.com",
        action="ADMIN_CREATE_USER",
        detail=f"Quản trị viên tạo người dùng thực tế mới: {clean_email} ({req.full_name}) vai trò {req.role}.",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã khởi tạo tài khoản {clean_email} thành công.",
        "user": {
            "id": uid,
            "email": clean_email,
            "fullName": req.full_name,
            "role": req.role,
            "status": "active"
        }
    }

@router.post("/users/{user_id}/lock")
def lock_user_endpoint(user_id: str, req: LockUserRequest, db: Session = Depends(get_db)):
    """
    Quản trị viên khóa tài khoản:
    - Loại khóa: 'temporary' (tạm khóa có ngày giờ) hoặc 'permanent' (khóa vĩnh viễn)
    - Nhập lý do bắt buộc
    - Lập tức thu hồi phiên đăng nhập để tài khoản bị khóa bị đăng xuất ngay lập tức
    """
    if not req.lock_reason or not req.lock_reason.strip():
        raise HTTPException(status_code=400, detail="Vui lòng nhập lý do khóa tài khoản.")

    with get_auth_connection() as conn:
        user = conn.execute("SELECT id, email, role, status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
        if user["status"] == "deleted":
            raise HTTPException(status_code=400, detail="Tài khoản đang ở trong Thùng rác (đã xóa mềm). Vui lòng khôi phục trước khi khóa/mở khóa.")

        if user["email"] == "quizgen.ai.team@gmail.com":
            raise HTTPException(status_code=400, detail="Không thể khóa Super Admin hệ thống.")

        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
        locked_until_str = None
        if req.lock_type == "temporary":
            if not req.locked_until or not req.locked_until.strip():
                raise HTTPException(status_code=400, detail="Vui lòng chọn thời gian tự động mở khóa cho hình thức tạm khóa.")
            locked_until_str = _normalize_locked_until_utc(req.locked_until)

        # 1. Cập nhật trạng thái khóa
        conn.execute(
            """UPDATE users SET 
               status = 'locked', 
               is_active = FALSE, 
               lock_type = ?, 
               lock_reason = ?, 
               locked_until = ?, 
               locked_at = ?,
               updated_at = ?
               WHERE id = ?""",
            (req.lock_type, req.lock_reason.strip(), locked_until_str, now_str, now_str, user_id)
        )

        # 2. Thu hồi toàn bộ token của tài khoản để kích hoạt đăng xuất lập tức
        conn.execute("UPDATE user_tokens SET revoked = TRUE WHERE user_id = ?", (user_id,))
        conn.commit()

        user_email = user["email"]

    lock_label = "Tạm khóa" if req.lock_type == "temporary" else "Khóa vĩnh viễn"
    if locked_until_str:
        vn_until = (datetime.strptime(locked_until_str, "%Y-%m-%d %H:%M:%S") + timedelta(hours=7)).strftime("%H:%M %d/%m/%Y")
        time_label = f" đến {vn_until} (giờ VN)"
    else:
        time_label = ""
    log_detail = f"Quản trị viên đã {lock_label} tài khoản {user_email}{time_label}. Lý do: {req.lock_reason.strip()}."

    db.add(AdminAuditLogDB(
        actor_email="quizgen.ai.team@gmail.com",
        action="ADMIN_LOCK_USER",
        detail=log_detail,
        severity="critical"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã {lock_label.lower()} tài khoản {user_email} thành công.",
        "userId": user_id,
        "lockType": req.lock_type,
        "lockReason": req.lock_reason,
        "lockedUntil": locked_until_str
    }

def _clear_user_upload_guard_state(user_ids: List[str]) -> None:
    """Dọn sạch Redis upload_cooldown + auth:session_barrier và đánh dấu đã xử lý các Strike 24h trong document_abuse_logs."""
    clean_ids = [str(uid).strip() for uid in (user_ids or []) if str(uid).strip()]
    if not clean_ids:
        return

    # 1. Xóa Redis upload_cooldown & auth:session_barrier
    try:
        import redis
        redis_url = os.getenv("REDIS_URL")
        if redis_url:
            r_client = redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1.5, socket_timeout=1.5)
        else:
            r_client = redis.Redis(
                host=os.getenv("REDIS_HOST", "localhost"),
                port=int(os.getenv("REDIS_PORT", "6379")),
                db=int(os.getenv("REDIS_DB", "0")),
                password=os.getenv("REDIS_PASSWORD") or None,
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
            )
        keys_to_del: List[str] = []
        for uid in clean_ids:
            keys_to_del.append(f"upload_cooldown:{uid}")
            keys_to_del.append(f"auth:session_barrier:{uid}")
        if keys_to_del:
            r_client.delete(*keys_to_del)
    except Exception:
        pass

    # 2. Đánh dấu các bản ghi document_abuse_logs unresolved là resolved = 1
    try:
        with get_doc_connection() as d_conn:
            for uid in clean_ids:
                d_conn.execute(
                    "UPDATE document_abuse_logs SET resolved = 1 WHERE user_id = ? AND resolved = 0",
                    (uid,),
                )
            d_conn.commit()
    except Exception:
        pass


@router.post("/users/{user_id}/unlock")
def unlock_user_endpoint(user_id: str, db: Session = Depends(get_db)):
    """Quản trị viên mở khóa tài khoản bất cứ lúc nào"""
    with get_auth_connection() as conn:
        user = conn.execute("SELECT id, email, status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
        if user["status"] == "deleted":
            raise HTTPException(status_code=400, detail="Tài khoản đang ở trong Thùng rác (đã xóa mềm). Hãy dùng chức năng Khôi phục thay vì Mở khóa.")

        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """UPDATE users SET 
               status = 'active', 
               is_active = TRUE, 
               lock_type = NULL, 
               lock_reason = NULL, 
               locked_until = NULL, 
               locked_at = NULL,
               updated_at = ?
               WHERE id = ?""",
            (now_str, user_id)
        )
        conn.commit()
        user_email = user["email"]

    _clear_user_upload_guard_state([user_id])

    db.add(AdminAuditLogDB(
        actor_email="quizgen.ai.team@gmail.com",
        action="ADMIN_UNLOCK_USER",
        detail=f"Quản trị viên đã mở khóa khôi phục quyền truy cập cho tài khoản {user_email}.",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã mở khóa tài khoản {user_email} thành công.",
        "userId": user_id
    }

@router.post("/users/{user_id}/reset-password")
@router.post("/admin/users/{user_id}/reset-password")
def reset_user_password_endpoint(user_id: str, req: AdminResetPasswordRequest, db: Session = Depends(get_db)):
    """
    Đặt lại mật khẩu tùy biến cho người dùng (hoặc chính tài khoản Quản trị viên)
    và tùy chọn đăng xuất tài khoản khỏi tất cả các thiết bị khác.
    """
    if not req.new_password or len(req.new_password.strip()) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu mới phải có độ dài tối thiểu 6 ký tự."
        )

    clean_actor = (req.actor_email or "").strip().lower()
    clean_target = user_id.strip()

    with get_auth_connection() as conn:
        user = conn.execute("SELECT id, email, role, full_name, status FROM users WHERE id = ?", (clean_target,)).fetchone()
        if not user:
            user = conn.execute("SELECT id, email, role, full_name, status FROM users WHERE lower(email) = ?", (clean_target.lower(),)).fetchone()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài khoản người dùng.")
        if user["status"] == "deleted":
            raise HTTPException(status_code=400, detail="Tài khoản đang ở trong Thùng rác (đã xóa mềm). Vui lòng khôi phục trước khi đặt lại mật khẩu.")

        actual_user_id = user["id"]
        target_email = user["email"]
        target_role = user["role"]

        # Mã hóa mật khẩu bằng bcrypt
        import bcrypt
        pwd_bytes = req.new_password.strip().encode('utf-8')[:72]
        pwd_hash = bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode('utf-8')
        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (pwd_hash, now_str, actual_user_id)
        )

        revoked_sessions_count = 0
        if req.revoke_other_sessions:
            current_rf_hash = None
            if req.current_refresh_token and req.current_refresh_token.strip():
                import hashlib
                current_rf_hash = hashlib.sha256(req.current_refresh_token.strip().encode()).hexdigest()

            if current_rf_hash:
                cursor = conn.execute(
                    "UPDATE user_tokens SET revoked = TRUE WHERE user_id = ? AND token_hash != ? AND revoked = FALSE",
                    (actual_user_id, current_rf_hash)
                )
            else:
                cursor = conn.execute(
                    "UPDATE user_tokens SET revoked = TRUE WHERE user_id = ? AND revoked = FALSE",
                    (actual_user_id,)
                )
            revoked_sessions_count = cursor.rowcount if cursor else 0

        conn.commit()

    # Ghi nhận vào Security Audit Log
    revoke_note = f" (Đã thu hồi {revoked_sessions_count} phiên thiết bị khác)" if req.revoke_other_sessions else " (Không thu hồi phiên)"
    is_self = (clean_actor and clean_actor == target_email.lower())
    actor_label = "Chính Admin" if is_self else f"Quản trị viên ({clean_actor or 'quizgen.ai.team@gmail.com'})"

    db.add(AdminAuditLogDB(
        actor_email=clean_actor or "quizgen.ai.team@gmail.com",
        action="ADMIN_RESET_PASSWORD",
        detail=f"{actor_label} đã đặt lại mật khẩu cho tài khoản {target_email}{revoke_note}.",
        severity="critical" if target_role == "admin" else "warning"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã đặt lại mật khẩu thành công cho tài khoản {target_email}." + (f" Đã đăng xuất khỏi {revoked_sessions_count} phiên thiết bị khác." if req.revoke_other_sessions else ""),
        "userId": actual_user_id,
        "email": target_email,
        "revokedSessionsCount": revoked_sessions_count
    }

@router.put("/users/{user_id}/role")
def update_user_role_endpoint(user_id: str, req: UpdateUserRoleRequest, db: Session = Depends(get_db)):
    """Nâng / Hạ quyền vai trò (Admin, Trưởng bộ môn, Giảng viên) trực tiếp trong auth.db"""
    clean_actor = (req.actor_email or "").strip().lower()
    raw_role = (req.role or "").strip().lower()
    role_map = {
        "lecturer": "lecturer",
        "giảng viên": "lecturer",
        "giang vien": "lecturer",
        "head_of_department": "head_of_department",
        "hod": "head_of_department",
        "trưởng bộ môn": "head_of_department",
        "truong bo mon": "head_of_department",
        "student": "student",
        "học sinh / sinh viên": "student",
        "hoc sinh / sinh vien": "student",
        "hssv": "student",
        "hs/sv": "student",
        "sinh viên": "student",
        "học sinh": "student",
        "admin": "admin",
        "quản trị viên": "admin",
        "quan tri vien": "admin",
    }
    norm_role = role_map.get(raw_role, raw_role)
    if norm_role not in ("lecturer", "head_of_department", "admin", "student"):
        raise HTTPException(status_code=400, detail=f"Vai trò không hợp lệ: {req.role}")
    req.role = norm_role

    with get_auth_connection() as conn:
        user = conn.execute("SELECT id, email, role, status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
        if user["status"] == "deleted":
            raise HTTPException(status_code=400, detail="Tài khoản đang ở trong Thùng rác (đã xóa mềm). Vui lòng khôi phục trước khi thay đổi vai trò.")

        user_email = user["email"].strip().lower()

        # Không thể hạ quyền Quản trị viên tối cao (quizgen.ai.team@gmail.com)
        if user_email == ROOT_ADMIN_EMAIL and req.role != "admin":
            raise HTTPException(status_code=400, detail="Không thể hạ quyền Quản trị viên tối cao.")

        # Quy tắc bảo mật: Chỉ Quản trị viên chính gốc mới được cấp vai trò Admin
        if req.role == "admin" and clean_actor != ROOT_ADMIN_EMAIL:
            raise HTTPException(
                status_code=403,
                detail="Chỉ tài khoản Quản trị viên chính gốc (quizgen.ai.team@gmail.com) mới có quyền cấp vai trò Quản trị viên (Admin)."
            )

        # Quy tắc bảo mật: Tài khoản được cấp quyền Admin không được phép thay đổi vai trò của Admin khác
        if user["role"] == "admin" and clean_actor != ROOT_ADMIN_EMAIL and user_email != clean_actor:
            raise HTTPException(
                status_code=403,
                detail="Chỉ Quản trị viên chính gốc mới có quyền thay đổi vai trò của Quản trị viên khác."
            )

        old_role = user["role"]
        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
        _sync_role_profiles_on_switch(conn, user_id, old_role, req.role, now_str)
        revoke_ts = int(time.time())
        conn.execute(
            "UPDATE users SET role = ?, session_revoked_before = ?, updated_at = ? WHERE id = ?",
            (req.role, revoke_ts, now_str, user_id),
        )
        conn.commit()

    db.add(AdminAuditLogDB(
        actor_email=clean_actor or ROOT_ADMIN_EMAIL,
        action="ADMIN_UPDATE_USER_ROLE",
        detail=f"Thay đổi phân quyền tài khoản {user_email} từ '{old_role}' sang '{req.role}' (Bởi: {clean_actor or ROOT_ADMIN_EMAIL}).",
        severity="warning" if req.role == "admin" else "info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã cập nhật vai trò cho {user_email} thành {req.role}.",
        "userId": user_id,
        "newRole": req.role
    }


@router.post("/users/{user_id}/review-proof")
@router.post("/admin/users/{user_id}/review-proof")
def review_lecturer_proof(user_id: str, req: Dict[str, Any], db: Session = Depends(get_db)):
    """Admin phê duyệt hoặc từ chối hồ sơ minh chứng Giảng viên."""
    action = str(req.get("action") or "").strip().lower()
    reason = str(req.get("reason") or "").strip()
    clean_actor = str(req.get("actor_email") or ROOT_ADMIN_EMAIL).strip().lower()
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Hành động phải là 'approve' hoặc 'reject'.")

    with get_auth_connection() as conn:
        _ensure_user_columns(conn)
        user = conn.execute("SELECT id, email, full_name, role, status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản cần duyệt.")
        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
        if action == "approve":
            conn.execute(
                """UPDATE users
                   SET status = 'active', is_active = TRUE, verification_status = 'approved',
                       reject_reason = NULL, reviewed_by = ?, reviewed_at = ?, updated_at = ?
                   WHERE id = ?""",
                (clean_actor, now_str, now_str, user_id),
            )
            _sync_role_profiles_on_switch(conn, user_id, user["role"] or "lecturer", "lecturer", now_str)
        else:
            if not reason:
                reason = "Minh chứng chưa rõ ràng hoặc chưa hợp lệ."
            conn.execute(
                """UPDATE users
                   SET status = 'rejected', verification_status = 'rejected',
                       reject_reason = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ?
                   WHERE id = ?""",
                (reason, clean_actor, now_str, now_str, user_id),
            )
        conn.commit()
        user_email = user["email"]

    db.add(AdminAuditLogDB(
        actor_email=clean_actor or ROOT_ADMIN_EMAIL,
        action="ADMIN_APPROVE_LECTURER_PROOF" if action == "approve" else "ADMIN_REJECT_LECTURER_PROOF",
        detail=f"{'Phê duyệt' if action == 'approve' else 'Từ chối'} minh chứng Giảng viên cho {user_email}. {reason}".strip(),
        severity="info" if action == "approve" else "warning",
    ))
    db.commit()
    return {
        "status": "success",
        "action": action,
        "message": f"Đã {'phê duyệt' if action == 'approve' else 'từ chối'} hồ sơ minh chứng cho {user_email}.",
    }

def _normalize_granted_plan_tier(raw_plan: Optional[str]) -> str:
    raw = (raw_plan or "FREE").strip().upper()
    if raw in ["PRO", "STANDARD", "PRO_MONTH"]:
        return "PRO_MONTH"
    if raw in ["PRO_YEAR", "YEAR"]:
        return "PRO_YEAR"
    if raw == "ENTERPRISE":
        return "ENTERPRISE"
    if raw == "FREE":
        return "FREE"
    import re as _re
    if _re.fullmatch(r"[A-Z0-9_-]{2,40}", raw):
        return raw
    return "FREE"


@router.post("/users/{user_id}/grant-plan")
def grant_user_plan_endpoint(user_id: str, req: GrantPlanRequest, db: Session = Depends(get_db)):
    """Cấp gói dịch vụ và tùy biến Quota đặc quyền cho người dùng, đồng bộ trực tiếp sang auth.db và payment.db"""
    clean_actor = (req.actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL

    # Chuẩn hóa mã gói cước (giữ nguyên gói tùy biến như ULTRA, TEAM, v.v.)
    norm_tier = _normalize_granted_plan_tier(req.plan_tier)

    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

    expires_at_str = None
    if norm_tier != "FREE" and req.duration_days > 0:
        exp_date = now_dt + timedelta(days=req.duration_days)
        expires_at_str = exp_date.strftime("%Y-%m-%d %H:%M:%S")

    # Nếu hạ về FREE, reset quota về mặc định gói trải nghiệm nếu chưa truyền custom
    custom_quota_exams = req.custom_quota_exams if norm_tier != "FREE" else (req.custom_quota_exams if req.custom_quota_exams is not None else 2)
    custom_quota_storage_mb = req.custom_quota_storage_mb if norm_tier != "FREE" else (req.custom_quota_storage_mb if req.custom_quota_storage_mb is not None else 100)

    from shared.db_compat import resolve_canonical_account_ids, strip_scoped_user_suffix
    base_target_uid = strip_scoped_user_suffix(user_id)

    with get_auth_connection() as conn:
        user = conn.execute(
            "SELECT id, email, role, plan_tier FROM users WHERE id = ? OR id = ? LIMIT 1",
            (user_id, base_target_uid),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")

        canonical_uid = str(user["id"]).strip()
        user_email = user["email"].strip().lower()

        # Đảm bảo schema có đủ các cột (an toàn transaction)
        _ensure_user_columns(conn)

        conn.execute(
            """UPDATE users 
               SET plan_tier = ?, plan_expires_at = ?, custom_quota_exams = ?, custom_quota_storage_mb = ?, updated_at = ?
               WHERE id = ?""",
            (norm_tier, expires_at_str, custom_quota_exams, custom_quota_storage_mb, now_str, canonical_uid)
        )
        conn.commit()

    _, all_target_uids, _ = resolve_canonical_account_ids(
        canonical_uid,
        email=user_email,
        auth_db_path=AUTH_DB_PATH,
    )
    sync_uids = [u for u in all_target_uids if u] or [canonical_uid]

    # [ĐỒNG BỘ ĐẶC QUYỀN SANG payment.db] - Đảm bảo User thực sự sở hữu Subscription và Quotas trên cả base ID & scoped ID
    try:
        p_conn = get_payment_connection()
        if p_conn:
            p_cur = p_conn.cursor()
            ph_sync = ",".join("?" for _ in sync_uids)
            # 1. Hủy mọi subscription đang active trước đó của user (gồm cả __staff / __stu nếu có)
            p_cur.execute(
                f"UPDATE subscriptions SET status = 'cancelled' WHERE user_id IN ({ph_sync}) AND status = 'active'",
                tuple(sync_uids),
            )

            if norm_tier != "FREE":
                # Lấy thông tin plan tương ứng trong payment.db
                p_cur.execute("SELECT id, name FROM plans WHERE code = ? LIMIT 1", (norm_tier,))
                plan_row = p_cur.fetchone()
                if plan_row:
                    plan_id = plan_row["id"]
                else:
                    plan_id = "plan_pro_monthly" if norm_tier == "PRO_MONTH" else "plan_pro_yearly" if norm_tier == "PRO_YEAR" else "plan_enterprise"

                sub_id = f"sub_admin_{uuid.uuid4().hex[:12]}"
                p_cur.execute(
                    """INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at, created_at, updated_at)
                       VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?)""",
                    (sub_id, canonical_uid, plan_id, norm_tier, now_str, expires_at_str, now_str, now_str)
                )

                # Upsert user_quotas
                p_cur.execute("SELECT user_id FROM user_quotas WHERE user_id = ?", (canonical_uid,))
                q_row = p_cur.fetchone()
                reset_date = (now_dt + timedelta(days=30)).strftime("%Y-%m-%d")
                if q_row:
                    p_cur.execute(
                        f"UPDATE user_quotas SET plan_code = ?, updated_at = ? WHERE user_id IN ({ph_sync})",
                        (norm_tier, now_str, *sync_uids),
                    )
                else:
                    p_cur.execute(
                        """INSERT INTO user_quotas (user_id, plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date, updated_at)
                           VALUES (?, ?, 0, 0, 0, ?, ?)""",
                        (canonical_uid, norm_tier, reset_date, now_str)
                    )
            else:
                # Trả về FREE trong user_quotas trên mọi ID liên kết
                p_cur.execute(
                    f"UPDATE user_quotas SET plan_code = 'FREE', updated_at = ? WHERE user_id IN ({ph_sync})",
                    (now_str, *sync_uids),
                )

            p_conn.commit()
            p_conn.close()
            print(f"[ADMIN-SERVICE] Đồng bộ đặc quyền thành công gói {norm_tier} sang payment.db cho {user_email}")
    except Exception as e:
        print(f"[ADMIN-SERVICE - WARNING] Lỗi đồng bộ sang payment.db: {e}")

    dur_text = f"{req.duration_days} ngày" if req.duration_days > 0 else "Vĩnh viễn"
    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_GRANT_PLAN",
        detail=f"Cấp gói '{norm_tier}' (Thời hạn: {dur_text}, Đề thi: {req.custom_quota_exams}, RAG: {req.custom_quota_storage_mb}MB) cho {user_email}. Lý do: {req.reason or 'N/A'}",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã cấp thành công gói {norm_tier} cho {user_email}.",
        "userId": user_id,
        "planTier": norm_tier,
        "planExpiresAt": expires_at_str,
        "customQuotaExams": req.custom_quota_exams,
        "customQuotaStorageMb": req.custom_quota_storage_mb
    }

@router.post("/users/bulk-grant-plan")
@router.post("/admin/users/bulk-grant-plan")
def bulk_grant_plan_endpoint(req: BulkGrantPlanRequest, db: Session = Depends(get_db)):
    """Cấp gói dịch vụ và hạn mức hàng loạt cho danh sách người dùng"""
    if not req.user_ids:
        raise HTTPException(status_code=400, detail="Danh sách người dùng không được để trống.")
    
    clean_actor = (req.actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL
    norm_tier = _normalize_granted_plan_tier(req.plan_tier)

    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    expires_at_str = None
    if norm_tier != "FREE" and req.duration_days > 0:
        expires_at_str = (now_dt + timedelta(days=req.duration_days)).strftime("%Y-%m-%d %H:%M:%S")

    custom_quota_exams = req.custom_quota_exams if norm_tier != "FREE" else (req.custom_quota_exams if req.custom_quota_exams is not None else 2)
    custom_quota_storage_mb = req.custom_quota_storage_mb if norm_tier != "FREE" else (req.custom_quota_storage_mb if req.custom_quota_storage_mb is not None else 100)

    updated_emails = []
    with get_auth_connection() as conn:
        for uid in req.user_ids:
            user = conn.execute("SELECT id, email, status FROM users WHERE id = ?", (uid,)).fetchone()
            if not user or user["status"] == "deleted":
                continue
            u_email = user["email"].strip().lower()
            conn.execute(
                """UPDATE users 
                   SET plan_tier = ?, plan_expires_at = ?, custom_quota_exams = ?, custom_quota_storage_mb = ?, updated_at = ?
                   WHERE id = ?""",
                (norm_tier, expires_at_str, custom_quota_exams, custom_quota_storage_mb, now_str, uid)
            )
            updated_emails.append(u_email)
        conn.commit()

    from shared.db_compat import resolve_canonical_account_ids, strip_scoped_user_suffix

    # Đồng bộ sang payment.db
    try:
        p_conn = get_payment_connection()
        if p_conn:
            p_cur = p_conn.cursor()
            for uid in req.user_ids:
                canon_uid, all_uids, _ = resolve_canonical_account_ids(
                    strip_scoped_user_suffix(uid),
                    auth_db_path=AUTH_DB_PATH,
                )
                target_uid = canon_uid or strip_scoped_user_suffix(uid) or uid
                sync_uids = [u for u in all_uids if u] or [target_uid]
                ph_sync = ",".join("?" for _ in sync_uids)
                p_cur.execute(
                    f"UPDATE subscriptions SET status = 'cancelled' WHERE user_id IN ({ph_sync}) AND status = 'active'",
                    tuple(sync_uids),
                )
                if norm_tier != "FREE":
                    p_cur.execute("SELECT id FROM plans WHERE code = ? LIMIT 1", (norm_tier,))
                    p_row = p_cur.fetchone()
                    p_id = p_row["id"] if p_row else ("plan_pro_monthly" if norm_tier == "PRO_MONTH" else "plan_pro_yearly" if norm_tier == "PRO_YEAR" else "plan_enterprise")
                    sub_id = f"sub_bulk_{uuid.uuid4().hex[:12]}"
                    p_cur.execute(
                        """INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at, created_at, updated_at)
                           VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?)""",
                        (sub_id, target_uid, p_id, norm_tier, now_str, expires_at_str, now_str, now_str)
                    )
                    reset_date = (now_dt + timedelta(days=30)).strftime("%Y-%m-%d")
                    p_cur.execute("SELECT user_id FROM user_quotas WHERE user_id = ?", (target_uid,))
                    if p_cur.fetchone():
                        p_cur.execute(
                            f"UPDATE user_quotas SET plan_code = ?, updated_at = ? WHERE user_id IN ({ph_sync})",
                            (norm_tier, now_str, *sync_uids),
                        )
                    else:
                        p_cur.execute(
                            """INSERT INTO user_quotas (user_id, plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date, updated_at)
                               VALUES (?, ?, 0, 0, 0, ?, ?)""",
                            (target_uid, norm_tier, reset_date, now_str)
                        )
                else:
                    p_cur.execute(
                        f"UPDATE user_quotas SET plan_code = 'FREE', updated_at = ? WHERE user_id IN ({ph_sync})",
                        (now_str, *sync_uids),
                    )
            p_conn.commit()
            p_conn.close()
    except Exception as e:
        print(f"[ADMIN-SERVICE - WARNING] Lỗi đồng bộ bulk plan sang payment.db: {e}")

    dur_text = f"{req.duration_days} ngày" if req.duration_days > 0 else "Vĩnh viễn"
    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_BULK_GRANT_PLAN",
        detail=f"Cấp gói hàng loạt '{norm_tier}' ({dur_text}) cho {len(updated_emails)} tài khoản: {', '.join(updated_emails[:5])}{'...' if len(updated_emails) > 5 else ''}. Lý do: {req.reason or 'N/A'}",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã cấp thành công gói {norm_tier} cho {len(updated_emails)} tài khoản.",
        "updatedCount": len(updated_emails),
        "planTier": norm_tier,
        "planExpiresAt": expires_at_str
    }

@router.post("/users/bulk-lock")
@router.post("/admin/users/bulk-lock")
def bulk_lock_users_endpoint(req: BulkLockUsersRequest, db: Session = Depends(get_db)):
    """Khóa tài khoản hàng loạt và thu hồi toàn bộ token đăng nhập"""
    if not req.user_ids:
        raise HTTPException(status_code=400, detail="Danh sách người dùng không được để trống.")
    
    clean_actor = (req.actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    locked_until_str = None
    if req.lock_type == "temporary":
        if not req.locked_until or not req.locked_until.strip():
            raise HTTPException(status_code=400, detail="Vui lòng chọn thời gian tự động mở khóa cho hình thức tạm khóa.")
        locked_until_str = _normalize_locked_until_utc(req.locked_until)
    locked_emails = []

    with get_auth_connection() as conn:
        for uid in req.user_ids:
            user = conn.execute("SELECT id, email, status FROM users WHERE id = ?", (uid,)).fetchone()
            if not user or user["email"] == ROOT_ADMIN_EMAIL or user["status"] == "deleted":
                continue
            u_email = user["email"].strip().lower()
            conn.execute(
                """UPDATE users 
                   SET is_active = FALSE, status = 'locked', lock_type = ?, lock_reason = ?, locked_until = ?, locked_at = ?, updated_at = ?
                   WHERE id = ?""",
                (req.lock_type, req.lock_reason, locked_until_str, now_str, now_str, uid)
            )
            conn.execute("UPDATE user_tokens SET revoked = TRUE WHERE user_id = ?", (uid,))
            locked_emails.append(u_email)
        conn.commit()

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_BULK_LOCK_USER",
        detail=f"Tạm khóa hàng loạt {len(locked_emails)} tài khoản. Lý do: {req.lock_reason}",
        severity="warning"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã khóa thành công {len(locked_emails)} tài khoản.",
        "lockedCount": len(locked_emails)
    }

@router.post("/users/bulk-unlock")
@router.post("/admin/users/bulk-unlock")
def bulk_unlock_users_endpoint(req: BulkUnlockUsersRequest, db: Session = Depends(get_db)):
    """Mở khóa tài khoản hàng loạt"""
    if not req.user_ids:
        raise HTTPException(status_code=400, detail="Danh sách người dùng không được để trống.")

    clean_actor = (req.actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    unlocked_emails = []
    unlocked_ids = []

    with get_auth_connection() as conn:
        for uid in req.user_ids:
            user = conn.execute("SELECT id, email, status FROM users WHERE id = ?", (uid,)).fetchone()
            if not user or user["status"] == "deleted":
                continue
            u_email = user["email"].strip().lower()
            conn.execute(
                """UPDATE users 
                   SET is_active = TRUE, status = 'active', lock_type = NULL, lock_reason = NULL, locked_until = NULL, locked_at = NULL, updated_at = ?
                   WHERE id = ?""",
                (now_str, uid)
            )
            unlocked_emails.append(u_email)
            unlocked_ids.append(uid)
        conn.commit()

    _clear_user_upload_guard_state(unlocked_ids)

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_BULK_UNLOCK_USER",
        detail=f"Mở khóa hàng loạt cho {len(unlocked_emails)} tài khoản.",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã mở khóa thành công {len(unlocked_emails)} tài khoản.",
        "unlockedCount": len(unlocked_emails)
    }

@router.post("/users/import-batch")
@router.post("/admin/users/import-batch")
def import_users_batch_endpoint(req: ImportUsersBatchRequest, db: Session = Depends(get_db)):
    """Nạp danh sách giảng viên hàng loạt từ Excel/CSV vào auth.db"""
    if not req.users:
        raise HTTPException(status_code=400, detail="Danh sách giảng viên cần nạp không được để trống.")

    clean_actor = (req.actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)

    # Chuẩn bị mật khẩu mặc định
    import bcrypt
    default_pass = req.default_password or "Admin@123456"
    pwd_bytes = default_pass.encode('utf-8')[:72]
    default_pwd_hash = bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode('utf-8')

    results = []
    imported_users = []

    with get_auth_connection() as conn:
        # Lấy toàn bộ email hiện có để so sánh
        existing_rows = conn.execute("SELECT email FROM users").fetchall()
        existing_emails = {r["email"].strip().lower() for r in existing_rows if r["email"]}

        batch_emails_seen = set()

        for item in req.users:
            email_clean = (item.email or "").strip().lower()
            if not email_clean or "@" not in email_clean:
                results.append({"email": item.email, "status": "failed", "reason": "Địa chỉ email không hợp lệ"})
                continue

            if email_clean in existing_emails or email_clean in batch_emails_seen:
                results.append({"email": email_clean, "status": "skipped", "reason": "Tài khoản email này đã tồn tại trên hệ thống"})
                continue

            batch_emails_seen.add(email_clean)

            # Phân quyền & gói cước
            u_role = item.role if item.role in ["lecturer", "head_of_department", "admin"] else "lecturer"
            if u_role == "admin" and clean_actor != ROOT_ADMIN_EMAIL:
                u_role = "lecturer"  # Chỉ root admin mới được nạp admin

            norm_tier = _normalize_granted_plan_tier(item.plan_tier or req.default_plan_tier or "FREE")

            uid = f"usr-{u_role[:3]}-{uuid.uuid4().hex[:8]}"

            # Hash mật khẩu riêng nếu có chỉ định, không thì dùng default hash
            if item.password and item.password.strip():
                p_bytes = item.password.strip().encode('utf-8')[:72]
                user_pwd_hash = bcrypt.hashpw(p_bytes, bcrypt.gensalt()).decode('utf-8')
            else:
                user_pwd_hash = default_pwd_hash

            conn.execute(
                """INSERT INTO users 
                   (id, email, password_hash, full_name, academic_title, university, department, role, is_active, status, plan_tier, created_at, updated_at) 
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, TRUE, ?, ?, ?, ?)""",
                (
                    uid,
                    email_clean,
                    user_pwd_hash,
                    (item.full_name or email_clean.split("@")[0]).strip(),
                    item.academic_title or "TS.",
                    item.university or "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
                    item.department or "Khoa Công nghệ Thông tin",
                    u_role,
                    "active",
                    norm_tier,
                    now_str,
                    now_str
                )
            )

            imported_users.append({
                "id": uid,
                "email": email_clean,
                "fullName": item.full_name,
                "role": u_role,
                "planTier": norm_tier
            })
            results.append({"email": email_clean, "fullName": item.full_name, "status": "success", "userId": uid, "planTier": norm_tier})

        conn.commit()

    # Đồng bộ các user có gói trả phí sang payment.db
    paid_imported = [u for u in imported_users if u["planTier"] != "FREE"]
    if paid_imported:
        try:
            p_conn = get_payment_connection()
            if p_conn:
                p_cur = p_conn.cursor()
                for pu in paid_imported:
                    p_tier = pu["planTier"]
                    p_cur.execute("SELECT id FROM plans WHERE code = ? LIMIT 1", (p_tier,))
                    p_row = p_cur.fetchone()
                    plan_id = p_row["id"] if p_row else "plan_pro_monthly"
                    sub_id = f"sub_imp_{uuid.uuid4().hex[:12]}"
                    exp_30d = (now_dt + timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
                    p_cur.execute(
                        """INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at, created_at, updated_at)
                           VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?)""",
                        (sub_id, pu["id"], plan_id, p_tier, now_str, exp_30d, now_str, now_str)
                    )
                    reset_date = (now_dt + timedelta(days=30)).strftime("%Y-%m-%d")
                    p_cur.execute(
                        """INSERT INTO user_quotas (user_id, plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date, updated_at)
                           VALUES (?, ?, 0, 0, 0, ?, ?)""",
                        (pu["id"], p_tier, reset_date, now_str)
                    )
                p_conn.commit()
                p_conn.close()
        except Exception as e:
            print(f"[ADMIN-SERVICE - WARNING] Lỗi đồng bộ import sang payment.db: {e}")

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_IMPORT_USERS",
        detail=f"Nạp hàng loạt {len(imported_users)} tài khoản giảng viên mới từ danh sách Excel/CSV (Bỏ qua/Trùng: {len(results) - len(imported_users)}).",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Nạp thành công {len(imported_users)}/{len(req.users)} tài khoản.",
        "importedCount": len(imported_users),
        "skippedCount": len(results) - len(imported_users),
        "total": len(req.users),
        "results": results
    }

@router.delete("/users/{user_id}")
def delete_user_endpoint(
    user_id: str,
    reason: Optional[str] = Query(None),
    actor_email: Optional[str] = Query(None),
    permanent: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Xóa mềm (mặc định -> Thùng rác) hoặc xóa vĩnh viễn tài khoản khỏi database khi permanent=true."""
    clean_actor = (actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL
    clean_reason = (reason or "").strip() or "Quản trị viên đưa tài khoản vào Thùng rác lưu trữ"
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

    with get_auth_connection() as conn:
        _ensure_user_columns(conn)
        user = conn.execute("SELECT id, email, status, full_name FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")

        if (user["email"] or "").lower() == ROOT_ADMIN_EMAIL:
            raise HTTPException(status_code=400, detail="Không thể xóa tài khoản Quản trị viên Tối cao.")

        user_email = user["email"]
        if permanent:
            if user["status"] != "deleted":
                raise HTTPException(
                    status_code=400,
                    detail="Chỉ có thể xóa vĩnh viễn tài khoản đã nằm trong Thùng rác."
                )
            conn.execute("DELETE FROM user_tokens WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()
        else:
            if user["status"] == "deleted":
                return {
                    "status": "success",
                    "softDeleted": True,
                    "userId": user_id,
                    "message": f"Tài khoản {user_email} hiện đã nằm trong Thùng rác.",
                }

            conn.execute(
                """UPDATE users SET
                   status = 'deleted',
                   is_active = FALSE,
                   deleted_at = ?,
                   deleted_by = ?,
                   delete_reason = ?,
                   updated_at = ?
                   WHERE id = ?""",
                (now_str, clean_actor, clean_reason, now_str, user_id),
            )
            conn.execute("UPDATE user_tokens SET revoked = TRUE WHERE user_id = ?", (user_id,))
            conn.commit()

    if permanent:
        db.add(AdminAuditLogDB(
            actor_email=clean_actor,
            action="ADMIN_PERMANENT_DELETE_USER",
            detail=f"Đã xóa vĩnh viễn tài khoản {user_email} (ID: {user_id}) khỏi cơ sở dữ liệu auth.",
            severity="critical"
        ))
        db.commit()

        return {
            "status": "success",
            "permanentDeleted": True,
            "userId": user_id,
            "message": f"Đã xóa vĩnh viễn tài khoản {user_email} khỏi cơ sở dữ liệu. Email này có thể đăng ký lại như mới."
        }

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_SOFT_DELETE_USER",
        detail=f"Xóa mềm (đưa vào Thùng rác) tài khoản {user_email} (ID: {user_id}). Lý do: {clean_reason}. Toàn bộ dữ liệu được bảo lưu để khôi phục.",
        severity="warning"
    ))
    db.commit()

    return {
        "status": "success",
        "softDeleted": True,
        "userId": user_id,
        "deletedAt": now_str,
        "message": f"Đã chuyển tài khoản {user_email} vào Thùng rác (toàn bộ dữ liệu được bảo lưu và có thể khôi phục)."
    }


@router.post("/users/{user_id}/restore")
def restore_user_endpoint(
    user_id: str,
    payload: Optional[Dict[str, Any]] = None,
    db: Session = Depends(get_db),
):
    """Khôi phục tài khoản người dùng từ Thùng rác (Soft Delete -> Active), giữ nguyên mật khẩu và dữ liệu đa dịch vụ."""
    clean_actor = ((payload or {}).get("actor_email") or "").strip().lower() or ROOT_ADMIN_EMAIL
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

    with get_auth_connection() as conn:
        _ensure_user_columns(conn)
        user = conn.execute("SELECT id, email, status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng để khôi phục.")

        user_email = user["email"]
        conn.execute(
            """UPDATE users SET
               status = 'active',
               is_active = TRUE,
               deleted_at = NULL,
               deleted_by = NULL,
               delete_reason = NULL,
               lock_type = NULL,
               lock_reason = NULL,
               locked_until = NULL,
               locked_at = NULL,
               updated_at = ?
               WHERE id = ?""",
            (now_str, user_id),
        )
        conn.commit()

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_RESTORE_USER",
        detail=f"Quản trị viên đã khôi phục tài khoản {user_email} (ID: {user_id}) từ Thùng rác về trạng thái Hoạt động.",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "restored": True,
        "userId": user_id,
        "message": f"Đã khôi phục tài khoản {user_email} cùng toàn bộ dữ liệu thành công."
    }

@router.get("/users/{user_id}/details")
def get_user_full_details(user_id: str, db: Session = Depends(get_db)):
    """
    Truy vấn toàn diện 360 độ dữ liệu và lịch sử hoạt động của một người dùng:
    - Hồ sơ cá nhân (Họ tên, email, học vị, khoa, trường, vai trò, trạng thái khóa)
    - Danh sách & số lượng file tài liệu/giáo trình đã tải lên (documents.db)
    - Lịch sử tạo câu hỏi trắc nghiệm & phân bổ Bloom (exam.db)
    - Lịch sử đóng gói & in/xuất đề thi (exam.db)
    - Lịch sử đăng nhập & phiên làm việc (auth.db user_tokens)
    - Nhật ký an ninh & kiểm toán liên quan đến tài khoản này (admin.db)
    """
    # 1. Lấy thông tin user từ auth.db
    with get_auth_connection() as a_conn:
        _ensure_user_columns(a_conn)
        _auto_unlock_expired_users(a_conn)
        user_row = a_conn.execute(
            """SELECT id, email, full_name, academic_title, university, department, 
                      role, is_active, status, lock_type, lock_reason, locked_until, 
                      locked_at, deleted_at, deleted_by, delete_reason,
                      verification_status, proof_file_url, proof_file_name, proof_note,
                      reject_reason, reviewed_by, reviewed_at, created_at, updated_at 
               FROM users WHERE id = ? OR email = ?""",
            (user_id, user_id)
        ).fetchone()

        if not user_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")

        user_data = dict(user_row)
        actual_user_id = user_data["id"]
        actual_email = user_data["email"]

        # Lấy lịch sử token / đăng nhập
        token_rows = a_conn.execute(
            """SELECT id, device_info, token_type, expires_at, revoked, created_at 
               FROM user_tokens WHERE user_id = ? 
               ORDER BY created_at DESC LIMIT 50""",
            (actual_user_id,)
        ).fetchall()

        login_history = []
        now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
        for tr in token_rows:
            tr_dict = dict(tr)
            is_revoked = bool(tr_dict.get("revoked"))
            exp_str = tr_dict.get("expires_at")
            is_expired = False
            if exp_str:
                try:
                    if isinstance(exp_str, datetime):
                        exp_dt = exp_str
                    else:
                        exp_dt = datetime.fromisoformat(str(exp_str).replace("Z", "+00:00"))
                    if getattr(exp_dt, "tzinfo", None) is not None:
                        exp_dt = exp_dt.astimezone(timezone.utc).replace(tzinfo=None)
                    if now_dt >= exp_dt:
                        is_expired = True
                except Exception:
                    pass

            session_status = "revoked" if is_revoked else ("expired" if is_expired else "active")
            login_history.append({
                "id": tr_dict["id"],
                "deviceInfo": tr_dict.get("device_info") or "Trình duyệt Web",
                "tokenType": tr_dict.get("token_type") or "refresh",
                "status": session_status,
                "createdAt": tr_dict.get("created_at") or "Vừa xong",
                "expiresAt": tr_dict.get("expires_at"),
                "revoked": is_revoked
            })

    # Các bí danh (aliases) hợp lệ của user_id trong các service khác (không gán nhầm lec-001 cho giảng viên khác)
    user_aliases = [
        actual_user_id,
        actual_email,
        actual_user_id.replace("usr-", ""),
        f"usr-{actual_user_id}",
    ]
    if actual_user_id in ("lec-001", "usr-lec-001"):
        user_aliases.append("lec-001")
    user_aliases = [a for a in set(user_aliases) if a]
    placeholders = ",".join(["?"] * len(user_aliases))

    # 2. Lấy danh sách tài liệu từ documents.db
    documents_list = []
    total_pages_sum = 0
    try:
        d_conn = get_doc_connection()
        if d_conn:
            with d_conn:
                doc_rows = d_conn.execute(
                    f"""SELECT id, name, file_path, file_size, total_pages, chapters_count, 
                               status, progress, error_message, created_at, updated_at 
                        FROM documents 
                        WHERE user_id IN ({placeholders}) 
                        ORDER BY created_at DESC""",
                    user_aliases
                ).fetchall()

                for dr in doc_rows:
                    dr_dict = dict(dr)
                    pages = dr_dict.get("total_pages") or 0
                    total_pages_sum += pages
                    documents_list.append({
                        "id": dr_dict["id"],
                        "name": dr_dict["name"],
                        "filePath": dr_dict.get("file_path"),
                        "fileSize": dr_dict.get("file_size") or "Không rõ",
                        "totalPages": pages,
                        "chaptersCount": dr_dict.get("chapters_count") or 0,
                        "status": dr_dict.get("status") or "ready",
                        "progress": dr_dict.get("progress") or 100,
                        "errorMessage": dr_dict.get("error_message"),
                        "createdAt": dr_dict.get("created_at") or "Vừa xong",
                        "updatedAt": dr_dict.get("updated_at")
                    })
    except Exception as e:
        print(f"[ADMIN USER DETAILS] Error reading documents.db: {e}")

    # 3. Lấy lịch sử tạo câu hỏi & đề thi từ exam.db
    questions_list = []
    bloom_stats = {"Nhận biết": 0, "Thông hiểu": 0, "Vận dụng": 0, "Phân tích": 0}
    exams_list = []
    try:
        e_conn = get_exam_connection()
        if e_conn:
            with e_conn:
                # A. Câu hỏi
                q_rows = e_conn.execute(
                    f"""SELECT id, document_id, textbook_name, chapter, bloom_level, 
                               question_text, status, created_by, created_at 
                        FROM questions 
                        WHERE created_by IN ({placeholders}) 
                        ORDER BY created_at DESC LIMIT 100""",
                    user_aliases
                ).fetchall()

                for qr in q_rows:
                    qr_dict = dict(qr)
                    b_level = qr_dict.get("bloom_level") or "Thông hiểu"
                    if b_level in bloom_stats:
                        bloom_stats[b_level] += 1
                    questions_list.append({
                        "id": qr_dict["id"],
                        "documentId": qr_dict.get("document_id"),
                        "textbookName": qr_dict.get("textbook_name") or "Giáo trình",
                        "chapter": qr_dict.get("chapter") or "Toàn tài liệu",
                        "bloomLevel": b_level,
                        "questionText": qr_dict.get("question_text") or "",
                        "status": qr_dict.get("status") or "approved",
                        "createdAt": qr_dict.get("created_at") or "Vừa xong"
                    })

                # B. Đề thi đã đóng gói / in
                exam_rows = e_conn.execute(
                    f"""SELECT id, user_id, title, subject, faculty, university, 
                               duration_minutes, exam_codes, selected_question_ids, format, created_at 
                        FROM exams 
                        WHERE user_id IN ({placeholders}) 
                        ORDER BY created_at DESC""",
                    user_aliases
                ).fetchall()

                import json
                for er in exam_rows:
                    er_dict = dict(er)
                    q_ids = []
                    try:
                        q_ids = json.loads(er_dict.get("selected_question_ids") or "[]")
                    except Exception:
                        pass

                    e_codes = []
                    try:
                        e_codes = json.loads(er_dict.get("exam_codes") or "[]")
                    except Exception:
                        pass

                    exams_list.append({
                        "id": er_dict["id"],
                        "title": er_dict["title"],
                        "subject": er_dict.get("subject") or er_dict["title"],
                        "faculty": er_dict.get("faculty") or "Khoa CNTT",
                        "university": er_dict.get("university") or "ĐH Giao thông Vận tải TP.HCM",
                        "durationMinutes": er_dict.get("duration_minutes") or 60,
                        "examCodes": e_codes,
                        "questionCount": len(q_ids) if q_ids else 40,
                        "format": er_dict.get("format") or "pdf",
                        "createdAt": er_dict.get("created_at") or "Vừa xong"
                    })
    except Exception as e:
        print(f"[ADMIN USER DETAILS] Error reading exam.db: {e}")

    # 4. Lấy nhật ký kiểm toán liên quan từ admin.db
    user_audit_logs = db.query(AdminAuditLogDB).filter(
        or_(
            AdminAuditLogDB.actor_email == actual_email,
            AdminAuditLogDB.detail.contains(actual_email)
        )
    ).order_by(desc(AdminAuditLogDB.timestamp)).limit(50).all()

    audit_logs_list = [
        {
            "id": l.id,
            "timestamp": l.timestamp.strftime("%d/%m/%Y, %H:%M:%S") if l.timestamp else "Vừa xong",
            "actorEmail": l.actor_email,
            "action": l.action,
            "detail": l.detail,
            "severity": l.severity,
            "ipAddress": l.ip_address
        }
        for l in user_audit_logs
    ]

    # 5. Lấy thông tin gói cước và lịch sử thanh toán từ payment.db
    current_subscription = None
    orders_list = []
    try:
        p_conn = get_payment_connection()
        if p_conn:
            p_cur = p_conn.cursor()
            p_cur.execute("""
                SELECT s.*, p.name as plan_name, p.price_vnd, p.duration_days
                FROM subscriptions s
                JOIN plans p ON s.plan_id = p.id
                WHERE s.user_id = ? AND s.status = 'active'
                ORDER BY s.created_at DESC LIMIT 1
            """, (actual_user_id,))
            s_row = p_cur.fetchone()
            if s_row:
                current_subscription = dict(s_row)
            
            p_cur.execute("""
                SELECT * FROM orders
                WHERE user_id = ? OR user_email = ?
                ORDER BY created_at DESC LIMIT 50
            """, (actual_user_id, actual_email))
            orders_list = [dict(r) for r in p_cur.fetchall()]
            p_conn.close()
    except Exception as e:
        print(f"[ADMIN USER DETAILS] Error reading payment.db: {e}")

    role_labels = {
        "admin": "Quản trị viên (Super Admin)",
        "head_of_department": "Trưởng bộ môn (HOD)",
        "lecturer": "Giảng viên (Lecturer)",
        "student": "Học sinh / Sinh viên",
    }

    return {
        "status": "success",
        "user": {
            "id": actual_user_id,
            "email": actual_email,
            "fullName": user_data["full_name"],
            "academicTitle": user_data.get("academic_title") or "TS.",
            "university": user_data.get("university") or "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
            "department": user_data.get("department") or "Khoa Công nghệ Thông tin",
            "role": user_data["role"],
            "roleLabel": role_labels.get(user_data["role"], "Giảng viên"),
            "status": user_data.get("status") or ("active" if user_data.get("is_active") else "locked"),
            "isActive": bool(user_data.get("is_active")),
            "lockType": user_data.get("lock_type"),
            "lockReason": user_data.get("lock_reason"),
            "lockedUntil": user_data.get("locked_until"),
            "lockedAt": user_data.get("locked_at"),
            "deletedAt": user_data.get("deleted_at"),
            "deletedBy": user_data.get("deleted_by"),
            "deleteReason": user_data.get("delete_reason"),
            "verificationStatus": user_data.get("verification_status"),
            "proofFileUrl": user_data.get("proof_file_url"),
            "proofFileName": user_data.get("proof_file_name"),
            "proofNote": user_data.get("proof_note"),
            "rejectReason": user_data.get("reject_reason"),
            "reviewedBy": user_data.get("reviewed_by"),
            "reviewedAt": user_data.get("reviewed_at"),
            "createdAt": user_data.get("created_at") or "Chưa rõ",
            "updatedAt": user_data.get("updated_at") or "Chưa rõ",
        },
        "stats": {
            "totalDocuments": len(documents_list),
            "totalDocumentPages": total_pages_sum,
            "totalQuestions": len(questions_list),
            "bloomBreakdown": bloom_stats,
            "totalExams": len(exams_list),
            "totalLogins": len(login_history),
            "totalAudits": len(audit_logs_list),
            "lastLoginAt": login_history[0]["createdAt"] if login_history else "Chưa ghi nhận"
        },
        "documents": documents_list,
        "questions": questions_list,
        "exams": exams_list,
        "loginHistory": login_history,
        "auditLogs": audit_logs_list,
        "subscription": current_subscription,
        "payments": orders_list
    }

