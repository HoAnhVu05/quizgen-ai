# -*- coding: utf-8 -*-
"""Layer 1 UI Ledger Coverage Gate: UI Map graph, aiCallable=false backing & FE listener safety."""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AI_SRC = ROOT / "services" / "ai-service" / "src"
if str(AI_SRC) not in sys.path:
    sys.path.insert(0, str(AI_SRC))

UI_MAP_PATH = ROOT / "src" / "config" / "quantaUIAddressMap.json"
TOOLS_CATALOG_PATH = AI_SRC / "quanta_v3" / "tools_catalog.py"
EXECUTORS_DIR = AI_SRC / "quanta_v3" / "executors"
SERVICES_DIR = ROOT / "services"

# Explicitly verified UI-only exceptions (no data mutation tool on BE).
EXPLICIT_UI_ONLY_EXEMPTIONS = {
    "confirm-modal-btn": "Generic confirmation dialog button; AI routes through tool confirm flow.",
    "qgroup-composer-send-recording-btn": "Browser MediaRecorder microphone voice clip upload.",
    "profile-security-current-password-input": "User password field; AI must never read or type raw passwords.",
    "profile-security-new-password-input": "User password field; AI must never read or type raw passwords.",
    "profile-security-confirm-password-input": "User password field; AI must never read or type raw passwords.",
    "profile-security-change-password-btn": "Password mutation trigger; must be clicked directly by the user for security.",
    "aigen-progress-cancel-btn": "In-flight generation abort button; calls POST /ai/jobs/{id}/cancel directly from the modal UI.",
    "aigen-job-resume-btn": "Resume polling banner button after page reload; UI state restoration only.",
    "qbank-empty-back-review-btn": "Pure navigation button returning lecturer from empty Step 4 to Step 3 review workspace.",
    "review-approve-all-cancel-btn": "Cancel button closing the flagged-question confirmation modal in Step 3.",
    "qbank-export-modal-omr-mode-shared-btn": "UI export-modal toggle selecting single shared blank-code OMR sheet (passed as omrMode to exam.export).",
    "qbank-export-modal-omr-mode-per-variant-btn": "UI export-modal toggle selecting per-variant OMR sheets (passed as omrMode to exam.export).",
    "qgroup-dm-refriend-btn": "Re-send friend request banner button on an unfriended 1-1 DM thread; delegates to friend-request API.",
    "auth-locked-alert-confirm-btn": "UI-only confirmation button dismissing the locked-account alert modal; no backend mutation.",
    "qbank-header-export-moodle-xml-btn": "UI export-menu trigger opening Moodle XML export configuration modal (downloads .xml/.zip).",
    "qbank-export-modal-moodle-tf-cloze-btn": "UI export-modal toggle selecting Cloze format for True/False items in Moodle XML.",
    "qbank-export-modal-moodle-tf-split-btn": "UI export-modal toggle selecting split True/False items in Moodle XML.",
    "qbank-header-push-moodle-btn": "Opens external Moodle / UTH Courses push modal requiring user-supplied personal Web Service Token.",
    "qbank-moodle-push-close-btn": "Modal close button for external Moodle / UTH Courses push dialog.",
    "qbank-moodle-push-cancel-btn": "Modal cancel button for external Moodle / UTH Courses push dialog.",
    "qbank-moodle-push-submit-btn": "Submits push to external Moodle LMS using personal Web Service Token; AI must never read or transmit external LMS tokens.",
    "study-history-upload-remove-img-btn": "UI-only local draft button removing an auto-cropped diagram from an uploaded exam preview before submission.",
}

# Verified mapping: aiCallable=false testId -> (kind, target, sub_op_or_method)
# kind in {"v3_tool", "openapi"}
BACKED_AI_CALLABLE_FALSE: dict[str, tuple[str, str, str]] = {
    # Forum (7) -> forum.managePost
    "forum-post-submit": ("v3_tool", "forum.managePost", "create"),
    "forum-edit-save-btn": ("v3_tool", "forum.managePost", "edit"),
    "post-delete-btn": ("v3_tool", "forum.managePost", "delete"),
    "forum-confirm-delete-btn": ("v3_tool", "forum.managePost", "delete"),
    "forum-post-like-btn": ("v3_tool", "forum.managePost", "like"),
    "forum-comment-submit-btn": ("v3_tool", "forum.managePost", "comment"),
    "forum-share-submit-btn": ("v3_tool", "forum.managePost", "share"),
    # Generate & Review (5)
    "generate-exam-start-btn": ("v3_tool", "exam.generate", ""),
    "review-batch-approve-btn": ("v3_tool", "exam.reviewAction", "approve_all"),
    "review-approve-all-confirm-btn": ("v3_tool", "exam.reviewAction", "approve_all"),
    "review-decision-approve-btn": ("v3_tool", "exam.reviewAction", "approve"),
    "review-decision-reject-btn": ("v3_tool", "exam.reviewAction", "reject"),
    "review-editor-save-btn": ("v3_tool", "exam.reviewAction", "patch_question"),
    # Bank export & bank CRUD (12)
    "qbank-export-modal-confirm-btn": ("v3_tool", "exam.export", ""),
    "qbank-header-download-key-btn": ("v3_tool", "exam.export", ""),
    "qbank-header-export-docx-btn": ("v3_tool", "exam.export", ""),
    "qbank-header-export-pdf-btn": ("v3_tool", "exam.export", ""),
    "qbank-header-export-omr-btn": ("v3_tool", "exam.export", ""),
    "qbank-header-save-exam-btn": ("v3_tool", "exam.export", ""),
    "qbank-header-assign-group-btn": ("v3_tool", "studyGroup.manage", "assign_exam"),
    "qbank-header-export-qti-btn": ("v3_tool", "exam.export", ""),
    "qbank-saved-export-docx-btn": ("v3_tool", "exam.export", ""),
    "qbank-saved-export-pdf-btn": ("v3_tool", "exam.export", ""),
    "qbank-saved-delete-btn": ("v3_tool", "exam.reviewAction", "delete_exam"),
    "qbank-list-item-delete-btn": ("v3_tool", "exam.reviewAction", "delete_question"),
    "qbank-preview-delete-dynamic-btn": ("v3_tool", "exam.reviewAction", "delete_question"),
    "qbank-detail-save-btn": ("v3_tool", "exam.reviewAction", "patch_question"),
    "qbank-preview-edit-save-btn": ("v3_tool", "exam.reviewAction", "patch_question"),
    # Pricing / Profile (3)
    "pricing-voucher-apply-btn": ("v3_tool", "payment.manage", "validate_voucher"),
    "profile-save-btn": ("v3_tool", "account.manage", "update_profile"),
    "profile-revoke-confirm-btn": ("v3_tool", "account.manage", "revoke_sessions"),
    # Support (3)
    "support-ticket-submit-btn": ("v3_tool", "support.prepareTicket", "prepare"),
    "support-reply-send-btn": ("v3_tool", "support.prepareTicket", "reply"),
    "support-csat-submit-btn": ("v3_tool", "support.prepareTicket", "feedback"),
    # Upload (10) -> doc.manage
    "textbook-share-email-submit-btn": ("v3_tool", "doc.manage", "share_email"),
    "textbook-appeal-submit-btn": ("v3_tool", "doc.manage", "appeal"),
    "textbook-inspect-reprocess-banner-btn": ("v3_tool", "doc.manage", "reprocess"),
    "textbook-inspect-reprocess-btn": ("v3_tool", "doc.manage", "reprocess"),
    "textbook-lineage-set-default-item-btn": ("v3_tool", "doc.manage", "set_default_version"),
    "textbook-lineage-delete-item-btn": ("v3_tool", "doc.manage", "delete"),
    "textbook-delete-version-confirm-btn": ("v3_tool", "doc.manage", "delete"),
    "textbook-delete-lineage-confirm-btn": ("v3_tool", "doc.manage", "delete"),
    "textbook-my-cancel-item-btn": ("v3_tool", "doc.manage", "cancel_ocr"),
    "textbook-my-retry-item-btn": ("v3_tool", "doc.manage", "retry"),
    "textbook-ocr-confirm-proceed-btn": ("v3_tool", "doc.manage", "confirm_ocr"),
    "textbook-report-submit-btn": ("v3_tool", "doc.manage", "report"),
    # Q-Group & Study History
    "qgroup-composer-send-btn": ("v3_tool", "qgroup.sendMessage", ""),
    "qgroup-header-mute-btn": ("v3_tool", "qgroup.chatManage", "mute"),
    "qgroup-menu-mute-btn": ("v3_tool", "qgroup.chatManage", "mute"),
    "qgroup-menu-pin-btn": ("v3_tool", "qgroup.chatManage", "pin"),
    "qgroup-pinned-unpin-btn": ("v3_tool", "qgroup.chatManage", "pin_message"),
    "qgroup-details-delete-dm-btn": ("v3_tool", "qgroup.chatManage", "clear_messages"),
    "qgroup-menu-hide-group-btn": ("v3_tool", "qgroup.chatManage", "hide_chat"),
    "qgroup-menu-delete-dm-btn": ("v3_tool", "qgroup.chatManage", "hide_chat"),
    "qgroup-create-submit-btn": ("v3_tool", "qgroup.group", "create"),
    "qgroup-join-submit-btn": ("v3_tool", "qgroup.group", "join"),
    "group-invite-join-btn": ("v3_tool", "qgroup.group", "join"),
    "qgroup-details-invite-btn": ("v3_tool", "qgroup.group", "invite_member"),
    "qgroup-direct-add-lookedup-invite-btn": ("v3_tool", "qgroup.group", "invite_member"),
    "qgroup-direct-add-batch-invite-btn": ("v3_tool", "qgroup.group", "invite_member"),
    "qgroup-details-add-lookedup-btn": ("v3_tool", "qgroup.group", "add_member"),
    "qgroup-direct-add-lookedup-add-now-btn": ("v3_tool", "qgroup.group", "add_member"),
    "qgroup-direct-add-batch-add-btn": ("v3_tool", "qgroup.group", "add_member"),
    "qgroup-details-leave-btn": ("v3_tool", "qgroup.group", "leave"),
    "chat-header-leave-btn": ("v3_tool", "qgroup.group", "leave"),
    "qgroup-details-disband-btn": ("v3_tool", "qgroup.group", "disband"),
    "qgroup-menu-disband-group-btn": ("v3_tool", "qgroup.group", "disband"),
    "qgroup-settings-disband-btn": ("v3_tool", "qgroup.group", "disband"),
    "qgroup-transfer-disband-btn": ("v3_tool", "qgroup.group", "disband"),
    "qgroup-transfer-submit-btn": ("v3_tool", "qgroup.group", "transfer_owner"),
    "qgroup-details-save-btn": ("v3_tool", "qgroup.group", "update"),
    "qgroup-settings-save-btn": ("v3_tool", "qgroup.group", "update"),
    "qgroup-details-unfriend-btn": ("v3_tool", "qgroup.friend", "unfriend"),
    "chat-header-unfriend-btn": ("v3_tool", "qgroup.friend", "unfriend"),
    "qgroup-friend-lookedup-add-btn": ("v3_tool", "qgroup.friend", "send_request"),
    "qgroup-friend-batch-send-btn": ("v3_tool", "qgroup.friend", "send_request"),
    "qgroup-friend-lookedup-accept-btn": ("v3_tool", "qgroup.friend", "respond_request"),
    "study-history-quick-submit-btn": ("v3_tool", "studyGroup.manage", "assign_exam"),
    # Q-Group Integrated Study Groups (12)
    "qgroup-study-student-join-submit-btn": ("v3_tool", "studyGroup.manage", "join_group"),
    "qgroup-study-create-submit-btn": ("v3_tool", "studyGroup.manage", "create_group"),
    "qgroup-study-join-co-submit-btn": ("v3_tool", "studyGroup.manage", "join_as_lecturer"),
    "qgroup-study-member-invite-submit-btn": ("v3_tool", "studyGroup.manage", "invite_lecturer"),
    "qgroup-study-member-approve-all-btn": ("v3_tool", "studyGroup.manage", "approve_all"),
    "qgroup-study-ann-submit-btn": ("v3_tool", "studyGroup.manage", "post_announcement"),
    "qgroup-study-settings-regen-code-btn": ("v3_tool", "studyGroup.manage", "regenerate_code"),
    "qgroup-study-settings-pin-btn": ("v3_tool", "studyGroup.manage", "pin"),
    "qgroup-study-settings-archive-btn": ("v3_tool", "studyGroup.manage", "archive"),
    "qgroup-study-settings-delete-btn": ("v3_tool", "studyGroup.manage", "delete_group"),
    "qgroup-study-settings-leave-btn": ("v3_tool", "studyGroup.manage", "leave_group"),
    "qgroup-study-settings-save-btn": ("v3_tool", "studyGroup.manage", "update_group"),
    "textbook-my-delete-item-btn": ("v3_tool", "doc.manage", "delete"),
    "qgroup-study-member-approve-btn": ("v3_tool", "studyGroup.manage", "member_action"),
    "qgroup-study-member-reject-btn": ("v3_tool", "studyGroup.manage", "member_action"),
    "qgroup-unhide-group-item-btn": ("v3_tool", "qgroup.chatManage", "hide_chat"),
}


def _collect_unblocked_openapi_routes() -> set[tuple[str, str, str]]:
    from quanta_v3.openapi_bridge import _is_atomic_handled_route

    available: set[tuple[str, str, str]] = set()
    for svc_dir in SERVICES_DIR.iterdir():
        if not svc_dir.is_dir() or svc_dir.name == "ai-service":
            continue
        svc = svc_dir.name.replace("-service", "")
        for py in svc_dir.rglob("*.py"):
            txt = py.read_text(encoding="utf-8", errors="ignore")
            if "quanta_tool" not in txt:
                continue
            prefix_m = re.search(r'APIRouter\(\s*prefix\s*=\s*["\']([^"\']+)["\']', txt)
            prefix = prefix_m.group(1) if prefix_m else ""
            lines = txt.splitlines()
            for i, line in enumerate(lines, 1):
                if "quanta_tool" not in line:
                    continue
                block = "\n".join(lines[max(0, i - 6) : min(len(lines), i + 2)])
                m = re.search(r'@(?:app|router)\.(get|post|put|patch|delete)\(\s*["\']([^"\']+)["\']', block, re.IGNORECASE)
                if not m:
                    continue
                method = m.group(1).upper()
                raw_path = m.group(2)
                full_path = (
                    prefix.rstrip("/") + "/" + raw_path.lstrip("/")
                    if prefix and raw_path.startswith("/") and not raw_path.startswith(prefix)
                    else raw_path
                )
                if prefix and raw_path == "/":
                    full_path = prefix
                if not _is_atomic_handled_route(svc, method, full_path, full_path):
                    available.add((svc, method, full_path))
    return available


class TestUILedgerCoverage(unittest.TestCase):
    """Kiểm chứng Sổ cái UI Map & FE listeners trước khi đóng gói ONNX."""

    def test_ui_map_zone_graph_and_files_exist(self) -> None:
        raw = json.loads(UI_MAP_PATH.read_text(encoding="utf-8"))
        zones = raw.get("zones", {})
        elements = raw.get("elements", {})

        referenced_as_parent = {
            zdef.get("parentZone")
            for zdef in zones.values()
            if isinstance(zdef, dict) and zdef.get("parentZone")
        }
        zones_with_elements = {
            edef.get("zone")
            for edef in elements.values()
            if isinstance(edef, dict) and edef.get("zone")
        }

        missing_el_zones = [eid for eid, edef in elements.items() if edef.get("zone") not in zones]
        missing_parents = [z for z, zd in zones.items() if zd.get("parentZone") and zd["parentZone"] not in zones]
        missing_triggers = [
            (z, zd.get("openTriggerId"))
            for z, zd in zones.items()
            if zd.get("openTriggerId") and zd["openTriggerId"] not in elements
        ]
        orphan_zones = sorted(set(zones.keys()) - zones_with_elements - referenced_as_parent)
        missing_files = [
            (eid, edef.get("file"))
            for eid, edef in elements.items()
            if not edef.get("file") or not (ROOT / edef["file"]).exists()
        ]

        self.assertEqual(missing_el_zones, [], f"Elements referencing unknown zone: {missing_el_zones}")
        self.assertEqual(missing_parents, [], f"Zones referencing unknown parentZone: {missing_parents}")
        self.assertEqual(missing_triggers, [], f"Zones with missing openTriggerId: {missing_triggers}")
        self.assertEqual(orphan_zones, [], f"Orphan zones with 0 elements and 0 children: {orphan_zones}")
        self.assertEqual(missing_files, [], f"UI Map elements with missing file on disk: {missing_files}")

        # Khóa cứng scoping cho Diagram Studio & menu đính kèm Bước 3 (không rò sang màn khác hoặc global '*')
        diag_zone = zones.get("diagram.modal") or {}
        self.assertEqual(diag_zone.get("screen"), "review")
        self.assertEqual(diag_zone.get("parentZone"), "review.attach_menu")
        self.assertEqual(diag_zone.get("openTriggerId"), "review-editor-diagram-studio-btn")
        for attach_eid in ("review-editor-diagram-studio-btn", "review-editor-snipper-btn", "review-editor-upload-image-input"):
            self.assertEqual((elements.get(attach_eid) or {}).get("zone"), "review.attach_menu", attach_eid)
        self.assertEqual((elements.get("review-editor-attach-toggle-btn") or {}).get("zone"), "latex.toolbar")

    def test_ui_map_ai_callable_false_backed_by_real_tool(self) -> None:
        from quanta_v3.tools_catalog import V3_TOOLS

        raw = json.loads(UI_MAP_PATH.read_text(encoding="utf-8"))
        elements = raw.get("elements", {})
        false_ids = sorted(eid for eid, edef in elements.items() if edef.get("aiCallable") is False)
        self.assertTrue(false_ids, "Expected aiCallable=false elements in quantaUIAddressMap.json")

        executor_blob = "\n".join(
            p.read_text(encoding="utf-8", errors="ignore")
            for p in EXECUTORS_DIR.glob("*.py")
        )
        openapi_routes = _collect_unblocked_openapi_routes()

        unmapped_dead_ends: list[str] = []
        broken_backing: list[str] = []

        for eid in false_ids:
            if eid in EXPLICIT_UI_ONLY_EXEMPTIONS:
                continue
            spec = BACKED_AI_CALLABLE_FALSE.get(eid)
            if not spec:
                unmapped_dead_ends.append(eid)
                continue
            kind, target, sub_op = spec
            if kind == "openapi":
                svc, route = target.split(":", 1)
                if (svc, sub_op.upper(), route) not in openapi_routes:
                    broken_backing.append(f"{eid} -> OpenAPI {sub_op} {svc}:{route} missing/blocked")
            elif kind == "v3_tool":
                tool_def = V3_TOOLS.get(target)
                if not tool_def:
                    broken_backing.append(f"{eid} -> V3_TOOL '{target}' missing")
                    continue
                if sub_op:
                    props = tool_def["schema"].properties or {}
                    op_enum_text = " ".join(
                        f"{getattr(props.get(k), 'description', '') or ''} {' '.join(str(x) for x in (getattr(props.get(k), 'enum', None) or []))}"
                        for k in ("action", "operation", "reviewAction", "mode")
                    )
                    if sub_op not in op_enum_text:
                        broken_backing.append(
                            f"{eid} -> {target} schema missing sub_op '{sub_op}' (declared: '{op_enum_text.strip()}')"
                        )
                    elif f'"{sub_op}"' not in executor_blob and f"'{sub_op}'" not in executor_blob:
                        broken_backing.append(f"{eid} -> executors/*.py missing handler for '{sub_op}'")
            else:
                broken_backing.append(f"{eid} -> unknown backing kind '{kind}'")

        failures = []
        if unmapped_dead_ends:
            failures.append(f"Unbacked aiCallable=false buttons ({len(unmapped_dead_ends)}): {unmapped_dead_ends}")
        if broken_backing:
            failures.append(f"Broken V3_TOOLS/OpenAPI backing ({len(broken_backing)}): {broken_backing}")
        self.assertEqual(failures, [], "\n".join(failures))

    def test_fe_listener_and_mount_safety_contracts(self) -> None:
        errors: list[str] = []

        qbank_txt = (ROOT / "src/components/QuestionBankScreen.tsx").read_text(encoding="utf-8")
        qbank_hooks_path = ROOT / "src/components/questionbank/useQuestionBankQuantaHooks.ts"
        qbank_listener_txt = (
            qbank_hooks_path.read_text(encoding="utf-8")
            if qbank_hooks_path.exists() and "quanta:qbank-action" in qbank_hooks_path.read_text(encoding="utf-8")
            else qbank_txt
        )
        m_qbank = re.search(
            r"useEffect\(\s*\(\)\s*=>\s*\{\s*const onQBankAction[\s\S]*?window\.addEventListener\('quanta:qbank-action'[\s\S]*?\}\s*(,?)\s*(?:\[[^\]]*\])?\s*\);",
            qbank_listener_txt,
        )
        if not m_qbank:
            errors.append("QuestionBankScreen.tsx / useQuestionBankQuantaHooks.ts: missing quanta:qbank-action useEffect block")
        elif ", [" not in m_qbank.group(0) and ",[" not in m_qbank.group(0):
            errors.append("QuestionBankScreen.tsx / useQuestionBankQuantaHooks.ts: quanta:qbank-action useEffect is missing dependency array -> re-subscribes every render")

        sidebar_txt = (ROOT / "src/components/Sidebar.tsx").read_text(encoding="utf-8")
        m_billing = re.search(r"const handleOpenBilling\s*=\s*\(([^)]*)\)\s*=>\s*\{[\s\S]*?\};", sidebar_txt)
        if not m_billing:
            errors.append("Sidebar.tsx: missing handleOpenBilling listener")
        elif not m_billing.group(1).strip() or "detail" not in m_billing.group(0):
            errors.append("Sidebar.tsx: handleOpenBilling ignores CustomEvent detail (tab/orderFilterTab dropped)")

        doc_cmd_txt = "\n".join(
            p.read_text(encoding="utf-8")
            for p in sorted((ROOT / "src/services/quantaCommands").glob("docAndSupportCommands*.ts"))
        )
        m_reproc = re.search(r"if \(action === 'reprocess'\)[\s\S]*?status:\s*'reprocessing'", doc_cmd_txt)
        if not m_reproc or "quanta:textbook-sync" not in m_reproc.group(0):
            errors.append("docAndSupportCommands.ts: doc.manage action='reprocess' does not emit quanta:textbook-sync")

        exam_cmd_txt = "\n".join(
            p.read_text(encoding="utf-8")
            for p in sorted((ROOT / "src/services/quantaCommands").glob("examCommands*.ts"))
        )
        m_rev = re.search(
            r"await navigateToScreen\(reviewTargetScreen\);[\s\S]{0,2000}?SELECT_QUESTION",
            exam_cmd_txt,
        )
        if not m_rev or "waitForCondition" not in m_rev.group(0) or "review-main-workspace" not in m_rev.group(0):
            errors.append("examCommands.ts: exam.review dispatches SELECT_QUESTION after navigateToScreen('review') without waiting for review-main-workspace mount")

        self.assertEqual(errors, [], "\n".join(errors))


if __name__ == "__main__":
    unittest.main()
