import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VM_METRICS_PATH = ROOT / "services" / "admin-service" / "src" / "vm_metrics.py"


def _load_vm_metrics():
    spec = importlib.util.spec_from_file_location("kt5c_admin_vm_metrics", str(VM_METRICS_PATH))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {VM_METRICS_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vm_metrics = _load_vm_metrics()


class TestKt5cBackupInfra(unittest.TestCase):
    def setUp(self):
        self._orig_backup_dir = os.environ.get("BACKUP_DIR")

    def tearDown(self):
        if self._orig_backup_dir is None:
            os.environ.pop("BACKUP_DIR", None)
        else:
            os.environ["BACKUP_DIR"] = self._orig_backup_dir

    def test_missing_directory_returns_exists_false(self):
        os.environ["BACKUP_DIR"] = str(Path(tempfile.gettempdir()) / "quizgen_missing_dir_kt5c_xyz")
        result = vm_metrics._check_latest_backup_infra()
        self.assertEqual(result, {"exists": False, "fileName": "", "updatedAt": "", "sizeMb": 0})

    def test_empty_or_invalid_files_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BACKUP_DIR"] = tmp
            (Path(tmp) / "empty.dump").write_bytes(b"")
            (Path(tmp) / "partial.dump.tmp").write_bytes(b"123456")
            (Path(tmp) / "notes.txt").write_text("not a backup", encoding="utf-8")

            result = vm_metrics._check_latest_backup_infra()
            self.assertFalse(result["exists"])
            self.assertEqual(result["fileName"], "")
            self.assertEqual(result["sizeMb"], 0)

    def test_picks_newest_non_empty_dump_or_sql_gz(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["BACKUP_DIR"] = tmp
            now = time.time()

            old_dump = Path(tmp) / "pre_deploy_old.dump"
            old_dump.write_bytes(b"A" * 1024)
            os.utime(old_dump, (now - 3600, now - 3600))

            newer_sql_gz = Path(tmp) / "nightly_20261229.sql.gz"
            newer_sql_gz.write_bytes(b"B" * (2 * 1024 * 1024))
            os.utime(newer_sql_gz, (now - 60, now - 60))

            ignored_log = Path(tmp) / "backup.log"
            ignored_log.write_bytes(b"C" * 512)
            os.utime(ignored_log, (now, now))

            empty_newer = Path(tmp) / "broken_empty.dump"
            empty_newer.write_bytes(b"")
            os.utime(empty_newer, (now + 10, now + 10))

            result = vm_metrics._check_latest_backup_infra()
            self.assertTrue(result["exists"])
            self.assertEqual(result["fileName"], "nightly_20261229.sql.gz")
            self.assertEqual(result["sizeMb"], 2.0)
            self.assertTrue(result["updatedAt"])

    def test_compose_mounts_only_in_prod_and_ghcr(self):
        ghcr = (ROOT / "docker-compose.ghcr.yml").read_text(encoding="utf-8")
        prod = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
        base = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")

        mount_line = "/opt/quizgen-backups:/opt/quizgen-backups:ro"
        self.assertIn(mount_line, ghcr)
        self.assertIn(mount_line, prod)
        self.assertNotIn("/opt/quizgen-backups", base)


if __name__ == "__main__":
    unittest.main()
