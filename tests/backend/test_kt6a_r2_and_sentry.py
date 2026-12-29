# -*- coding: utf-8 -*-
"""KT-6A unit tests for optional backend Sentry initializer and R2 sync helper."""

from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_module_by_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class _FakeR2Client:
    def __init__(self):
        self.objects: dict[str, dict] = {}
        self.deleted: list[str] = []

    def upload_file(self, filename: str, bucket: str, key: str):
        data = Path(filename).read_bytes()
        self.objects[key] = {
            "Key": key,
            "Size": len(data),
            "Body": data,
            "ETag": f'"etag-{len(data)}"',
            "LastModified": datetime.now(timezone.utc),
        }

    def put_object(self, Bucket: str, Key: str, Body: bytes):
        self.objects[Key] = {
            "Key": Key,
            "Size": len(Body),
            "Body": Body,
            "ETag": f'"etag-{len(Body)}"',
            "LastModified": datetime.now(timezone.utc),
        }

    def head_object(self, Bucket: str, Key: str):
        obj = self.objects[Key]
        return {"ContentLength": obj["Size"], "ETag": obj["ETag"]}

    def list_objects_v2(self, Bucket: str, Prefix: str, MaxKeys: int = 1000, ContinuationToken=None):
        matched = [v for k, v in self.objects.items() if k.startswith(Prefix)]
        return {"Contents": matched, "IsTruncated": False}

    def delete_object(self, Bucket: str, Key: str):
        self.deleted.append(Key)
        self.objects.pop(Key, None)

    def download_file(self, bucket: str, key: str, filename: str):
        Path(filename).write_bytes(self.objects[key]["Body"])


class TestSentryOptionalBackend(unittest.TestCase):
    def setUp(self):
        self.mod = _load_module_by_path("kt6a_sentry_init", REPO_ROOT / "shared" / "sentry_init.py")

    def test_empty_dsn_is_noop(self):
        with mock.patch.dict(os.environ, {"SENTRY_DSN": ""}, clear=False):
            self.assertFalse(self.mod.init_sentry("api-gateway"))

    def test_missing_sdk_returns_false_gracefully(self):
        with (
            mock.patch.dict(os.environ, {"SENTRY_DSN": "https://abc@example.ingest.sentry.io/1"}, clear=False),
            mock.patch.dict(sys.modules, {"sentry_sdk": None}),
        ):
            self.assertFalse(self.mod.init_sentry("api-gateway"))

    def test_init_and_before_send_scrub_sensitive_data(self):
        recorded = {}
        fake_sdk = types.SimpleNamespace(
            init=lambda **kw: recorded.update({"init": kw}),
            set_tag=lambda k, v: recorded.update({"tag": (k, v)}),
        )
        with (
            mock.patch.dict(os.environ, {"SENTRY_DSN": "https://pub@example.ingest.sentry.io/42"}, clear=False),
            mock.patch.dict(sys.modules, {"sentry_sdk": fake_sdk}),
        ):
            ok = self.mod.init_sentry("api-gateway", environment="production", release="sha-123")
        self.assertTrue(ok)
        self.assertFalse(recorded["init"]["send_default_pii"])
        self.assertEqual(recorded["tag"], ("service", "api-gateway"))

        event = {
            "request": {
                "headers": {"Authorization": "Bearer secret-jwt", "Cookie": "sid=xyz", "Accept": "application/json"},
                "cookies": {"sid": "xyz"},
                "data": {"password": "pw", "name": "ok"},
            },
            "extra": {"token": "tok-123", "step": "sync"},
            "user": {"id": "u1", "email": "a@b.com", "ip_address": "1.2.3.4"},
        }
        cleaned = self.mod._before_send(event)
        self.assertEqual(cleaned["request"]["headers"]["Authorization"], "[Filtered]")
        self.assertEqual(cleaned["request"]["headers"]["Cookie"], "[Filtered]")
        self.assertEqual(cleaned["request"]["headers"]["Accept"], "application/json")
        self.assertEqual(cleaned["request"]["cookies"], "[Filtered]")
        self.assertEqual(cleaned["request"]["data"]["password"], "[Filtered]")
        self.assertEqual(cleaned["extra"]["token"], "[Filtered]")
        self.assertEqual(cleaned["extra"]["step"], "sync")
        self.assertNotIn("email", cleaned["user"])
        self.assertNotIn("ip_address", cleaned["user"])
        self.assertEqual(cleaned["user"]["id"], "u1")


class TestR2SyncHelper(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kt6a_r2_"))
        self.r2 = _load_module_by_path("kt6a_r2_helper", REPO_ROOT / "deploy" / "azure" / "r2_sync_helper.py")
        self.s3 = _FakeR2Client()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_upload_db_verifies_and_prunes_past_14_days_keeping_min_7(self):
        now = datetime.now(timezone.utc)
        for i in range(10):
            key = f"backups/postgres/old_{i:02d}.dump"
            self.s3.objects[key] = {
                "Key": key,
                "Size": 100 + i,
                "Body": b"x" * (100 + i),
                "ETag": f'"e{i}"',
                "LastModified": now - timedelta(days=20 + i),
            }
        dump_file = self.tmp / "latest.dump"
        dump_file.write_bytes(b"PGDMP-test-payload")
        args = argparse.Namespace(file=str(dump_file), prefix="backups/postgres/", retain_days=14, min_keep=7)
        res = self.r2.cmd_upload_db(args, s3=self.s3, bucket="test-bucket")

        self.assertEqual(res["key"], "backups/postgres/latest.dump")
        self.assertEqual(res["size_bytes"], len(b"PGDMP-test-payload"))
        self.assertEqual(res["total_backups"], 7)
        self.assertEqual(res["pruned_count"], 4)
        self.assertIn("backups/postgres/latest.dump", self.s3.objects)

    def test_sync_data_incremental_and_excludes_temp_and_chunks(self):
        data_dir = self.tmp / "data"
        (data_dir / "uploads").mkdir(parents=True)
        (data_dir / "chunks").mkdir(parents=True)
        (data_dir / "uploads" / "a.pdf").write_bytes(b"AAAA")
        (data_dir / "uploads" / "b.pdf").write_bytes(b"BB")
        (data_dir / "uploads" / "skip.tmp").write_bytes(b"TMP")
        (data_dir / "uploads" / "skip.part").write_bytes(b"PART")
        (data_dir / "chunks" / "c1.bin").write_bytes(b"CHUNK")

        args = argparse.Namespace(
            prefix="backups/doc-data/",
            data_dir=str(data_dir),
            docker_container=None,
            container_data_dir="/app/data",
            workers=2,
        )
        r1 = self.r2.cmd_sync_data(args, s3=self.s3, bucket="test-bucket")
        self.assertEqual(r1["uploaded_files"], 2)
        self.assertEqual(r1["skipped_files"], 0)
        self.assertEqual(r1["remote_total_files"], 2)
        self.assertNotIn("backups/doc-data/uploads/skip.tmp", self.s3.objects)
        self.assertNotIn("backups/doc-data/chunks/c1.bin", self.s3.objects)

        # Modify b.pdf size only -> second sync uploads only 1 file
        (data_dir / "uploads" / "b.pdf").write_bytes(b"BBBBBB")
        r2 = self.r2.cmd_sync_data(args, s3=self.s3, bucket="test-bucket")
        self.assertEqual(r2["uploaded_files"], 1)
        self.assertEqual(r2["skipped_files"], 1)
        self.assertEqual(r2["remote_total_files"], 2)

    def test_download_latest_db_picks_newest_and_verifies_size(self):
        now = datetime.now(timezone.utc)
        self.s3.objects["backups/postgres/older.dump"] = {
            "Key": "backups/postgres/older.dump",
            "Size": 3,
            "Body": b"old",
            "ETag": '"1"',
            "LastModified": now - timedelta(hours=2),
        }
        self.s3.objects["backups/postgres/newer.dump"] = {
            "Key": "backups/postgres/newer.dump",
            "Size": 5,
            "Body": b"newer",
            "ETag": '"2"',
            "LastModified": now,
        }
        out = self.tmp / "restored.dump"
        res = self.r2.cmd_download_latest_db(
            argparse.Namespace(prefix="backups/postgres/", output=str(out)),
            s3=self.s3,
            bucket="test-bucket",
        )
        self.assertEqual(res["key"], "backups/postgres/newer.dump")
        self.assertEqual(out.read_bytes(), b"newer")

    def test_vanished_tar_stderr_classifier(self):
        vanished = (
            "tar: uploads/tb-123.pdf: Cannot stat: No such file or directory\n"
            "tar: Exiting with failure status due to previous errors"
        )
        self.assertTrue(self.r2._is_vanished_tar_stderr(vanished))
        self.assertFalse(self.r2._is_vanished_tar_stderr("tar: uploads/secret.pdf: Cannot open: Permission denied"))
        self.assertFalse(self.r2._is_vanished_tar_stderr(""))


if __name__ == "__main__":
    unittest.main()
