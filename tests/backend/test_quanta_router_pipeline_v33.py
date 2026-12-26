import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import quanta_router_dataset_pipeline as pipeline  # noqa: E402
import quanta_router_pool_triage as triage  # noqa: E402


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + ("\n" if rows else "")
    path.write_text(text, encoding="utf-8")


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class TestQuantaRouterPipelineV33(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.dataset_dir = self.tmp_dir / "dataset"
        self.reports_dir = self.dataset_dir / "cycle_reports"
        self.dataset_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

        self.contract_path = self.dataset_dir / "routing_contract.json"
        self.train_path = self.dataset_dir / "train_gold.jsonl"
        self.holdout_path = self.dataset_dir / "holdout_test.jsonl"
        self.disputed_path = self.dataset_dir / "disputed_review.jsonl"
        self.train_bak_path = self.dataset_dir / "train_gold.v31_backup.jsonl"
        self.holdout_bak_path = self.dataset_dir / "holdout_test.v31_backup.jsonl"

        self._patches = [
            patch.object(pipeline, "DATASET_DIR", self.dataset_dir),
            patch.object(pipeline, "REPORTS_DIR", self.reports_dir),
            patch.object(pipeline, "CONTRACT_PATH", self.contract_path),
            patch.object(pipeline, "TRAIN_GOLD_PATH", self.train_path),
            patch.object(pipeline, "HOLDOUT_TEST_PATH", self.holdout_path),
            patch.object(pipeline, "DISPUTED_PATH", self.disputed_path),
            patch.object(pipeline, "TRAIN_V31_BACKUP_PATH", self.train_bak_path),
            patch.object(pipeline, "HOLDOUT_V31_BACKUP_PATH", self.holdout_bak_path),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_init_contract_v33_7_domains_23_tools_no_legacy_leaks(self) -> None:
        pipeline.cmd_init_contract()
        raw_text = self.contract_path.read_text(encoding="utf-8")
        contract = json.loads(raw_text)

        self.assertEqual(contract["version"], "3.3.0")
        self.assertEqual(
            contract["domains"],
            ["docs_generate", "review_bank_export", "qgroup", "forum", "study_groups", "billing_support", "general"],
        )
        tools = contract["tools"]
        self.assertEqual(len(tools), 23)
        self.assertEqual(sum(1 for t in tools.values() if t["readOnly"]), 9)
        self.assertEqual(sum(1 for t in tools.values() if not t["readOnly"]), 14)
        self.assertIn("qgroup", contract["lecturerScreens"])
        self.assertIn("study_groups", contract["domains"])
        self.assertEqual(len(contract["canonicalActionToToolMatrix"]), 24)
        structural_blob = json.dumps({
            "domains": contract["domains"],
            "tools": {k: v["domains"] for k, v in tools.items()},
            "core": contract["coreToolsAlwaysAvailable"],
            "matrix": contract["canonicalActionToToolMatrix"],
            "screens": contract["lecturerScreens"],
            "zones": contract["lecturerZones"],
        }, ensure_ascii=False)
        for legacy in ("general_admin", "qgroup_forum", "qgroup.setMute"):
            self.assertNotIn(legacy, structural_blob)

    def test_extract_db_from_jsonl_history_20m_dedup_and_pii_masking(self) -> None:
        dump_path = self.tmp_dir / "db_dump.jsonl"
        rows = [
            {
                "id": "m1", "user_id": "u1", "role": "user", "screen": "qgroup",
                "content": "Tìm giúp Thầy Nguyễn Văn An số 0987654321 và email an.nguyen@gmail.com",
                "created_at": "2026-12-20T10:00:00Z",
            },
            {
                "id": "m2", "user_id": "u1", "role": "assistant", "screen": "qgroup",
                "content": "Đã tìm thấy giảng viên Nguyễn Văn An.",
                "created_at": "2026-12-20T10:01:00Z",
            },
            {
                "id": "m3", "user_id": "u1", "role": "user", "screen": "qgroup",
                "content": "Gửi lời mời kết bạn cho thầy ấy",
                "created_at": "2026-12-20T10:15:00Z",  # <= 20 min from m2
            },
            {
                "id": "m4", "user_id": "u1", "role": "user", "screen": "bank",
                "content": "Xuất đề kiểm tra giữa kỳ PDF",
                "created_at": "2026-12-20T10:40:00Z",  # > 20 min from m3
            },
            {
                "id": "m5", "user_id": "u2", "role": "user", "screen": "bank",
                "content": "Xuất đề kiểm tra giữa kỳ PDF",
                "created_at": "2026-12-20T11:00:00Z",  # exact dup (query, screen, hist)
            },
            {
                "id": "m6", "user_id": "u2", "role": "user", "screen": "upload",
                "content": "Xuất đề kiểm tra giữa kỳ PDF",
                "created_at": "2026-12-20T11:05:00Z",  # different screen -> separate item
            },
        ]
        _write_jsonl(dump_path, rows)

        pipeline.cmd_extract_db(limit_sample=20, from_jsonl=str(dump_path), include_copilot_messages=True, mask_pii=True)
        pool = _read_jsonl(self.reports_dir / "db_unique_pool.jsonl")
        self.assertEqual(len(pool), 4)

        by_key = {(r["query"], r["currentScreen"]): r for r in pool}
        masked_q = "Tìm giúp Thầy Nguyễn Văn An số 0901234567 và email giangvien@edu.vn"
        self.assertIn((masked_q, "qgroup"), by_key)
        self.assertEqual(by_key[(masked_q, "qgroup")]["historySnippet"], "")

        followup = by_key[("Gửi lời mời kết bạn cho thầy ấy", "qgroup")]
        self.assertIn("Nguyễn Văn An", followup["historySnippet"])
        self.assertIn("0901234567", followup["historySnippet"])
        self.assertNotIn("0987654321", followup["historySnippet"])
        self.assertNotIn("an.nguyen@gmail.com", followup["historySnippet"])

        bank_item = by_key[("Xuất đề kiểm tra giữa kỳ PDF", "bank")]
        self.assertEqual(bank_item["historySnippet"], "")
        self.assertEqual(bank_item["dbHint"]["occurrences"], 2)
        self.assertIn(("Xuất đề kiểm tra giữa kỳ PDF", "upload"), by_key)

    def test_triage_checkpoint_fail_closed_origin_meta_and_v33_hard_flags(self) -> None:
        pipeline.cmd_init_contract()

        # 1. Checkpoint guard rejects stale or reordered batch IDs
        ckpt = self.tmp_dir / "batch_000.json"
        ckpt.write_text(json.dumps([{"id": "b"}, {"id": "a"}]), encoding="utf-8")
        self.assertIsNone(triage._load_valid_batch_checkpoint(ckpt, [{"id": "a"}, {"id": "b"}]))
        self.assertEqual(len(triage._load_valid_batch_checkpoint(ckpt, [{"id": "b"}, {"id": "a"}]) or []), 2)

        # 2. Slice items with origin metadata + deliberate v3.3 edge cases
        cycle = "unit_triage_v33"
        sdir = self.reports_dir / f"{cycle}_slices"
        sdir.mkdir(parents=True, exist_ok=True)
        items = [
            {"id": "id_ok_1", "origSplit": "holdout", "origId": "h1", "origSource": "db_trace", "source": "db_trace", "query": "Kiểm tra số lượt tạo đề còn lại", "currentScreen": "dashboard", "historySnippet": ""},
            {"id": "id_ok_2", "origSplit": "train", "origId": "t1", "origSource": "blind_sim", "source": "blind_sim", "query": "Mở giúp tôi trang ngân hàng đề", "currentScreen": "dashboard", "historySnippet": ""},
            {"id": "id_ro_write", "origSplit": "train", "origId": "t2", "origSource": "blind_sim", "source": "blind_sim", "query": "Xem danh sách gói Pro hiện có", "currentScreen": "pricing", "historySnippet": ""},
            {"id": "id_legacy_dom", "origSplit": "holdout", "origId": "h2", "origSource": "db_trace", "source": "db_trace", "query": "Nhắn cho cô Hoa", "currentScreen": "qgroup", "historySnippet": ""},
            {"id": "id_quota_drift", "origSplit": "train", "origId": "t3", "origSource": "blind_sim", "source": "blind_sim", "query": "Hạn mức token của tôi còn bao nhiêu?", "currentScreen": "support", "historySnippet": ""},
            {"id": "id_casual_dom", "origSplit": "train", "origId": "t4", "origSource": "blind_sim", "source": "blind_sim", "query": "Chào Quanta buổi sáng nhé", "currentScreen": "dashboard", "historySnippet": ""},
        ]
        (sdir / "slice_00.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")

        def fake_gemini(keys, sys_inst, user_prompt, *args, **kwargs):
            if "Agent 1A" in sys_inst:
                return {"items": [{"id": x["id"], "realism": "KEEP", "note": ""} for x in items]}
            if "Agent 1B" in sys_inst:
                return {"labels": [
                    {"id": "id_ok_1", "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["billing.read"], "targetZones": [], "needsHistory": False, "isHardNegative": False},
                    {"id": "id_ok_2", "mode": "action_command", "domains": ["review_bank_export"], "tools": ["ui.openView"], "targetZones": [], "needsHistory": False, "isHardNegative": False},
                    {"id": "id_ro_write", "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["payment.manage"], "targetZones": [], "needsHistory": False, "isHardNegative": False},
                    {"id": "id_legacy_dom", "mode": "action_command", "domains": ["qgroup_forum"], "tools": ["qgroup.findContacts", "qgroup.sendMessage"], "targetZones": [], "needsHistory": False, "isHardNegative": False},
                    {"id": "id_quota_drift", "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["doc.searchRag"], "targetZones": [], "needsHistory": False, "isHardNegative": False},
                    {"id": "id_casual_dom", "mode": "casual", "domains": ["billing_support"], "tools": [], "targetZones": [], "needsHistory": False, "isHardNegative": False},
                ]}
            if "Agent 2A" in sys_inst:
                return {"challenges": [{"id": x["id"], "status": "OK", "objection": "", "proposedMode": "", "proposedDomains": [], "proposedTools": []} for x in items]}
            if "Agent 2B (Fast Verifier" in sys_inst:
                # Omit id_ok_2 deliberately -> must fail-closed to DISPUTED
                return {"audits": [{"id": "id_ok_1", "verdict": "OK", "mode": "", "domains": [], "tools": [], "note": ""}]}
            # Roundtable Judge fixes the 4 hard-flagged items cleanly
            return {"judgments": [
                {"id": "id_ro_write", "verdict": "FIXED_BY_DEBATE", "consensusVotes": 4, "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["billing.read"], "targetZones": [], "needsHistory": False, "isHardNegative": False, "summary": "fixed"},
                {"id": "id_legacy_dom", "verdict": "FIXED_BY_DEBATE", "consensusVotes": 4, "mode": "action_command", "domains": ["qgroup"], "tools": ["qgroup.findContacts", "qgroup.sendMessage"], "targetZones": [], "needsHistory": False, "isHardNegative": False, "summary": "fixed"},
                {"id": "id_quota_drift", "verdict": "FIXED_BY_DEBATE", "consensusVotes": 4, "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["billing.read"], "targetZones": [], "needsHistory": False, "isHardNegative": False, "summary": "fixed"},
                {"id": "id_casual_dom", "verdict": "FIXED_BY_DEBATE", "consensusVotes": 4, "mode": "casual", "domains": ["general"], "tools": [], "targetZones": [], "needsHistory": False, "isHardNegative": False, "summary": "fixed"},
            ]}

        with patch.object(triage, "call_gemini_pool_json", side_effect=fake_gemini):
            t_sum = triage.run_pool_debate_triage(["k1", "k2"], self.contract_path, self.dataset_dir, self.reports_dir, cycle, fresh=True)
            self.assertEqual(t_sum["unanimous_3_of_3"], 2)
            self.assertEqual(t_sum["roundtable_needed"], 4)

            rt_rows = {r["id"]: r for r in _read_jsonl(self.reports_dir / f"{cycle}_triage" / "roundtable_needed.jsonl")}
            self.assertIn("readonly_has_write_tool", rt_rows["id_ro_write"]["hardFlags"])
            self.assertIn("legacy_domain", rt_rows["id_legacy_dom"]["hardFlags"])
            self.assertIn("quota_drift", rt_rows["id_quota_drift"]["hardFlags"])
            self.assertIn("casual_wrong_domain", rt_rows["id_casual_dom"]["hardFlags"])

            adj_sum = triage.run_pool_roundtable_adjudication(["k1", "k2"], self.contract_path, self.dataset_dir, self.reports_dir, cycle, fresh=True)
            self.assertEqual(adj_sum["totalAdjudicated"], 6)

        adj_rows = {r["id"]: r for r in _read_jsonl(self.reports_dir / f"{cycle}_adjudicated.jsonl")}
        self.assertEqual(adj_rows["id_ok_1"]["verdict"], "AGREED")
        self.assertEqual(adj_rows["id_ok_2"]["verdict"], "DISPUTED")
        self.assertEqual(adj_rows["id_ok_2"]["consensusVotes"], 2)
        self.assertEqual(adj_rows["id_legacy_dom"]["origSplit"], "holdout")
        self.assertEqual(adj_rows["id_legacy_dom"]["origId"], "h2")
        self.assertEqual(adj_rows["id_legacy_dom"]["origSource"], "db_trace")

    def test_prepare_relabel_immutable_backup_and_commit_relabel_invariants(self) -> None:
        pipeline.cmd_init_contract()
        v31_train = [
            {"id": "tr_1", "source": "blind_sim", "query": "Tạo đề kiểm tra", "currentScreen": "generate", "historySnippet": "", "mode": "action_command", "domains": ["docs_generate"], "tools": ["exam.generate"]},
            {"id": "tr_2", "source": "db_trace", "query": "Chào Quanta", "currentScreen": "dashboard", "historySnippet": "", "mode": "casual", "domains": ["general_admin"], "tools": []},
        ]
        v31_holdout = [
            {"id": "ho_1", "source": "db_trace", "query": "Xem gói Pro đang dùng", "currentScreen": "pricing", "historySnippet": "", "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["payment.manage"]},
        ]
        _write_jsonl(self.train_path, v31_train)
        _write_jsonl(self.holdout_path, v31_holdout)

        pipeline.cmd_prepare_relabel("rel_c1", include_unseen_db=False, num_slices=2, fresh=True)
        self.assertTrue(self.train_bak_path.is_file())
        self.assertTrue(self.holdout_bak_path.is_file())
        orig_bak_bytes = self.train_bak_path.read_bytes()

        # Mutate train_gold and rerun prepare-relabel -> backups must remain immutable
        _write_jsonl(self.train_path, [{"id": "mutated", "query": "other"}])
        pipeline.cmd_prepare_relabel("rel_c1", include_unseen_db=False, num_slices=2, fresh=True)
        self.assertEqual(self.train_bak_path.read_bytes(), orig_bak_bytes)

        adj_path = self.reports_dir / "rel_c1_adjudicated.jsonl"
        adjudicated = [
            {"id": "ho_1", "origId": "ho_1", "origSplit": "holdout", "origSource": "db_trace", "query": "Xem gói Pro đang dùng", "currentScreen": "pricing", "historySnippet": "", "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["billing.read"], "consensusVotes": 4, "verdict": "FIXED_BY_DEBATE"},
            {"id": "tr_1", "origId": "tr_1", "origSplit": "train", "origSource": "blind_sim", "query": "Tạo đề kiểm tra", "currentScreen": "generate", "historySnippet": "", "mode": "action_command", "domains": ["docs_generate"], "tools": ["exam.generate"], "consensusVotes": 4, "verdict": "AGREED"},
            {"id": "tr_dup_ho", "origId": "tr_dup_ho", "origSplit": "train", "origSource": "db_trace", "query": "Xem gói Pro đang dùng", "currentScreen": "pricing", "historySnippet": "", "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["billing.read"], "consensusVotes": 4, "verdict": "AGREED"},
            {"id": "tr_onnx_leak", "origId": "tr_onnx_leak", "origSplit": "train", "origSource": "blind_sim", "query": "Kiểm tra gói Pro đang sử dụng", "currentScreen": "pricing", "historySnippet": "", "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["billing.read"], "consensusVotes": 4, "verdict": "AGREED"},
            {"id": "tr_bad_ro", "origId": "tr_bad_ro", "origSplit": "train", "origSource": "blind_sim", "query": "Hỏi cách thanh toán", "currentScreen": "pricing", "historySnippet": "", "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["payment.manage"], "consensusVotes": 4, "verdict": "AGREED"},
            {"id": "tr_bad_cas", "origId": "tr_bad_cas", "origSplit": "train", "origSource": "db_trace", "query": "Chào Quanta", "currentScreen": "dashboard", "historySnippet": "", "mode": "casual", "domains": ["billing_support"], "tools": [], "consensusVotes": 4, "verdict": "AGREED"},
        ]
        _write_jsonl(adj_path, adjudicated)

        # Fail-loud when ONNX embed is unavailable with require_onnx=True
        with patch.object(pipeline, "_embed_via_rag", return_value=None):
            with self.assertRaises(RuntimeError):
                pipeline.cmd_commit_relabel(adj_path, "rel_c1", require_onnx=True, holdout_ratio=0.12)

        # Mock orthogonal vectors except ho_1 vs tr_onnx_leak (>= 0.945 cosine)
        def fake_embed(texts: list[str]) -> list[list[float]]:
            vecs = []
            for t in texts:
                if "gói Pro đang" in t:
                    vecs.append([1.0, 0.0, 0.0])
                else:
                    vecs.append([0.0, 1.0, 0.0])
            return vecs

        with patch.object(pipeline, "_embed_via_rag", side_effect=fake_embed):
            pipeline.cmd_commit_relabel(adj_path, "rel_c1", require_onnx=True, holdout_ratio=0.12)

        committed_train = _read_jsonl(self.train_path)
        committed_holdout = _read_jsonl(self.holdout_path)
        committed_disputed = _read_jsonl(self.disputed_path)

        self.assertEqual([r["id"] for r in committed_holdout], ["ho_1"])
        self.assertEqual([r["id"] for r in committed_train], ["tr_1"])
        self.assertEqual(len(committed_train) + len(committed_holdout) + len(committed_disputed), len(adjudicated))

        issues_by_id = {r["id"]: r.get("validationIssues", []) for r in committed_disputed}
        self.assertIn("cross_split_norm_leakage_into_holdout", issues_by_id["tr_dup_ho"])
        self.assertTrue(any(s.startswith("cross_split_onnx_leakage") for s in issues_by_id["tr_onnx_leak"]))
        self.assertTrue(any("readonly_qa_forbids_write_tools" in s for s in issues_by_id["tr_bad_ro"]))
        self.assertTrue(any("casual_must_use_general_domain" in s for s in issues_by_id["tr_bad_cas"]))

    def test_vm_noise_filtering_and_v33_social_sprawl_validation(self) -> None:
        pipeline.cmd_init_contract()
        contract = json.loads(self.contract_path.read_text(encoding="utf-8"))
        vt, vd = set(contract["tools"].keys()), set(contract["domains"])
        vm, vz = set(contract["modes"].keys()), set(contract["lecturerZones"].keys())

        # 1. VM & E2E noise filtered out in extract-db while realistic queries survive
        dump_path = self.tmp_dir / "vm_noise.jsonl"
        _write_jsonl(dump_path, [
            {"id": "n1", "user_query": "[Tự động thức giấc xử lý sự cố] kiểm tra tab", "screen": "dashboard"},
            {"id": "n2", "user_query": "Mình vừa gặp sự cố trên màn hình ngân hàng đề", "screen": "bank"},
            {"id": "n3", "user_query": 'Bình luận vào "E2E Sweep Bài 1797652521"', "screen": "forum"},
            {"id": "ok1", "user_query": "Xem danh sách lớp học tập đang phụ trách", "screen": "study_groups"},
        ])
        pipeline.cmd_extract_db(limit_sample=10, from_jsonl=str(dump_path), include_copilot_messages=False)
        pool = _read_jsonl(self.reports_dir / "db_unique_pool.jsonl")
        self.assertEqual([r["query"] for r in pool], ["Xem danh sách lớp học tập đang phụ trách"])

        # 2. Social shortcut exemption vs general drift, ui.openView sprawl (>=4), billing.read + general
        _, e_social = pipeline._validate_v33_record(
            {"id": "s1", "query": "Mở lối tắt vào kênh YouTube xem cách trộn mã đề", "mode": "action_command", "domains": ["general"], "tools": ["ui.openView"], "verdict": "AGREED", "consensusVotes": 4},
            contract, vt, vd, vm, vz,
        )
        self.assertEqual(e_social, [])
        _, e_drift = pipeline._validate_v33_record(
            {"id": "s2", "query": "Trộn mã đề đi", "mode": "action_command", "domains": ["general"], "tools": ["ui.openView"], "verdict": "AGREED", "consensusVotes": 4},
            contract, vt, vd, vm, vz,
        )
        self.assertIn("domain_drift_general", e_drift)
        _, e_sprawl = pipeline._validate_v33_record(
            {"id": "s3", "query": "Gọi thoại Huddle với cô Lan", "mode": "action_command", "domains": ["qgroup", "forum", "general", "docs_generate"], "tools": ["ui.openView"], "verdict": "AGREED", "consensusVotes": 4},
            contract, vt, vd, vm, vz,
        )
        self.assertIn("ui_openview_domain_sprawl", e_sprawl)
        _, e_red = pipeline._validate_v33_record(
            {"id": "s4", "query": "Xem quota còn lại", "mode": "readonly_qa", "domains": ["billing_support", "general"], "tools": ["billing.read"], "verdict": "AGREED", "consensusVotes": 4},
            contract, vt, vd, vm, vz,
        )
        self.assertIn("redundant_general_drift", e_red)

    def test_prepare_audit_repair_and_commit_repair_fixes_sprawl_and_promotes_holdout(self) -> None:
        pipeline.cmd_init_contract()
        _write_jsonl(self.train_path, [
            {"id": "tr_sprawl", "cycle": "relabel_v33_c1", "source": "blind_sim", "query": "Gọi thoại Huddle với cô Lan", "currentScreen": "qgroup", "historySnippet": "", "mode": "action_command", "domains": ["docs_generate", "forum", "general", "qgroup"], "tools": ["ui.openView"], "consensusVotes": 4, "verdict": "AGREED"},
            {"id": "tr_red_gen", "cycle": "relabel_v33_c1", "source": "db_trace", "query": "Kiểm tra số lượt AI còn lại", "currentScreen": "support", "historySnippet": "", "mode": "readonly_qa", "domains": ["billing_support", "general"], "tools": ["billing.read"], "consensusVotes": 4, "verdict": "AGREED"},
        ])
        _write_jsonl(self.holdout_path, [
            {"id": "ho_clean", "cycle": "relabel_v33_c1", "source": "db_trace", "query": "Tạo đề kiểm tra chương 1", "currentScreen": "generate", "historySnippet": "", "mode": "action_command", "domains": ["docs_generate"], "tools": ["doc.list", "exam.generate"], "consensusVotes": 4, "verdict": "AGREED"},
        ])
        _write_jsonl(self.disputed_path, [
            {"id": "ho_recov", "cycle": "relabel_v33_c1", "origSplit": "holdout", "source": "db_trace", "query": "Mở màn bank", "currentScreen": "dashboard", "historySnippet": "", "mode": "action_command", "domains": ["review_bank_export"], "tools": [], "consensusVotes": 4, "verdict": "REJECT_UNREALISTIC", "validationIssues": ["rejected_unrealistic", "action_command_missing_tools"]},
            {"id": "tr_leak_keep", "cycle": "relabel_v33_c1", "origSplit": "train", "source": "db_trace", "query": "Tạo đề kiểm tra chương 1 bản 2", "currentScreen": "generate", "historySnippet": "", "mode": "action_command", "domains": ["docs_generate"], "tools": ["doc.list", "exam.generate"], "consensusVotes": 4, "verdict": "AGREED", "validationIssues": ["cross_split_onnx_leakage(sim=0.95)"]},
        ])

        pipeline.cmd_prepare_audit_repair("rep_c1", num_slices=1, fresh=True, source_cycle="relabel_v33_c1")
        manifest = json.loads((self.reports_dir / "rep_c1_repair_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["fromTrain"], manifest["fromHoldout"], manifest["fromDisputed"]), (2, 0, 1))

        # Verify triage pruning collapses redundant domains cleanly before commit-repair
        self.assertEqual(triage._prune_superfluous_domains(["docs_generate", "forum", "general", "qgroup"], ["ui.openView"], "Gọi thoại Huddle với cô Lan"), ["qgroup"])
        self.assertEqual(triage._prune_superfluous_domains(["billing_support", "general"], ["billing.read"], "Kiểm tra số lượt AI còn lại"), ["billing_support"])

        rep_adj = self.reports_dir / "rep_c1_adjudicated.jsonl"
        _write_jsonl(rep_adj, [
            {"id": "tr_sprawl", "origId": "tr_sprawl", "origSplit": "train", "query": "Gọi thoại Huddle với cô Lan", "currentScreen": "qgroup", "historySnippet": "", "mode": "action_command", "domains": ["qgroup"], "tools": ["ui.openView"], "consensusVotes": 4, "verdict": "FIXED_BY_DEBATE"},
            {"id": "tr_red_gen", "origId": "tr_red_gen", "origSplit": "train", "query": "Kiểm tra số lượt AI còn lại", "currentScreen": "support", "historySnippet": "", "mode": "readonly_qa", "domains": ["billing_support"], "tools": ["billing.read"], "consensusVotes": 4, "verdict": "FIXED_BY_DEBATE"},
            {"id": "ho_recov", "origId": "ho_recov", "origSplit": "holdout", "query": "Mở màn bank", "currentScreen": "dashboard", "historySnippet": "", "mode": "action_command", "domains": ["review_bank_export"], "tools": ["ui.openView"], "consensusVotes": 4, "verdict": "FIXED_BY_DEBATE"},
        ])

        with patch.object(pipeline, "_embed_via_rag", side_effect=lambda texts: [[1.0 if i == idx else 0.0 for i in range(len(texts))] for idx in range(len(texts))]):
            pipeline.cmd_commit_repair(rep_adj, "rep_c1", require_onnx=True, holdout_ratio=0.12)

        final_train = {r["id"]: r for r in _read_jsonl(self.train_path)}
        final_holdout = {r["id"]: r for r in _read_jsonl(self.holdout_path)}
        final_disputed = {r["id"]: r for r in _read_jsonl(self.disputed_path)}

        self.assertEqual(final_train["tr_sprawl"]["domains"], ["qgroup"])
        self.assertEqual(final_train["tr_red_gen"]["domains"], ["billing_support"])
        self.assertIn("ho_recov", final_holdout)
        self.assertNotIn("ho_recov", final_train)
        self.assertEqual(set(final_disputed.keys()), {"tr_leak_keep"})
        self.assertEqual(len(final_train) + len(final_holdout) + len(final_disputed), 5)

    def test_sanitize_gold_purges_noise_flips_readonly_and_validates_guard(self) -> None:
        pipeline.cmd_init_contract()
        contract = json.loads(self.contract_path.read_text(encoding="utf-8"))
        vt, vd = set(contract["tools"].keys()), set(contract["domains"])
        vm, vz = set(contract["modes"].keys()), set(contract["lecturerZones"].keys())

        self.assertTrue(triage._all_readonly_tools(["studyGroup.list"], contract["tools"]))
        _, errs_ro = pipeline._validate_v33_record(
            {"id": "x1", "query": "Kiểm tra cảnh báo SEB", "mode": "action_command", "domains": ["study_groups"], "tools": ["studyGroup.list"], "verdict": "AGREED", "consensusVotes": 4},
            contract, vt, vd, vm, vz,
        )
        self.assertIn("action_command_all_readonly_tools", errs_ro)

        _write_jsonl(self.train_path, [
            {"id": "tr_noise1", "query": "Xuất đề mã ABC_KHONG_TON_TAI ra Word", "currentScreen": "bank", "historySnippet": "", "mode": "action_command", "domains": ["review_bank_export"], "tools": ["exam.list", "exam.export"]},
            {"id": "tr_ro_flip", "query": "Kiểm tra xem có sinh viên nào dính cảnh báo SEB không", "currentScreen": "study_groups", "historySnippet": "", "mode": "action_command", "domains": ["study_groups"], "tools": ["studyGroup.list"]},
            {"id": "tr_flip_conflict", "query": "Xem danh sách tài liệu học tập", "currentScreen": "upload", "historySnippet": "", "mode": "action_command", "domains": ["docs_generate"], "tools": ["doc.list"]},
        ])
        _write_jsonl(self.holdout_path, [
            {"id": "ho_noise2", "query": "🛠️ [Tự động thức giấc xử lý sự cố] Nút xuất QTI", "currentScreen": "bank", "historySnippet": "", "mode": "readonly_qa", "domains": ["general"], "tools": ["doc.searchRag"]},
            {"id": "ho_clean_ro", "query": "Xem tài liệu giáo trình hiện có", "currentScreen": "upload", "historySnippet": "", "mode": "readonly_qa", "domains": ["docs_generate"], "tools": ["doc.list", "doc.readPages"]},
        ])
        _write_jsonl(self.disputed_path, [])

        def fake_embed(texts: list[str]) -> list[list[float]]:
            return [[1.0, 0.0] if "tài liệu" in t.lower() else [0.0, 1.0] for t in texts]

        with patch.object(pipeline, "_embed_via_rag", side_effect=fake_embed):
            pipeline.cmd_sanitize_gold(require_onnx=True)

        tr_out = {r["id"]: r for r in _read_jsonl(self.train_path)}
        ho_out = {r["id"]: r for r in _read_jsonl(self.holdout_path)}
        disp_out = {r["id"]: r for r in _read_jsonl(self.disputed_path)}

        self.assertEqual(tr_out["tr_ro_flip"]["mode"], "readonly_qa")
        self.assertEqual(set(tr_out.keys()), {"tr_ro_flip"})
        self.assertEqual(set(ho_out.keys()), {"ho_clean_ro"})
        self.assertEqual(disp_out["tr_noise1"]["validationIssues"], ["sanitized_system_noise"])
        self.assertEqual(disp_out["ho_noise2"]["validationIssues"], ["sanitized_system_noise"])
        self.assertTrue(any("onnx_label_inconsistency_vs_holdout" in s for s in disp_out["tr_flip_conflict"]["validationIssues"]))


if __name__ == "__main__":
    unittest.main()
