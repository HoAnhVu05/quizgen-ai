# -*- coding: utf-8 -*-
"""Bloom target balancing & exact-count enforcement for normalized questions."""
from __future__ import annotations
import re
from typing import Any, Dict, List, Optional


def enforce_normalized_question_totals(
    normalized: List[Dict[str, Any]], expected_total: Optional[int], is_blueprint: bool,
    bloom_matrix: Optional[Dict[str, int]],
) -> List[Dict[str, Any]]:
    # [SỬA LỖI LỆCH SỐ LƯỢNG CÂU HỎI]: Đảm bảo trả về CHÍNH XÁC đúng số câu hỏi yêu cầu, tuyệt đối không thừa / thiếu
    if expected_total is not None and expected_total > 0 and (not is_blueprint or bool(bloom_matrix)):
        if bloom_matrix:
            nb_target = bloom_matrix.get("nhanBiet", bloom_matrix.get("nhan_biet", 0))
            th_target = bloom_matrix.get("thongHieu", bloom_matrix.get("thong_hieu", 0))
            vd_target = bloom_matrix.get("vanDung", bloom_matrix.get("van_dung", 0))
            pt_target = bloom_matrix.get("phanTich", bloom_matrix.get("phan_tich", 0))

            nb_bucket = [q for q in normalized if "nhận biết" in str(q["bloomLevel"]).lower()]
            th_bucket = [q for q in normalized if "thông hiểu" in str(q["bloomLevel"]).lower()]
            vd_bucket = [q for q in normalized if "vận dụng" in str(q["bloomLevel"]).lower()]
            pt_bucket = [q for q in normalized if "phân tích" in str(q["bloomLevel"]).lower()]
            other_bucket = [q for q in normalized if q not in nb_bucket and q not in th_bucket and q not in vd_bucket and q not in pt_bucket]

            selected = []
            leftover = []

            # Khớp chỉ tiêu từng mức độ nhận thức
            selected.extend(nb_bucket[:nb_target])
            leftover.extend(nb_bucket[nb_target:])

            selected.extend(th_bucket[:th_target])
            leftover.extend(th_bucket[th_target:])

            selected.extend(vd_bucket[:vd_target])
            leftover.extend(vd_bucket[vd_target:])

            selected.extend(pt_bucket[:pt_target])
            leftover.extend(pt_bucket[pt_target:])

            leftover.extend(other_bucket)

            # Nếu còn thiếu so với expected_total (ví dụ LLM gán nhãn lệch nhóm), bổ sung từ leftover
            if len(selected) < expected_total and leftover:
                needed = expected_total - len(selected)
                selected.extend(leftover[:needed])

            # Nếu vượt quá, cắt chính xác về expected_total
            if len(selected) > expected_total:
                selected = selected[:expected_total]

            if selected:
                normalized = selected

        elif len(normalized) > expected_total:
            normalized = normalized[:expected_total]

    return normalized
