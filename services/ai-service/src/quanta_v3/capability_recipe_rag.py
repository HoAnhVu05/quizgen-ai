# -*- coding: utf-8 -*-
"""
Đợt 10D — Sổ Năng Lực RAG siêu nhẹ (`capability_recipe_rag.py`, < 200 KB RAM).
- Nạp `quantaCapabilityRegistry.json` (45 capabilities đã nghiệm thu A1) có cache `mtime`.
- Lexical (`expand_ui_search_tokens`) + cosine tùy chọn (`rag-service /embed`, cache 45 vec ~69 KB, fallback mượt).
- Khóa RBAC cứng: `user_role == "student"` -> trả `[]`.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

try:
    from ..copilot_system_rag import expand_ui_search_tokens
except (ImportError, ValueError):
    try:
        from src.copilot_system_rag import expand_ui_search_tokens
    except ImportError:
        from copilot_system_rag import expand_ui_search_tokens  # type: ignore
try:
    from .executors.common import strip_accents
    from .ui_whitelist import load_ui_whitelist
except ImportError:
    from src.quanta_v3.executors.common import strip_accents
    from src.quanta_v3.ui_whitelist import load_ui_whitelist

_LOCK = threading.Lock()
_CACHE: Dict[str, Any] = {"mtime": -1.0, "path": None, "recipes": [], "embed_matrix": None, "embed_failed_at": 0.0}
_EMBED_RETRY_COOLDOWN_SEC = 120.0
_STOPWORDS = frozenset({
    "toi", "cho", "em", "giup", "minh", "anh", "chi", "thay", "co", "ban", "vui", "long", "hay", "duoc", "khong",
    "voi", "cua", "va", "cac", "nay", "kia", "do", "la", "de", "can", "muon", "biet", "xem", "lam", "thu", "di",
    "nha", "nhe", "mo", "trong", "len", "xuong", "nut", "trang", "man", "hinh", "cung", "tu", "bang", "mot", "cai",
})


def _resolve_registry_path() -> Optional[Path]:
    env_p = (os.getenv("QUANTA_CAPABILITY_REGISTRY_PATH") or "").strip()
    parents = Path(__file__).resolve().parents
    cands = ([Path(env_p)] if env_p else []) + [Path("/app/config/quantaCapabilityRegistry.json")]
    if len(parents) > 4:
        cands.append(parents[4] / "src" / "config" / "quantaCapabilityRegistry.json")
    if len(parents) > 3:
        cands.append(parents[3] / "config" / "quantaCapabilityRegistry.json")
    return next((c for c in cands if c.is_file()), None)


def _tokenize_norm(text: str) -> Set[str]:
    return {
        t for tok in expand_ui_search_tokens(text or "")
        if len((t := strip_accents(str(tok or "").lower()).strip())) >= 2 and t not in _STOPWORDS
    }


def _build_entry_path(cap: Dict[str, Any]) -> str:
    path_obj = cap.get("path") or {}
    parts = []
    for st in (path_obj.get("steps") or [])[:5]:
        if isinstance(st, dict):
            verb = str(st.get("verb") or st.get("tool") or "").strip()
            tgt = str(st.get("targetName") or st.get("targetScreen") or "").strip()
            if verb:
                parts.append(f"{verb}:{tgt}" if tgt else verb)
    return " -> ".join(parts) if parts else str(path_obj.get("kind") or "ui_sequence")


def _load_recipes_cached() -> List[Dict[str, Any]]:
    path = _resolve_registry_path()
    if path is None:
        return []
    try:
        mt = path.stat().st_mtime
    except OSError:
        return []
    with _LOCK:
        if _CACHE["path"] == str(path) and _CACHE["mtime"] == mt and _CACHE["recipes"]:
            return _CACHE["recipes"]
        raw = json.loads(path.read_text(encoding="utf-8"))
        groups_meta = raw.get("groups") or {}
        wl = load_ui_whitelist()
        wl_elems, wl_zones = wl.get("elements") or {}, wl.get("zones") or {}
        recipes: List[Dict[str, Any]] = []
        for cap in raw.get("capabilities") or []:
            cid = str(cap.get("capabilityId") or "").strip() if isinstance(cap, dict) else ""
            if not cid:
                continue
            grp, name_vi = str(cap.get("group") or "").strip(), str(cap.get("nameVi") or cid).strip()
            screens: List[str] = []
            zones: List[str] = []
            el_records: List[Dict[str, Any]] = []
            label_parts: List[str] = []
            for eid in (str(e).strip() for e in (cap.get("elementIds") or []) if str(e).strip()):
                meta = wl_elems.get(eid) or {}
                zname = str(meta.get("zone") or "").strip()
                z_scr = str((wl_zones.get(zname) or {}).get("screen") or "").strip()
                lbl, etype = str(meta.get("label") or "").strip(), str(meta.get("type") or "button").strip()
                if zname and zname not in zones:
                    zones.append(zname)
                if z_scr and z_scr not in screens:
                    screens.append(z_scr)
                if lbl:
                    label_parts.append(lbl)
                el_records.append({"id": eid, "label": lbl, "type": etype, "tokens": _tokenize_norm(f"{eid.replace('-', ' ')} {lbl}")})
            if not screens:
                screens = [str(s) for s in ((groups_meta.get(grp) or {}).get("screens") or [])]
            title_tokens = _tokenize_norm(f"{cid.replace('-', ' ')} {name_vi} {grp.replace('_', ' ')} {' '.join(screens)}")
            all_tokens = set(title_tokens).union(*(er["tokens"] for er in el_records))
            recipes.append({
                "capabilityId": cid, "group": grp, "nameVi": name_vi, "screens": screens[:6], "zones": zones[:6],
                "entryPath": _build_entry_path(cap), "elRecords": el_records, "titleTokens": title_tokens,
                "allTokens": all_tokens, "embedText": f"{name_vi} | Nhóm: {grp} | Màn: {', '.join(screens[:4])} | {', '.join(label_parts[:10])}"[:400],
            })
        _CACHE.update({"path": str(path), "mtime": mt, "recipes": recipes, "embed_matrix": None, "embed_failed_at": 0.0})
        return recipes


def _l2_norm_vec(vec: Sequence[float]) -> List[float]:
    vals = [float(x) for x in vec]
    nrm = max(1e-9, math.sqrt(sum(x * x for x in vals)))
    return [x / nrm for x in vals]


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _call_rag_embed(texts: Sequence[str], mode: str = "query", timeout_sec: float = 0.5) -> Optional[List[List[float]]]:
    rag_url = (os.getenv("RAG_SERVICE_URL") or "http://rag-service:8003").rstrip("/")
    headers = {"Content-Type": "application/json"}
    secret = (os.getenv("INTERNAL_GATEWAY_SECRET") or "").strip()
    if secret:
        headers["X-Internal-Gateway-Secret"] = secret
    req = urllib.request.Request(
        f"{rag_url}/embed", data=json.dumps({"texts": list(texts), "mode": mode}).encode("utf-8"),
        headers=headers, method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        vecs = json.loads(resp.read().decode("utf-8")).get("embeddings") or []
    if len(vecs) != len(texts):
        return None
    return [_l2_norm_vec(v) for v in vecs]


def _get_embed_matrix_optional(recipes: List[Dict[str, Any]], use_embed: bool) -> Optional[List[List[float]]]:
    if not use_embed or not recipes:
        return None
    with _LOCK:
        mat = _CACHE.get("embed_matrix")
        if isinstance(mat, list) and len(mat) == len(recipes):
            return mat
        if time.monotonic() - float(_CACHE.get("embed_failed_at") or 0.0) < _EMBED_RETRY_COOLDOWN_SEC:
            return None
    try:
        mat = _call_rag_embed([r["embedText"] for r in recipes], mode="passage", timeout_sec=0.8)
    except Exception:
        mat = None
    with _LOCK:
        _CACHE["embed_matrix" if mat is not None else "embed_failed_at"] = mat if mat is not None else time.monotonic()
    return mat


def _pick_key_elements(el_records: List[Dict[str, Any]], q_tokens: Set[str], max_items: int = 6) -> List[Dict[str, str]]:
    def _rank(idx_rec: Tuple[int, Dict[str, Any]]) -> Tuple[int, int, int]:
        idx, rec = idx_rec
        return (len(q_tokens & rec["tokens"]) if q_tokens else 0, int(rec["type"] in ("modal_trigger", "menu_trigger", "button", "select", "input")), -idx)
    return [{"id": r["id"], "label": r["label"][:65]} for _, r in sorted(enumerate(el_records), key=_rank, reverse=True)[:max_items]]


def search_capability_recipes(
    query: str, current_screen: str = "", user_role: str = "lecturer", limit: int = 3, *, use_embed: bool = False,
) -> List[Dict[str, Any]]:
    """Tra cứu top-K công thức từ Sổ Năng Lực (khóa RBAC cứng: student -> [])."""
    if (user_role or "").strip().lower() == "student" or len((query or "").strip()) < 2:
        return []
    recipes = _load_recipes_cached()
    if not recipes:
        return []
    q_tokens, scr_low = _tokenize_norm(query), (current_screen or "").strip().lower()
    mat = _get_embed_matrix_optional(recipes, use_embed=use_embed)
    q_vec: Optional[List[float]] = None
    if mat is not None:
        try:
            qv = _call_rag_embed([query.strip()], mode="query", timeout_sec=0.45)
            q_vec = qv[0] if qv is not None else None
        except Exception:
            q_vec = None
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for idx, rec in enumerate(recipes):
        t_hits, a_hits = len(q_tokens & rec["titleTokens"]), len(q_tokens & rec["allTokens"])
        lex = (2.2 * t_hits + 0.75 * max(0, a_hits - t_hits)) / max(1.0, len(q_tokens))
        scr_boost = 0.25 if scr_low and scr_low in rec["screens"] else 0.0
        sem = _dot(mat[idx], q_vec) if (mat is not None and q_vec is not None) else 0.0
        if a_hits > 0 or sem >= 0.78:
            scored.append((lex + scr_boost + (0.9 * max(0.0, sem - 0.65) if sem else 0.0), rec))
    scored.sort(key=lambda kv: kv[0], reverse=True)
    return [
        {
            "capabilityId": rec["capabilityId"], "group": rec["group"], "nameVi": rec["nameVi"],
            "screens": rec["screens"], "zones": rec["zones"][:4], "entryPath": rec["entryPath"],
            "keyElements": _pick_key_elements(rec["elRecords"], q_tokens, max_items=6), "score": round(sc, 3),
        }
        for sc, rec in scored[: max(1, min(int(limit or 3), 5))]
    ]


def format_capability_recipes_block(recipes: List[Dict[str, Any]], max_chars: int = 850) -> str:
    """Định dạng gọn nhẹ top-3 công thức <= `max_chars` ký tự cho Phase 1 Planner."""
    if not recipes:
        return ""
    header = "CAPABILITY_RECIPES (tham khảo chuỗi thao tác đã kiểm chứng):"
    lines, cur_len = [header], len(header)
    for rec in recipes[:3]:
        els = ", ".join(e["id"] for e in (rec.get("keyElements") or [])[:6])
        line = f"- {rec.get('nameVi')} [{'/'.join((rec.get('screens') or [])[:3])}] ({rec.get('capabilityId')}): {els}"
        if cur_len + len(line) + 1 > max_chars:
            rem = max_chars - cur_len - 4
            if rem > 24:
                lines.append(line[:rem] + "...")
            break
        lines.append(line)
        cur_len += len(line) + 1
    return "\n".join(lines) if len(lines) > 1 else ""
