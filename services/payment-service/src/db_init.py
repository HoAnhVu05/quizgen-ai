# -*- coding: utf-8 -*-
"""Database schema initialization and default plan seeding for payment-service."""

from __future__ import annotations

import json
import os


def _init_db_impl(main_mod) -> None:
    conn = main_mod.get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS plans (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        code TEXT UNIQUE NOT NULL,
        price_vnd INTEGER NOT NULL DEFAULT 0,
        duration_days INTEGER NOT NULL DEFAULT 0,
        max_documents INTEGER NOT NULL DEFAULT 3,
        max_questions_month INTEGER NOT NULL DEFAULT 50,
        max_exams_month INTEGER NOT NULL DEFAULT 2,
        token_limit INTEGER NOT NULL DEFAULT 200000,
        allow_qti_export BOOLEAN DEFAULT 0,
        allow_full_bloom BOOLEAN DEFAULT 0,
        features_json TEXT,
        is_popular BOOLEAN DEFAULT 0,
        is_active BOOLEAN DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cursor.execute("PRAGMA table_info(plans)")
    existing_plan_cols = {row[1] for row in cursor.fetchall()}
    added_token_col = False
    if "token_limit" not in existing_plan_cols:
        cursor.execute("ALTER TABLE plans ADD COLUMN token_limit INTEGER NOT NULL DEFAULT 200000")
        added_token_col = True
    for col_name, col_type in (
        ("max_upload_mb", "INTEGER"),
        ("upload_burst_2m", "INTEGER"),
        ("upload_hourly", "INTEGER"),
    ):
        if col_name not in existing_plan_cols:
            try:
                cursor.execute(f"ALTER TABLE plans ADD COLUMN {col_name} {col_type}")
            except Exception as exc:
                main_mod.logger.warning("[PAYMENT-SERVICE] Plan column migration skipped (%s): %s", col_name, exc)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS subscriptions (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        plan_id TEXT NOT NULL,
        plan_code TEXT NOT NULL,
        status TEXT NOT NULL,
        starts_at TIMESTAMP NOT NULL,
        expires_at TIMESTAMP,
        auto_renew BOOLEAN DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id TEXT PRIMARY KEY,
        order_code TEXT UNIQUE NOT NULL,
        user_id TEXT NOT NULL,
        user_email TEXT NOT NULL,
        user_name TEXT NOT NULL,
        plan_id TEXT NOT NULL,
        plan_code TEXT NOT NULL,
        plan_name TEXT NOT NULL,
        amount_vnd INTEGER NOT NULL,
        payment_method TEXT NOT NULL,
        status TEXT NOT NULL,
        qr_url TEXT,
        transfer_content TEXT NOT NULL,
        bank_name TEXT NOT NULL,
        bank_account TEXT NOT NULL,
        bank_account_name TEXT NOT NULL,
        paid_at TIMESTAMP,
        bank_reference TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        expires_at TIMESTAMP NOT NULL,
        payos_order_code INTEGER
    );
    """)

    cursor.execute("PRAGMA table_info(orders)")
    existing_order_cols = {row[1] for row in cursor.fetchall()}
    for col_name, col_def in (
        ("payos_order_code", "INTEGER"),
        ("cancel_reason", "TEXT"),
        ("voucher_code", "TEXT"),
        ("discount_percent", "INTEGER DEFAULT 0"),
        ("original_amount_vnd", "INTEGER"),
    ):
        if col_name not in existing_order_cols:
            cursor.execute(f"ALTER TABLE orders ADD COLUMN {col_name} {col_def}")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS vouchers (
        id TEXT PRIMARY KEY,
        code TEXT UNIQUE NOT NULL,
        discount_percent INTEGER NOT NULL,
        max_uses INTEGER DEFAULT 50,
        used_count INTEGER DEFAULT 0,
        expires_at TEXT,
        is_active INTEGER DEFAULT 1,
        description TEXT,
        created_at TEXT
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_quotas (
        user_id TEXT PRIMARY KEY,
        plan_code TEXT NOT NULL DEFAULT 'FREE',
        documents_used INTEGER DEFAULT 0,
        questions_used_month INTEGER DEFAULT 0,
        exams_used_month INTEGER DEFAULT 0,
        quota_reset_date DATE NOT NULL,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS webhook_idempotency_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        idempotency_key TEXT UNIQUE NOT NULL,
        order_code TEXT,
        source TEXT,
        status TEXT,
        response_payload TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    cursor.execute("SELECT COUNT(*) FROM plans")
    if cursor.fetchone()[0] == 0:
        default_plans = [
            (
                "plan_free", "Gói Trải Nghiệm", "FREE", 0, 0,
                3, 50, 2, 200000, False, False,
                json.dumps([
                    "Tối đa 3 giáo trình lưu trữ (≤ 15MB/file)",
                    "Sinh 50 câu hỏi AI/tháng (Mức Bloom 1 & 2)",
                    "Xuất 2 đề thi Word/PDF mỗi tháng",
                    "Hỗ trợ đảo tối đa 2 mã đề thi hoán vị",
                ], ensure_ascii=False),
                False, True,
            ),
            (
                "plan_pro_monthly", "Gói PRO Giảng Viên (Tháng)", "PRO_MONTH", 2000, 30,
                999999, 1000, 999999, 2000000, True, True,
                json.dumps([
                    "Không giới hạn số lượng giáo trình tải lên (≤ 50MB/file)",
                    "Sinh 1.000 câu hỏi trắc nghiệm AI mỗi tháng",
                    "Đầy đủ 4 cấp độ tư duy Bloom (Nhận biết → Phân tích)",
                    "Xuất bản chuẩn LMS Canvas / Moodle (QTI 2.1 & XML)",
                    "Đảo tối đa 8 mã đề và in ấn trực tiếp tờ đề A4",
                    "Ưu tiên xử lý và hỗ trợ kỹ thuật 24/7",
                ], ensure_ascii=False),
                True, True,
            ),
            (
                "plan_pro_yearly", "Gói PRO Giảng Viên (1 Năm)", "PRO_YEAR", 5000, 365,
                999999, 1000, 999999, 3000000, True, True,
                json.dumps([
                    "Toàn bộ quyền lợi của Gói PRO Giảng Viên",
                    "Tiết kiệm chi phí ưu đãi chỉ 5.000đ trọn gói cả năm",
                    "Thời hạn sử dụng trọn vẹn 365 ngày",
                    "Tặng kèm bộ mẫu thể thức đề thi chuẩn các trường Đại học",
                ], ensure_ascii=False),
                False, True,
            ),
            (
                "plan_enterprise", "Gói Khoa & Bộ Môn", "ENTERPRISE", 4990000, 365,
                999999, 999999, 999999, 15000000, True, True,
                json.dumps([
                    "Dành cho Trưởng bộ môn & Ban Chủ nhiệm Khoa",
                    "Chia sẻ ngân hàng câu hỏi dùng chung cho toàn Bộ môn",
                    "Không giới hạn giáo trình, câu hỏi và lượt xuất đề thi",
                    "Phân tích ma trận độ phủ đề thi khảo thí cấp trường",
                    "Hợp đồng chuyển giao, chứng từ thanh toán điện tử và hỗ trợ đào tạo trực tiếp",
                ], ensure_ascii=False),
                False, True,
            ),
        ]
        cursor.executemany("""
        INSERT INTO plans (id, name, code, price_vnd, duration_days, max_documents, max_questions_month, max_exams_month, token_limit, allow_qti_export, allow_full_bloom, features_json, is_popular, is_active)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, default_plans)

    cursor.execute("UPDATE plans SET price_vnd = 2000 WHERE code = 'PRO_MONTH'")
    cursor.execute("UPDATE plans SET price_vnd = 5000 WHERE code = 'PRO_YEAR'")
    cursor.execute(
        "UPDATE plans SET features_json = REPLACE(features_json, ?, ?) "
        "WHERE UPPER(code) = 'ENTERPRISE' AND features_json LIKE ?",
        (
            "Hợp đồng, hóa đơn đỏ VAT và đào tạo chuyển giao trực tiếp",
            "Hợp đồng chuyển giao, chứng từ thanh toán điện tử và hỗ trợ đào tạo trực tiếp",
            "%hóa đơn đỏ VAT%",
        ),
    )

    default_tokens = {"FREE": 200000, "PRO_MONTH": 2000000, "PRO_YEAR": 3000000, "ENTERPRISE": 15000000}
    has_explicit_admin_limits = False
    admin_db_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "admin-service", "data", "admin.db"))
    try:
        adm_c = main_mod.open_db_connection(admin_db_path, search_path="admin,public", database_url=main_mod.DATABASE_URL, readonly=True, timeout=2.0)
        if adm_c:
            adm_row = adm_c.execute("SELECT value FROM admin_configs WHERE key = 'tier_token_limits'").fetchone()
            adm_c.close()
            if adm_row and adm_row[0]:
                parsed_adm = json.loads(adm_row[0])
                if isinstance(parsed_adm, dict):
                    has_explicit_admin_limits = True
                    for k, v in parsed_adm.items():
                        if isinstance(v, (int, float)) and v >= 0:
                            default_tokens[str(k).upper()] = int(v)
    except Exception as exc:
        main_mod.logger.warning("[PAYMENT-SERVICE] Admin config token limit read warning: %s", exc)
    if added_token_col:
        for pcode, tok in default_tokens.items():
            cursor.execute("UPDATE plans SET token_limit = ? WHERE UPPER(code) = ?", (tok, pcode))
    else:
        for pcode, tok in default_tokens.items():
            if not has_explicit_admin_limits:
                cursor.execute(
                    "UPDATE plans SET token_limit = ? WHERE UPPER(code) = ? AND (token_limit IS NULL OR token_limit <= 0 OR token_limit = 50000)",
                    (tok, pcode),
                )
            else:
                cursor.execute(
                    "UPDATE plans SET token_limit = ? WHERE UPPER(code) = ? AND (token_limit IS NULL OR token_limit <= 0)",
                    (tok, pcode),
                )

    conn.commit()
    conn.close()
    print("[PAYMENT-SERVICE] Database initialized successfully (TPBank VietQR ready).")
