# -*- coding: utf-8 -*-
"""
Unit tests for Step 2 Quanta v3 hardening (`tests/backend/test_quanta_v3_hardening.py`):
- 4-key `quotaSummary` normalization (including unlimited `effectiveLimit=0, remainingTokens=0 -> exhausted=False`)
- `build_unified_state_snapshot(..., include_social=False|True)` HTTP & local-fallback skipping
- Skipping duplicate `resolve_verified_user_profile` when `verifiedUserId` & `verifiedUserEmail` are pre-populated
- Shared `turn_deadline` timeout clamping and cutoff in `_generate_step_with_fallback` and `_render_phase3_reply` grace
"""

from __future__ import annotations

import importlib.util
import sys
import time
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SERVICE_ROOT = REPO_ROOT / "services" / "ai-service"

for _p in (str(REPO_ROOT), str(AI_SERVICE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _has_pkg(mod_name: str) -> bool:
    try:
        return importlib.util.find_spec(mod_name) is not None
    except Exception:
        return False


if not _has_pkg("google.genai"):
    genai_types_mod = types.ModuleType("google.genai.types")
    genai_types_mod.HttpOptions = lambda **kw: SimpleNamespace(**kw)
    genai_types_mod.GenerateContentConfig = lambda **kw: SimpleNamespace(**kw)
    genai_types_mod.ThinkingConfig = lambda **kw: SimpleNamespace(**kw)
    genai_types_mod.ToolConfig = lambda **kw: SimpleNamespace(**kw)
    genai_types_mod.FunctionCallingConfig = lambda **kw: SimpleNamespace(**kw)
    genai_types_mod.Content = lambda **kw: SimpleNamespace(**kw)
    genai_types_mod.Part = lambda **kw: SimpleNamespace(**kw)
    genai_mod = types.ModuleType("google.genai")
    genai_mod.types = genai_types_mod
    genai_mod.Client = mock.MagicMock()
    sys.modules.setdefault("google.genai.types", genai_types_mod)
    sys.modules.setdefault("google.genai", genai_mod)
    google_pkg = sys.modules.setdefault("google", types.ModuleType("google"))
    google_pkg.genai = genai_mod

from src.quanta_v3 import llm_runtime, phase3_narrator, state_snapshot  # noqa: E402
from src.quanta_v3.plan_executor import ExecutionResult  # noqa: E402


class TestQuantaV3Hardening(unittest.IsolatedAsyncioTestCase):
    def test_quota_summary_four_key_normalization_and_unlimited_guard(self):
        # 1. Unlimited plan: effectiveLimit == 0 and remainingTokens == 0 must NEVER be exhausted=True
        q_unlim = state_snapshot._lookup_quota_summary(
            "u-ent",
            "ent@uth.edu.vn",
            {
                "quotaSummary": {
                    "planCode": "enterprise",
                    "remainingTokens": 0,
                    "effectiveLimit": 0,
                    "extraNoiseField": "ignored",
                    "effectiveUsed": 999,
                }
            },
        )
        self.assertEqual(set(q_unlim.keys()), {"planCode", "remainingTokens", "limitTokens", "exhausted"})
        self.assertEqual(q_unlim["planCode"], "enterprise")
        self.assertEqual(q_unlim["remainingTokens"], 0)
        self.assertEqual(q_unlim["limitTokens"], 0)
        self.assertFalse(q_unlim["exhausted"])

        # 2. Limited plan with 0 remaining -> exhausted=True
        q_limited_empty = state_snapshot._lookup_quota_summary(
            "u-free",
            "free@uth.edu.vn",
            {"quotaSummary": {"planCode": "free", "remainingTokens": 0, "limitTokens": 30000}},
        )
        self.assertTrue(q_limited_empty["exhausted"])
        self.assertEqual(q_limited_empty["limitTokens"], 30000)

        # 3. isOverQuota flag honored when exhausted key is absent
        q_over = state_snapshot._lookup_quota_summary(
            "u-over",
            "over@uth.edu.vn",
            {"quotaSummary": {"planCode": "free", "remainingTokens": 100, "effectiveLimit": 30000, "isOverQuota": True}},
        )
        self.assertTrue(q_over["exhausted"])

        # 4. Fallback token_quota lookup branch reads effectiveLimit & isOverQuota safely
        fake_st = {
            "planCode": "enterprise",
            "remainingTokens": 0,
            "effectiveLimit": 0,
            "isOverQuota": False,
        }
        with mock.patch("src.token_quota.get_user_token_quota_status", return_value=fake_st):
            q_fb = state_snapshot._lookup_quota_summary("u-ent", "ent@uth.edu.vn", {})
        self.assertEqual(q_fb, {"planCode": "enterprise", "remainingTokens": 0, "limitTokens": 0, "exhausted": False})

        # 4b. Explicit isOverQuota=False (e.g. admin) with remainingTokens=0 and effectiveLimit=1000 -> exhausted=False
        fake_admin_st = {
            "planCode": "admin",
            "remainingTokens": 0,
            "effectiveLimit": 1000,
            "isOverQuota": False,
        }
        with mock.patch("src.token_quota.get_user_token_quota_status", return_value=fake_admin_st):
            q_admin = state_snapshot._lookup_quota_summary("u-admin", "admin@uth.edu.vn", {})
        self.assertEqual(q_admin, {"planCode": "admin", "remainingTokens": 0, "limitTokens": 1000, "exhausted": False})

        # 4c. Malformed empty strings in remainingTokens / limitTokens must not raise ValueError
        q_malformed = state_snapshot._lookup_quota_summary(
            "u-mal",
            "mal@uth.edu.vn",
            {"quotaSummary": {"planCode": "free", "remainingTokens": "", "limitTokens": ""}},
        )
        self.assertEqual(q_malformed, {"planCode": "free", "remainingTokens": None, "limitTokens": 0, "exhausted": False})

        # 5. main._attach_quota_summary produces exact 4-key normalized dict
        from src.main import _attach_quota_summary

        ctx: dict = {}
        _attach_quota_summary(
            ctx,
            {
                "planCode": "pro",
                "remainingTokens": 12000,
                "effectiveLimit": 50000,
                "isOverQuota": False,
                "bonusTokens": 5000,
                "usedMonth": 38000,
            },
        )
        self.assertEqual(
            ctx["quotaSummary"],
            {"planCode": "pro", "remainingTokens": 12000, "limitTokens": 50000, "exhausted": False},
        )

    async def test_snapshot_skips_social_and_duplicate_identity_resolve(self):
        called_urls = []
        qg_fallback_calls = 0

        async def _fake_fetch(_client, url, headers, params=None):
            called_urls.append(url)
            if url.endswith("/documents"):
                return {"documents": [{"id": "doc-1", "name": "Giáo trình C", "status": "ready", "total_pages": 10}]}
            if url.endswith("/exams"):
                return [{"id": "ex-1", "title": "Đề mẫu", "subject": "CNTT", "totalQuestions": 10}]
            if url.endswith("/exams/workspace/sync"):
                return {"questions": [{"id": "q-1"}]}
            if url.endswith("/qgroups"):
                return [{"id": "qg-1", "name": "Nhóm A", "members": ["a@uth.edu.vn"]}]
            if url.endswith("/forum/posts"):
                return [{"id": "p-1", "title": "Bài 1"}]
            if "/student/groups/" in url:
                return {"groups": [{"id": "sg-1", "name": "Lớp K24", "memberCount": 20, "pendingCount": 1}]}
            return None

        def _fake_qg_fallback(_email):
            nonlocal qg_fallback_calls
            qg_fallback_calls += 1
            return {"friendsCount": 2, "channelsCount": 1, "recentPostsCount": 3}

        preverified_ctx = {
            "currentScreen": "generate",
            "verifiedUserId": "usr-verified-1",
            "verifiedUserEmail": "lec@uth.edu.vn",
            "verifiedUserRole": "head_of_department",
            "quotaSummary": {"planCode": "pro", "remainingTokens": 5000, "limitTokens": 50000, "exhausted": False},
        }

        with (
            mock.patch.object(state_snapshot, "_fetch_http_json", side_effect=_fake_fetch),
            mock.patch.object(state_snapshot, "resolve_verified_user_profile", side_effect=AssertionError("Should skip duplicate auth resolve")),
            mock.patch.object(state_snapshot, "_fallback_local_qgroup_summary", side_effect=_fake_qg_fallback),
        ):
            snap_no_social = await state_snapshot.build_unified_state_snapshot(
                preverified_ctx, "usr-verified-1", "lec@uth.edu.vn", include_social=False
            )

        self.assertEqual(snap_no_social["userId"], "usr-verified-1")
        self.assertEqual(snap_no_social["userEmail"], "lec@uth.edu.vn")
        self.assertEqual(snap_no_social["role"], "head_of_department")
        self.assertFalse(any("/qgroups" in u or "/forum/posts" in u or "/student/groups" in u for u in called_urls))
        self.assertEqual(qg_fallback_calls, 0)
        self.assertEqual(snap_no_social["qgroupSummary"], {"friendsCount": 0, "channelsCount": 0, "recentPostsCount": 0})
        self.assertEqual(snap_no_social["studyGroupsSummary"], {"count": 0, "pendingMembersTotal": 0, "items": []})

        # include_social=True still fetches social endpoints when requested
        called_urls.clear()
        with (
            mock.patch.object(state_snapshot, "_fetch_http_json", side_effect=_fake_fetch),
            mock.patch.object(state_snapshot, "resolve_verified_user_profile", return_value={"user_id": "usr-raw-2", "email": "gv2@uth.edu.vn", "role": "lecturer"}) as mock_prof,
        ):
            snap_with_social = await state_snapshot.build_unified_state_snapshot(
                {"currentScreen": "qgroup", "quotaSummary": {"planCode": "free", "remainingTokens": 1000, "limitTokens": 30000, "exhausted": False}},
                "usr-raw-2",
                "gv2@uth.edu.vn",
                include_social=True,
            )
        mock_prof.assert_called_once()
        self.assertTrue(any("/qgroups" in u for u in called_urls))
        self.assertTrue(any("/forum/posts" in u for u in called_urls))
        self.assertTrue(any("/student/groups" in u for u in called_urls))
        self.assertEqual(snap_with_social["studyGroupsSummary"]["count"], 1)

    async def test_turn_deadline_clamping_cutoff_and_narrator_grace(self):
        # 1. Expired turn_deadline (<= 1.0s left) stops immediately without probing Gemini
        seen_timeouts = []

        class _FakeModels:
            def generate_content(self, model=None, contents=None, config=None):
                seen_timeouts.append(getattr(getattr(config, "http_options", None), "timeout", None))
                return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(text="ok")]))], usage_metadata=None)

        fake_client = SimpleNamespace(models=_FakeModels())
        fake_gen = SimpleNamespace(model_name="gemini-2.5-flash", api_keys=["k1"], current_key_idx=0)

        with (
            mock.patch.object(llm_runtime, "get_quanta_model_ladder", return_value=["gemini-2.5-flash"]),
            mock.patch.object(llm_runtime, "get_congested_models", return_value=set()),
            mock.patch.object(llm_runtime, "get_promote_blacklist", return_value=set()),
            mock.patch.object(llm_runtime, "get_model_timeouts", return_value={"quanta_default": 22.0, "quanta_congested": 10.0, "quanta_overall_deadline": 65.0}),
            mock.patch.object(llm_runtime, "is_model_in_cooldown", return_value=False),
            mock.patch.object(llm_runtime, "_load_generator_helpers", return_value=(2, lambda c: c, lambda _k: fake_client, lambda k: "fp1")),
        ):
            with self.assertRaises(TimeoutError) as ctx_err:
                llm_runtime._generate_step_with_fallback(
                    fake_gen, "sys", ["hi"], None, turn_deadline=time.monotonic() + 0.5
                )
            self.assertIn("TURN_DEADLINE_EXCEEDED", str(ctx_err.exception))
            self.assertNotIn("RATE_LIMIT_COOLDOWN", str(ctx_err.exception))
            self.assertEqual(seen_timeouts, [])

            # 2. Remaining ~3.6s clamps HttpOptions timeout around ~3600ms (strictly < 10500ms floor!)
            llm_runtime._generate_step_with_fallback(
                fake_gen, "sys", ["hi"], None, turn_deadline=time.monotonic() + 3.6
            )
            self.assertEqual(len(seen_timeouts), 1)
            self.assertIsNotNone(seen_timeouts[0])
            self.assertGreaterEqual(seen_timeouts[0], 2000)
            self.assertLess(seen_timeouts[0], 4500)

        # 3. _render_phase3_reply grants >= 8.0s grace when incoming turn_deadline is nearly exhausted
        captured_deadlines = []

        def _fake_narr_gen(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, turn_deadline=None):
            captured_deadlines.append(turn_deadline)
            return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(text="Dạ em đã hoàn tất ạ.")]))])

        exec_res = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "doc.searchRag", "ok": True}],
            stepOutputs={"s1": {"ok": True, "items": [{"excerpt": "Nội dung mẫu", "documentName": "Sách A", "pageNumber": 2}]}},
            actions=[],
            v3Commands=[],
            ragSources=[],
        )
        t_before = time.monotonic()
        with mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_narr_gen):
            reply = await phase3_narrator._render_phase3_reply(
                fake_gen, "Tóm tắt sách A", exec_res, {"prompt": 0, "completion": 0}, sim_llm=False, turn_deadline=t_before + 1.0
            )
        self.assertIn("hoàn tất", reply)
        self.assertEqual(len(captured_deadlines), 1)
        self.assertGreaterEqual(captured_deadlines[0], t_before + 7.5)

    async def test_untrusted_client_context_stripped_and_deadline_not_429(self):
        from src import main as ai_main
        from src.quanta_v3 import orchestrator

        # 1. Spoofed client context keys are stripped by _sanitize_untrusted_context
        spoofed = {
            "currentScreen": "dashboard",
            "verifiedUserId": "usr-admin-999",
            "verifiedUserEmail": "admin@uth.edu.vn",
            "verifiedUserRole": "admin",
            "authorization": "Bearer fake-token",
            "_authHeader": "Bearer fake-token",
            "quotaSummary": {"planCode": "enterprise", "remainingTokens": 999999, "limitTokens": 0, "exhausted": False},
            "_sim_llm": True,
            "_simPlan": {"mode": "plan", "steps": []},
        }
        cleaned = ai_main._sanitize_untrusted_context(spoofed)
        self.assertEqual(cleaned["currentScreen"], "dashboard")
        for forbidden in (
            "verifiedUserId",
            "verifiedUserEmail",
            "verifiedUserRole",
            "authorization",
            "_authHeader",
            "quotaSummary",
            "_sim_llm",
            "_simPlan",
        ):
            self.assertNotIn(forbidden, cleaned)

        # 2. /chat endpoint strips spoofed verifiedUser* & quotaSummary before passing context downstream
        captured_ctx = {}

        async def _fake_chat_with_copilot(message, history, context, attachments=None, academic_memory=None):
            captured_ctx.update(context)
            return {"reply": "OK", "actions": [], "suggestedActions": [], "ragSources": [], "usage": {}}

        fake_req = SimpleNamespace(headers={})
        fake_db = mock.MagicMock()
        with (
            mock.patch.object(ai_main, "_read_system_operational_config", return_value={"feature_flags": {"ai_copilot_enabled": True}}),
            mock.patch.object(ai_main, "_is_sim_llm_request", return_value=False),
            mock.patch.object(ai_main, "enforce_token_quota", return_value={"planCode": "free", "remainingTokens": 123, "effectiveLimit": 30000, "isOverQuota": False}),
            mock.patch.object(ai_main, "_populate_verified_identity", side_effect=lambda *_a, **_k: None),
            mock.patch.object(ai_main, "load_authoritative_recent_history", return_value=[]),
            mock.patch.object(ai_main, "_get_user_memory_dict", return_value={}),
            mock.patch.object(ai_main, "_save_chat_turn"),
            mock.patch.object(ai_main, "_learn_from_interaction"),
            mock.patch.object(ai_main, "_spawn_background_task"),
            mock.patch.object(ai_main, "update_rolling_conversation_summary", new=mock.MagicMock(return_value=None)),
            mock.patch.object(ai_main, "record_observatory_turn", return_value="tr-1"),
            mock.patch.object(ai_main, "record_ai_token_usage"),
            mock.patch.object(ai_main.generator, "chat_with_copilot", side_effect=_fake_chat_with_copilot),
        ):
            await ai_main.chat_copilot_endpoint(
                req={"message": "Xin chào", "context": spoofed},
                request=fake_req,
                user_id="usr-lec-real",
                x_user_id="usr-lec-real",
                x_user_email="lec@uth.edu.vn",
                db=fake_db,
            )

        self.assertNotIn("verifiedUserId", captured_ctx)
        self.assertNotIn("verifiedUserRole", captured_ctx)
        self.assertNotIn("verifiedUserEmail", captured_ctx)
        self.assertEqual(
            captured_ctx.get("quotaSummary"),
            {"planCode": "free", "remainingTokens": 123, "limitTokens": 30000, "exhausted": False},
        )

        # 3. TimeoutError(TURN_DEADLINE_EXCEEDED) in orchestrator is NOT misreported as 429
        fake_gen = SimpleNamespace(model=object(), model_name="gemini-2.5-flash", _build_gemini_contents=lambda m, h, a: [m])
        with (
            mock.patch.object(orchestrator, "route_intent", return_value={"domains": ["general"], "route_mode": "semantic_e5"}),
            mock.patch.object(orchestrator, "classify_execution_mode", return_value={"mode": "casual", "source": "onnx_e5"}),
            mock.patch.object(orchestrator, "_generate_step_with_fallback", side_effect=TimeoutError("TURN_DEADLINE_EXCEEDED: timed out")),
        ):
            events = []
            async for ev in orchestrator.run_quanta_v3_stream(fake_gen, "xin chào", history=[], context={"currentScreen": "dashboard", "userId": "u1"}):
                events.append(ev)
        done_ev = next(e for e in events if e.get("type") == "done")
        self.assertFalse(done_ev["telemetry"]["isQuota429"])
        self.assertNotIn("Free Tier", done_ev["reply"])
        self.assertIn("thời gian chờ", done_ev["reply"])

    def test_role_model_ladders_external_override_thinking_level_and_singleton_isolation(self):
        import json
        import os
        import tempfile
        from src.quanta_v3 import shared_runtime_store as srs

        srs.reset_runtime_store_for_tests()
        # (a) Default config splits planner (no flash-lite) vs narrator (includes flash-lite)
        planner_ladder = srs.get_quanta_model_ladder(role="planner")
        narrator_ladder = srs.get_quanta_model_ladder(role="narrator")
        self.assertTrue(planner_ladder)
        self.assertTrue(all("lite" not in m.lower() for m in planner_ladder), planner_ladder)
        self.assertTrue(any("lite" in m.lower() for m in narrator_ladder), narrator_ladder)

        # (b) External quanta_models.json overriding quanta_candidates without role keys preserves reload behavior
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            cfg_path = Path(tmp.name)
            json.dump(
                {
                    "default_model": "gemini-2.5-flash",
                    "quanta_candidates": ["gemini-2.5-flash", "gemini-2.5-pro"],
                },
                tmp,
            )
        try:
            with mock.patch.dict(os.environ, {"QUANTA_MODELS_CONFIG_PATH": str(cfg_path)}, clear=False):
                srs.reset_runtime_store_for_tests()
                self.assertEqual(srs.get_quanta_model_ladder(), ["gemini-2.5-flash", "gemini-2.5-pro"])
                self.assertEqual(srs.get_quanta_model_ladder(role="planner"), ["gemini-2.5-flash", "gemini-2.5-pro"])
                self.assertEqual(srs.get_quanta_model_ladder(role="narrator"), ["gemini-2.5-flash", "gemini-2.5-pro"])
        finally:
            cfg_path.unlink(missing_ok=True)
            srs.reset_runtime_store_for_tests()

        # (c) thinking_level feature-detection never passes unsupported field to google-genai==1.47.0 ThinkingConfig
        seen_thinking_cfgs = []

        class _FakeModelsCapture:
            def __init__(self):
                self.models_called = []

            def generate_content(self, model=None, contents=None, config=None):
                self.models_called.append(model)
                seen_thinking_cfgs.append((model, getattr(config, "thinking_config", None)))
                if model == "gemini-3-flash-preview" and len(self.models_called) == 1:
                    raise RuntimeError("503 unavailable")
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(text="ok")]))],
                    usage_metadata=None,
                )

        cap_models = _FakeModelsCapture()
        fake_client = SimpleNamespace(models=cap_models)
        fake_gen = SimpleNamespace(model_name="gemini-3-flash-preview", api_keys=["k1"], current_key_idx=0)

        with (
            mock.patch.object(llm_runtime, "get_congested_models", return_value=set()),
            mock.patch.object(llm_runtime, "get_promote_blacklist", return_value=set()),
            mock.patch.object(llm_runtime, "get_model_timeouts", return_value={"quanta_default": 16.0, "quanta_congested": 11.0, "quanta_overall_deadline": 65.0}),
            mock.patch.object(llm_runtime, "is_model_in_cooldown", return_value=False),
            mock.patch.object(llm_runtime, "_load_generator_helpers", return_value=(2, lambda c: c, lambda _k: fake_client, lambda k: "fp1")),
        ):
            # Narrator call falls back from gemini-3-flash-preview -> gemini-2.5-flash; must NOT mutate generator.model_name
            llm_runtime._generate_step_with_fallback(
                fake_gen, "sys", ["hi"], None, thinking_level="LOW", model_role="narrator"
            )
            self.assertEqual(fake_gen.model_name, "gemini-3-flash-preview")
            # Verify thinking_level matches installed google-genai SDK capability and Gemini model version
            from google.genai import types as _genai_types
            sdk_supports_tl = bool(
                hasattr(_genai_types, "ThinkingConfig")
                and "thinking_level" in (getattr(_genai_types.ThinkingConfig, "model_fields", None) or {})
            )
            for called_model, tc in seen_thinking_cfgs:
                if tc is None:
                    continue
                tl_val = getattr(tc, "thinking_level", None)
                if "2.5" in (called_model or "").lower() or not sdk_supports_tl:
                    self.assertIsNone(tl_val)
                else:
                    self.assertIsNotNone(tl_val)

            # (d) Even if generator.model_name was poisoned to flash-lite, planner ignores it & stays on planner ladder
            fake_gen.model_name = "gemini-3.5-flash-lite"
            cap_models.models_called.clear()
            llm_runtime._generate_step_with_fallback(
                fake_gen, "sys", ["hi"], None, fast_json=True, thinking_budget=0, model_role="planner"
            )
            self.assertTrue(all("lite" not in m.lower() for m in cap_models.models_called), cap_models.models_called)
            self.assertEqual(cap_models.models_called[0], "gemini-3-flash-preview")

    async def test_v3_tools_enum_no_empty_objects_and_student_role_filtering(self):
        from google.genai import types
        from src.quanta_v3.executors.study_group_helpers import exec_attempt_action
        from src.quanta_v3.planner_tool_calling import build_planner_genai_tools
        from src.quanta_v3.tools_catalog import V3_TOOLS, select_planner_tools

        empty_objects = []

        def _walk_schema(schema_obj, path: str) -> None:
            if schema_obj is None:
                return
            stype = str(getattr(schema_obj, "type", "") or "")
            props = getattr(schema_obj, "properties", None)
            if "OBJECT" in stype.upper():
                if not props:
                    empty_objects.append(path)
                else:
                    for pk, pv in props.items():
                        _walk_schema(pv, f"{path}.{pk}")
            items = getattr(schema_obj, "items", None)
            if items is not None:
                _walk_schema(items, f"{path}[]")

        for tname, tspec in V3_TOOLS.items():
            _walk_schema(tspec["schema"], tname)

        self.assertEqual(empty_objects, [], f"Empty OBJECT schemas found: {empty_objects}")

        # Verify enum coverage on finite string fields
        for tname, field_name in (
            ("doc.manage", "action"),
            ("exam.generate", "mode"),
            ("exam.generate", "examStandard"),
            ("exam.reviewAction", "reviewAction"),
            ("exam.export", "format"),
            ("qgroup.sendMessage", "scope"),
            ("forum.managePost", "operation"),
            ("studyGroup.list", "scope"),
            ("studyGroup.manage", "action"),
            ("billing.read", "action"),
            ("account.manage", "action"),
            ("payment.manage", "action"),
            ("ui.openView", "actionType"),
        ):
            prop = V3_TOOLS[tname]["schema"].properties[field_name]
            self.assertTrue(bool(getattr(prop, "enum", None)), f"Missing enum on {tname}.{field_name}")

        # studyGroup.manage uses gradeItems and exec_attempt_action accepts both gradeItems & legacy grades
        sg_props = V3_TOOLS["studyGroup.manage"]["schema"].properties
        self.assertIn("gradeItems", sg_props)
        self.assertNotIn("grades", sg_props)

        posted_bodies = []

        async def _fake_http(method, url, headers=None, json_body=None, timeout=5.0):
            posted_bodies.append(json_body)
            return {"ok": True, "data": {"score": 9.0}}

        with mock.patch("src.quanta_v3.executors.study_group_helpers.http_json_with_status", side_effect=_fake_http):
            r_list = await exec_attempt_action(
                "grade_manual",
                {"attemptId": "att-1", "gradeItems": [{"questionId": "q-10", "score": 8.5, "maxScore": 10.0, "comment": "Tốt"}]},
                "http://127.0.0.1:8007",
                {},
                "sgrp-1",
            )
            r_dict = await exec_attempt_action(
                "grade_manual",
                {"attemptId": "att-1", "grades": {"q-11": {"score": 9.0}}},
                "http://127.0.0.1:8007",
                {},
                "sgrp-1",
            )
        self.assertTrue(r_list["ok"])
        self.assertTrue(r_dict["ok"])
        self.assertEqual(posted_bodies[0]["grades"]["q-10"]["score"], 8.5)
        self.assertEqual(posted_bodies[1]["grades"]["q-11"]["score"], 9.0)

        # Role scoping: student must NOT receive lecturer/forum/exam tools even in fallback_all
        stu_all = select_planner_tools(None, "study_groups", "tạo đề thi", route_mode="fallback_all", user_role="student")
        for forbidden in (
            "doc.manage",
            "exam.generate",
            "exam.reviewAction",
            "exam.export",
            "exam.list",
            "forum.listPosts",
            "forum.managePost",
        ):
            self.assertNotIn(forbidden, stu_all)
        for allowed in ("studyGroup.manage", "studyGroup.list", "qgroup.findContacts", "doc.list", "billing.read", "ui.openView", "web.search"):
            self.assertIn(allowed, stu_all)

        stu_tools = build_planner_genai_tools(None, "study_groups", "xem bài", "fallback_all", None, None, [], user_role="student")
        stu_names = {d.name for d in stu_tools[0].function_declarations}
        self.assertNotIn("exam.generate", stu_names)
        self.assertNotIn("exam.list", stu_names)
        self.assertNotIn("forum.managePost", stu_names)
        self.assertIn("studyGroup.list", stu_names)

        # Enum parity checks: admin_portal/student_portal, select_item, zip, department, and support_exec normalization
        self.assertIn("admin_portal", V3_TOOLS["ui.openView"]["schema"].properties["targetScreen"].enum)
        self.assertIn("student_portal", V3_TOOLS["ui.openView"]["schema"].properties["targetScreen"].enum)
        self.assertIn("select_item", V3_TOOLS["ui.openView"]["schema"].properties["actionType"].enum)
        self.assertIn("zip", V3_TOOLS["exam.export"]["schema"].properties["format"].enum)
        self.assertIn("department", V3_TOOLS["doc.manage"]["schema"].properties["sharingScope"].enum)

        from src.quanta_v3.executors.support_exec import _normalize_screen_and_tab, exec_support_prepare_ticket
        norm_admin, _, _ = _normalize_screen_and_tab("admin", "", "navigate")
        self.assertEqual(norm_admin, "admin_portal")
        sup_res = await exec_support_prepare_ticket(
            {"title": "Hỏi học vụ", "description": "Mô tả chi tiết câu hỏi học vụ trên hệ thống", "category": "academic"},
            {"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
            "hỏi học vụ",
        )
        self.assertTrue(sup_res["ok"])
        self.assertEqual(sup_res["action"]["data"]["category"], "GENERAL_INQUIRY")

    def test_planner_prompt_native_vs_json_split(self):
        from src.quanta_v3.planner_prompt import _build_planner_prompt, _format_tool_params
        from src.quanta_v3.tools_catalog import V3_TOOLS

        snap = {"userId": "u-1", "role": "lecturer", "currentScreen": "bank"}
        native_sys = _build_planner_prompt(
            snap, "", [{"toolName": "api.extra", "method": "GET", "path": "/x", "description": "Extra", "properties": {}}],
            route_info={"domains": ["review_bank_export"], "route_mode": "semantic_e5"},
            user_message="xuất đề",
            native_tool_calling=True,
        )
        json_sys = _build_planner_prompt(
            snap, "", [{"toolName": "api.extra", "method": "GET", "path": "/x", "description": "Extra", "properties": {}}],
            route_info={"domains": ["review_bank_export"], "route_mode": "semantic_e5"},
            user_message="xuất đề",
            native_tool_calling=False,
        )
        self.assertNotIn("JSON OUTPUT:", native_sys)
        self.assertNotIn("TOOLS (", native_sys)
        self.assertNotIn("OPENAPI TOOLS", native_sys)
        self.assertIn("SNAPSHOT:", native_sys)
        self.assertIn("QUY TẮC:", native_sys)
        self.assertIn("JSON OUTPUT:", json_sys)
        self.assertIn("TOOLS (", json_sys)
        self.assertIn("docx|pdf|qti|zip|bundle|print|save|omr", _format_tool_params(V3_TOOLS["exam.export"]))

    async def test_clarify_resume_preserves_prior_read_res_attachments_and_skips_readonly_qa(self):
        import tempfile
        from src.quanta_v3 import orchestrator
        from src.quanta_v3.flow_session_store import FlowSessionStore

        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name)
            fake_gen = SimpleNamespace(model=object(), model_name="gemini-3-flash-preview", _build_gemini_contents=lambda m, h, a: [SimpleNamespace(parts=[SimpleNamespace(text=m)])])
            seen_sys_prompts = []
            turn_calls = {"n": 0}

            def _fake_llm(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
                turn_calls["n"] += 1
                seen_sys_prompts.append(sys_inst)
                if turn_calls["n"] == 1:
                    # Native call reads doc.list first
                    fc = SimpleNamespace(name="doc.list", args={"keyword": "Giải tích"})
                    return SimpleNamespace(
                        candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=[SimpleNamespace(function_call=fc, text=None)]))],
                        usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=15),
                    )
                if turn_calls["n"] == 2:
                    # After reading doc.list, asks clarify with short Q&A-like option label
                    fc = SimpleNamespace(
                        name="__planner_clarify__",
                        args={
                            "question": "Thầy/Cô muốn dùng giáo trình vừa tìm để làm gì ạ?",
                            "options": [
                                {"label": "Xem thông tin sách", "replyText": "Làm sao để xem chi tiết giáo trình đó?"},
                                {"label": "Tạo đề 10 câu", "replyText": "Tạo đề thi 10 câu từ giáo trình đó"},
                            ],
                        },
                    )
                    return SimpleNamespace(
                        candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=[SimpleNamespace(function_call=fc, text=None)]))],
                        usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=15),
                    )
                if turn_calls["n"] == 3:
                    # Turn 2 after clarify_resume binds $s1.items[0].id from prior_read_res!
                    fc = SimpleNamespace(name="doc.manage", args={"action": "preview", "documentId": "$s1.items[0].id"})
                    return SimpleNamespace(
                        candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=[SimpleNamespace(function_call=fc, text=None)]))],
                        usage_metadata=SimpleNamespace(prompt_token_count=50, candidates_token_count=15),
                    )
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=[SimpleNamespace(function_call=None, text="Dạ em đã mở xem trước giáo trình Giải tích 1 ạ.")]))],
                    usage_metadata=SimpleNamespace(prompt_token_count=30, candidates_token_count=15),
                )

            exec_calls = []

            async def _fake_exec(tool_name, args, context=None, user_message="", generator=None):
                exec_calls.append((tool_name, dict(args), list((context or {}).get("_chatAttachments") or [])))
                if tool_name == "doc.list":
                    return {"ok": True, "id": "book-42", "items": [{"id": "book-42", "name": "Giải tích 1"}]}
                return {"ok": True, "id": str(args.get("documentId") or ""), "items": []}

            att_turn1 = [{"id": "att-1", "name": "bia.png", "type": "image", "url": "/uploads/bia.png"}]

            with (
                mock.patch.object(orchestrator, "get_flow_session_store", return_value=store),
                mock.patch.object(orchestrator, "route_intent", return_value={"domains": ["docs_generate"], "route_mode": "semantic_e5"}) as route_mock,
                mock.patch.object(orchestrator, "classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}) as mode_mock,
                mock.patch.object(orchestrator, "build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "upload", "quotaSummary": {}})),
                mock.patch.object(orchestrator, "retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch.object(orchestrator, "_generate_step_with_fallback", side_effect=_fake_llm),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec),
            ):
                ev1 = [e async for e in orchestrator.run_quanta_v3_stream(fake_gen, "xử lý giáo trình giải tích", history=[], context={"currentScreen": "upload", "userId": "u-res"}, attachments=att_turn1)]
                done1 = next(e for e in ev1 if e.get("type") == "done")
                self.assertEqual(done1["routing"]["v3Path"], "clarify")

                # Turn 2: even if classify_execution_mode WOULD classify as readonly_qa, clarify_resume bypasses it!
                route_mock.reset_mock()
                mode_mock.reset_mock()
                mode_mock.return_value = {"mode": "readonly_qa", "source": "onnx_e5"}
                ev2 = [e async for e in orchestrator.run_quanta_v3_stream(fake_gen, "1", history=[], context={"currentScreen": "upload", "userId": "u-res"})]
                done2 = next(e for e in ev2 if e.get("type") == "done")

            route_mock.assert_not_called()
            mode_mock.assert_not_called()
            self.assertEqual(done2["routing"]["v3Path"], "clarify_resume")
            # Prior observation from Turn 1 injected into Turn 2 Phase 1 Planner system prompt
            self.assertIn("book-42", seen_sys_prompts[2])
            # Variable $s1.items[0].id resolved cleanly + Turn 1 attachment preserved into Turn 2 tool ctx!
            self.assertEqual(exec_calls[-1][0], "doc.manage")
            self.assertEqual(exec_calls[-1][1]["documentId"], "book-42")
            self.assertEqual(exec_calls[-1][2], att_turn1)
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_qgroup_onnx_retains_exam_list_and_capabilities_discover_expands_safely(self):
        from google.genai import types
        from src.quanta_v3 import capability_discovery as cd
        from src.quanta_v3.planner_tool_calling import build_planner_genai_tools, run_planner_phase1_loop
        from src.quanta_v3.tools_catalog import V3_TOOLS, select_planner_tools

        # 1. qgroup ONNX-routed prompt retains exam.list without re-adding full ALWAYS_CORE_TOOLS
        self.assertEqual(len(V3_TOOLS), 23)
        self.assertNotIn("capabilities.discover", V3_TOOLS)
        qg_pruned = select_planner_tools(
            domains=["qgroup"],
            current_screen="qgroup",
            message="Gửi đề thi mới nhất cho thầy Cường trên Q-Group",
            route_mode="onnx_router_int8",
            predicted_tools=["qgroup.findContacts", "qgroup.sendMessage"],
        )
        self.assertIn("exam.list", qg_pruned)
        self.assertNotIn("forum.listPosts", qg_pruned)
        self.assertNotIn("billing.read", qg_pruned)

        # 2. capabilities.discover dynamically expands missing tool into planner_tools on Round 1 -> invoked on Round 2
        planner_tools = build_planner_genai_tools(
            domains=["qgroup"],
            current_screen="qgroup",
            user_message="Đổi gói Pro và kiểm tra voucher",
            route_mode="onnx_router_int8",
            predicted_tools=["qgroup.findContacts"],
            openapi_bridge=None,
            relevant_openapi=[],
            user_role="lecturer",
        )
        init_names = {d.name for d in planner_tools[0].function_declarations}
        self.assertIn("capabilities.discover", init_names)
        self.assertNotIn("payment.manage", init_names)

        round_tools_seen = []
        call_n = {"n": 0}

        def _fake_discover_then_call(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
            call_n["n"] += 1
            round_tools_seen.append({d.name for d in tools[0].function_declarations})
            if call_n["n"] == 1:
                fc = types.Part.from_function_call(
                    name="capabilities.discover",
                    args={"query": "voucher tạo đơn hàng nâng cấp gói Pro", "scope": "tools"},
                )
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=types.Content(role="model", parts=[fc]))],
                    usage_metadata=SimpleNamespace(prompt_token_count=30, candidates_token_count=10),
                )
            fc = types.Part.from_function_call(
                name="payment.manage",
                args={"action": "validate_voucher", "code": "UTH2026"},
            )
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=types.Content(role="model", parts=[fc]))],
                usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=12),
            )

        fake_gen = SimpleNamespace(model=object(), model_name="gemini-3-flash-preview")
        phase1_events = []
        with mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_discover_then_call):
            async for ev in run_planner_phase1_loop(
                generator=fake_gen,
                planner_sys="SYS",
                base_contents=[types.Content(role="user", parts=[types.Part(text="Kiểm tra voucher UTH2026")])],
                planner_tools=planner_tools,
                executor=mock.MagicMock(),
                snapshot={"currentScreen": "qgroup", "role": "lecturer"},
                ctx={"currentScreen": "qgroup", "role": "lecturer"},
                message="Kiểm tra voucher UTH2026",
                token_tally={"prompt": 0, "completion": 0},
                sim_plan_fn=None,
                executed_plan=[],
                status_callback=mock.AsyncMock(),
                bridge=None,
            ):
                phase1_events.append(ev)

        done_p1 = next(e for e in phase1_events if e.get("type") == "_phase1_done")
        self.assertEqual(done_p1["mode"], "plan")
        self.assertEqual(done_p1["plan"]["steps"][0]["tool"], "payment.manage")
        self.assertNotIn("payment.manage", round_tools_seen[0])
        self.assertIn("payment.manage", round_tools_seen[1])

        # 3. Cap <= 2 calls per turn & strict RBAC for lecturer (no admin-*) and student (no exam.*/doc.manage/admin-*)
        cap_tools = build_planner_genai_tools(["study_groups"], "study_groups", "xem lớp", "semantic_e5", None, None, [], user_role="student")
        r1 = await cd.run_capability_discover_and_expand(
            {"query": "tạo đề thi xuất pdf quản lý người dùng admin", "scope": "all"},
            cap_tools,
            {"currentScreen": "study_groups", "role": "student"},
            {"currentScreen": "study_groups", "role": "student"},
            None,
            discover_count=1,
        )
        self.assertTrue(r1["ok"])
        self.assertTrue(all(t not in ("exam.generate", "exam.export", "exam.list", "doc.manage", "forum.managePost") for t in r1["addedTools"]))
        self.assertFalse(any(str(el.get("id") or "").startswith("admin-") for el in r1["uiMatches"]))

        # Lecturer searching admin portal UI gets zero admin-* leaks
        lec_tools = build_planner_genai_tools(["general"], "dashboard", "mở cổng admin", "semantic_e5", None, None, [], user_role="lecturer")
        r_lec_admin = await cd.run_capability_discover_and_expand(
            {"query": "mở cổng quản trị admin quản lý người dùng", "scope": "ui"},
            lec_tools,
            {"currentScreen": "dashboard", "role": "lecturer"},
            {"currentScreen": "dashboard", "role": "lecturer"},
            None,
            discover_count=1,
        )
        self.assertFalse(any(str(el.get("id") or "").startswith(("admin-", "nav-admin-", "topheader-admin-")) for el in r_lec_admin["uiMatches"]))

        # 3rd discover call in same turn is blocked
        r3 = await cd.run_capability_discover_and_expand(
            {"query": "đọc trang sách", "scope": "tools"},
            lec_tools,
            {"currentScreen": "dashboard", "role": "lecturer"},
            {"currentScreen": "dashboard", "role": "lecturer"},
            None,
            discover_count=3,
        )
        self.assertFalse(r3["ok"])
        self.assertEqual(r3["error"], "CAPABILITY_DISCOVER_LIMIT_REACHED")

    async def test_capabilities_discover_mixed_parity_word_boundary_and_student_rbac(self):
        from types import SimpleNamespace
        from google.genai import types
        from src.quanta_v3 import capability_discovery as cd
        from src.quanta_v3.planner_tool_calling import build_planner_genai_tools

        # 1) Mixed fn_calls parity: [capabilities.discover, doc.list] -> 2 FunctionResponse parts in exact order
        tools_turn1 = build_planner_genai_tools(
            domains=["qgroup"],
            current_screen="qgroup",
            user_message="tìm và đọc tài liệu",
            route_mode="onnx_router_int8",
            predicted_tools=["qgroup.findContacts"],
            openapi_bridge=None,
            relevant_openapi=[],
            user_role="lecturer",
        )
        tools_turn2 = build_planner_genai_tools(
            domains=["qgroup"],
            current_screen="qgroup",
            user_message="tìm và đọc tài liệu",
            route_mode="onnx_router_int8",
            predicted_tools=["qgroup.findContacts"],
            openapi_bridge=None,
            relevant_openapi=[],
            user_role="lecturer",
        )
        fc_disc = SimpleNamespace(name=cd.CAPABILITIES_DISCOVER_NAME, args={"query": "đọc tài liệu", "scope": "tools"})
        fc_doc = SimpleNamespace(name="doc.list", args={"limit": 5})
        model_content = types.Content(role="model", parts=[types.Part(text="call tools")])
        plan_resp = SimpleNamespace(candidates=[SimpleNamespace(content=model_content)])

        handled, next_count, next_contents = await cd.handle_planner_discover_turn(
            [fc_disc, fc_doc],
            plan_resp,
            tools_turn1,
            {"currentScreen": "qgroup", "role": "lecturer"},
            {"currentScreen": "qgroup", "role": "lecturer"},
            None,
            [types.Content(role="user", parts=[types.Part(text="tìm và đọc tài liệu")])],
            0,
        )
        self.assertTrue(handled)
        self.assertEqual(next_count, 1)
        resp_parts = next_contents[-1].parts
        self.assertEqual(len(resp_parts), 2)
        self.assertEqual(resp_parts[0].function_response.name, cd.CAPABILITIES_DISCOVER_NAME)
        self.assertEqual(resp_parts[1].function_response.name, "doc.list")
        self.assertTrue(resp_parts[1].function_response.response["result"]["deferred"])
        # Fresh planner_tools per turn: expanding tools_turn1 must not mutate tools_turn2
        turn2_names = {d.name for d in tools_turn2[0].function_declarations}
        self.assertNotIn("doc.readPages", turn2_names)

        # 2) Word-boundary & domain concept ranking without stopword distortion
        r_pay = cd.discover_missing_v3_tools("thanh toán gói pro", existing_tool_names=set(), user_role="lecturer")
        self.assertTrue(r_pay)
        self.assertIn(r_pay[0]["name"], ("payment.manage", "billing.read"))
        self.assertIn("payment.manage", [x["name"] for x in r_pay[:2]])

        r_exam = cd.discover_missing_v3_tools("tạo câu hỏi ôn tập cho em tôi gup", existing_tool_names=set(), user_role="lecturer")
        self.assertTrue(r_exam)
        self.assertIn(r_exam[0]["name"], ("exam.generate", "exam.list"))
        self.assertIn("exam.generate", [x["name"] for x in r_exam[:2]])

        r_acc = cd.discover_missing_v3_tools("đổi mật khẩu", existing_tool_names=set(), user_role="lecturer")
        self.assertTrue(r_acc)
        self.assertEqual(r_acc[0]["name"], "account.manage")

        # 3) Student RBAC blocks lecturer UI screens and staff /student/* OpenAPI routes
        for blocked_scr in ("generate", "review", "forum", "upload", "bank", "qgroup", "analytics"):
            self.assertTrue(
                cd.is_restricted_ui_scope(blocked_scr, blocked_scr, f"{blocked_scr}-btn", "student_portal", "student"),
                f"Expected student blocked from UI screen {blocked_scr}",
            )
        self.assertFalse(
            cd.is_restricted_ui_scope("student_portal.groups", "student_portal", "student-join-btn", "student_portal", "student")
        )

        for method, path in (
            ("GET", "/student/groups/1/analytics"),
            ("GET", "/student/groups/1/live-monitor"),
            ("POST", "/student/groups/1/assignments"),
            ("POST", "/student/attempts/1/lock"),
            ("POST", "/student/attempts/1/grade-manual"),
            ("DELETE", "/student/groups/1/members/2"),
            ("GET", "/student/groups/lecturer"),
            ("POST", "/student/groups/1/invite-lecturer"),
            ("GET", "/student/groups/1/export"),
            ("GET", "/exams"),
            ("POST", "/documents/upload"),
        ):
            self.assertFalse(
                cd._is_openapi_allowed_for_role(SimpleNamespace(path=path, method=method), "student"),
                f"Expected student blocked from {method} {path}",
            )

        for method, path in (
            ("GET", "/student/groups/my"),
            ("GET", "/student/groups/1/assignments"),
            ("GET", "/documents"),
        ):
            self.assertTrue(
                cd._is_openapi_allowed_for_role(SimpleNamespace(path=path, method=method), "student"),
                f"Expected student allowed for {method} {path}",
            )

    async def test_read_loop_self_correction_and_terminal_error_abort(self):
        from google.genai import types
        from src.quanta_v3.plan_executor import FlowSessionStore, PlanExecutor
        from src.quanta_v3.planner_recovery import is_recoverable_error_code
        from src.quanta_v3.planner_tool_calling import build_planner_genai_tools, run_planner_phase1_loop
        import tempfile

        self.assertTrue(is_recoverable_error_code("ENTITY_NOT_FOUND"))
        self.assertTrue(is_recoverable_error_code("VARIABLE_BINDING_ERROR"))
        self.assertTrue(is_recoverable_error_code("HTTP_422_UNPROCESSABLE"))
        self.assertFalse(is_recoverable_error_code("FORBIDDEN_ADMIN_SCOPE"))
        self.assertFalse(is_recoverable_error_code("UNAUTHENTICATED"))
        self.assertFalse(is_recoverable_error_code("QUOTA_EXHAUSTED"))
        self.assertFalse(is_recoverable_error_code("MODULE_IN_MAINTENANCE:exam"))
        self.assertFalse(is_recoverable_error_code("STUDY_GROUP_PERMISSION_DENIED"))

        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            executor = PlanExecutor(session_store=FlowSessionStore(sqlite_path=tmp_db.name))
            tools = build_planner_genai_tools(
                domains=["docs_generate"],
                current_screen="upload",
                user_message="Tìm sách Giải tích",
                route_mode="onnx_router_int8",
                predicted_tools=["doc.list", "exam.generate"],
                openapi_bridge=None,
                relevant_openapi=[],
                user_role="lecturer",
            )
            fake_gen = SimpleNamespace(
                api_available=True,
                model="gemini-2.5-flash",
                _build_gemini_contents=lambda msg, h, a: [types.Content(role="user", parts=[types.Part(text=msg)])],
            )
            sig = b"sig_step6_read"

            # 1) Recoverable ENTITY_NOT_FOUND -> retries with adjusted args and succeeds
            seen_contents = []
            turn = {"n": 0}

            def _fake_recover_read(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
                turn["n"] += 1
                seen_contents.append(contents)
                if turn["n"] == 1:
                    p = types.Part.from_function_call(name="doc.list", args={"keyword": "Giải tích nâng cao 2099"})
                    p.thought_signature = sig
                    return SimpleNamespace(
                        candidates=[SimpleNamespace(content=types.Content(role="model", parts=[p]))],
                        usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=10),
                    )
                if turn["n"] == 2:
                    p = types.Part.from_function_call(name="doc.list", args={"keyword": "Giải tích"})
                    return SimpleNamespace(
                        candidates=[SimpleNamespace(content=types.Content(role="model", parts=[p]))],
                        usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=10),
                    )
                p = types.Part.from_function_call(name="__planner_react_readonly__", args={"topic": "Giải tích"})
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=types.Content(role="model", parts=[p]))],
                    usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=10),
                )

            exec_calls = []

            async def _fake_exec_read(name, args, context=None, user_message="", generator=None):
                exec_calls.append(args.get("keyword"))
                if "2099" in str(args.get("keyword") or ""):
                    return {"ok": False, "error": "ENTITY_NOT_FOUND", "hint": "Không thấy sách 2099"}
                return {"ok": True, "id": "doc-gt1", "items": [{"id": "doc-gt1", "title": "Giải tích 1"}]}

            out_evs = []
            with (
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_recover_read),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec_read),
            ):
                async for ev in run_planner_phase1_loop(
                    generator=fake_gen,
                    planner_sys="sys",
                    base_contents=[types.Content(role="user", parts=[types.Part(text="Tìm sách Giải tích")])],
                    planner_tools=tools,
                    executor=executor,
                    snapshot={"currentScreen": "upload", "role": "lecturer"},
                    ctx={"currentScreen": "upload"},
                    message="Tìm sách Giải tích",
                    token_tally={"prompt": 0, "completion": 0},
                    sim_plan_fn=None,
                    executed_plan=[],
                    status_callback=None,
                ):
                    out_evs.append(ev)

            done_rec = next(e for e in out_evs if e.get("type") == "_phase1_done")
            self.assertEqual(done_rec["mode"], "react_readonly")
            self.assertTrue(done_rec["readRes"].ok)
            self.assertEqual(exec_calls, ["Giải tích nâng cao 2099", "Giải tích"])
            self.assertEqual(seen_contents[1][-2].parts[0].thought_signature, sig)
            self.assertEqual(seen_contents[1][-1].parts[0].function_response.response["result"]["errorCode"], "ENTITY_NOT_FOUND")

            # 2) Terminal FORBIDDEN_* does NOT retry (1 LLM call -> immediate read_error)
            term_calls = {"n": 0}

            def _fake_term_llm(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
                term_calls["n"] += 1
                p = types.Part.from_function_call(name="doc.list", args={"keyword": "secret"})
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=types.Content(role="model", parts=[p]))],
                    usage_metadata=SimpleNamespace(prompt_token_count=20, candidates_token_count=5),
                )

            term_evs = []
            with (
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_term_llm),
                mock.patch(
                    "src.quanta_v3.plan_executor.execute_v3_tool",
                    new=mock.AsyncMock(return_value={"ok": False, "error": "FORBIDDEN_ADMIN_SCOPE"}),
                ),
            ):
                async for ev in run_planner_phase1_loop(
                    generator=fake_gen,
                    planner_sys="sys",
                    base_contents=[types.Content(role="user", parts=[types.Part(text="xem secret")])],
                    planner_tools=tools,
                    executor=executor,
                    snapshot={"currentScreen": "upload", "role": "lecturer"},
                    ctx={"currentScreen": "upload"},
                    message="xem secret",
                    token_tally={"prompt": 0, "completion": 0},
                    sim_plan_fn=None,
                    executed_plan=[],
                    status_callback=None,
                ):
                    term_evs.append(ev)

            self.assertEqual(term_calls["n"], 1)
            self.assertEqual(next(e for e in term_evs if e.get("type") == "_phase1_done")["mode"], "read_error")

            # 3) Cap read_error_retry at 2 (max 3 total calls = 1 initial + 2 retries)
            cap_calls = {"n": 0}

            def _fake_cap_llm(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
                cap_calls["n"] += 1
                p = types.Part.from_function_call(name="doc.list", args={"keyword": f"miss-{cap_calls['n']}"})
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=types.Content(role="model", parts=[p]))],
                    usage_metadata=SimpleNamespace(prompt_token_count=20, candidates_token_count=5),
                )

            cap_evs = []
            with (
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_cap_llm),
                mock.patch(
                    "src.quanta_v3.plan_executor.execute_v3_tool",
                    new=mock.AsyncMock(return_value={"ok": False, "error": "ENTITY_NOT_FOUND"}),
                ),
            ):
                async for ev in run_planner_phase1_loop(
                    generator=fake_gen,
                    planner_sys="sys",
                    base_contents=[types.Content(role="user", parts=[types.Part(text="miss")])],
                    planner_tools=tools,
                    executor=executor,
                    snapshot={"currentScreen": "upload", "role": "lecturer"},
                    ctx={"currentScreen": "upload"},
                    message="miss",
                    token_tally={"prompt": 0, "completion": 0},
                    sim_plan_fn=None,
                    executed_plan=[],
                    status_callback=None,
                ):
                    cap_evs.append(ev)

            self.assertEqual(cap_calls["n"], 3)
            self.assertEqual(next(e for e in cap_evs if e.get("type") == "_phase1_done")["mode"], "read_error")
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_pre_mutation_recovery_and_partial_mutation_guard(self):
        from google.genai import types
        from src.quanta_v3.orchestrator import run_quanta_v3_stream
        from src.quanta_v3.plan_executor import FlowSessionStore
        import tempfile

        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name)
            fake_gen = SimpleNamespace(
                api_available=True,
                model="gemini-2.5-flash",
                _build_gemini_contents=lambda msg, h, a: [types.Content(role="user", parts=[types.Part(text=msg)])],
            )

            # 1) Pre-mutation failure (VARIABLE_BINDING_ERROR / ENTITY_NOT_FOUND before any Write) recovers cleanly
            llm_meta = []

            def _fake_recovery_stream(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
                llm_meta.append((tool_mode, kwargs.get("thinking_budget"), kwargs.get("thinking_level")))
                n = len(llm_meta)
                if n == 1:
                    # Emit plan with bad examId -> triggers ENTITY_NOT_FOUND pre-mutation
                    txt = '{"mode":"plan","steps":[{"id":"s1","tool":"exam.export","args":{"examId":"exam-wrong","format":"docx"}}]}'
                    return SimpleNamespace(
                        candidates=[SimpleNamespace(content=types.Content(role="model", parts=[types.Part(text=txt)]))],
                        usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=10),
                    )
                if n == 2:
                    # Recovery Round 1: fix with valid examId directly (zero prior writes)
                    p = types.Part.from_function_call(name="exam.export", args={"examId": "exam-fixed-1", "format": "docx"})
                    return SimpleNamespace(
                        candidates=[SimpleNamespace(content=types.Content(role="model", parts=[p]))],
                        usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=10),
                    )
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=types.Content(role="model", parts=[types.Part(text="Đã xuất đề exam-fixed-1 ra Word ạ.")]))],
                    usage_metadata=SimpleNamespace(prompt_token_count=20, candidates_token_count=10),
                )

            export_calls = []

            async def _fake_export_exec(tool_name, args, context=None, user_message="", generator=None):
                export_calls.append((tool_name, dict(args)))
                if args.get("examId") == "exam-wrong":
                    return {"ok": False, "error": "ENTITY_NOT_FOUND", "hint": "Không tìm thấy đề exam-wrong"}
                return {"ok": True, "id": args.get("examId"), "url": "/api/v1/ai/chat/exports/ok.docx", "action": {"type": "export_docx", "data": {"downloadUrl": "/api/v1/ai/chat/exports/ok.docx"}}}

            rec_events = []
            with (
                mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["review_bank_export"], "route_mode": "semantic_e5"}),
                mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "bank", "examsSummary": {"count": 1, "items": [{"id": "exam-fixed-1"}]}, "quotaSummary": {"exhausted": False}})),
                mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_recovery_stream),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_export_exec),
            ):
                async for ev in run_quanta_v3_stream(fake_gen, "Xuất đề exam-fixed-1 ra Word", history=[], context={"currentScreen": "bank", "userId": "u-rec"}):
                    rec_events.append(ev)

            done_rec = next(e for e in rec_events if e.get("type") == "done")
            self.assertEqual([c[1].get("examId") for c in export_calls], ["exam-wrong", "exam-fixed-1"])
            self.assertTrue(any(a.get("type") == "export_docx" for a in done_rec["actions"]))
            # Recovery planner call forwarded thinking_budget=256 and thinking_level="low"
            self.assertEqual(llm_meta[1], ("ANY", 256, "low"))

            # 2) Partial-mutation guard: s1 (Write) succeeded, s2 failed with ENTITY_NOT_FOUND -> MUST NOT RETRY
            partial_llm_calls = {"n": 0}
            partial_exec_calls = []

            def _fake_partial_llm(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
                partial_llm_calls["n"] += 1
                txt = (
                    '{"mode":"plan","steps":['
                    '{"id":"s1","tool":"forum.managePost","args":{"action":"create","title":"Bài A","content":"Nội dung bài viết hợp lệ dài hơn 10 ký tự"}},'
                    '{"id":"s2","tool":"exam.export","args":{"examId":"missing-exam","format":"docx"}}'
                    ']}'
                )
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=types.Content(role="model", parts=[types.Part(text=txt)]))],
                    usage_metadata=SimpleNamespace(prompt_token_count=40, candidates_token_count=10),
                )

            async def _fake_partial_exec(tool_name, args, context=None, user_message="", generator=None):
                partial_exec_calls.append(tool_name)
                if tool_name == "forum.managePost":
                    return {"ok": True, "id": "post-1"}
                return {"ok": False, "error": "ENTITY_NOT_FOUND", "hint": "Không thấy đề"}

            partial_events = []
            with (
                mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["qgroup_forum"], "route_mode": "semantic_e5"}),
                mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"userId": "u-part", "currentScreen": "forum", "examsSummary": {"count": 1, "items": [{"id": "missing-exam"}]}, "quotaSummary": {"exhausted": False}})),
                mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_partial_llm),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_partial_exec),
            ):
                async for ev in run_quanta_v3_stream(fake_gen, "Đăng bài và xuất đề", history=[], context={"currentScreen": "forum", "userId": "u-part"}):
                    partial_events.append(ev)

            done_part = next(e for e in partial_events if e.get("type") == "done")
            self.assertEqual(partial_llm_calls["n"], 1)
            self.assertEqual(partial_exec_calls, ["forum.managePost", "exam.export"])
            self.assertIn("ENTITY_NOT_FOUND", done_part["telemetry"]["toolErrors"])
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

        # 3) Line-count guard on all 9 guarded quanta_v3 files (< 400 lines)
        q3_dir = REPO_ROOT / "services" / "ai-service" / "src" / "quanta_v3"
        for fname in (
            "orchestrator.py",
            "planner_prompt.py",
            "planner_tool_calling.py",
            "plan_executor.py",
            "plan_healer.py",
            "react_readonly.py",
            "phase3_narrator.py",
            "flow_session_store.py",
            "v3_command_normalizer.py",
        ):
            n_lines = len((q3_dir / fname).read_text(encoding="utf-8").splitlines())
            self.assertLess(n_lines, 400, f"{fname} exceeded 399 lines: {n_lines}")

    async def test_recovery_clarify_handoff_paused_status_guard_and_step_key_parity(self):
        from google.genai import types
        from src.quanta_v3.orchestrator import run_quanta_v3_stream
        from src.quanta_v3.plan_executor import ExecutionResult, FlowSessionStore
        from src.quanta_v3.planner_recovery import _has_succeeded_write_step, should_retry_read_error
        from src.quanta_v3.react_readonly import is_readonly_step
        import tempfile

        # 1) should_retry_read_error blocks paused_confirm / paused_disambiguation even with recoverable errorCode
        for paused_st in ("paused_confirm", "paused_disambiguation", "completed"):
            self.assertFalse(
                should_retry_read_error(
                    ExecutionResult(ok=False, status=paused_st, errorCode="ENTITY_NOT_FOUND"),
                    read_error_retry=0,
                    sim_plan_fn=None,
                    t_start=0.0,
                    time_budget=1e9,
                    turn_deadline=None,
                )
            )

        # 2) _has_succeeded_write_step matches (step_id, tool_name) so reused 's1' IDs don't misclassify args
        seen_args = []

        def _spy_readonly(tname, args, bridge=None):
            seen_args.append((tname, dict(args or {})))
            return is_readonly_step(tname, args, bridge)

        self.assertFalse(
            _has_succeeded_write_step(
                steps_executed=[{"id": "s1", "tool": "doc.list", "ok": True}],
                raw_steps=[{"id": "s1", "tool": "doc.list", "args": {"keyword": "đại số"}}],
                executed_plan=[{"id": "s1", "tool": "forum.managePost", "args": {"action": "create"}}],
                bridge=None,
                is_readonly_fn=_spy_readonly,
            )
        )
        self.assertEqual(seen_args, [("doc.list", {"keyword": "đại số"})])
        self.assertTrue(
            _has_succeeded_write_step(
                steps_executed=[{"id": "s1", "tool": "studyGroup.manage", "ok": True}],
                raw_steps=[{"id": "s1", "tool": "studyGroup.manage", "args": {"action": "assign_exam"}}],
                executed_plan=[{"id": "s1", "tool": "doc.list", "args": {"keyword": "đại số"}}],
                bridge=None,
                is_readonly_fn=is_readonly_step,
            )
        )

        # 3) Pre-mutation failure -> recovery Phase 1 emits __planner_clarify__ -> orchestrator emits v3Path=="clarify" with chips
        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name)
            fake_gen = SimpleNamespace(
                api_available=True,
                model="gemini-2.5-flash",
                _build_gemini_contents=lambda msg, h, a: [types.Content(role="user", parts=[types.Part(text=msg)])],
            )
            turn = {"n": 0}

            def _fake_clarify_recovery_llm(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
                turn["n"] += 1
                if turn["n"] == 1:
                    txt = '{"mode":"plan","steps":[{"id":"s1","tool":"exam.export","args":{"examId":"exam-missing","format":"docx"}}]}'
                    return SimpleNamespace(
                        candidates=[SimpleNamespace(content=types.Content(role="model", parts=[types.Part(text=txt)]))],
                        usage_metadata=SimpleNamespace(prompt_token_count=30, candidates_token_count=10),
                    )
                fc = types.Part.from_function_call(
                    name="__planner_clarify__",
                    args={
                        "question": "Dạ Thầy/Cô muốn xuất đề thi nào ạ?",
                        "options": [
                            {"label": "Đề Giải tích", "replyText": "Xuất đề Giải tích ra Word"},
                            {"label": "Đề Đại số", "replyText": "Xuất đề Đại số ra Word"},
                        ],
                    },
                )
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=types.Content(role="model", parts=[fc]))],
                    usage_metadata=SimpleNamespace(prompt_token_count=30, candidates_token_count=10),
                )

            events = []
            with (
                mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["review_bank_export"], "route_mode": "semantic_e5"}),
                mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"userId": "u-clar", "currentScreen": "bank", "examsSummary": {"count": 1, "items": [{"id": "exam-missing"}]}, "quotaSummary": {"exhausted": False}})),
                mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_clarify_recovery_llm),
                mock.patch(
                    "src.quanta_v3.plan_executor.execute_v3_tool",
                    new=mock.AsyncMock(return_value={"ok": False, "error": "ENTITY_NOT_FOUND", "hint": "Không tìm thấy đề"}),
                ),
            ):
                async for ev in run_quanta_v3_stream(fake_gen, "Xuất đề exam-missing ra Word", history=[], context={"currentScreen": "bank", "userId": "u-clar"}):
                    events.append(ev)

            done_ev = next(e for e in events if e.get("type") == "done")
            self.assertEqual(turn["n"], 2)
            self.assertEqual(done_ev["routing"]["v3Path"], "clarify")
            self.assertIn("muốn xuất đề thi nào", done_ev["reply"])
            self.assertNotIn("chưa thể thực hiện thao tác", done_ev["reply"].lower())
            self.assertTrue(any(a.get("type") == "disambiguation_choices" and len((a.get("data") or {}).get("choices") or []) == 2 for a in done_ev["actions"]))
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_zero_uncovered_openapi_routes_new_subops_and_no_openapi_autoinject(self):
        from google.genai import types
        import tempfile
        from src.quanta_v3.executors import account_exec, docs_exec, exam_exec, social_exec, study_group_exec, support_exec
        from src.quanta_v3.orchestrator import run_quanta_v3_stream
        from src.quanta_v3.plan_executor import FlowSessionStore
        from src.quanta_v3.tools_catalog import READ_TOOL_NAMES, V3_TOOLS, WRITE_TOOL_NAMES

        # 1) Ledger completeness: _collect_unblocked_openapi_routes() == set(), Read(9) & Write(14) disjoint
        self.assertEqual(len(V3_TOOLS), 23)
        self.assertEqual(len(READ_TOOL_NAMES), 9)
        self.assertEqual(len(WRITE_TOOL_NAMES), 14)
        self.assertEqual(READ_TOOL_NAMES & WRITE_TOOL_NAMES, set())

        contracts_dir = str(REPO_ROOT / "tests" / "contracts")
        if contracts_dir not in sys.path:
            sys.path.insert(0, contracts_dir)
        from test_ui_ledger_coverage import _collect_unblocked_openapi_routes

        self.assertEqual(_collect_unblocked_openapi_routes(), set())

        # 2) Representative new Atomic sub-ops across executors
        ctx = {"userId": "u-s7", "userEmail": "gv@uth.edu.vn", "userRole": "lecturer"}
        seen_http = []

        async def _fake_http_status(method, url, headers=None, params=None, json_body=None, timeout=4.0):
            seen_http.append((method, url, dict(params or {}), dict(json_body or {})))
            if "/orders/" in url and url.endswith("/status"):
                return {"ok": True, "status_code": 200, "data": {"order_id": "ord-1", "status": "PENDING"}}
            if "/orders/" in url and url.endswith("/auto-detect"):
                return {"ok": True, "status_code": 200, "data": {"status": "COMPLETED"}}
            if "/faq/articles" in url and not url.endswith("/vote"):
                return {"ok": True, "status_code": 200, "data": [{"id": "art-1", "slug": "omr", "title": "In OMR"}]}
            if "/faq/categories" in url:
                return {"ok": True, "status_code": 200, "data": [{"id": "cat-1", "slug": "omr"}]}
            if url.endswith("/unread-count"):
                return {"ok": True, "status_code": 200, "data": {"unread_count": 3}}
            if url.endswith("/analytics/bloom"):
                return {"ok": True, "status_code": 200, "data": {"summary": {"total": 20}}}
            if "/audit-logs" in url:
                return {"ok": True, "status_code": 200, "data": [{"id": "log-1", "action": "approved"}]}
            if url.endswith("/versions"):
                return {"ok": True, "status_code": 200, "data": {"versions": [{"id": "doc-v1"}]}}
            if url.endswith("/progress"):
                return {"ok": True, "status_code": 200, "data": {"documentId": "doc-1", "progress": 100}}
            if url.endswith("/bookmark"):
                return {"ok": True, "status_code": 200, "data": {"status": "success", "isBookmarked": True}}
            if "/qgroups/preview/" in url:
                return {"ok": True, "status_code": 200, "data": {"group": {"id": "qg-prev", "name": "Toán"}}}
            if "/student/groups/preview/" in url:
                return {"ok": True, "status_code": 200, "data": {"group": {"id": "sg-prev", "name": "Lớp K24"}}}
            return {"ok": True, "status_code": 200, "data": {"id": "ok-1", "status": "RESOLVED"}}

        with (
            mock.patch.object(account_exec, "http_json_with_status", side_effect=_fake_http_status),
            mock.patch.object(account_exec, "resolve_verified_user_profile", return_value={"user_id": "u-s7", "email": "gv@uth.edu.vn"}),
            mock.patch.object(support_exec, "http_json_with_status", side_effect=_fake_http_status),
            mock.patch.object(exam_exec, "http_json_with_status", side_effect=_fake_http_status),
            mock.patch.object(exam_exec, "resolve_verified_user_profile", return_value={"user_id": "u-s7", "email": "gv@uth.edu.vn", "role": "lecturer"}),
            mock.patch.object(docs_exec, "http_json_with_status", side_effect=_fake_http_status),
            mock.patch.object(social_exec, "http_json_with_status", side_effect=_fake_http_status),
            mock.patch.object(social_exec, "fetch_social_list", new=mock.AsyncMock(return_value=[{"id": "post-1", "title": "P1"}])),
            mock.patch.object(study_group_exec, "http_json_with_status", side_effect=_fake_http_status),
            mock.patch.object(study_group_exec, "_resolve_actor", new=mock.AsyncMock(return_value=({}, "u-s7", "gv@uth.edu.vn", "lecturer", {}, {}))),
        ):
            self.assertTrue((await account_exec.exec_billing_read({"action": "order_status", "order_id": "ord-1"}, ctx, ""))["ok"])
            self.assertTrue((await account_exec.exec_billing_read({"action": "faq", "query": "omr"}, ctx, ""))["ok"])
            self.assertEqual((await account_exec.exec_billing_read({"action": "support_unread"}, ctx, ""))["unreadCount"], 3)
            self.assertTrue((await account_exec.exec_payment_manage({"action": "auto_detect", "order_id": "ord-1"}, ctx, ""))["ok"])
            self.assertTrue((await support_exec.exec_support_prepare_ticket({"mode": "reply", "ticket_id": "TK-1", "message": "Đã gửi log"}, ctx, ""))["ok"])
            self.assertTrue((await support_exec.exec_support_prepare_ticket({"mode": "feedback", "ticket_id": "TK-1", "rating": 5, "comment": "Rất tốt"}, ctx, ""))["ok"])
            self.assertTrue((await exam_exec.exec_exam_list({"scope": "bloom"}, ctx, ""))["ok"])
            self.assertTrue((await exam_exec.exec_exam_list({"scope": "audit_logs", "question_id": "q-1"}, ctx, ""))["ok"])
            self.assertTrue((await docs_exec.exec_doc_list({"scope": "versions", "document_id": "doc-1"}, ctx, ""))["ok"])
            self.assertTrue((await docs_exec.exec_doc_list({"scope": "progress", "document_id": "doc-1"}, ctx, ""))["ok"])
            self.assertTrue((await social_exec.exec_forum_manage_post({"operation": "bookmark", "postId": "post-1"}, ctx, ""))["isBookmarked"])
            self.assertEqual((await social_exec.exec_qgroup_find_contacts({"kind": "preview", "code_or_id": "QG123"}, ctx, ""))["id"], "qg-prev")
            self.assertEqual((await study_group_exec.exec_study_group_list({"scope": "preview", "joinCode": "SG123"}, ctx, ""))["id"], "sg-prev")

        self.assertTrue(any("/orders/ord-1/auto-detect" in u for _, u, _, _ in seen_http))
        self.assertTrue(any("/tickets/TK-1/feedback" in u for _, u, _, _ in seen_http))
        self.assertTrue(any("/qgroups/preview/QG123" in u for _, u, _, _ in seen_http))

        # 3) Normal Phase 1 turns do NOT call select_relevant_tools or inject api.* OpenAPI tools
        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name)
            fake_gen = SimpleNamespace(
                api_available=True,
                model="gemini-2.5-flash",
                _build_gemini_contents=lambda msg, h, a: [types.Content(role="user", parts=[types.Part(text=msg)])],
            )
            seen_tool_names = []

            def _fake_llm_no_oa(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
                if tools:
                    seen_tool_names.append([d.name for d in tools[0].function_declarations])
                p = types.Part.from_function_call(name="__planner_react_readonly__", args={"topic": "faq"})
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=types.Content(role="model", parts=[p]))],
                    usage_metadata=SimpleNamespace(prompt_token_count=20, candidates_token_count=5),
                )

            select_spy = mock.AsyncMock(return_value=[])
            fake_bridge = SimpleNamespace(
                select_relevant_tools=select_spy,
                to_genai_declarations=lambda specs=None: [],
                get_tool_spec=lambda n: None,
            )
            with (
                mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                mock.patch("src.quanta_v3.orchestrator.get_openapi_bridge", return_value=fake_bridge),
                mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["billing_support"], "route_mode": "semantic_e5"}),
                mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"userId": "u-s7", "currentScreen": "support", "quotaSummary": {"exhausted": False}})),
                mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_llm_no_oa),
                mock.patch("src.quanta_v3.react_readonly._generate_step_with_fallback", side_effect=lambda *a, **k: SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role="model", parts=[types.Part(text="Dạ xong ạ.")]))], usage_metadata=None)),
            ):
                async for _ in run_quanta_v3_stream(fake_gen, "Kiểm tra FAQ hỗ trợ", history=[], context={"currentScreen": "support", "userId": "u-s7"}):
                    pass

            self.assertEqual(select_spy.await_count, 0)
            self.assertTrue(seen_tool_names)
            self.assertFalse(any(n.startswith("api.") for n in seen_tool_names[0]))
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_phase3_narrator_preserves_extra_data_and_support_mode_guard(self):
        import json
        from google.genai import types
        from src.quanta_v3.phase3_narrator import _build_fast_phase3_reply, _render_phase3_reply
        from src.quanta_v3.plan_executor import ExecutionResult

        p3_lines = len((REPO_ROOT / "services" / "ai-service" / "src" / "quanta_v3" / "phase3_narrator.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(p3_lines, 400)

        captured_payloads = []

        def _fake_narrator_llm(generator, sys_inst, contents, tools=None, tool_mode=None, token_tally=None, **kwargs):
            captured_payloads.append(json.loads(contents[0].parts[0].text))
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=types.Content(role="model", parts=[types.Part(text="Dạ có 3 phản hồi chưa đọc ạ.")]))],
                usage_metadata=SimpleNamespace(prompt_token_count=20, candidates_token_count=10),
            )

        exec_unread = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[
                {"id": "s1", "tool": "billing.read", "ok": True},
                {"id": "s2", "tool": "support.prepareTicket", "ok": True},
                {"id": "s3", "tool": "support.prepareTicket", "ok": True},
                {"id": "s4", "tool": "doc.list", "ok": True},
            ],
            stepOutputs={
                "s1": {"ok": True, "id": "", "items": [], "unreadCount": 3, "unread_count": 3},
                "s2": {"ok": True, "id": "TK-1", "items": [], "ticketId": "TK-1", "reply": {"id": "msg-1", "message_body": "Đã nhận"}},
                "s3": {"ok": True, "id": "TK-1", "items": [], "feedback": {"rating_stars": 5}, "helpful_count": 7, "quick_tip": "Chọn A4"},
                "s4": {"ok": True, "id": "", "items": [], "stats": {"textbooksIndexed": 4, "totalShared": 2}},
            },
        )
        with mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_narrator_llm):
            reply = await _render_phase3_reply(SimpleNamespace(), "Kiểm tra ticket", exec_unread, {"prompt": 0, "completion": 0})

        self.assertIn("3 phản hồi", reply)
        steps_p = captured_payloads[0]["steps"]
        self.assertEqual(steps_p[0]["data"]["unreadCount"], 3)
        self.assertEqual(steps_p[1]["data"]["reply"]["message_body"], "Đã nhận")
        self.assertEqual(steps_p[2]["data"]["feedback"]["rating_stars"], 5)
        self.assertEqual(steps_p[2]["data"]["helpful_count"], 7)
        self.assertEqual(steps_p[2]["data"]["quick_tip"], "Chọn A4")
        self.assertEqual(steps_p[3]["data"]["stats"]["textbooksIndexed"], 4)

        # Fast-template guard: support.prepareTicket with mode='reply' must NOT claim "đã soạn sẵn Thẻ Phiếu Hỗ Trợ"
        exec_non_prep = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "support.prepareTicket", "ok": True}],
            stepOutputs={"s1": {"ok": True, "id": "TK-1"}},
            v3Commands=[{"commandId": "support.prepareTicket", "params": {"mode": "reply", "ticket_id": "TK-1"}}],
        )
        fast_txt = _build_fast_phase3_reply(exec_non_prep)
        self.assertNotIn("soạn sẵn thẻ phiếu hỗ trợ", fast_txt.lower())

    async def test_capability_registry_parity_and_confirm_policies(self):
        from src.quanta_v3.capability_registry import CAPABILITY_SPECS, detect_confirm_from_registry, validate_registry_parity
        from src.quanta_v3.plan_healer import _detect_confirmation_requirement

        parity = validate_registry_parity()
        self.assertTrue(parity["ok"], msg=str(parity))
        self.assertEqual(parity["count"], 23)
        self.assertEqual(CAPABILITY_SPECS["exam.generate"].allowedRoles, ("lecturer", "admin"))
        self.assertEqual(CAPABILITY_SPECS["studyGroup.manage"].allowedRoles, ("lecturer", "student", "admin"))
        self.assertEqual(CAPABILITY_SPECS["forum.managePost"].moduleFlag, "forum_enabled")

        for tool_name, args, exp_danger in (
            ("doc.manage", {"action": "delete", "documentId": "tb-1"}, "danger"),
            ("forum.managePost", {"operation": "delete", "postId": "p-1"}, "danger"),
            ("qgroup.sendMessage", {"scope": "all", "message": "Hi"}, "danger"),
            ("payment.manage", {"action": "create_order", "plan_code": "PRO"}, "payment"),
            ("support.prepareTicket", {"mode": "prepare", "autoSubmit": True, "title": "Lỗi"}, "danger"),
            ("account.manage", {"action": "revoke_sessions"}, "danger"),
        ):
            c1 = detect_confirm_from_registry(tool_name, args)
            c2 = _detect_confirmation_requirement(tool_name, args)
            self.assertIsNotNone(c1)
            self.assertEqual(c1, c2)
            self.assertEqual(c1["dangerLevel"], exp_danger)
        self.assertIsNone(detect_confirm_from_registry("forum.managePost", {"operation": "create", "content": "ok"}))

        ph_lines = len((REPO_ROOT / "services" / "ai-service" / "src" / "quanta_v3" / "plan_healer.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(ph_lines, 400)

    async def test_qgroup_send_message_backend_single_and_broadcast_and_offline_fallback(self):
        from src.quanta_v3.executors.social_exec import exec_qgroup_send_message

        sample_groups = [
            {"id": "qg-1", "name": "Nhóm CNTT", "ownerEmail": "gv@uth.edu.vn", "members": ["gv@uth.edu.vn", "a@uth.edu.vn"]},
            {"id": "dm-2", "isDirect": True, "ownerEmail": "gv@uth.edu.vn", "directPartnerEmail": "b@uth.edu.vn", "directPartnerName": "Thầy B"},
        ]
        ctx = {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "userName": "TS. GV", "userRole": "lecturer"}
        posted = []

        async def _fake_post(method, url, headers=None, json_body=None, params=None, timeout=5.0):
            posted.append((method, url, json_body))
            return {"ok": True, "status_code": 200, "data": {"status": "success", "message": {**(json_body or {}), "groupId": "qg-1"}}}

        with (
            mock.patch("src.quanta_v3.executors.social_exec._check_qgroup_maintenance", new=mock.AsyncMock(return_value=False)),
            mock.patch("src.quanta_v3.executors.social_exec.resolve_verified_user_profile", return_value={"id": "u-1", "email": "gv@uth.edu.vn", "name": "TS. GV", "role": "lecturer"}),
            mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=sample_groups)),
            mock.patch("src.quanta_v3.executors.social_exec.http_json_with_status", side_effect=_fake_post),
        ):
            r_single = await exec_qgroup_send_message({"targetName": "Nhóm CNTT", "message": "Chiều nay họp nhé"}, ctx, "nhắn nhóm CNTT")
            self.assertTrue(r_single["ok"])
            self.assertIs(r_single["v3_command"]["params"]["alreadyExecutedByBackend"], True)
            self.assertEqual(r_single["v3_command"]["deltaPayload"]["newMessage"]["text"], "Chiều nay họp nhé")
            self.assertEqual(r_single["action"]["data"]["actionType"], "v3_command")

            r_bc = await exec_qgroup_send_message({"scope": "all", "message": "Chúc mừng năm mới"}, ctx, "nhắn tất cả")
            self.assertTrue(r_bc["ok"])
            self.assertIs(r_bc["v3_command"]["params"]["alreadyExecutedByBackend"], True)
            self.assertEqual(r_bc["v3_command"]["deltaPayload"]["recipientCount"], 2)
            self.assertEqual(len(posted), 3)

        # Offline fallback when document-service unreachable
        with (
            mock.patch("src.quanta_v3.executors.social_exec._check_qgroup_maintenance", new=mock.AsyncMock(return_value=False)),
            mock.patch("src.quanta_v3.executors.social_exec.resolve_verified_user_profile", return_value={"id": "u-1", "email": "gv@uth.edu.vn", "role": "lecturer"}),
            mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=sample_groups)),
            mock.patch("src.quanta_v3.executors.social_exec.http_json_with_status", new=mock.AsyncMock(return_value={"ok": False, "status_code": 0, "error": "SERVICE_UNAVAILABLE:document"})),
        ):
            r_off = await exec_qgroup_send_message({"targetId": "qg-1", "message": "Offline test"}, ctx, "nhắn")
            self.assertTrue(r_off["ok"])
            self.assertEqual(r_off["action"]["data"]["actionType"], "send_qgroup_message")
            self.assertFalse(bool(r_off["v3_command"]["params"].get("alreadyExecutedByBackend")))

    async def test_forum_manage_post_backend_meta_draft_safety_and_bookmark_sse(self):
        from src.quanta_v3.executors.social_exec import exec_forum_manage_post
        from src.quanta_v3.executors.social_helpers import parse_forum_meta_content

        ctx = {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "userName": "TS. GV", "userRole": "lecturer"}
        existing_post = {
            "id": "post-101",
            "authorEmail": "gv@uth.edu.vn",
            "title": "Đề mẫu",
            "content": '<!--FORUM_META:{"title":"Đề mẫu","category":"exam","tags":["Toan"],"linkUrl":"https://uth.edu.vn"}-->\nNội dung cũ',
            "comments": [{"id": "c-1", "authorEmail": "gv@uth.edu.vn", "content": "Bình luận cũ"}],
        }
        calls = []

        async def _fake_forum_http(method, url, headers=None, json_body=None, params=None, timeout=5.0):
            calls.append((method, url, headers, json_body))
            if method == "POST" and url.endswith("/forum/posts"):
                return {"ok": True, "status_code": 200, "data": {"status": "success", "post": json_body}}
            if method == "PUT":
                return {"ok": True, "status_code": 200, "data": {"status": "success", "post": {**existing_post, **(json_body or {})}}}
            return {"ok": True, "status_code": 200, "data": {"status": "success"}}

        with (
            mock.patch("src.quanta_v3.executors.social_exec.get_system_feature_flags", return_value={"forum_enabled": True}),
            mock.patch("src.quanta_v3.executors.social_exec.resolve_verified_user_profile", return_value={"id": "u-1", "email": "gv@uth.edu.vn", "name": "TS. GV", "role": "lecturer"}),
            mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=[existing_post])),
            mock.patch("src.quanta_v3.executors.social_exec.http_json_with_status", side_effect=_fake_forum_http),
        ):
            # 1) draftOnly / autoSubmit=False MUST NOT mutate backend
            r_draft = await exec_forum_manage_post({"operation": "create", "title": "Nháp", "content": "Nội dung nháp", "autoSubmit": False}, ctx, "soạn nháp")
            self.assertTrue(r_draft["ok"])
            self.assertEqual(len(calls), 0)
            self.assertFalse(bool(r_draft["v3_command"]["params"].get("alreadyExecutedByBackend")))

            # 2) create executes on BE with FORUM_META & minimal [navigate, sync_spotlight] visualSteps (no open_modal/type/fake_click)
            r_create = await exec_forum_manage_post({"operation": "create", "title": "Bài mới", "content": "Thân bài", "category": "textbook", "tags": ["AI"]}, ctx, "đăng bài")
            self.assertTrue(r_create["ok"])
            self.assertIs(r_create["v3_command"]["params"]["alreadyExecutedByBackend"], True)
            c_kinds = [s.get("kind") for s in (r_create["v3_command"].get("visualSteps") or [])]
            self.assertEqual(c_kinds, ["navigate", "sync_spotlight"])
            c_meta, c_body = parse_forum_meta_content(calls[-1][3]["content"])
            self.assertEqual(c_meta["category"], "textbook")
            self.assertEqual(c_meta["tags"], ["AI"])
            self.assertEqual(c_body, "Thân bài")

            # 3) edit(mode="append") preserves existing FORUM_META & appends body with minimal visualSteps
            r_edit = await exec_forum_manage_post({"operation": "edit", "postId": "post-101", "content": "Bổ sung mới", "mode": "append"}, ctx, "sửa bài")
            self.assertTrue(r_edit["ok"])
            self.assertIs(r_edit["v3_command"]["params"]["alreadyExecutedByBackend"], True)
            e_kinds = [s.get("kind") for s in (r_edit["v3_command"].get("visualSteps") or [])]
            self.assertEqual(e_kinds, ["navigate", "sync_spotlight"])
            e_meta, e_body = parse_forum_meta_content(calls[-1][3]["content"])
            self.assertEqual(e_meta["category"], "exam")
            self.assertEqual(e_meta["linkUrl"], "https://uth.edu.vn")
            self.assertIn("Nội dung cũ", e_body)
            self.assertIn("Bổ sung mới", e_body)

            # 4) delete & delete_comment execute on BE with non-empty X-User-Id
            r_del = await exec_forum_manage_post({"operation": "delete", "postId": "post-101"}, ctx, "xóa bài")
            self.assertTrue(r_del["ok"])
            self.assertIs(r_del["v3_command"]["params"]["alreadyExecutedByBackend"], True)
            self.assertEqual(calls[-1][2].get("X-User-Id"), "u-1")

        # 5) document-service forum.py bookmark broadcasts post_updated SSE
        forum_src = "\n".join(
            p.read_text(encoding="utf-8")
            for p in sorted((REPO_ROOT / "services" / "document-service" / "src" / "routers").glob("forum*.py"))
        )
        bm_block = forum_src.split("def toggle_forum_post_bookmark", 1)[1].split("@router.post", 1)[0]
        self.assertIn('_broadcast_forum_event("post_updated"', bm_block)

    async def test_wp1_working_memory_and_clean_clarify_resume(self):
        import tempfile
        from src.quanta_v3.plan_executor import ExecutionResult
        from src.quanta_v3.plan_healer import _auto_heal_missing_lookup_steps
        from src.quanta_v3.planner_recovery import (
            format_turn_tool_trace,
            make_step_trace_entry,
            restore_clarify_resume_state,
            seed_seen_calls_from_prior,
        )
        from src.quanta_v3.working_memory import (
            WorkingMemoryStore,
            extract_memory_updates_from_react,
            format_working_memory_for_prompt,
        )
        from src.quanta_observatory import evaluate_quanta_turn

        tmp_db = tempfile.NamedTemporaryFile(suffix="_wm.db", delete=False)
        tmp_db.close()
        try:
            store = WorkingMemoryStore(sqlite_path=tmp_db.name)
            seen_calls = [(("doc.readPages", '{"document_id": "tb-034"}'), {"ok": True, "id": "tb-034", "document_name": "Đường lối.pdf", "chapters": [{"title": "Chương 1: Sự ra đời của Đảng"}]})]
            patch = extract_memory_updates_from_react(seen_calls)
            store.update("u-wm", patch)
            wm = store.get("u-wm")
            self.assertEqual(wm["lastDoc"]["id"], "tb-034")
            self.assertEqual(wm["lastDoc"]["name"], "Đường lối.pdf")
            compact = format_working_memory_for_prompt(wm)
            self.assertEqual(compact["lastDoc"]["id"], "tb-034")

            # Stale localStorage activeBookId=tb-079 on dashboard MUST yield to workingMemory.lastDoc=tb-034
            snap = {
                "currentScreen": "dashboard",
                "activeBookId": "tb-079",
                "activeBookName": "HH2-1.pdf",
                "workingMemory": wm,
                "documentsSummary": {"count": 2, "items": [{"id": "tb-079", "name": "HH2-1.pdf"}, {"id": "tb-034", "name": "Đường lối.pdf"}]},
            }
            healed = _auto_heal_missing_lookup_steps(
                [{"id": "s1", "tool": "exam.generate", "args": {"questionCount": 10, "chapterTitle": "Chương 1: Sự ra đời của Đảng"}}],
                {},
                "tạo 1 đề dựa trên nội dung vừa tóm tắt",
                snapshot=snap,
            )
            self.assertEqual(healed[0]["args"]["bookId"], "tb-034")

            # MT-02 regression: generic doc.list(keyword="") + exam.generate(bookId="$s1.items[0].id") MUST bind workingMemory.lastDoc directly
            healed_mt02 = _auto_heal_missing_lookup_steps(
                [
                    {"id": "s1", "tool": "doc.list", "args": {"keyword": ""}},
                    {"id": "s2", "tool": "exam.generate", "args": {"bookId": "$s1.items[0].id", "questionCount": 5}},
                ],
                {},
                "tạo 5 câu trắc nghiệm từ sách vừa tóm tắt",
                snapshot={**snap, "activeBookId": "", "activeBookName": ""},
            )
            self.assertEqual([s["tool"] for s in healed_mt02], ["exam.generate"])
            self.assertEqual(healed_mt02[0]["args"]["bookId"], "tb-034")
            self.assertEqual(healed_mt02[0]["args"]["bookName"], "Đường lối.pdf")

            # Explicit keyword doc.list MUST NOT be overwritten by workingMemory.lastDoc
            healed_explicit = _auto_heal_missing_lookup_steps(
                [
                    {"id": "s1", "tool": "doc.list", "args": {"keyword": "Giải tích"}},
                    {"id": "s2", "tool": "exam.generate", "args": {"bookId": "$s1.items[0].id", "questionCount": 5}},
                ],
                {},
                "tạo 5 câu môn Giải tích",
                snapshot={**snap, "activeBookId": "", "activeBookName": ""},
            )
            self.assertEqual([s["tool"] for s in healed_explicit], ["doc.list", "exam.generate"])
            self.assertEqual(healed_explicit[1]["args"]["bookId"], "$s1.items[0].id")

            # Clean clarify_resume: seed seen_calls + exclude fromPriorTurn steps from trace
            st1 = make_step_trace_entry("s1", "exam.list", {"limit": 10}, {"ok": True})
            paused = {
                "sessionId": "cl-1",
                "originalQuery": "liệt kê đề rồi gửi nhóm",
                "stepsExecuted": [st1],
                "stepOutputs": {"s1": {"ok": True, "items": []}},
            }
            resumed = restore_clarify_resume_state(paused, {"label": "qg-1", "raw": {"replyText": "Gửi qg-1"}}, "qg-1", {})
            prior = resumed["priorReadRes"]
            self.assertTrue(prior.stepsExecuted[0].get("fromPriorTurn"))
            self.assertIn(("exam.list", st1["argsSig"]), seed_seen_calls_from_prior(prior))
            st2 = make_step_trace_entry("s2", "qgroup.sendMessage", {"targetId": "qg-1"}, {"ok": True})
            turn_trace = format_turn_tool_trace(prior.stepsExecuted + [st2])
            self.assertEqual([t["name"] for t in turn_trace], ["qgroup.sendMessage"])

            # Observatory: ui_whitelist_sanitized alone keeps PASS verdict
            ev_wl = evaluate_quanta_turn("tìm sách", "Dạ có sách ạ.", telemetry={"calledTools": [{"name": "doc.list", "ok": True, "argsSig": '{"keyword":"a"}'}], "verifierFlags": ["ui_whitelist_sanitized"]})
            self.assertEqual(ev_wl["verdict"], "PASS")
            ev_real = evaluate_quanta_turn("tìm sách", "Dạ có sách ạ.", telemetry={"calledTools": [{"name": "doc.list", "ok": True}], "verifierFlags": ["verifier_sanitized"]})
            self.assertEqual(ev_real["verdict"], "SUSPECT")
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_wp2_exam_export_truthfulness_and_forum_created_at_ms(self):
        from src.quanta_v3.executors import exam_exec
        from src.quanta_v3.state_snapshot import check_plan_preconditions
        from shared.db_compat import _social_table_config

        # 1) forum.managePost bookmark allowed in check_plan_preconditions
        pre_bm = check_plan_preconditions(
            [{"id": "s1", "tool": "forum.managePost", "args": {"operation": "bookmark", "postId": "fp-1"}}],
            {"userId": "u1", "userEmail": "gv@uth.edu.vn"},
        )
        self.assertTrue(pre_bm["ok"], pre_bm)

        # 2) viaUi=True with ONLY pending unapproved ws_qs and step4QuestionsCount=0 MUST fail NO_QUESTIONS_TO_EXPORT
        with (
            mock.patch.object(exam_exec, "resolve_verified_user_profile", return_value={"user_id": "u-e", "email": "e@uth.edu.vn", "role": "lecturer"}),
            mock.patch.object(
                exam_exec,
                "load_workspace_and_chat_questions_async",
                new=mock.AsyncMock(return_value={"exam_db_qs": [], "ws_qs": [{"id": "q1", "status": "pending", "question": "Q?"}], "ws_meta": {}, "chat_qs": [{"question": "Old chat?"}]}),
            ),
        ):
            r_pend = await exam_exec.exec_exam_export(
                {"format": "docx", "viaUi": True},
                {"userId": "u-e", "userEmail": "e@uth.edu.vn", "step3QuestionsCount": 1, "step4QuestionsCount": 0},
                "xuất word",
            )
            self.assertFalse(r_pend["ok"])
            self.assertEqual(r_pend["error"], "NO_QUESTIONS_TO_EXPORT")

            # 3) viaUi=False MUST NOT fall back to chat_qs when exam_db_qs and ws_qs are empty
            with mock.patch.object(
                exam_exec,
                "load_workspace_and_chat_questions_async",
                new=mock.AsyncMock(return_value={"exam_db_qs": [], "ws_qs": [], "ws_meta": {}, "chat_qs": [{"question": "Scraped chat Q?", "options": ["A. 1", "B. 2"], "correctAnswerId": "A"}]}),
            ):
                r_no_chat = await exam_exec.exec_exam_export(
                    {"format": "docx", "viaUi": False},
                    {"userId": "u-e", "userEmail": "e@uth.edu.vn"},
                    "xuất word",
                )
                self.assertFalse(r_no_chat["ok"])
                self.assertEqual(r_no_chat["error"], "NO_QUESTIONS_TO_EXPORT")

        # 4) shared/db_compat.py forum_posts mapper derives created_at_ms > 0 from createdAt ISO or post id
        cfg = _social_table_config("forum_posts.json")
        self.assertIsNotNone(cfg)
        mapper = cfg[2]
        row_iso = mapper({"id": "post-abc", "authorEmail": "a@b.c", "createdAt": "2026-12-23T09:53:50.114962Z"})
        self.assertGreater(row_iso[3], 1_700_000_000_000)
        row_id = mapper({"id": "post-1798019630033", "authorEmail": "a@b.c"})
        self.assertEqual(row_id[3], 1798019630033)

    def test_record_gemini_error_cooldown_rpm_vs_daily_429(self):
        from src.quanta_v3 import shared_runtime_store as srs

        recorded = []

        def _fake_set(model, key_fp, ttl_seconds, reason="rate_limit"):
            recorded.append((model, key_fp, ttl_seconds, reason))
            return ttl_seconds

        with mock.patch.object(srs, "set_model_cooldown", side_effect=_fake_set):
            rpm_err = RuntimeError(
                "429 RESOURCE_EXHAUSTED: Quota exceeded for metric "
                "generativelanguage.googleapis.com/generate_content_free_tier_requests, "
                "limit: 5, quotaId: GenerateRequestsPerMinutePerProjectPerModel-FreeTier"
            )
            self.assertEqual(srs.record_gemini_error_cooldown("gemini-3-flash-preview", "fp1", rpm_err), "rate_limit")

            daily_err = RuntimeError(
                "429 RESOURCE_EXHAUSTED: Quota exceeded for metric "
                "generativelanguage.googleapis.com/generate_content_free_tier_requests, "
                "limit: 20, quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier"
            )
            self.assertEqual(srs.record_gemini_error_cooldown("gemini-3-flash-preview", "fp2", daily_err), "rate_limit")

        self.assertEqual(recorded[0], ("gemini-3-flash-preview", "fp1", 45.0, "rate_limit"))
        self.assertEqual(recorded[1], ("gemini-3-flash-preview", "fp2", 600.0, "rate_limit"))


if __name__ == "__main__":
    unittest.main()
