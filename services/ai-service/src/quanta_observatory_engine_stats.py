# -*- coding: utf-8 -*-
"""Live engine stats & analytics breakdowns for Quanta Observatory."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

try:
    from .models import QuantaEpisodicMemoryDB, UserAcademicMemoryDB
except ImportError:
    from src.models import QuantaEpisodicMemoryDB, UserAcademicMemoryDB

from .quanta_observatory_constants import REPO_ROOT

logger = logging.getLogger("ai-service.observatory_engine_stats")

_JSON_MTIME_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}

ACTIVE_DOMAINS: Tuple[str, ...] = (
    "docs_generate",
    "review_bank_export",
    "qgroup",
    "forum",
    "study_groups",
    "billing_support",
    "general",
)

ROUTER_MODE_LABELS: Dict[str, str] = {
    "onnx_v3": "Định tuyến ngữ nghĩa",
    "onnx_router_int8": "Định tuyến ngữ nghĩa",
    "semantic_e5": "Định tuyến ngữ nghĩa",
    "lexical_fallback": "Dự phòng từ khóa",
    "fallback_all": "Tải toàn bộ công cụ",
    "casual_bypass": "Hội thoại xã giao",
}

TOOL_LABELS_VI: Dict[str, str] = {
    "execute_virtual_hands": "Bàn tay ảo giao diện",
    "search_textbook_rag": "Tra cứu giáo trình (RAG)",
    "api_request": "Gọi API nghiệp vụ",
    "doc.list": "Danh sách giáo trình",
    "doc.search": "Tìm kiếm giáo trình",
    "doc.read": "Đọc nội dung giáo trình",
    "doc.upload": "Tải lên giáo trình",
    "doc.share": "Chia sẻ giáo trình",
    "exam.list": "Danh sách đề thi",
    "exam.generate": "Sinh đề thi AI",
    "exam.export": "Xuất đề thi",
    "exam.read": "Xem chi tiết đề thi",
    "exam.update": "Cập nhật câu hỏi đề thi",
    "exam.delete": "Xóa đề thi",
    "qgroup.list": "Danh sách nhóm Q-Group",
    "qgroup.sendMessage": "Gửi tin nhắn Q-Group",
    "qgroup.manage": "Quản lý nhóm Q-Group",
    "forum.list": "Danh sách bài diễn đàn",
    "forum.managePost": "Quản lý bài diễn đàn",
    "studyGroup.list": "Danh sách lớp học tập",
    "studyGroup.manage": "Quản lý lớp & giao bài",
    "billing.read": "Tra cứu gói cước & quota",
    "support.prepareTicket": "Soạn phiếu hỗ trợ",
    "get_user_plan_and_quota": "Tra cứu gói cước & quota",
    "search_system_guide": "Tra cứu hướng dẫn sử dụng",
    "web_search": "Tìm kiếm trực tuyến",
}

_VERSION_DISPLAY_RE = re.compile(r"^v?(\d+\.\d+)(?:\.\d+)?$", re.IGNORECASE)


def _read_json_cached(path: Path) -> Dict[str, Any]:
    key = str(path)
    try:
        st = path.stat()
    except OSError:
        return {}
    cached = _JSON_MTIME_CACHE.get(key)
    if cached and cached[0] == st.st_mtime:
        return cached[1]
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(parsed, dict):
            _JSON_MTIME_CACHE[key] = (st.st_mtime, parsed)
            return parsed
    except Exception as exc:
        logger.debug("Failed reading JSON config %s: %s", path.name, type(exc).__name__)
    return {}


def _load_ui_map_counts() -> Tuple[int, int]:
    candidates = [
        Path(__file__).resolve().parents[1] / "config" / "quantaUIAddressMap.json",
        REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json",
    ]
    for cand in candidates:
        if cand.is_file():
            data = _read_json_cached(cand)
            zones = data.get("zones")
            elements = data.get("elements")
            if isinstance(zones, dict) or isinstance(elements, dict):
                return (
                    len(zones) if isinstance(zones, dict) else 0,
                    len(elements) if isinstance(elements, dict) else 0,
                )
    return 0, 0


def _load_quanta_model_config() -> Tuple[str, int]:
    cfg_path = Path(__file__).resolve().parent / "config" / "quanta_models.json"
    if not cfg_path.is_file():
        return "", 0
    data = _read_json_cached(cfg_path)
    default_model = str(data.get("default_model") or "").strip()
    candidates = data.get("quanta_candidates")
    if isinstance(candidates, list) and candidates:
        fallback_count = max(0, len(candidates) - 1)
    else:
        fallback_count = 0
    return default_model, fallback_count


def _format_engine_version(raw_ver: str) -> str:
    clean = str(raw_ver or "").strip()
    if not clean:
        return "v3.4"
    m = _VERSION_DISPLAY_RE.match(clean)
    if m:
        return f"v{m.group(1)}"
    return clean if clean.lower().startswith("v") else f"v{clean}"


def _resolve_latest_release_version(db: Session, fallback: str) -> str:
    try:
        try:
            from .models import QuantaEvolutionReleaseDB
        except ImportError:
            from src.models import QuantaEvolutionReleaseDB
        rows = db.query(QuantaEvolutionReleaseDB.version).order_by(QuantaEvolutionReleaseDB.created_at.desc()).all()
        if rows:
            best = max(
                (str(r[0] or "").strip() for r in rows if r and r[0]),
                key=lambda v: tuple(int(x) for x in re.findall(r"\d+", v)) or (0,),
                default="",
            )
            if best:
                return _format_engine_version(best)
    except Exception as exc:
        logger.debug("Evolution version lookup skipped: %s", type(exc).__name__)
    return _format_engine_version(fallback)


def is_backfill_trace(row: Any) -> bool:
    route_mode = str(getattr(row, "route_mode", "") or "").strip()
    model_name = str(getattr(row, "model_name", "") or "").strip()
    trace_id = str(getattr(row, "id", "") or "").strip()
    return route_mode == "lexical_backfill" or model_name == "historical-chat-log" or trace_id.startswith("hist-")


def format_router_mode_label(mode: str) -> str:
    clean = str(mode or "").strip()
    if clean in ROUTER_MODE_LABELS:
        return ROUTER_MODE_LABELS[clean]
    if "onnx" in clean.lower() or "semantic" in clean.lower() or "e5" in clean.lower():
        return "Định tuyến ngữ nghĩa"
    if "lexical" in clean.lower():
        return "Dự phòng từ khóa"
    if "fallback" in clean.lower():
        return "Tải toàn bộ công cụ"
    if "casual" in clean.lower():
        return "Hội thoại xã giao"
    return "Định tuyến khác"


def format_tool_label_vi(tool_name: str) -> str:
    clean = str(tool_name or "").strip()
    if clean in TOOL_LABELS_VI:
        return TOOL_LABELS_VI[clean]
    if clean.startswith("ui_action:"):
        sub = clean.split(":", 1)[1].strip()
        return f"Thao tác giao diện ({sub})" if sub else "Thao tác giao diện"
    if "." in clean:
        prefix, action = clean.split(".", 1)
        return f"{prefix.capitalize()}: {action}"
    return clean.replace("_", " ").capitalize() or "Công cụ khác"


def build_engine_health(db: Session) -> Dict[str, Any]:
    raw_version = "v3.4"
    tools_count = 0
    try:
        try:
            from .quanta_v3 import QUANTA_VERSION, V3_TOOLS
        except ImportError:
            from src.quanta_v3 import QUANTA_VERSION, V3_TOOLS
        raw_version = str(QUANTA_VERSION or raw_version)
        tools_count = len(V3_TOOLS) if V3_TOOLS is not None else 0
    except Exception as exc:
        logger.debug("quanta_v3 metadata import skipped: %s", type(exc).__name__)

    version = _resolve_latest_release_version(db, raw_version)
    ui_zones, ui_elements = _load_ui_map_counts()
    default_model, fallback_count = _load_quanta_model_config()

    active_ep_count = 0
    ep_total_reuses = 0
    try:
        row = (
            db.query(
                func.count(QuantaEpisodicMemoryDB.id),
                func.coalesce(func.sum(QuantaEpisodicMemoryDB.usage_count), 0),
            )
            .filter(QuantaEpisodicMemoryDB.status == "ACTIVE")
            .one()
        )
        active_ep_count = int(row[0] or 0)
        ep_total_reuses = int(row[1] or 0)
    except Exception as exc:
        logger.debug("Episodic health query skipped: %s", type(exc).__name__)

    user_profiles_count = 0
    user_interactions = 0
    try:
        mem_row = (
            db.query(
                func.count(UserAcademicMemoryDB.user_id),
                func.coalesce(func.sum(UserAcademicMemoryDB.interaction_count), 0),
            )
            .one()
        )
        user_profiles_count = int(mem_row[0] or 0)
        user_interactions = int(mem_row[1] or 0)
    except Exception as exc:
        logger.debug("UserAcademicMemory health query skipped: %s", type(exc).__name__)

    return {
        "version": version,
        "toolsCount": tools_count,
        "uiZonesCount": ui_zones,
        "uiElementsCount": ui_elements,
        "defaultModel": default_model,
        "fallbackModelsCount": fallback_count,
        "activeEpisodesCount": active_ep_count,
        "episodeTotalReuses": ep_total_reuses,
        "userMemoryProfilesCount": user_profiles_count,
        "userMemoryInteractions": user_interactions,
    }


def build_model_breakdown(
    live_rows: List[Any],
    percentile_fn: Callable[[List[int], float], int],
) -> List[Dict[str, Any]]:
    buckets: Dict[str, Dict[str, Any]] = {}
    for r in live_rows:
        model = str(getattr(r, "model_name", "") or "").strip() or "unknown"
        if model == "historical-chat-log":
            continue
        slot = buckets.setdefault(model, {"turns": 0, "pass": 0, "lats": [], "tokens": 0})
        slot["turns"] += 1
        if str(getattr(r, "verdict", "") or "") == "PASS":
            slot["pass"] += 1
        lat = int(getattr(r, "latency_ms", 0) or 0)
        if lat > 0:
            slot["lats"].append(lat)
        slot["tokens"] += int(getattr(r, "prompt_tokens", 0) or 0) + int(getattr(r, "completion_tokens", 0) or 0)

    out = []
    for model, st in buckets.items():
        turns = int(st["turns"])
        lats = st["lats"]
        out.append({
            "model": model,
            "turns": turns,
            "passCount": int(st["pass"]),
            "passRatePct": round(100.0 * st["pass"] / max(1, turns), 1),
            "avgLatencyMs": int(round(sum(lats) / len(lats))) if lats else 0,
            "p95LatencyMs": percentile_fn(lats, 95),
            "totalTokens": int(st["tokens"]),
        })
    out.sort(key=lambda x: x["turns"], reverse=True)
    return out


def build_router_breakdown(live_rows: List[Any]) -> List[Dict[str, Any]]:
    buckets: Dict[str, Dict[str, Any]] = {}
    total = 0
    for r in live_rows:
        mode = str(getattr(r, "route_mode", "") or "").strip()
        if not mode or mode == "lexical_backfill":
            continue
        slot = buckets.setdefault(mode, {"count": 0, "toolsSum": 0})
        slot["count"] += 1
        slot["toolsSum"] += int(getattr(r, "tool_count", 0) or 0)
        total += 1

    out = []
    for mode, st in buckets.items():
        cnt = int(st["count"])
        out.append({
            "mode": mode,
            "label": format_router_mode_label(mode),
            "count": cnt,
            "pct": round(100.0 * cnt / max(1, total), 1),
            "avgTools": round(st["toolsSum"] / max(1, cnt), 2),
        })
    out.sort(key=lambda x: x["count"], reverse=True)
    return out


def build_tool_health(rows: List[Any], top_n: int = 8) -> List[Dict[str, Any]]:
    stats: Dict[str, Dict[str, int]] = {}
    for r in rows:
        called = getattr(r, "called_tools", None)
        called_list = called if isinstance(called, list) else []
        flagged_names = set()
        for entry in called_list:
            if isinstance(entry, dict):
                name = str(entry.get("name") or "").strip()
                ok = entry.get("ok", True) is not False
            elif isinstance(entry, str):
                name = entry.strip()
                ok = True
            else:
                continue
            if not name:
                continue
            slot = stats.setdefault(name, {"calls": 0, "errors": 0})
            slot["calls"] += 1
            if not ok:
                slot["errors"] += 1
                flagged_names.add(name)

        errs = getattr(r, "tool_errors", None)
        if isinstance(errs, list):
            for err_item in errs:
                err_str = str(err_item or "").strip()
                if ":" not in err_str:
                    continue
                prefix = err_str.split(":", 1)[0].strip()
                if prefix in stats and prefix not in flagged_names:
                    stats[prefix]["errors"] = min(stats[prefix]["calls"], stats[prefix]["errors"] + 1)

    out = []
    for tool_name, st in stats.items():
        calls = int(st["calls"])
        errors = int(st["errors"])
        ok_cnt = max(0, calls - errors)
        out.append({
            "tool": tool_name,
            "labelVi": format_tool_label_vi(tool_name),
            "calls": calls,
            "errors": errors,
            "successRatePct": round(100.0 * ok_cnt / max(1, calls), 1),
        })
    out.sort(key=lambda x: (-x["calls"], x["tool"]))
    return out[:max(1, top_n)]
