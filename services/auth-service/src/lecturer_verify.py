# -*- coding: utf-8 -*-
"""AI verification helper for lecturer proof uploads."""

from __future__ import annotations

import json
import logging
import os
import re
import ssl
import urllib.error
import urllib.request

logger = logging.getLogger("auth-service")

def _ai_verify_lecturer_proof(
    full_name: str,
    email: str,
    university: str,
    department: str,
    proof_note: str,
    proof_name: str,
    proof_data: str,
) -> dict:
    """Tự động đọc ảnh/PDF minh chứng và thông tin giảng viên bằng Gemini AI để duyệt ngay nếu uy tín."""
    api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    email_low = (email or "").strip().lower()
    is_edu_domain = any(email_low.endswith(sfx) or f".{sfx}" in email_low for sfx in (".edu.vn", ".edu", ".ac.vn"))

    parts = []
    prompt = (
        "Bạn là hệ thống AI kiểm định hồ sơ Giảng viên của nền tảng khảo thí QuizGen AI.\n"
        "Hãy đánh giá tính xác thực và độ uy tín của hồ sơ đăng ký Giảng viên sau:\n"
        f"- Họ tên: {full_name}\n"
        f"- Email: {email} (tên miền giáo dục .edu/.edu.vn: {'Có' if is_edu_domain else 'Không'})\n"
        f"- Trường / Đơn vị: {university}\n"
        f"- Khoa / Bộ môn: {department}\n"
        f"- Tên tệp minh chứng: {proof_name or 'Không có'}\n"
        f"- Ghi chú xác minh: {proof_note or 'Không có'}\n\n"
        "TIÊU CHÍ DUYỆT:\n"
        "- LƯU Ý QUAN TRỌNG: Giảng viên hoàn toàn có thể đăng ký bằng email cá nhân (như @gmail.com, @yahoo.com...), KHÔNG bắt buộc phải dùng email trường! Hãy đánh giá dựa trên tệp minh chứng và thông tin công tác.\n"
        "- Trả về credible=true (confidence >= 0.75) nếu tệp đính kèm là thẻ Giảng viên/Cán bộ, quyết định công tác, hợp đồng giảng dạy, trang hồ sơ giảng viên của trường, hoặc email tên miền giáo dục chính thức khớp thông tin.\n"
        "- Trả về credible=false nếu ảnh mờ không đọc được, là thẻ Sinh viên/Học sinh, ảnh ngẫu nhiên/meme, hoặc thiếu minh chứng rõ ràng.\n"
        'Chỉ trả JSON thuần đúng định dạng: {"credible": true/false, "confidence": 0.0-1.0, "reason": "Giải thích ngắn tiếng Việt"}'
    )
    parts.append({"text": prompt})

    if proof_data.startswith("data:") and ";base64," in proof_data:
        try:
            header, b64_str = proof_data.split(";base64,", 1)
            mime_type = header.replace("data:", "").strip().lower()
            if mime_type in ("image/png", "image/jpeg", "image/jpg", "image/webp", "application/pdf") and len(b64_str) < 6_500_000:
                if mime_type == "image/jpg":
                    mime_type = "image/jpeg"
                parts.append({"inline_data": {"mime_type": mime_type, "data": b64_str}})
        except Exception as proof_err:
            logger.warning("[AUTH] Failed to attach proof image: %s", proof_err)

    if api_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
            body = json.dumps({
                "contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            }).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
            ctx = ssl.create_default_context()
            with urllib.request.urlopen(req, context=ctx, timeout=18.0) as resp:
                raw_resp = json.loads(resp.read().decode("utf-8"))
            cands = raw_resp.get("candidates") or []
            if cands:
                txt = "".join(str(p.get("text") or "") for p in (cands[0].get("content") or {}).get("parts") or [])
                parsed = json.loads(txt.strip())
                credible = bool(parsed.get("credible"))
                conf = float(parsed.get("confidence") or (0.85 if credible else 0.4))
                reason = str(parsed.get("reason") or "AI đã kiểm tra hồ sơ minh chứng.").strip()
                return {"credible": credible, "confidence": conf, "reason": reason}
        except Exception as exc:
            print(f"[AUTH-SERVICE AI VERIFY] Gemini fallback: {exc}")

    # Deterministic fallback when offline / no API key: never auto-approve purely by file size
    return {
        "credible": False,
        "confidence": 0.45,
        "reason": "Quanta AI chưa thể xác minh tự động trực tuyến; chuyển Ban Quản Trị kiểm tra tệp minh chứng trước khi kích hoạt.",
    }
