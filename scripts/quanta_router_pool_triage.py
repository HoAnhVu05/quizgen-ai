#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fast Parallel Gemini Key Pool Engine for Quanta Router Dataset Pipeline:
- Parallel Blind User Simulator across all available Gemini API keys (0 Antigravity tokens)
- Parallel 3-Agent Pool Debate (1A Realism Critic, 1B Code Architect Labeler, 2A Adversarial Skeptic)
- Deterministic Python Hard-Rule Gate splitting results into:
    1) unanimous_3_of_3.jsonl (ready for fast 2B 4th-vote confirmation)
    2) roundtable_needed.jsonl (disputed / challenged / boundary edge-cases for full 4-Agent Roundtable)
    3) rejected_pool.jsonl (clear spam/test noise agreed by 1A + 2A)
"""

from __future__ import annotations

import json
import math
import re
import shutil
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_CANDIDATE_MODELS: Tuple[str, ...] = (
    "gemini-3-flash-preview",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
)

ALLOWED_MODES: Tuple[str, ...] = ("casual", "readonly_qa", "action_command")
LEGACY_DOMAINS: set[str] = {"general_admin", "qgroup_forum"}
LEGACY_TOOLS: set[str] = {"qgroup.setMute", "qgroup.membership"}
ORIGIN_META_KEYS: Tuple[str, ...] = ("origSplit", "origId", "origSource", "origCycle")

_GENERAL_DRIFT_KEYWORDS: Tuple[str, ...] = (
    "tron de", "ma de", "buoc 2", "buoc 3", "buoc 4", "ngan hang de", "kho de",
    "giao trinh", "tai sach", "ho so", "trang ca nhan", "goi pro", "bang gia",
    "ho tro", "ticket", "dien dan", "forum", "q-group", "qgroup", "nhom chat",
    "lop hoc", "kenh hoc tap", "giao bai", "sinh vien", "thi thu", "study group",
)
_SOCIAL_LINK_EXEMPT_RE = re.compile(r"\b(?:youtube|ytb|facebook|tiktok|fb)\b|https?://", re.IGNORECASE)
_PRODUCT_REAL_WORDS: Tuple[str, ...] = (
    "buoc ", "man ", "bank", "forum", "review", "qgroup", "q-group",
    "token", "goi ", "word", "pdf", "xuat ", "tao ", "mo ", "chuyen ",
)


def _require_keys(keys: List[str]) -> None:
    if not keys:
        raise ValueError("Gemini API key pool `keys` must be non-empty.")


def _origin_meta(row: Dict[str, Any]) -> Dict[str, Any]:
    return {k: row[k] for k in ORIGIN_META_KEYS if k in row and row[k] is not None}


def _load_valid_batch_checkpoint(ckpt_file: Path, batch: List[Dict[str, Any]]) -> Optional[List[Dict[str, Any]]]:
    if not ckpt_file.exists():
        return None
    try:
        cached = json.loads(ckpt_file.read_text(encoding="utf-8"))
        expected_keys = [(str(x.get("id") or ""), str(x.get("origSplit") or "")) for x in batch]
        if (
            isinstance(cached, list)
            and len(cached) == len(batch)
            and [(str(c.get("id") or ""), str(c.get("origSplit") or "")) for c in cached if isinstance(c, dict)] == expected_keys
        ):
            return cached
    except Exception:
        pass
    return None


def _closure_missing_tools(tools: List[str], doms: List[str], tools_spec: Dict[str, Any]) -> List[str]:
    dom_set = set(doms)
    missing: List[str] = []
    for t in tools:
        if t != "ui.openView" and t in tools_spec:
            allowed = set(tools_spec[t].get("domains") or [])
            if not allowed.intersection(dom_set):
                missing.append(t)
    return missing


def _prune_superfluous_domains(doms: List[str], tools: List[str], query: str, screen: str = "") -> List[str]:
    """Loại domain 'general'/'review_bank_export' thừa trên các nhãn đơn miền sạch."""
    if not doms:
        return doms
    cleaned = list(dict.fromkeys(doms))
    q_asc = _strip_accents(query)
    t_set = set(tools)
    if t_set and t_set <= {"billing.read", "account.manage"} and "billing_support" in cleaned and "general" in cleaned:
        cleaned = [d for d in cleaned if d != "general"]
    elif tools == ["doc.list"] and "docs_generate" in cleaned:
        cleaned = [d for d in cleaned if d != "general"]
        if "review_bank_export" in cleaned and not any(
            k in q_asc for k in ("de thi", "ngan hang de", "buoc 3", "buoc 4", "kho de", "review", "bank", "xuat de", "exam")
        ):
            cleaned = [d for d in cleaned if d != "review_bank_export"]
    elif tools == ["ui.openView"] and len(cleaned) > 1:
        if "qgroup" in cleaned and any(k in q_asc for k in ("huddle", "ghi am", "goi thoai")):
            cleaned = ["qgroup"]
    return sorted(set(cleaned)) or doms


def _all_readonly_tools(tools: List[str], tools_spec: Dict[str, Any]) -> bool:
    return bool(tools) and all(
        t in tools_spec and bool(tools_spec[t].get("readOnly", False)) for t in tools
    )


def _strip_accents(text: str) -> str:
    try:
        from src.quanta_v3.ui_whitelist import strip_accents as _ui_strip_acc

        return str(_ui_strip_acc(text)).lower()
    except Exception:
        s = (text or "").replace("đ", "d").replace("Đ", "D")
        s = unicodedata.normalize("NFD", s)
        return "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()


def _extract_result_list(payload: Dict[str, Any], preferred_key: str) -> List[Dict[str, Any]]:
    val = payload.get(preferred_key)
    if isinstance(val, list):
        return [x for x in val if isinstance(x, dict)]
    if isinstance(payload.get("items"), list):
        return [x for x in payload["items"] if isinstance(x, dict)]
    for v in payload.values():
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
    return []


def _parse_json_payload(txt: str) -> Dict[str, Any]:
    cleaned = (txt or "").strip()
    if not cleaned:
        return {}
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {"items": parsed}
    except Exception:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            parsed = json.loads(cleaned[start : end + 1])
            return parsed if isinstance(parsed, dict) else {"items": parsed}
        raise


def _build_gen_config(types: Any, sys_inst: str, temperature: float, cur_model: str, thinking_budget: Optional[int]) -> Any:
    kwargs: Dict[str, Any] = {
        "system_instruction": sys_inst,
        "response_mime_type": "application/json",
        "temperature": temperature,
    }
    if thinking_budget is not None and "flash-lite" not in cur_model:
        kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=thinking_budget)
    return types.GenerateContentConfig(**kwargs)


def call_gemini_pool_json(
    keys: List[str],
    sys_inst: str,
    user_prompt: str,
    start_key_idx: int = 0,
    model: str = "gemini-3-flash-preview",
    temperature: float = 0.2,
    thinking_budget: Optional[int] = 0,
) -> Dict[str, Any]:
    from google import genai
    from google.genai import types

    models_to_try: List[str] = []
    for m in (model, *DEFAULT_CANDIDATE_MODELS):
        if m and m not in models_to_try:
            models_to_try.append(m)

    last_exc: Optional[Exception] = None
    n_keys = len(keys)
    max_key_tries = min(max(n_keys, 1), 6)
    dead_models_by_key: Dict[int, set[str]] = {}
    disable_thinking_models: set[str] = set()

    for round_idx, cur_model in enumerate(models_to_try):
        for attempt in range(max_key_tries):
            key_idx = (start_key_idx + attempt) % n_keys
            if cur_model in dead_models_by_key.get(key_idx, set()):
                continue
            api_key = keys[key_idx]
            try:
                client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=50000))
                eff_budget = None if cur_model in disable_thinking_models else thinking_budget
                resp = client.models.generate_content(
                    model=cur_model,
                    contents=user_prompt,
                    config=_build_gen_config(types, sys_inst, temperature, cur_model, eff_budget),
                )
                return _parse_json_payload(resp.text or "")
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                if "invalid_argument" in msg and ("thinking" in msg or "budget" in msg):
                    disable_thinking_models.add(cur_model)
                    continue
                is_not_found = (
                    "404" in msg
                    or "not_found" in msg
                    or "not found" in msg
                    or "no longer available" in msg
                    or "not supported" in msg
                )
                if is_not_found:
                    dead_models_by_key.setdefault(key_idx, set()).add(cur_model)
                    break
                if "429" in msg or "quota" in msg or "resource_exhausted" in msg:
                    time.sleep(0.5 + 0.2 * attempt)
                else:
                    time.sleep(0.25)
        if round_idx == len(models_to_try) - 1:
            break

    # Final safety sweep across remaining non-404 (key, model) pairs
    for cur_model in models_to_try:
        for attempt in range(min(n_keys, 11)):
            key_idx = (start_key_idx + attempt) % n_keys
            if cur_model in dead_models_by_key.get(key_idx, set()):
                continue
            api_key = keys[key_idx]
            try:
                client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=60000))
                eff_budget = None if cur_model in disable_thinking_models else thinking_budget
                resp = client.models.generate_content(
                    model=cur_model,
                    contents=user_prompt,
                    config=_build_gen_config(types, sys_inst, temperature, cur_model, eff_budget),
                )
                return _parse_json_payload(resp.text or "")
            except Exception as exc:
                last_exc = exc
                time.sleep(0.5)

    raise RuntimeError(f"Gemini pool call failed after retries: {last_exc}")


def build_compact_contract_text(contract_path: Path, dataset_dir: Path) -> str:
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    lines = [
        "=== HỢP ĐỒNG ĐỊNH TUYẾN RÚT GỌN — QUANTA v3.3 (7 Domains / 23 Tools) ===",
        "MODES: " + " | ".join(f"{k}: {v}" for k, v in contract["modes"].items()),
        "DOMAINS: " + ", ".join(contract["domains"]),
        "TOOLS (name | domains | ro | mô tả):",
    ]
    for t_name, spec in contract["tools"].items():
        short_desc = str(spec["description"]).split(". ")[0][:135]
        lines.append(f"- {t_name} | dom={spec['domains']} | ro={spec['readOnly']} | {short_desc}")
    lines.append("RULES:")
    for r in contract["boundaryRules"]:
        lines.append(f"- {r}")
    lines.append("CANONICAL MATRIX: " + json.dumps(contract["canonicalActionToToolMatrix"], ensure_ascii=False))
    lines.append("SCREENS: " + ", ".join(contract["lecturerScreens"]))
    lines.append("ZONES: " + ", ".join(sorted(contract["lecturerZones"].keys())))
    compact = "\n".join(lines) + "\n"
    (dataset_dir / "routing_contract_compact.txt").write_text(compact, encoding="utf-8")
    return compact


def run_parallel_blind_sim(
    keys: List[str],
    personas: List[Dict[str, str]],
    priority_hints: str,
    seen_q: set[str],
    forbidden_re: re.Pattern[str],
    contextless_re: re.Pattern[str],
    norm_fn,
    qid_fn,
    reports_dir: Path,
    count: int,
    seed: int,
    output_name: str,
) -> List[Dict[str, Any]]:
    _require_keys(keys)
    screens = ["dashboard", "upload", "generate", "review", "bank", "qgroup", "forum", "study_groups", "support"]
    web_surface_desc = (
        "QuizGen AI là website hỗ trợ giảng viên đại học làm đề thi & dạy học, gồm các khu vực trên màn hình:\n"
        "1. Tổng quan (Dashboard) & Lối tắt mở YouTube/Facebook/TikTok, đổi hiệu ứng hạt nền.\n"
        "2. Bước 1 - Kho Giáo trình: tải file mới từ máy (mở màn hình tải lên), xem danh sách/thư viện, đọc nội dung trang, tìm kiếm trong tài liệu, xem trước, sửa siêu dữ liệu (tên/môn/tác giả/khoa/trường), chia sẻ dùng chung hoặc qua email, xóa giáo trình.\n"
        "3. Bước 2 - Sinh câu hỏi AI: chọn giáo trình, chọn chương, chỉnh tỉ lệ mức độ khó Bloom (Nhận biết/Thông hiểu/Vận dụng/Phân tích), ghi chú sư phạm, sinh đề thi.\n"
        "4. Bước 3 - Duyệt & Biên tập đề: duyệt từng câu, từ chối, sửa câu hỏi/đáp án, thêm/xóa câu, duyệt tất cả, lưu đề, chuyển sang Bước 4.\n"
        "5. Bước 4 - Ngân hàng Đề thi: xem đề đã lưu, xuất file Word (.docx), PDF, QTI/ZIP, OMR hoặc xuất 2 đề khác nhau.\n"
        "6. Hội nhóm Q-Group (Chat & Kênh chuyên môn đồng nghiệp): tìm liên hệ/lời mời, gửi/duyệt/hủy lời mời kết bạn hoặc hủy kết bạn, tạo/vào bằng mã/mời/rời/giải tán/sửa/duyệt Kênh chuyên môn, nhắn tin/gửi đính kèm tài liệu hoặc đề thi, tắt/bật thông báo, ghim hội thoại/tin nhắn, xóa lịch sử chat, đánh dấu đã đọc, gọi thoại Huddle.\n"
        "7. Diễn đàn Học thuật: xem/tìm bài viết, bình luận, bài đã lưu, đăng/sửa/xóa bài, thích/bỏ thích, bình luận, chia sẻ bài sang Q-Group.\n"
        "8. Hỗ trợ, Tài khoản & Gói cước: xem hồ sơ, cấu hình cá nhân, bảng giá gói Free/Pro/Team/Plus, gói đang dùng, lịch sử đơn hàng, lượt/token còn lại, danh sách/chi tiết phiếu hỗ trợ; sửa hồ sơ/tùy chọn/thu hồi phiên đăng nhập; tạo/hủy đơn nâng cấp; tạo/trả lời phiếu hỗ trợ.\n"
        "9. Tìm kiếm thêm thông tin thực tế ngoài Internet (thông tư Bộ GD&ĐT, ngày âm lịch...) hoặc hỏi lý thuyết/cách sử dụng các tính năng web.\n"
        "10. Lớp học tập cho sinh viên (Kênh học tập): xem danh sách lớp giảng viên/của tôi/công khai, thành viên, thông báo, bài tập/đề thi lớp, cảnh báo SEB, thống kê điểm; tạo/sửa/xóa/vào bằng mã/rời lớp, mời giảng viên dạy chung, duyệt/từ chối/xóa sinh viên, đăng thông báo, giao đề thi/bài tập, đóng/mở/xóa bài tập.\n"
    )

    per_persona = max(16, math.ceil(count / len(personas)))
    sub_batch_size = 34
    jobs: List[Tuple[int, int, Dict[str, str], int]] = []
    for p_idx, persona in enumerate(personas):
        rounds_for_p = max(1, math.ceil((per_persona + 8) / sub_batch_size))
        for r_idx in range(rounds_for_p):
            jobs.append((p_idx, r_idx, persona, min(sub_batch_size, per_persona + 8)))

    def _run_sim_job(job_idx: int, job: Tuple[int, int, Dict[str, str], int]) -> Tuple[str, List[Dict[str, Any]]]:
        p_idx, r_idx, persona, need_n = job
        sys_inst = (
            "Bạn là BỘ GIẢ LẬP NGƯỜI DÙNG THẬT (Blind User Simulator) — đóng vai giảng viên đại học Việt Nam chat với trợ lý Quanta.\n"
            "TUYỆT ĐỐI KHÔNG dùng ngôn ngữ kỹ thuật lập trình hay tên hàm/ID code.\n"
            f"Bối cảnh sản phẩm:\n{web_surface_desc}\n{priority_hints}\n"
            'Xuất JSON object {"items": [{"query": "...", "currentScreen": "...", "historySnippet": "..."}]}.\n'
            "- `currentScreen` chọn hợp lý trong: " + ", ".join(screens) + " (gồm cả tình huống đứng màn hình này nhưng kêu việc màn hình khác!).\n"
            '- `historySnippet` rỗng "" cho câu độc lập; điền 1 câu ngắn nếu `query` là câu nối tiếp thiếu chủ ngữ.\n'
            "- Tự nhiên 100%, không lặp khuôn mẫu."
        )
        user_prompt = (
            f"Persona [{persona['id']}]: {persona['desc']}\n"
            f"Trọng tâm: {persona['focus']}\n"
            f"Sinh đúng {need_n} câu yêu cầu thực tế khác nhau hoàn toàn (seed={seed}-{p_idx}-{r_idx})."
        )
        try:
            obj = call_gemini_pool_json(
                keys,
                sys_inst,
                user_prompt,
                start_key_idx=(seed + job_idx) % len(keys),
                model="gemini-3-flash-preview",
                temperature=0.95,
            )
            return persona["id"], list(obj.get("items") or [])
        except Exception as exc:
            print(f"[WARN] Sim job {p_idx}-{r_idx} failed: {exc}", file=sys.stderr)
            return persona["id"], []

    t0 = time.perf_counter()
    max_workers = min(8, max(2, len(keys)))
    raw_batches: List[Tuple[str, List[Dict[str, Any]]]] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [pool.submit(_run_sim_job, idx, j) for idx, j in enumerate(jobs)]
        for fut in as_completed(futs):
            raw_batches.append(fut.result())

    generated: List[Dict[str, Any]] = []
    for persona_id, parsed_items in raw_batches:
        for it in parsed_items:
            if not isinstance(it, dict):
                continue
            q = re.sub(r"\s+", " ", str(it.get("query") or "")).strip()
            if not q or len(q) < 2 or forbidden_re.search(q):
                continue
            scr = str(it.get("currentScreen") or "dashboard").strip().lower()
            if scr not in screens:
                scr = "dashboard"
            hist = re.sub(r"\s+", " ", str(it.get("historySnippet") or "")).strip()
            if len(q.split()) <= 2 and not hist and contextless_re.match(q):
                continue
            nq = norm_fn(q)
            if nq in seen_q:
                continue
            seen_q.add(nq)
            generated.append({
                "id": qid_fn(q, scr, hist),
                "source": "blind_sim",
                "persona": persona_id,
                "query": q,
                "currentScreen": scr,
                "historySnippet": hist,
            })
            if len(generated) >= count:
                break
        if len(generated) >= count:
            break

    out_path = reports_dir / output_name
    out_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in generated) + "\n", encoding="utf-8")
    print(f"Blind simulator (parallel {max_workers}w across {len(keys)} keys) generated {len(generated)} queries in {time.perf_counter()-t0:.1f}s -> {out_path}")
    return generated


def run_pool_debate_triage(
    keys: List[str],
    contract_path: Path,
    dataset_dir: Path,
    reports_dir: Path,
    cycle_name: str,
    batch_size: int = 32,
    fresh: bool = False,
) -> Dict[str, int]:
    _require_keys(keys)
    compact_contract = build_compact_contract_text(contract_path, dataset_dir)
    contract_obj = json.loads(contract_path.read_text(encoding="utf-8"))
    valid_tools = set(contract_obj["tools"].keys())
    valid_domains = set(contract_obj["domains"])
    valid_zones = set(contract_obj["lecturerZones"].keys())

    sdir = reports_dir / f"{cycle_name}_slices"
    items: List[Dict[str, Any]] = []
    for p in sorted(sdir.glob("slice_*.json")):
        items.extend(json.loads(p.read_text(encoding="utf-8")))
    if not items:
        raise RuntimeError(f"Khong tim thay items trong {sdir}")

    t0 = time.perf_counter()
    batches = [items[i : i + batch_size] for i in range(0, len(items), batch_size)]
    max_workers = min(5, max(2, len(keys) // 2))
    tdir = reports_dir / f"{cycle_name}_triage"
    ckpt_dir = tdir / "checkpoints"
    if fresh:
        shutil.rmtree(ckpt_dir, ignore_errors=True)
        for old_name in ("unanimous_3_of_3.jsonl", "roundtable_needed.jsonl", "rejected_pool.jsonl"):
            (tdir / old_name).unlink(missing_ok=True)
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    def _debate_one_batch(b_idx: int, batch: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        ckpt_file = ckpt_dir / f"batch_{b_idx:03d}.json"
        cached = None if fresh else _load_valid_batch_checkpoint(ckpt_file, batch)
        if cached is not None:
            return cached
        slim_input = json.dumps(
            [{"id": x["id"], "q": x["query"], "scr": x.get("currentScreen", "dashboard"), "hist": x.get("historySnippet", "")} for x in batch],
            ensure_ascii=False,
        )
        p1a_sys = (
            "Agent 1A (User Realism Critic). Đánh giá từng item:\n"
            "- KEEP: câu giảng viên thật tự nhiên (kể cả teencode, không dấu, câu nối khi có hist).\n"
            "- FLAG_AMBIGUOUS: câu quá cộc <=2 từ thiếu hist hoặc tối nghĩa.\n"
            "- REJECT_UNREALISTIC: câu test rác đếm lượt/số lần, lộ key kỹ thuật, vô nghĩa.\n"
            'Xuất JSON: {"items": [{"id":"...", "realism":"KEEP|FLAG_AMBIGUOUS|REJECT_UNREALISTIC", "note":"rỗng nếu KEEP"}]}'
        )
        p1b_sys = (
            "Agent 1B (Code Architect Labeler - Quanta v3.3). Tuân thủ TUYỆT ĐỐI hợp đồng rút gọn dưới đây.\n"
            f"{compact_contract}\n"
            "- CHỈ sử dụng đúng 3 mode trong `MODES = [\"casual\", \"readonly_qa\", \"action_command\"]`. Các lệnh cần tra cứu rồi thực thi (multi-step lookup + write) BẮT BUỘC gắn `mode=\"action_command\"`, TUYỆT ĐỐI KHÔNG dùng `\"read_then_plan\"`. Mọi `action_command` BẮT BUỘC chứa ít nhất 1 Write tool (`readOnly=false`); các tổ hợp chỉ gồm Read tool (vd `['studyGroup.list']`, `['doc.list', 'doc.readPages']`) TUYỆT ĐỐI là `mode=\"readonly_qa\"`.\n"
            "- `READONLY_ACTION_ALLOWLIST` là RỖNG: `billing.read` sở hữu toàn bộ 8 scope đọc (`get_profile`, `list_prefs`, `list_plans`, `my_subscription`, `order_history`, `quota`, `list_tickets`, `ticket_detail`). `account.manage`, `payment.manage`, `support.prepareTicket` thuần Write — KHÔNG BAO GIỜ gán cho `readonly_qa`.\n"
            "- Phân biệt RÕ `doc.searchRag` vs `billing.read`: câu hỏi cách làm/FAQ/tính năng/ưu đãi/tương thích LMS ('Làm thế nào...', 'Cách kiểm tra...', 'Gói Free có ... không?', 'hỗ trợ LMS nào?', 'ưu đãi 20/11', 'hóa đơn đỏ') -> `doc.searchRag` (scope=system); CHỈ dùng `billing.read` khi tra cứu dữ liệu sống của user hoặc bảng giá gói (quota/lượt/token còn lại, gói đang dùng, đơn VietQR, danh sách/trạng thái ticket đã gửi, hồ sơ).\n"
            "- KHÔNG nhét thêm `\"general\"` vào tác vụ đơn miền (`[\"billing.read\"]`/`[\"account.manage\"]` ở `billing_support`, `[\"doc.list\"]` ở `docs_generate`), KHÔNG gán >= 4 domains cho `ui.openView` trừ khi câu thật sự trải nhiều màn hình; Huddle / ghi âm tin nhắn thuộc `[\"qgroup\"]`.\n"
            "- Các từ chỉ thị ngữ cảnh màn hình hiện tại ('đề thi này', 'giáo trình này', 'tài khoản của tôi', 'bước 4', 'bài viết này') dùng workspace hiện tại (`needsHistory=false`), KHÔNG đánh `needsHistory=true` khi `hist` rỗng trừ khi câu cụt thiếu chủ ngữ thật sự phụ thuộc lượt chat trước.\n"
            "- `doc.manage`, `qgroup.friend`, `qgroup.group`, `qgroup.chatManage`, `studyGroup.list/manage` thay thế các mẹo `ui.openView` cũ; `ui.openView` CHỈ dùng khi mở màn hình/modal/chọn file upload/Huddle/trộn UI Bước 4.\n"
            "- Tách rạch ròi 3 domain xã hội/lớp học: `qgroup` (chat 1-1, bạn bè, Kênh chuyên môn đồng nghiệp) vs `forum` (bài đăng cộng đồng công khai) vs `study_groups` (Lớp học tập cho sinh viên, giao đề/bài tập, duyệt SV, SEB, thống kê điểm).\n"
            "- Mọi item LUÔN có ít nhất 1 domain trong `domains[]` (7 domains chuẩn; `casual` luôn dùng `[\"general\"]` và `tools=[]`). TUYỆT ĐỐI KHÔNG dùng `\"general_admin\"` hay `\"qgroup_forum\"` hay `\"qgroup.setMute\"`.\n"
            'Xuất JSON object (KHÔNG xuất array trần): {"labels": [{"id":"...", "mode":"casual|readonly_qa|action_command", "domains":["general"], "tools":[], "targetZones":[], "needsHistory":false, "isHardNegative":false}]}'
        )

        with ThreadPoolExecutor(max_workers=2) as pair_exec:
            f1a = pair_exec.submit(call_gemini_pool_json, keys, p1a_sys, f"Đánh giá {len(batch)} câu:\n{slim_input}", b_idx % len(keys), "gemini-3-flash-preview", 0.1, 0)
            f1b = pair_exec.submit(call_gemini_pool_json, keys, p1b_sys, f"Gán nhãn {len(batch)} câu:\n{slim_input}", (b_idx + 3) % len(keys), "gemini-3-flash-preview", 0.1, 256)
            res1a = f1a.result()
            res1b = f1b.result()

        list1b = _extract_result_list(res1b, "labels")
        p2a_sys = (
            "Agent 2A (Adversarial Skeptic - Quanta v3.3). Phản biện gắt từng nhãn của 1B theo RULES & CANONICAL MATRIX:\n"
            "- Chỉ ghi `status='OK'` với mảng rỗng nếu hoàn toàn chuẩn.\n"
            "- Kiểm tra nghiêm ngặt: (1) chỉ 3 mode `casual|readonly_qa|action_command` (cấm `read_then_plan`; mọi `action_command` BẮT BUỘC có >= 1 Write tool `readOnly=false`, không được gắn `action_command` cho tổ hợp thuần Read tool như `['studyGroup.list']`); (2) `readonly_qa` CHỈ chứa Read tool (`READONLY_ACTION_ALLOWLIST` rỗng, đọc dữ liệu sống profile/plan/order/quota/ticket là `billing.read`, còn hỏi cách làm/FAQ/tính năng/LMS/ưu đãi 20-11/hóa đơn đỏ là `doc.searchRag`, KHÔNG dùng `payment.manage`/`account.manage`/`support.prepareTicket`); (3) xóa/sửa/chia sẻ sách phải là `doc.manage`, kết bạn/nhóm/mute/pin/xóa chat Q-Group phải là `qgroup.*`, lớp học tập SV phải là `studyGroup.*` (không lạm dụng `ui.openView`, Huddle/ghi âm là `[\"qgroup\"]`, cấm `ui.openView` tràn nhiều domain); (4) không nhét thừa `\"general\"` vào tác vụ đơn miền (`billing.read`/`account.manage`/`doc.list`), chỉ thị màn hình hiện tại ('đề thi này', 'bước 4') có `needsHistory=false`, phân biệt `qgroup` vs `forum` vs `study_groups`, cấm `general_admin`/`qgroup_forum`/`qgroup.setMute`.\n"
            "- Nếu có BẤT KỲ sai sót nào, đặt `status='CHALLENGE'` kèm `objection`, `proposedMode`, `proposedDomains`, `proposedTools`.\n"
            f"{compact_contract}\n"
            'Xuất JSON object (KHÔNG xuất array trần): {"challenges": [{"id":"...", "status":"OK|CHALLENGE", "objection":"", "proposedMode":"", "proposedDomains":[], "proposedTools":[]}]}'
        )
        p2a_user = f"INPUT:\n{slim_input}\n\n1B LABELS:\n{json.dumps(list1b, ensure_ascii=False)}"
        res2a = call_gemini_pool_json(keys, p2a_sys, p2a_user, (b_idx + 6) % len(keys), "gemini-3-flash-preview", 0.1, 256)

        m1a = {x.get("id"): x for x in _extract_result_list(res1a, "items")}
        m1b = {x.get("id"): x for x in list1b}
        m2a = {x.get("id"): x for x in _extract_result_list(res2a, "challenges")}

        merged = []
        for raw in batch:
            rid = raw["id"]
            c = m1a.get(rid) or {"realism": "FLAG_AMBIGUOUS", "note": "missing_1a"}
            lb = m1b.get(rid) or {}
            sk = m2a.get(rid) or {"status": "CHALLENGE", "objection": "missing_2a", "proposedMode": "", "proposedDomains": [], "proposedTools": []}
            merged.append({**raw, "r1a": c, "l1b": lb, "s2a": sk})
        ckpt_file.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
        return merged

    pool_results: List[Dict[str, Any]] = []
    done_batches = 0
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futs = [executor.submit(_debate_one_batch, idx, b) for idx, b in enumerate(batches)]
        for fut in as_completed(futs):
            pool_results.extend(fut.result())
            done_batches += 1
            print(f"[pool-triage {cycle_name}] batch {done_batches}/{len(batches)} done ({time.perf_counter()-t0:.1f}s)", flush=True)

    unanimous: List[Dict[str, Any]] = []
    roundtable: List[Dict[str, Any]] = []
    rejected_auto: List[Dict[str, Any]] = []

    for row in pool_results:
        r1a = row["r1a"]
        l1b = row["l1b"]
        s2a = row["s2a"]
        q = str(row.get("query") or "")
        ql = q.lower()
        mode = str(l1b.get("mode") or "")
        doms = [str(d).strip() for d in (l1b.get("domains") or []) if str(d).strip()]
        tools = [str(t).strip() for t in (l1b.get("tools") or []) if str(t).strip()]
        zones = [str(z).strip() for z in (l1b.get("targetZones") or []) if str(z).strip() and str(z).strip() in valid_zones]
        meta = _origin_meta(row)

        ql_norm = _strip_accents(q)
        is_system_noise = bool(
            re.search(r"(?:\((?:lần|lượt)\s*\d+\)|#\d+|\(\d{1,3}\))\s*$", ql)
            or re.search(
                r"^\[phản\s*hồi\s*chủ\s*động|\[QUANTA_INCIDENT_RECOVERY\]|^__.*__$|"
                r"\[Tự\s*động\s*thức\s*giấc|Mình\s+vừa\s+gặp\s+sự\s+cố\s+trên\s+màn\s+hình|"
                r"E2E\s+(?:Sweep|Kênh\s+Vét\s+Cạn).*\d{8,}",
                q,
                re.IGNORECASE,
            )
        )
        has_product_word = any(w in ql_norm for w in _PRODUCT_REAL_WORDS)
        is_gibberish = (not any(ch.isalpha() for ch in ql_norm)) or len(ql_norm.strip()) < 2

        if (
            r1a.get("realism") == "REJECT_UNREALISTIC"
            and s2a.get("status") == "OK"
            and (is_system_noise or is_gibberish or not has_product_word)
        ):
            clean_doms = [d for d in doms if d in valid_domains]
            rejected_auto.append({
                "id": row["id"], "source": row.get("source"), "query": q, "currentScreen": row.get("currentScreen"),
                "historySnippet": row.get("historySnippet", ""), "verdict": "REJECT_UNREALISTIC",
                "consensusVotes": 4, "mode": mode if mode in ALLOWED_MODES else "casual",
                "domains": clean_doms or ["general"], "tools": [], "targetZones": [],
                "needsHistory": False, "isHardNegative": False, "debateSummary": f"1A+2A auto-rejected spam: {r1a.get('note', '')}",
                **meta,
            })
            continue

        hard_flags = []
        if r1a.get("realism") != "KEEP":
            hard_flags.append(f"1A:{r1a.get('realism')}")
        if s2a.get("status") != "OK":
            hard_flags.append("2A:CHALLENGE")
        if mode not in ALLOWED_MODES:
            hard_flags.append("bad_mode")
        if any(d in LEGACY_DOMAINS for d in doms):
            hard_flags.append("legacy_domain")
        if any(t in LEGACY_TOOLS for t in tools):
            hard_flags.append("legacy_tool")
        if not doms or any(d not in valid_domains for d in doms):
            hard_flags.append("bad_domains")
        if any(t not in valid_tools for t in tools):
            hard_flags.append("bad_tools")
        if mode == "action_command":
            if not tools:
                hard_flags.append("action_missing_tools")
            elif _all_readonly_tools(tools, contract_obj["tools"]):
                hard_flags.append("action_command_all_readonly_tools")
        if mode == "casual":
            if tools:
                hard_flags.append("casual_has_tools")
            if set(doms) != {"general"}:
                hard_flags.append("casual_wrong_domain")
        if mode == "readonly_qa":
            if not tools:
                hard_flags.append("readonly_qa_missing_tools")
            write_tools = [
                t for t in tools
                if t in contract_obj["tools"] and not bool(contract_obj["tools"][t].get("readOnly", False))
            ]
            if write_tools:
                hard_flags.append("readonly_has_write_tool")
        for t in tools:
            if t != "ui.openView" and t in contract_obj["tools"]:
                if not set(contract_obj["tools"][t]["domains"]).intersection(doms):
                    hard_flags.append(f"domain_mismatch:{t}")
        if any(k in ql for k in ("tỉ lệ", "tỷ lệ", "ma trận bloom", "câu khó")) and mode == "action_command" and "exam.generate" not in tools:
            hard_flags.append("bloom_drift")
        if any(k in ql for k in ("lượt tạo", "bao nhiêu lượt", "hạn mức", "token", "quota")) and mode == "readonly_qa" and set(tools) != {"billing.read"}:
            hard_flags.append("quota_drift")
        needs_hist = bool(l1b.get("needsHistory", False))
        hist_txt = str(row.get("historySnippet") or "").strip()
        if needs_hist and not hist_txt:
            hard_flags.append("needs_history_empty_snippet")
        if len(q.split()) <= 3 and not hist_txt and mode == "action_command":
            hard_flags.append("short_action_no_hist")
        if re.search(r"(?:\((?:lần|lượt)\s*\d+\)|#\d+|\(\d{1,3}\))\s*$", ql):
            hard_flags.append("trace_counter_leak")
        if tools == ["ui.openView"] and len(doms) >= 3:
            hard_flags.append("ui_openview_domain_sprawl")
        if (
            tools == ["ui.openView"]
            and (doms == ["general"] or doms == ["general_admin"])
            and not _SOCIAL_LINK_EXEMPT_RE.search(ql_norm)
            and any(k in ql_norm for k in _GENERAL_DRIFT_KEYWORDS)
        ):
            hard_flags.append("domain_drift_general")
        if tools == ["doc.list"] and any(k in ql_norm for k in ("tai sach", "tai giao trinh", "upload sach", "up giao trinh")):
            hard_flags.append("doc_upload_missing_ui_openview")
        if "chia se" in ql_norm and any(k in ql_norm for k in ("bai viet", "bai dang", "bai hay", "bai nay")) and "qgroup.sendMessage" in tools:
            hard_flags.append("forum_share_wrong_tool")
        if "ui.openView" in tools and any(k in ql_norm for k in ("hieu ung hat", "tuyet roi", "particles")) and "account.manage" not in tools:
            hard_flags.append("toggle_particles_wrong_tool")

        if not hard_flags:
            unanimous.append({
                "id": row["id"], "source": row.get("source"), "query": q, "currentScreen": row.get("currentScreen"),
                "historySnippet": row.get("historySnippet", ""), "mode": mode, "domains": sorted(set(doms)),
                "tools": tools, "targetZones": zones, "needsHistory": bool(l1b.get("needsHistory", False) and hist_txt),
                "isHardNegative": bool(l1b.get("isHardNegative", False)),
                **meta,
            })
        else:
            roundtable.append({
                "id": row["id"], "source": row.get("source"), "query": q, "currentScreen": row.get("currentScreen"),
                "historySnippet": row.get("historySnippet", ""), "hardFlags": hard_flags,
                "p1a": r1a, "p1b": {"mode": mode, "domains": doms, "tools": tools, "zones": zones, "needsHistory": l1b.get("needsHistory", False)},
                "p2a": s2a,
                **meta,
            })

    tdir = reports_dir / f"{cycle_name}_triage"
    tdir.mkdir(parents=True, exist_ok=True)
    (tdir / "unanimous_3_of_3.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in unanimous) + ("\n" if unanimous else ""), encoding="utf-8")
    (tdir / "roundtable_needed.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in roundtable) + ("\n" if roundtable else ""), encoding="utf-8")
    (tdir / "rejected_pool.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rejected_auto) + ("\n" if rejected_auto else ""), encoding="utf-8")

    summary = {
        "cycle": cycle_name,
        "elapsedSec": round(time.perf_counter() - t0, 1),
        "totalProcessed": len(pool_results),
        "unanimous_3_of_3": len(unanimous),
        "roundtable_needed": len(roundtable),
        "auto_rejected": len(rejected_auto),
        "triageDir": str(tdir),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return summary


def run_pool_roundtable_adjudication(
    keys: List[str],
    contract_path: Path,
    dataset_dir: Path,
    reports_dir: Path,
    cycle_name: str,
    audit_batch_size: int = 38,
    judge_batch_size: int = 22,
    fresh: bool = False,
) -> Dict[str, Any]:
    """Chạy Agent 2B Fast Audit (trên 3/3) + Final Roundtable Judge (trên disputed) song song qua API pool."""
    _require_keys(keys)
    compact_contract = build_compact_contract_text(contract_path, dataset_dir)
    contract_obj = json.loads(contract_path.read_text(encoding="utf-8"))
    valid_tools = set(contract_obj["tools"].keys())
    valid_domains = set(contract_obj["domains"])
    valid_zones = set(contract_obj["lecturerZones"].keys())

    tdir = reports_dir / f"{cycle_name}_triage"
    unanimous = _read_jsonl_local(tdir / "unanimous_3_of_3.jsonl")
    roundtable = _read_jsonl_local(tdir / "roundtable_needed.jsonl")
    rejected_auto = _read_jsonl_local(tdir / "rejected_pool.jsonl")

    audit_ckpt = tdir / "audit_checkpoints"
    judge_ckpt = tdir / "judge_checkpoints"
    out_path = reports_dir / f"{cycle_name}_adjudicated.jsonl"
    if fresh:
        shutil.rmtree(audit_ckpt, ignore_errors=True)
        shutil.rmtree(judge_ckpt, ignore_errors=True)
        out_path.unlink(missing_ok=True)
    audit_ckpt.mkdir(parents=True, exist_ok=True)
    judge_ckpt.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    max_workers = min(5, max(2, len(keys) // 2))

    # 1. Agent 2B Fast Audit on unanimous 3/3
    audit_batches = [unanimous[i : i + audit_batch_size] for i in range(0, len(unanimous), audit_batch_size)]

    def _audit_batch(b_idx: int, batch: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        ckpt_file = audit_ckpt / f"batch_{b_idx:03d}.json"
        cached = None if fresh else _load_valid_batch_checkpoint(ckpt_file, batch)
        if cached is not None:
            return cached

        slim = [
            {
                "id": x["id"],
                "q": x["query"],
                "scr": x.get("currentScreen", "dashboard"),
                "hist": x.get("historySnippet", ""),
                "mode": x["mode"],
                "domains": x["domains"],
                "tools": x["tools"],
            }
            for x in batch
        ]
        sys_2b = (
            "Agent 2B (Fast Verifier - Quanta v3.3). Kiểm tra nhanh danh sách 3/3 đồng thuận theo hợp đồng:\n"
            f"{compact_contract}\n"
            "- CHỈ dùng 3 mode: `casual|readonly_qa|action_command` (lookup+write là `action_command`, KHÔNG dùng `read_then_plan`; mọi `action_command` BẮT BUỘC có >= 1 Write tool `readOnly=false`, tổ hợp thuần Read tool như `['studyGroup.list']` là `readonly_qa`).\n"
            "- `READONLY_ACTION_ALLOWLIST` rỗng: tra cứu dữ liệu sống profile/prefs/plans/sub/orders/quota/tickets dùng `billing.read`; còn hỏi cách làm/FAQ/tính năng/LMS/ưu đãi 20-11/hóa đơn đỏ dùng `doc.searchRag` (`account.manage`, `payment.manage`, `support.prepareTicket` thuần Write).\n"
            "- Không nhét thừa `\"general\"` cho `billing.read`/`account.manage`/`doc.list` đơn miền; `ui.openView` Huddle/ghi âm dùng `[\"qgroup\"]`, không gán >= 4 domains; chỉ thị màn hình hiện tại ('đề thi này', 'bước 4') dùng `needsHistory=false`.\n"
            "- Không nhầm `doc.manage`/`qgroup.*`/`studyGroup.*` với `ui.openView`, không nhầm `qgroup` vs `forum` vs `study_groups`, không dùng `general_admin`/`qgroup_forum`/`qgroup.setMute`.\n"
            "- Nếu chuẩn 100%: `verdict='OK'`.\n"
            "- Nếu phát hiện lỗi sai nghiêm trọng (nhầm mode, nhầm `billing.read` với `doc.searchRag`/`payment.manage`/`account.manage`/`support.prepareTicket`, dùng `ui.openView` thay BE tool hoặc tràn domain, thiếu tool cần thiết, câu rác): "
            "đặt `verdict='FIX'` (ghi rõ `mode`, `domains`, `tools`, `note`) hoặc `verdict='REJECT_UNREALISTIC'`.\n"
            'Xuất JSON: {"audits": [{"id":"...", "verdict":"OK|FIX|REJECT_UNREALISTIC", "mode":"", "domains":[], "tools":[], "note":""}]}'
        )
        res = call_gemini_pool_json(
            keys,
            sys_2b,
            f"Kiểm định {len(batch)} mục:\n{json.dumps(slim, ensure_ascii=False)}",
            start_key_idx=(b_idx + 2) % len(keys),
            model="gemini-3-flash-preview",
            temperature=0.1,
            thinking_budget=0,
        )
        by_id = {str(a.get("id") or ""): a for a in _extract_result_list(res, "audits")}
        out: List[Dict[str, Any]] = []
        for x in batch:
            meta = _origin_meta(x)
            hist_txt = str(x.get("historySnippet") or "").strip()
            clean_nh = bool(x.get("needsHistory", False) and hist_txt)
            a = by_id.get(str(x["id"]))
            if not isinstance(a, dict) or not str(a.get("verdict") or "").strip():
                out.append({
                    **x,
                    **meta,
                    "consensusVotes": 2,
                    "verdict": "DISPUTED",
                    "debateSummary": "2B Fast Audit omitted item id or verdict (fail-closed -> DISPUTED).",
                })
                continue
            v = str(a.get("verdict") or "").strip().upper()
            if v == "REJECT_UNREALISTIC":
                out.append({**x, **meta, "consensusVotes": 3, "verdict": "REJECT_UNREALISTIC", "debateSummary": f"2B rejected: {a.get('note', '')}"})
            elif v == "FIX":
                new_m = str(a.get("mode") or x["mode"]).strip()
                raw_d = a.get("domains") if a.get("domains") else x["domains"]
                new_d = sorted({str(d).strip() for d in raw_d if str(d).strip() in valid_domains})
                raw_t = a.get("tools") if "tools" in a and a.get("tools") is not None else x["tools"]
                new_t = [str(t).strip() for t in raw_t if str(t).strip() in valid_tools]
                if new_m == "casual":
                    new_t = []
                    if not new_d and "general" in valid_domains:
                        new_d = ["general"]
                else:
                    new_d = _prune_superfluous_domains(new_d, new_t, str(x.get("query") or ""), str(x.get("currentScreen") or ""))
                invalid_fix = (
                    new_m not in ALLOWED_MODES
                    or not new_d
                    or (new_m == "casual" and new_d != ["general"])
                    or (new_m == "action_command" and (not new_t or _all_readonly_tools(new_t, contract_obj["tools"])))
                    or (
                        new_m == "readonly_qa"
                        and (
                            not new_t
                            or any(t in contract_obj["tools"] and not bool(contract_obj["tools"][t].get("readOnly", False)) for t in new_t)
                        )
                    )
                    or bool(_closure_missing_tools(new_t, new_d, contract_obj["tools"]))
                    or (new_t == ["ui.openView"] and len(new_d) >= 4)
                )
                if invalid_fix:
                    out.append({
                        **x,
                        **meta,
                        "consensusVotes": 2,
                        "verdict": "DISPUTED",
                        "debateSummary": f"2B Fast Audit FIX invalid after filter (fail-closed -> DISPUTED): {a.get('note', '')}",
                    })
                else:
                    out.append({
                        **x,
                        **meta,
                        "mode": new_m,
                        "domains": new_d,
                        "tools": new_t,
                        "needsHistory": clean_nh,
                        "consensusVotes": 3,
                        "verdict": "FIXED_BY_DEBATE",
                        "debateSummary": f"2B Fast Audit fixed (3/4): {a.get('note', '')}",
                    })
            elif v == "OK":
                pruned_doms = _prune_superfluous_domains(list(x["domains"]), list(x["tools"]), str(x.get("query") or ""), str(x.get("currentScreen") or ""))
                out.append({
                    **x,
                    **meta,
                    "domains": pruned_doms,
                    "needsHistory": clean_nh,
                    "consensusVotes": 4,
                    "verdict": "AGREED",
                    "debateSummary": "4/4 đồng thuận (Pool 1A+1B+2A + 2B Fast Audit).",
                })
            else:
                out.append({
                    **x,
                    **meta,
                    "consensusVotes": 2,
                    "verdict": "DISPUTED",
                    "debateSummary": f"2B Fast Audit unknown verdict '{v}' (fail-closed -> DISPUTED).",
                })
        ckpt_file.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        return out

    # 2. Agent 2B Final Roundtable Judge on disputed items
    judge_batches = [roundtable[i : i + judge_batch_size] for i in range(0, len(roundtable), judge_batch_size)]

    def _judge_batch(b_idx: int, batch: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        ckpt_file = judge_ckpt / f"batch_{b_idx:03d}.json"
        cached = None if fresh else _load_valid_batch_checkpoint(ckpt_file, batch)
        if cached is not None:
            return cached

        slim = [
            {
                "id": x["id"],
                "q": x["query"],
                "scr": x.get("currentScreen", "dashboard"),
                "hist": x.get("historySnippet", ""),
                "flags": x.get("hardFlags", []),
                "1a": x.get("p1a", {}),
                "1b": x.get("p1b", {}),
                "2a": x.get("p2a", {}),
            }
            for x in batch
        ]
        sys_judge = (
            "Agent 2B (Roundtable Final Judge - Quanta v3.3). Phán quyết cuối cùng cho các ca tranh luận (1A vs 1B vs 2A) theo đúng hợp đồng:\n"
            f"{compact_contract}\n"
            "- Phân tích phản biện của 2A và cờ `flags`. CHỈ dùng 3 mode `casual|readonly_qa|action_command` (KHÔNG dùng `read_then_plan`). Mọi `action_command` BẮT BUỘC có >= 1 Write tool (`readOnly=false`); các tổ hợp chỉ gồm Read tool như `['studyGroup.list']` hoặc `['doc.list', 'doc.readPages']` là `readonly_qa`.\n"
            "- `READONLY_ACTION_ALLOWLIST` rỗng: hỏi bảng giá/gói đang dùng/lượt còn lại/quota/token/hồ sơ/đơn hàng/ticket -> `readonly_qa` + `['billing.read']`; còn hỏi cách làm/FAQ/tính năng/LMS/ưu đãi 20-11/hóa đơn đỏ ('Làm thế nào...', 'Gói Free có ... không?') -> `readonly_qa` + `['doc.searchRag']`; khẩu ngữ nâng cấp/mua gói ('nâng cấp đi', 'pro đi') -> `action_command` + `['billing_support']` + `['payment.manage']`.\n"
            "- KHÔNG giữ thừa `\"general\"` khi tool chỉ thuộc đơn miền (`billing.read`/`account.manage`/`doc.list`); `ui.openView` KHÔNG mang >= 4 domains trừ khi đa miền rõ rệt (Huddle / ghi âm tin nhắn dùng `['qgroup']`).\n"
            "- Chỉ thị màn hình hiện tại ('đề thi này', 'giáo trình này', 'tài khoản của tôi', 'bước 4') dùng workspace hiện tại (`needsHistory=false`). Các lệnh ngắn có nghĩa rõ ràng ('sang bước 4', 'mở forum', 'xuất pdf') cứu thành `AGREED`/`FIXED_BY_DEBATE` thay vì reject nhầm.\n"
            "- Tách rạch ròi `doc.manage`/`qgroup.*`/`studyGroup.*` vs `ui.openView`, và `qgroup` vs `forum` vs `study_groups`; dùng `'general'` (KHÔNG dùng `'general_admin'`).\n"
            "- Trả `verdict`: `'AGREED'` (đồng ý 1B/cũ), `'FIXED_BY_DEBATE'` (sửa chuẩn theo kết luận hội đồng, votes=3..4), `'DISPUTED'` (quá mơ hồ thiếu ngữ cảnh -> votes<=2), hoặc `'REJECT_UNREALISTIC'` (rác/lỗi).\n"
            'Xuất JSON: {"judgments": [{"id":"...", "verdict":"AGREED|FIXED_BY_DEBATE|DISPUTED|REJECT_UNREALISTIC", "consensusVotes":4, "mode":"...", "domains":[], "tools":[], "targetZones":[], "needsHistory":false, "isHardNegative":false, "summary":"ngắn gọn"}]}'
        )
        res = call_gemini_pool_json(
            keys,
            sys_judge,
            f"Phán quyết {len(batch)} ca tranh luận:\n{json.dumps(slim, ensure_ascii=False)}",
            start_key_idx=(b_idx + 5) % len(keys),
            model="gemini-3-flash-preview",
            temperature=0.1,
            thinking_budget=256,
        )
        by_id = {str(j.get("id") or ""): j for j in _extract_result_list(res, "judgments")}
        out: List[Dict[str, Any]] = []
        for x in batch:
            meta = _origin_meta(x)
            j = by_id.get(str(x["id"]))
            p1b = x.get("p1b") or {}
            if not isinstance(j, dict):
                fb_mode = str(p1b.get("mode") or "readonly_qa").strip()
                if fb_mode not in ALLOWED_MODES:
                    fb_mode = "readonly_qa"
                fb_doms = sorted({str(d).strip() for d in (p1b.get("domains") or []) if str(d).strip() in valid_domains})
                if fb_mode == "casual" and not fb_doms and "general" in valid_domains:
                    fb_doms = ["general"]
                fb_tools = [] if fb_mode == "casual" else [str(t).strip() for t in (p1b.get("tools") or []) if str(t).strip() in valid_tools]
                fb_zones = [str(z).strip() for z in (p1b.get("zones") or []) if str(z).strip() in valid_zones]
                out.append({
                    "id": x["id"],
                    "source": x.get("source") or "blind_sim",
                    "query": x["query"],
                    "currentScreen": x.get("currentScreen") or "dashboard",
                    "historySnippet": x.get("historySnippet") or "",
                    "mode": fb_mode,
                    "domains": fb_doms,
                    "tools": fb_tools,
                    "targetZones": fb_zones,
                    "needsHistory": bool(p1b.get("needsHistory", False)),
                    "isHardNegative": bool(x.get("isHardNegative", True)),
                    "consensusVotes": 2,
                    "verdict": "DISPUTED",
                    "debateSummary": "Roundtable Judge omitted item id (fail-closed -> DISPUTED).",
                    **meta,
                })
                continue

            ver = str(j.get("verdict") or "DISPUTED").strip().upper()
            if ver not in ("AGREED", "FIXED_BY_DEBATE", "DISPUTED", "REJECT_UNREALISTIC"):
                ver = "DISPUTED"
            default_votes = 4 if ver == "AGREED" else (3 if ver == "FIXED_BY_DEBATE" else 2)
            raw_votes = j.get("consensusVotes")
            if isinstance(raw_votes, bool) or raw_votes is None or raw_votes == "":
                votes = default_votes
            else:
                try:
                    votes = int(raw_votes)
                except (TypeError, ValueError):
                    votes = default_votes
            mode = str(j.get("mode") or p1b.get("mode") or "readonly_qa").strip()
            if mode not in ALLOWED_MODES:
                mode = "readonly_qa"
                if ver != "REJECT_UNREALISTIC":
                    ver = "DISPUTED"
                    votes = 2
            doms = sorted({str(d).strip() for d in (j.get("domains") or p1b.get("domains") or []) if str(d).strip() in valid_domains})
            tools = [str(t).strip() for t in (j.get("tools") or p1b.get("tools") or []) if str(t).strip() in valid_tools]
            zones = [str(z).strip() for z in (j.get("targetZones") or p1b.get("zones") or []) if str(z).strip() in valid_zones]
            summary_txt = str(j.get("summary") or "Roundtable judged.")

            if mode == "casual":
                tools = []
                if not doms and "general" in valid_domains:
                    doms = ["general"]
                elif doms != ["general"] and ver != "REJECT_UNREALISTIC":
                    ver = "DISPUTED"
                    votes = 2
                    summary_txt = f"{summary_txt} [casual_wrong_domain -> DISPUTED]".strip()
            elif not doms and ver != "REJECT_UNREALISTIC":
                ver = "DISPUTED"
                votes = 2
                summary_txt = f"{summary_txt} [empty_domains_after_filter -> DISPUTED]".strip()
            else:
                if ver in ("AGREED", "FIXED_BY_DEBATE") and mode == "readonly_qa":
                    if not tools:
                        ver = "DISPUTED"
                        votes = 2
                        summary_txt = f"{summary_txt} [readonly_qa_missing_tools -> DISPUTED]".strip()
                    elif any(t in contract_obj["tools"] and not bool(contract_obj["tools"][t].get("readOnly", False)) for t in tools):
                        ver = "DISPUTED"
                        votes = 2
                        summary_txt = f"{summary_txt} [readonly_has_write_tool -> DISPUTED]".strip()
                if ver in ("AGREED", "FIXED_BY_DEBATE") and mode == "action_command":
                    if not tools:
                        ver = "DISPUTED"
                        votes = 2
                        summary_txt = f"{summary_txt} [action_missing_tools -> DISPUTED]".strip()
                    elif _all_readonly_tools(tools, contract_obj["tools"]):
                        ver = "DISPUTED"
                        votes = 2
                        summary_txt = f"{summary_txt} [action_command_all_readonly_tools -> DISPUTED]".strip()
                if ver != "REJECT_UNREALISTIC" and doms:
                    doms = _prune_superfluous_domains(doms, tools, str(x.get("query") or ""), str(x.get("currentScreen") or ""))
                    if tools == ["ui.openView"] and len(doms) >= 4:
                        ver = "DISPUTED"
                        votes = 2
                        summary_txt = f"{summary_txt} [ui_openview_domain_sprawl -> DISPUTED]".strip()
                    for t_miss in _closure_missing_tools(tools, doms, contract_obj["tools"]):
                        allowed_doms = [d for d in (contract_obj["tools"][t_miss].get("domains") or []) if d in valid_domains]
                        if len(allowed_doms) == 1:
                            doms = sorted(set(doms) | {allowed_doms[0]})
                            summary_txt = f"{summary_txt} [auto_closed_domain:{allowed_doms[0]}]".strip()
                        else:
                            ver = "DISPUTED"
                            votes = 2
                            summary_txt = f"{summary_txt} [domain_mismatch:{t_miss} -> DISPUTED]".strip()

            hist_txt = str(x.get("historySnippet") or "").strip()
            raw_nh = bool(j.get("needsHistory", p1b.get("needsHistory", False)))
            eff_nh = bool(raw_nh and hist_txt) if ver in ("AGREED", "FIXED_BY_DEBATE") else raw_nh

            out.append({
                "id": x["id"],
                "source": x.get("source") or "blind_sim",
                "query": x["query"],
                "currentScreen": x.get("currentScreen") or "dashboard",
                "historySnippet": x.get("historySnippet") or "",
                "mode": mode,
                "domains": doms,
                "tools": tools,
                "targetZones": zones,
                "needsHistory": eff_nh,
                "isHardNegative": bool(j.get("isHardNegative", True)),
                "consensusVotes": votes,
                "verdict": ver,
                "debateSummary": summary_txt,
                **meta,
            })
        ckpt_file.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        return out

    adjudicated: List[Dict[str, Any]] = [{**r, **_origin_meta(r)} for r in rejected_auto]
    with ThreadPoolExecutor(max_workers=max_workers) as exec_pool:
        audit_futs = [exec_pool.submit(_audit_batch, i, b) for i, b in enumerate(audit_batches)]
        judge_futs = [exec_pool.submit(_judge_batch, i, b) for i, b in enumerate(judge_batches)]
        done_a = 0
        for f in as_completed(audit_futs):
            adjudicated.extend(f.result())
            done_a += 1
            print(f"[audit {cycle_name}] {done_a}/{len(audit_batches)} done ({time.perf_counter()-t0:.1f}s)", flush=True)
        done_j = 0
        for f in as_completed(judge_futs):
            adjudicated.extend(f.result())
            done_j += 1
            print(f"[judge {cycle_name}] {done_j}/{len(judge_batches)} done ({time.perf_counter()-t0:.1f}s)", flush=True)

    out_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in adjudicated) + ("\n" if adjudicated else ""), encoding="utf-8")
    summary = {
        "cycle": cycle_name,
        "elapsedSec": round(time.perf_counter() - t0, 1),
        "totalAdjudicated": len(adjudicated),
        "output": str(out_path),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return summary


def run_post_audit_cleanup(
    keys: List[str],
    contract_path: Path,
    dataset_dir: Path,
    reports_dir: Path,
    batch_size: int = 24,
) -> Dict[str, Any]:
    """Hậu kiểm nhắm thẳng nhóm câu cụt thiếu historySnippet, lệch domain general, vi phạm Read-vs-Write hoặc thiếu ui.openView."""
    _require_keys(keys)
    compact_contract = build_compact_contract_text(contract_path, dataset_dir)
    contract_obj = json.loads(contract_path.read_text(encoding="utf-8"))
    valid_tools = set(contract_obj["tools"].keys())
    valid_domains = set(contract_obj["domains"])

    train_path = dataset_dir / "train_gold.jsonl"
    holdout_path = dataset_dir / "holdout_test.jsonl"
    disputed_path = dataset_dir / "disputed_review.jsonl"

    train_rows = _read_jsonl_local(train_path)
    holdout_rows = _read_jsonl_local(holdout_path)
    disputed_rows = _read_jsonl_local(disputed_path)

    def _is_suspect(r: Dict[str, Any]) -> List[str]:
        reasons: List[str] = []
        q = str(r.get("query") or "").strip()
        hist = str(r.get("historySnippet") or "").strip()
        tools = r.get("tools") or []
        doms = r.get("domains") or []
        mode = r.get("mode")
        qn = _strip_accents(q)
        if bool(r.get("needsHistory")) and not hist:
            reasons.append("needsHistory_empty_hist")
        if mode == "action_command" and len(q.split()) <= 3 and not hist:
            reasons.append("short3_action_no_hist")
        if any(d in LEGACY_DOMAINS for d in doms):
            reasons.append("legacy_domain")
        if any(t in LEGACY_TOOLS for t in tools):
            reasons.append("legacy_tool")
        if mode == "readonly_qa" and any(
            t in contract_obj["tools"] and not bool(contract_obj["tools"][t].get("readOnly", False)) for t in tools
        ):
            reasons.append("readonly_has_write_tool")
        if (
            tools == ["ui.openView"]
            and not _SOCIAL_LINK_EXEMPT_RE.search(qn)
            and (doms == ["general_admin"] or (doms == ["general"] and any(k in qn for k in _GENERAL_DRIFT_KEYWORDS)))
        ):
            reasons.append("ui_only_general")
        if tools == ["doc.list"] and any(k in qn for k in ("tai sach", "tai giao trinh", "upload", "up giao trinh")):
            reasons.append("doc_upload_missing_ui")
        return reasons

    suspects: List[Dict[str, Any]] = []
    for split_name, rows in (("train", train_rows), ("holdout", holdout_rows)):
        for r in rows:
            rs = _is_suspect(r)
            if rs:
                suspects.append({"split": split_name, "row": r, "reasons": rs})

    if not suspects:
        print(json.dumps({"suspectsFound": 0, "status": "already_clean"}))
        return {"suspectsFound": 0}

    t0 = time.perf_counter()
    batches = [suspects[i : i + batch_size] for i in range(0, len(suspects), batch_size)]
    max_workers = min(6, max(2, len(keys) // 2))

    def _audit_suspect_batch(b_idx: int, batch: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        slim = [
            {
                "id": item["row"]["id"],
                "q": item["row"]["query"],
                "scr": item["row"].get("currentScreen", "dashboard"),
                "hist": item["row"].get("historySnippet", ""),
                "mode": item["row"]["mode"],
                "domains": item["row"]["domains"],
                "tools": item["row"]["tools"],
                "needsHistory": bool(item["row"].get("needsHistory", False)),
                "flags": item["reasons"],
            }
            for item in batch
        ]
        sys_post = (
            "Agent 2B (Post-Audit Judge - Quanta v3.3). Rà soát nhóm mẫu nghi vấn từ dataset Router Quanta v3.3 (7 Domains / 23 Tools) theo hợp đồng:\n"
            f"{compact_contract}\n"
            "QUY TẮC XỬ LÝ TỪNG CA:\n"
            "1. CHỈ dùng 3 mode `casual|readonly_qa|action_command` (KHÔNG dùng `read_then_plan`). `READONLY_ACTION_ALLOWLIST` rỗng: đọc profile/prefs/plans/sub/orders/quota/tickets BẮT BUỘC dùng `billing.read` (`readonly_qa`), KHÔNG dùng `account.manage`/`payment.manage`/`support.prepareTicket`.\n"
            "2. Nếu câu TỰ ĐỦ NGHĨA không cần ngữ cảnh trước (vd 'Mua thêm lượt', 'Duyệt tất cả', 'Tải file QTI', 'Mở YouTube', 'Trộn đề đi', 'Tải sách lên', 'Chuyển sang Bước 4', 'vào trang cá nhân', 'xem quota'):\n"
            "   - Chọn `action='KEEP_OR_FIX'`, `needsHistory=false`.\n"
            "   - Sửa chuẩn `domains` & `tools`: 'Trộn đề đi'/'Chuyển sang Bước 4' -> `review_bank_export`; 'vào trang cá nhân' -> `['billing_support']` + `['ui.openView']` (hoặc xem thông tin hồ sơ/quota -> `readonly_qa` + `['billing_support']` + `['billing.read']`); 'Tải sách lên kho' -> `['docs_generate']` + `['ui.openView']`; 'xóa/chia sẻ/sửa sách' -> `['docs_generate']` + `['doc.manage']`; 'Tạo lớp học tập SV'/'Giao đề cho lớp' -> `['study_groups']` + `['studyGroup.manage']`; mở YouTube/Facebook/TikTok/Tổng quan -> `['general']` + `['ui.openView']` (KHÔNG dùng `'general_admin'`).\n"
            "3. Nếu câu BẮT BUỘC PHỤ THUỘC NGỮ CẢNH trước (vd 'Sửa lại đi', 'Ghim lại', 'Xóa đi', 'Đăng đi', 'Nhắn hết luôn đi', 'Lưu đề thi', 'Tải sách này lên kho'):\n"
            "   - Nếu gắn được 1 câu `historySnippet` tiếng Việt ngắn hợp lý tạo tình huống multi-turn chuẩn -> chọn `action='FIX_WITH_HISTORY'`, điền rõ `historySnippet` (KHÔNG được rỗng) và `needsHistory=true`, kèm `mode/domains/tools` khớp tình huống.\n"
            "   - Nếu câu quá cụt tối nghĩa/phản ứng rác ('ơ, ai kêu mở sp đâu') hoặc BỊA TÍNH NĂNG KHÔNG CÓ TRÊN WEB ('Xem điểm danh', 'web tập huấn của Bộ Giáo dục trên dashboard', 'ghim YouTube ra màn hình chính') -> chọn `action='REMOVE_TO_DISPUTED'`.\n"
            'Xuất JSON: {"decisions": [{"id":"...", "action":"KEEP_OR_FIX|FIX_WITH_HISTORY|REMOVE_TO_DISPUTED", "mode":"...", "domains":[], "tools":[], "historySnippet":"", "needsHistory":false, "reason":"ngắn gọn"}]}'
        )
        res = call_gemini_pool_json(
            keys,
            sys_post,
            f"Hậu kiểm {len(batch)} mẫu nghi vấn:\n{json.dumps(slim, ensure_ascii=False)}",
            start_key_idx=b_idx % len(keys),
            model="gemini-3-flash-preview",
            temperature=0.1,
            thinking_budget=256,
        )
        return {str(d.get("id") or ""): d for d in _extract_result_list(res, "decisions")}

    decisions: Dict[str, Dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [pool.submit(_audit_suspect_batch, i, b) for i, b in enumerate(batches)]
        for fut in as_completed(futs):
            decisions.update(fut.result())

    stats = {"suspectsFound": len(suspects), "keptOrFixed": 0, "fixedWithHistory": 0, "removedToDisputed": 0, "elapsedSec": 0.0}

    def _apply(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for r in rows:
            dec = decisions.get(r["id"])
            if not dec:
                out.append(r)
                continue
            act = str(dec.get("action") or "KEEP_OR_FIX").upper()
            if act == "REMOVE_TO_DISPUTED":
                disputed_rows.append({
                    **r,
                    "verdict": "REJECT_UNREALISTIC",
                    "validationIssues": [f"post_audit_removed: {dec.get('reason', '')}"],
                })
                stats["removedToDisputed"] += 1
                continue
            new_mode = str(dec.get("mode") or r["mode"]).strip()
            if new_mode not in ALLOWED_MODES:
                new_mode = r["mode"] if r["mode"] in ALLOWED_MODES else "readonly_qa"
            fallback_doms = [d for d in r["domains"] if d in valid_domains] or ["general"]
            new_doms = sorted({str(d).strip() for d in (dec.get("domains") or r["domains"]) if str(d).strip() in valid_domains}) or fallback_doms
            new_tools = [str(t).strip() for t in (dec.get("tools") or r["tools"]) if str(t).strip() in valid_tools]
            if new_mode == "action_command" and not new_tools:
                new_tools = [t for t in r["tools"] if t in valid_tools]
                if not new_tools:
                    disputed_rows.append({**r, "verdict": "DISPUTED", "validationIssues": ["post_audit_action_missing_tools"]})
                    stats["removedToDisputed"] += 1
                    continue
            if new_mode == "casual":
                new_tools = []
                new_doms = ["general"]
            elif new_mode == "readonly_qa":
                new_tools = [
                    t for t in new_tools
                    if t in contract_obj["tools"] and bool(contract_obj["tools"][t].get("readOnly", False))
                ]
                if not new_tools:
                    disputed_rows.append({**r, "verdict": "DISPUTED", "validationIssues": ["post_audit_readonly_had_no_read_tool"]})
                    stats["removedToDisputed"] += 1
                    continue
            # Ensure tool-domain closure & prune superfluous general/review_bank_export
            for t in new_tools:
                if t != "ui.openView" and t in contract_obj["tools"]:
                    t_doms = set(contract_obj["tools"][t]["domains"])
                    if not t_doms.intersection(new_doms):
                        new_doms = sorted(set(new_doms) | {contract_obj["tools"][t]["domains"][0]})
            if new_mode != "casual":
                new_doms = _prune_superfluous_domains(new_doms, new_tools, str(r.get("query") or ""), str(r.get("currentScreen") or ""))

            new_hist = str(dec.get("historySnippet") or r.get("historySnippet") or "").strip()
            new_nh = bool(dec.get("needsHistory", False)) and bool(new_hist)
            if act == "FIX_WITH_HISTORY" and not new_hist:
                disputed_rows.append({**r, "verdict": "DISPUTED", "validationIssues": ["post_audit_missing_history_after_fix"]})
                stats["removedToDisputed"] += 1
                continue

            updated = {
                **r,
                "mode": new_mode,
                "domains": new_doms,
                "tools": new_tools,
                "historySnippet": new_hist,
                "needsHistory": new_nh,
                "debateSummary": f"{r.get('debateSummary', '')} | PostAudit[{act}]: {dec.get('reason', '')}".strip(" |"),
            }
            out.append(updated)
            if act == "FIX_WITH_HISTORY":
                stats["fixedWithHistory"] += 1
            else:
                stats["keptOrFixed"] += 1
        return out

    new_train = _apply(train_rows)
    new_holdout = _apply(holdout_rows)
    stats["elapsedSec"] = round(time.perf_counter() - t0, 1)
    stats["finalTrainGold"] = len(new_train)
    stats["finalHoldoutTest"] = len(new_holdout)
    stats["finalTotal"] = len(new_train) + len(new_holdout)

    train_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in new_train) + "\n", encoding="utf-8")
    holdout_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in new_holdout) + "\n", encoding="utf-8")
    disputed_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in disputed_rows) + "\n", encoding="utf-8")
    (reports_dir / "post_audit_report.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return stats


def _read_jsonl_local(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        return []
    out: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                out.append(obj)
        except Exception:
            continue
    return out
