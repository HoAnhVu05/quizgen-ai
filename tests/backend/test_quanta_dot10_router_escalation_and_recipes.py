# -*- coding: utf-8 -*-
"""
Đợt 10E — Regression test tổng hợp cho:
1. Thang mở khóa 4 tầng theo xác suất ONNX (`router_escalation.py` + `select_planner_tools`).
2. Nén 23 tool schema (`<= 35,000` chars, giữ nguyên đủ 23 tool, `enum`, `required`).
3. Sổ Năng Lực RAG siêu nhẹ (`capability_recipe_rag.py`) + tích hợp `capabilities.discover` & `planner_prompt.py`.
"""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path
from typing import Dict

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = REPO_ROOT / "services" / "ai-service"
if str(AI_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_ROOT))

from src.quanta_v3.capability_discovery import run_capability_discover_and_expand  # noqa: E402
from src.quanta_v3.capability_recipe_rag import (  # noqa: E402
    _load_recipes_cached,
    format_capability_recipes_block,
    search_capability_recipes,
)
from src.quanta_v3.planner_prompt import _build_planner_prompt_with_count  # noqa: E402
from src.quanta_v3.router_escalation import (  # noqa: E402
    TIER_0_CASUAL,
    TIER_1_FOCUSED,
    TIER_2_MULTI_DOMAIN,
    TIER_3_FULL_23,
)
from src.quanta_v3.tools_catalog import (  # noqa: E402
    V3_TOOLS,
    get_v3_tool_declarations,
    select_planner_tools,
)


def _mk_dom_probs(**kw: float) -> Dict[str, float]:
    base = {
        "docs_generate": 0.02,
        "review_bank_export": 0.02,
        "qgroup": 0.02,
        "forum": 0.02,
        "study_groups": 0.02,
        "billing_support": 0.02,
        "general": 0.02,
    }
    base.update(kw)
    return base


class TestQuantaDot10RouterEscalation(unittest.TestCase):
    def test_tier_0_casual(self) -> None:
        ri = {
            "route_mode": "onnx_router_int8",
            "mode": "casual",
            "mode_probs": {"casual": 0.94, "readonly_qa": 0.04, "action_command": 0.02},
            "domain_probs": _mk_dom_probs(general=0.92),
            "tool_probs": {"doc.searchRag": 0.05},
            "predicted_tools": [],
        }
        picked = select_planner_tools(domains=["general"], current_screen="dashboard", message="Chào em nhé", route_info=ri)
        self.assertEqual(ri["escalationTier"], TIER_0_CASUAL)
        self.assertEqual(ri["selectedToolCount"], 0)
        self.assertEqual(picked, {})

    def test_tier_0_blocked_when_has_attachments(self) -> None:
        ri = {
            "route_mode": "onnx_router_int8",
            "mode": "casual",
            "mode_probs": {"casual": 0.94, "readonly_qa": 0.04, "action_command": 0.02},
            "domain_probs": _mk_dom_probs(general=0.92),
            "tool_probs": {"doc.searchRag": 0.05},
            "predicted_tools": [],
        }
        picked = select_planner_tools(
            domains=["general"], current_screen="dashboard", message="Này em xem",
            route_info=ri, has_attachments=True,
        )
        self.assertNotEqual(ri["escalationTier"], TIER_0_CASUAL)
        self.assertGreater(len(picked), 0)

    def test_tier_1_focused_single_domain(self) -> None:
        ri = {
            "route_mode": "onnx_router_int8",
            "mode": "action_command",
            "mode_probs": {"casual": 0.02, "readonly_qa": 0.06, "action_command": 0.92},
            "domain_probs": _mk_dom_probs(forum=0.91),
            "tool_probs": {"forum.listPosts": 0.85, "forum.managePost": 0.89},
            "predicted_tools": ["forum.listPosts", "forum.managePost"],
        }
        picked = select_planner_tools(domains=["forum"], current_screen="forum", message="Đăng bài lên diễn đàn", route_info=ri)
        self.assertEqual(ri["escalationTier"], TIER_1_FOCUSED)
        self.assertIn("forum.managePost", picked)
        self.assertIn("ui.openView", picked)
        self.assertIn("doc.searchRag", picked)
        self.assertLessEqual(len(picked), 7)

    def test_tier_2_multi_domain(self) -> None:
        ri = {
            "route_mode": "onnx_router_int8",
            "mode": "action_command",
            "mode_probs": {"casual": 0.02, "readonly_qa": 0.14, "action_command": 0.84},
            "domain_probs": _mk_dom_probs(review_bank_export=0.78, study_groups=0.66),
            "tool_probs": {"exam.list": 0.82, "exam.export": 0.77, "studyGroup.manage": 0.69},
            "predicted_tools": ["exam.list", "exam.export", "studyGroup.manage"],
        }
        picked = select_planner_tools(
            domains=["review_bank_export", "study_groups"], current_screen="bank",
            message="Xuất đề Giải tích rồi giao cho lớp K24", route_info=ri,
        )
        self.assertEqual(ri["escalationTier"], TIER_2_MULTI_DOMAIN)
        self.assertIn("exam.export", picked)
        self.assertIn("studyGroup.manage", picked)
        self.assertGreaterEqual(len(picked), 6)
        self.assertLess(len(picked), 23)

    def test_tier_3_triggers_all_uncertainty_and_rbac(self) -> None:
        cases = [
            # fallback_all
            {"route_mode": "fallback_all", "mode_probs": {}, "domain_probs": {}},
            # max(domain_probs) < 0.50
            {
                "route_mode": "onnx_router_int8", "mode": "action_command",
                "mode_probs": {"casual": 0.05, "readonly_qa": 0.15, "action_command": 0.80},
                "domain_probs": _mk_dom_probs(qgroup=0.42, forum=0.39),
                "tool_probs": {"qgroup.sendMessage": 0.50},
            },
            # >= 4 domains >= 0.28
            {
                "route_mode": "onnx_router_int8", "mode": "action_command",
                "mode_probs": {"casual": 0.02, "readonly_qa": 0.10, "action_command": 0.88},
                "domain_probs": _mk_dom_probs(docs_generate=0.75, review_bank_export=0.45, qgroup=0.35, forum=0.30),
                "tool_probs": {"exam.generate": 0.60},
            },
            # mode_margin < 0.15
            {
                "route_mode": "onnx_router_int8", "mode": "action_command",
                "mode_probs": {"casual": 0.05, "readonly_qa": 0.44, "action_command": 0.51},
                "domain_probs": _mk_dom_probs(forum=0.85),
                "tool_probs": {"forum.managePost": 0.60},
            },
            # action_command but max(write_tool_probs) < 0.35
            {
                "route_mode": "onnx_router_int8", "mode": "action_command",
                "mode_probs": {"casual": 0.02, "readonly_qa": 0.08, "action_command": 0.90},
                "domain_probs": _mk_dom_probs(qgroup=0.85),
                "tool_probs": {"qgroup.findContacts": 0.80, "qgroup.sendMessage": 0.18},
            },
        ]
        for idx, ri in enumerate(cases):
            picked = select_planner_tools(current_screen="dashboard", message="lệnh test", route_info=ri)
            self.assertEqual(ri["escalationTier"], TIER_3_FULL_23, f"case #{idx} expected tier_3_full_23, got {ri.get('escalationTier')}")
            self.assertEqual(len(picked), 23)

        # Incident recovery forces tier_3
        ri_inc = {
            "route_mode": "onnx_router_int8", "mode": "casual",
            "mode_probs": {"casual": 0.95, "readonly_qa": 0.03, "action_command": 0.02},
            "domain_probs": _mk_dom_probs(general=0.95),
            "tool_probs": {},
        }
        picked_inc = select_planner_tools(message="[QUANTA_INCIDENT_RECOVERY] nút xuất bị khóa", route_info=ri_inc)
        self.assertEqual(ri_inc["escalationTier"], TIER_3_FULL_23)
        self.assertEqual(len(picked_inc), 23)

        # Student RBAC still strips lecturer-only tools on tier_3
        ri_stu = dict(cases[1])
        picked_stu = select_planner_tools(user_role="student", message="test", route_info=ri_stu)
        self.assertEqual(ri_stu["escalationTier"], TIER_3_FULL_23)
        self.assertNotIn("exam.generate", picked_stu)
        self.assertNotIn("forum.managePost", picked_stu)
        self.assertLess(len(picked_stu), 23)

    def test_backward_compat_without_route_info(self) -> None:
        picked = select_planner_tools(domains=["forum"], current_screen="forum", message="đăng bài")
        self.assertIn("forum.managePost", picked)
        self.assertIn("forum.listPosts", picked)


class TestQuantaDot10SchemaCompression(unittest.TestCase):
    def test_compressed_23_tool_declarations_budget_and_integrity(self) -> None:
        self.assertEqual(len(V3_TOOLS), 23)
        bundle = get_v3_tool_declarations()
        self.assertIsNotNone(bundle)
        decls = [d.model_dump(exclude_none=True) for d in bundle.function_declarations]
        self.assertEqual(len(decls), 23)
        total_chars = len(json.dumps(decls, ensure_ascii=False))
        self.assertLessEqual(total_chars, 35000, f"Expected <= 35000 chars after compression, got {total_chars}")
        by_name = {d["name"]: d for d in decls}
        for req_name in ("studyGroup.manage", "exam.reviewAction", "doc.manage", "qgroup.group", "account.manage", "ui.openView"):
            self.assertIn(req_name, by_name)
            self.assertTrue(by_name[req_name].get("parameters", {}).get("required"))


class TestQuantaDot10CapabilityRecipeRag(unittest.TestCase):
    def test_registry_loads_all_45_capabilities(self) -> None:
        recipes = _load_recipes_cached()
        self.assertEqual(len(recipes), 45)

    def test_six_multibutton_workflows_and_char_budget(self) -> None:
        queries = [
            ("cấu hình ma trận Blueprint Bloom sinh đề", "generate", {"cap-exam-generate"}),
            ("xuất đề thi PDF kèm phiếu OMR và trộn mã đề", "bank", {"cap-exam-bank"}),
            ("giao đề và giám sát bài thi trực tuyến trong lớp học tập", "qgroup", {"qgroup-study-monitor-and-grading", "qgroup-study-settings-modal-controls"}),
            ("gọi Huddle hoặc chuyển quyền trưởng nhóm Q-Group", "qgroup", {"qgroup-huddle-call-controls", "qgroup-transfer-owner-modal", "qgroup-channel-settings-modal"}),
            ("đăng bài viết diễn đàn mới đính kèm ảnh", "forum", {"cap-forum-feed-composer"}),
            ("lập phiếu hỗ trợ kỹ thuật và đánh giá CSAT", "support", {"cap-support-center"}),
        ]
        for query, screen, expected_any in queries:
            hits = search_capability_recipes(query, current_screen=screen, user_role="lecturer", limit=3, use_embed=False)
            self.assertGreaterEqual(len(hits), 1, f"No recipe hits for: {query}")
            hit_ids = {h["capabilityId"] for h in hits}
            self.assertTrue(hit_ids & expected_any, f"Query '{query}' got {hit_ids}, expected overlap with {expected_any}")
            block = format_capability_recipes_block(hits, max_chars=850)
            self.assertTrue(block.startswith("CAPABILITY_RECIPES"))
            self.assertLessEqual(len(block), 850)
            self.assertLessEqual(len(hits[0]["keyElements"]), 6)

    def test_student_rbac_hard_block(self) -> None:
        self.assertEqual(search_capability_recipes("xuất đề thi PDF", current_screen="bank", user_role="student", use_embed=False), [])
        self.assertEqual(format_capability_recipes_block([]), "")

    def test_planner_prompt_and_discover_include_recipes(self) -> None:
        snap = {"userId": "u1", "role": "lecturer", "currentScreen": "bank", "visibleTestIds": ["qbank-studio-header"]}
        prompt, _cnt = _build_planner_prompt_with_count(
            snap, "", [], route_info={"domains": ["review_bank_export"], "route_mode": "fallback_all"},
            user_message="xuất đề thi PDF kèm OMR", native_tool_calling=True, user_role="lecturer",
        )
        self.assertIn("CAPABILITY_RECIPES", prompt)

        res_lec = asyncio.run(run_capability_discover_and_expand(
            {"query": "xuất đề PDF OMR", "scope": "all"}, [], snap, {"userRole": "lecturer"}, None, discover_count=1,
        ))
        self.assertTrue(res_lec["ok"])
        self.assertGreaterEqual(len(res_lec.get("recipes") or []), 1)

        res_stu = asyncio.run(run_capability_discover_and_expand(
            {"query": "xuất đề PDF OMR", "scope": "all"}, [], {"role": "student", "currentScreen": "dashboard"}, {"userRole": "student"}, None, discover_count=1,
        ))
        self.assertEqual(res_stu.get("recipes"), [])

    def test_rag_embed_sends_internal_gateway_secret_header(self) -> None:
        from unittest.mock import patch
        from src.quanta_v3 import capability_recipe_rag as rag_mod

        captured = {}

        class _FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"embeddings": [[3.0, 4.0]]}).encode("utf-8")

        def _fake_urlopen(req, timeout=0.5):
            captured["headers"] = {k.lower(): v for k, v in req.header_items()}
            return _FakeResp()

        with patch.dict("os.environ", {"INTERNAL_GATEWAY_SECRET": "test-sec-123"}), patch.object(rag_mod.urllib.request, "urlopen", side_effect=_fake_urlopen):
            vecs = rag_mod._call_rag_embed(["hello"], mode="query")
        self.assertIsNotNone(vecs)
        self.assertEqual(captured["headers"].get("x-internal-gateway-secret"), "test-sec-123")
        self.assertAlmostEqual(vecs[0][0], 0.6, places=5)
        self.assertAlmostEqual(vecs[0][1], 0.8, places=5)

    def test_build_planner_prompt_never_calls_rag_embed_sync(self) -> None:
        from unittest.mock import patch
        from src.quanta_v3 import capability_recipe_rag as rag_mod

        snap = {"userId": "u1", "role": "lecturer", "currentScreen": "bank", "visibleTestIds": ["qbank-studio-header"]}
        with patch.object(rag_mod, "_call_rag_embed", side_effect=AssertionError("Must not call _call_rag_embed synchronously in planner prompt")):
            prompt, _cnt = _build_planner_prompt_with_count(
                snap, "", [], route_info={"domains": ["review_bank_export"], "route_mode": "fallback_all"},
                user_message="xuất đề thi PDF kèm OMR", native_tool_calling=True, user_role="lecturer",
            )
        self.assertIn("CAPABILITY_RECIPES", prompt)


if __name__ == "__main__":
    unittest.main()
