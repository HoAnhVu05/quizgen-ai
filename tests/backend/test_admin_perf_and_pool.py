# -*- coding: utf-8 -*-
"""Unit tests for KT-4C Admin perf, caching, and PostgreSQL connection pool hygiene."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from shared.db_compat import PgCompatConnection  # noqa: E402


def _load_admin_pkg():
    admin_root = REPO_ROOT / "services" / "admin-service"
    pkg_name = "admin_svc_kt4c_test"
    if pkg_name not in sys.modules:
        pkg_spec = importlib.util.spec_from_file_location(
            pkg_name,
            admin_root / "src" / "__init__.py",
            submodule_search_locations=[str(admin_root / "src")],
        )
        pkg_mod = importlib.util.module_from_spec(pkg_spec)
        sys.modules[pkg_name] = pkg_mod
        pkg_spec.loader.exec_module(pkg_mod)
    return pkg_name


class TestPgCompatConnectionExit(unittest.TestCase):
    def test_exit_commits_and_closes_on_success(self) -> None:
        raw = MagicMock()
        conn = PgCompatConnection(raw)
        with conn:
            pass
        raw.commit.assert_called_once()
        raw.rollback.assert_not_called()
        raw.close.assert_called_once()

    def test_exit_rolls_back_and_closes_on_error(self) -> None:
        raw = MagicMock()
        conn = PgCompatConnection(raw)
        with self.assertRaises(RuntimeError):
            with conn:
                raise RuntimeError("boom")
        raw.rollback.assert_called_once()
        raw.commit.assert_not_called()
        raw.close.assert_called_once()


class TestAdminPerfAndCaching(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        pkg = _load_admin_pkg()
        cls.monitoring = importlib.import_module(f"{pkg}.routers.monitoring_audit")
        cls.analytics = importlib.import_module(f"{pkg}.routers.analytics_power")
        cls.tokens = importlib.import_module(f"{pkg}.routers.token_management")
        cls.shared = importlib.import_module(f"{pkg}.shared")

    def test_monitor_services_parallel_and_5s_cache_with_force(self) -> None:
        self.monitoring._HEALTH_CACHE["ts"] = 0.0
        self.monitoring._HEALTH_CACHE["payload"] = None
        call_count = 0

        async def _fake_get(_url: str):
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.08)
            resp = MagicMock()
            resp.status_code = 200
            return resp

        fake_client = MagicMock()
        fake_client.__aenter__ = lambda _self=None: asyncio.sleep(0, result=fake_client)
        fake_client.__aexit__ = lambda *_a: asyncio.sleep(0, result=False)
        fake_client.get = _fake_get

        with patch.object(self.monitoring.httpx, "AsyncClient", return_value=fake_client), \
             patch.object(self.monitoring, "_check_self_db_sync", return_value=(True, 1.2)):
            t0 = time.perf_counter()
            res1 = asyncio.run(self.monitoring.monitor_services(force=False))
            elapsed = time.perf_counter() - t0
            self.assertEqual(res1["totalServices"], 10)
            self.assertEqual(res1["onlineCount"], 10)
            # 9 remote services x 80ms in parallel must finish well under sequential 720ms
            self.assertLess(elapsed, 0.45, f"Expected parallel ping, took {elapsed:.3f}s")
            first_calls = call_count
            self.assertEqual(first_calls, 9)

            # Cached hit within 5s
            res2 = asyncio.run(self.monitoring.monitor_services(force=False))
            self.assertEqual(res2["onlineCount"], 10)
            self.assertEqual(call_count, first_calls)

            # force=True bypasses cache
            res3 = asyncio.run(self.monitoring.monitor_services(force=True))
            self.assertEqual(res3["onlineCount"], 10)
            self.assertEqual(call_count, first_calls + 9)

    def test_token_overview_uses_single_ai_conn_lifecycle(self) -> None:
        state = {"closed": False, "execs": 0}

        class _SingleLifeConn:
            def __enter__(self):
                if state["closed"]:
                    raise RuntimeError("InterfaceError: connection already closed")
                return self

            def __exit__(self, *_a):
                state["closed"] = True
                return False

            def execute(self, _sql: str, _params=None):
                if state["closed"]:
                    raise RuntimeError("InterfaceError: connection already closed")
                state["execs"] += 1
                cur = MagicMock()
                cur.fetchall.return_value = []
                return cur

        fake_sqlite = MagicMock()
        fake_sqlite.__enter__.return_value.execute.return_value.fetchall.return_value = []
        fake_sqlite.__exit__.return_value = False

        with patch.object(self.tokens, "_load_tier_policies", return_value={"FREE": 100000}), \
             patch.object(self.tokens, "_load_plans_map", return_value={}), \
             patch.object(self.tokens, "_load_active_subscriptions_map", return_value={}), \
             patch.object(self.tokens, "_load_rag_usage_map", return_value={}), \
             patch.object(self.tokens, "_load_ai_usage_map", return_value={}), \
             patch.object(self.tokens, "_load_overrides_map", return_value={}), \
             patch.object(self.tokens, "get_auth_connection", return_value=fake_sqlite), \
             patch.object(self.tokens, "get_ai_connection", return_value=_SingleLifeConn()), \
             patch.object(self.tokens, "get_rag_connection", return_value=None), \
             patch.object(self.tokens, "_get_admin_sqlite", return_value=fake_sqlite):
            res = self.tokens.get_system_token_overview(db=MagicMock())
        self.assertIn("summary", res)
        self.assertEqual(state["execs"], 2)
        self.assertTrue(state["closed"])

    def test_dashboard_charts_30s_cache(self) -> None:
        self.shared.clear_analytics_cache()
        fake_auth = MagicMock()
        fake_auth.__enter__.return_value.execute.return_value.fetchall.return_value = []
        fake_auth.__exit__.return_value = False
        auth_calls = 0

        def _get_auth():
            nonlocal auth_calls
            auth_calls += 1
            return fake_auth

        sentinel = {"status": "success", "cached_check": True}
        with patch.object(self.analytics, "_load_active_subscriptions_map", return_value={}), \
             patch.object(self.analytics, "get_auth_connection", side_effect=_get_auth), \
             patch.object(self.analytics, "collect_docs_and_exams", return_value={}), \
             patch.object(self.analytics, "collect_ops_and_community", return_value={}), \
             patch.object(self.analytics, "assemble_dashboard_charts_response", return_value=sentinel):
            out1 = self.analytics.get_dashboard_charts(time_range="7d", department="all", heat_year=2026, heat_month=12, db=MagicMock())
            out2 = self.analytics.get_dashboard_charts(time_range="7d", department="all", heat_year=2026, heat_month=12, db=MagicMock())
        self.assertEqual(out1, sentinel)
        self.assertEqual(out2, sentinel)
        self.assertEqual(auth_calls, 1)


if __name__ == "__main__":
    unittest.main()
