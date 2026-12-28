# -*- coding: utf-8 -*-
"""Regression guards for [SCRUM-283] P0 production hotfix:
1. All 10 app services in docker-compose.yml & docker-compose.prod.yml declare SECRET_KEY & INTERNAL_GATEWAY_SECRET.
2. Same-second POST /refresh rotation issues distinct JWT jti claims and never self-blacklists the new refresh token.
"""

from __future__ import annotations

import hashlib
import importlib
import os
import shutil
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import yaml
from fastapi.testclient import TestClient
from jose import jwt

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICES_DIR = REPO_ROOT / "services"
TEST_SECRET = "kt3a-p0-parity-test-secret-2026"
APP_SERVICES = (
    "api-gateway",
    "auth-service",
    "document-service",
    "rag-service",
    "ai-service",
    "exam-service",
    "admin-service",
    "payment-service",
    "support-service",
    "student-service",
)


def _extract_env_map(svc_cfg: dict) -> dict[str, str]:
    env = svc_cfg.get("environment") or {}
    if isinstance(env, dict):
        return {str(k): str(v) for k, v in env.items()}
    out: dict[str, str] = {}
    for item in env:
        if isinstance(item, str) and "=" in item:
            k, v = item.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _load_pkg(pkg_name: str, service_dir: Path, entry_submod: str = "main"):
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(service_dir / "src")]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    return importlib.import_module(f"{pkg_name}.{entry_submod}")


def _cleanup_pkg(pkg_name: str) -> None:
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)


class _FrozenDateTime(datetime):
    @classmethod
    def now(cls, tz=None):
        fixed = datetime.fromtimestamp(1800000000, tz=timezone.utc)
        return fixed if tz is not None else fixed.replace(tzinfo=None)


class TestProdAuthAndComposeParity(unittest.TestCase):
    def test_all_ten_services_declare_secret_key_and_internal_gateway_secret(self):
        base_compose = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
        prod_compose = yaml.safe_load((REPO_ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))

        for fname, data in (("docker-compose.yml", base_compose), ("docker-compose.prod.yml", prod_compose)):
            services = data.get("services") or {}
            for svc in APP_SERVICES:
                self.assertIn(svc, services, f"{svc} missing from {fname}")
                env_map = _extract_env_map(services[svc])
                self.assertIn("SECRET_KEY", env_map, f"{svc} missing SECRET_KEY in {fname}")
                self.assertIn(
                    "INTERNAL_GATEWAY_SECRET",
                    env_map,
                    f"{svc} missing INTERNAL_GATEWAY_SECRET in {fname}",
                )
                if fname == "docker-compose.prod.yml":
                    self.assertIn(":?", env_map["SECRET_KEY"], f"{svc} SECRET_KEY must fail-fast in prod compose")
                    self.assertIn(
                        ":?",
                        env_map["INTERNAL_GATEWAY_SECRET"],
                        f"{svc} INTERNAL_GATEWAY_SECRET must fail-fast in prod compose",
                    )

        pay_prod_env = _extract_env_map(prod_compose["services"]["payment-service"])
        self.assertEqual(pay_prod_env.get("ALLOW_MOCK_AUTH"), "false")

    def test_same_second_refresh_rotation_generates_distinct_jti_and_never_self_blacklists(self):
        tmp_dir = Path(tempfile.mkdtemp(prefix="p0_auth_jti_"))
        pkg = "p0_auth_jti_svc"
        env_patch = mock.patch.dict(
            os.environ,
            {
                "DATABASE_URL": f"sqlite:///{(tmp_dir / 'auth.db').as_posix()}",
                "SECRET_KEY": TEST_SECRET,
                "REDIS_HOST": "127.0.0.1",
                "REDIS_PORT": "16399",
                "ENVIRONMENT": "testing",
            },
            clear=False,
        )
        env_patch.start()
        main_mod = None
        db_mod = None
        try:
            main_mod = _load_pkg(pkg, SERVICES_DIR / "auth-service", "main")
            main_mod.cache.is_connected = False
            main_mod.cache.client = None
            main_mod.cache._memory_store.clear()
            db_mod = sys.modules[f"{pkg}.database"]
            models_mod = sys.modules[f"{pkg}.models"]
            db_mod.Base.metadata.create_all(bind=db_mod.engine)

            with db_mod.SessionLocal() as db:
                user = models_mod.UserDB(
                    id="usr-admin-p0",
                    email="admin.p0@uth.edu.vn",
                    full_name="Admin P0",
                    password_hash="hashed",
                    role="admin",
                    is_active=True,
                )
                db.add(user)
                db.commit()
                db.refresh(user)
                with mock.patch.object(main_mod.time, "time", return_value=1800000000.0), mock.patch.object(
                    main_mod, "datetime", _FrozenDateTime
                ):
                    old_access = main_mod.create_access_token(user, session_id="sid-p0-1", db=db)
                    old_refresh, old_exp = main_mod.create_refresh_token(user, session_id="sid-p0-1", db=db)
                    db.add(
                        models_mod.UserTokenDB(
                            id="tok-p0-init",
                            user_id=user.id,
                            token_hash=hashlib.sha256(old_refresh.encode()).hexdigest(),
                            token_type="refresh",
                            session_id="sid-p0-1",
                            expires_at=old_exp,
                            revoked=False,
                        )
                    )
                    db.commit()

            old_access_claims = jwt.decode(old_access, TEST_SECRET, algorithms=["HS256"])
            old_refresh_claims = jwt.decode(old_refresh, TEST_SECRET, algorithms=["HS256"])
            self.assertTrue(old_access_claims.get("jti"))
            self.assertTrue(old_refresh_claims.get("jti"))

            client = TestClient(main_mod.app)
            with mock.patch.object(main_mod.time, "time", return_value=1800000000.0), mock.patch.object(
                main_mod, "datetime", _FrozenDateTime
            ):
                r1 = client.post("/refresh", json={"refresh_token": old_refresh})
                self.assertEqual(r1.status_code, 200, r1.text)
                new_refresh_1 = r1.json()["refresh_token"]
                self.assertNotEqual(new_refresh_1, old_refresh)
                self.assertNotEqual(
                    hashlib.sha256(new_refresh_1.encode()).hexdigest(),
                    hashlib.sha256(old_refresh.encode()).hexdigest(),
                )
                self.assertNotEqual(
                    jwt.decode(new_refresh_1, TEST_SECRET, algorithms=["HS256"]).get("jti"),
                    old_refresh_claims.get("jti"),
                )

                r2 = client.post("/refresh", json={"refresh_token": new_refresh_1})
                self.assertEqual(r2.status_code, 200, r2.text)
                new_refresh_2 = r2.json()["refresh_token"]
                self.assertNotEqual(new_refresh_2, new_refresh_1)

                r_replay = client.post("/refresh", json={"refresh_token": old_refresh})
                self.assertEqual(r_replay.status_code, 401, r_replay.text)
            client.close()
        finally:
            if db_mod is not None:
                db_mod.engine.dispose()
            _cleanup_pkg(pkg)
            env_patch.stop()
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_no_undeclared_global_statements_in_backend_services(self) -> None:
        import ast

        roots = [REPO_ROOT / "api-gateway" / "src"] + sorted((REPO_ROOT / "services").glob("*/src"))
        missing = []
        for sdir in roots:
            if not sdir.is_dir():
                continue
            for py_path in sorted(sdir.rglob("*.py")):
                if "worker_kit" in py_path.parts:
                    continue
                tree = ast.parse(py_path.read_text(encoding="utf-8", errors="ignore"), str(py_path))
                mod_defs = set()
                for stmt in tree.body:
                    if isinstance(stmt, ast.Import):
                        for a in stmt.names:
                            mod_defs.add((a.asname or a.name).split(".")[0])
                    elif isinstance(stmt, ast.ImportFrom):
                        for a in stmt.names:
                            if a.name != "*":
                                mod_defs.add(a.asname or a.name)
                    elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        mod_defs.add(stmt.name)
                    elif isinstance(stmt, ast.Assign):
                        for t in stmt.targets:
                            for x in ast.walk(t):
                                if isinstance(x, ast.Name):
                                    mod_defs.add(x.id)
                    elif isinstance(stmt, ast.AnnAssign):
                        for x in ast.walk(stmt.target):
                            if isinstance(x, ast.Name):
                                mod_defs.add(x.id)
                    elif isinstance(stmt, (ast.If, ast.Try)):
                        for sub in ast.walk(stmt):
                            if isinstance(sub, ast.Assign):
                                for t in sub.targets:
                                    for x in ast.walk(t):
                                        if isinstance(x, ast.Name):
                                            mod_defs.add(x.id)
                            elif isinstance(sub, ast.AnnAssign):
                                for x in ast.walk(sub.target):
                                    if isinstance(x, ast.Name):
                                        mod_defs.add(x.id)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Global):
                        for nm in node.names:
                            if nm not in mod_defs:
                                missing.append(f"{py_path.relative_to(REPO_ROOT)}:{node.lineno}:{nm}")
        self.assertEqual(missing, [], f"Undeclared module globals found: {missing}")

    def test_api_gateway_lifespan_starts_and_serves_health(self) -> None:
        try:
            from fastapi.testclient import TestClient
        except Exception:
            self.skipTest("fastapi TestClient not installed")

        pkg = "gw_lifespan_smoke_pkg"
        env_patch = mock.patch.dict(
            os.environ,
            {
                "ENVIRONMENT": "development",
                "SECRET_KEY": TEST_SECRET,
                "INTERNAL_GATEWAY_SECRET": "gw-smoke-internal",
            },
            clear=False,
        )
        env_patch.start()
        try:
            gw_main = _load_pkg(pkg, REPO_ROOT / "api-gateway", "main")
            with TestClient(gw_main.app) as client:
                r = client.get("/health")
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(r.json().get("status"), "healthy")
        finally:
            _cleanup_pkg(pkg)
            env_patch.stop()


if __name__ == "__main__":
    unittest.main()
