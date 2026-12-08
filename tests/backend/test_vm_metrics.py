import importlib
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ADMIN_ROOT = REPO_ROOT / "services" / "admin-service"


class TestVmMetrics(unittest.TestCase):
    def setUp(self):
        self._prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(self._prev_src.keys()):
            sys.modules.pop(k, None)
        sys.path.insert(0, str(ADMIN_ROOT))

    def tearDown(self):
        if sys.path and sys.path[0] == str(ADMIN_ROOT):
            sys.path.remove(str(ADMIN_ROOT))
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(self._prev_src)

    def test_collect_vm_metrics_snapshot_structure(self):
        vm_mod = importlib.import_module("src.vm_metrics")
        snap = vm_mod.collect_vm_metrics_snapshot()
        self.assertEqual(snap["status"], "success")
        self.assertGreaterEqual(snap["cpuCores"], 1)
        self.assertGreaterEqual(snap["cpuPercent"], 0.0)
        self.assertLessEqual(snap["cpuPercent"], 100.0)
        self.assertIn("totalMb", snap["memory"])
        self.assertIn("totalGb", snap["disk"])
        self.assertGreaterEqual(len(snap["history"]), 1)
        self.assertEqual(vm_mod.format_uptime_vi(90065), "1d 1h 1m")


if __name__ == "__main__":
    unittest.main()
