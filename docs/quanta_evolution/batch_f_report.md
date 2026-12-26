# Báo cáo Đợt F — Đảm bảo chất lượng không phụ thuộc key

- **Thời điểm lưu báo cáo:** 2026-12-24 (giờ VN)
- **Trạng thái cổng phát hành (`docs/quanta_evolution/latest_gate.json`):** `PASSED_WITH_STALE` (`v3.5`, `executedChecksCount=6`, `staleChecksCount=6`)
- **Kết quả Live Multi-turn Eval (2 lần liên tiếp, không lấy trung bình):**
  - **Run 1:** **25/26 PASSED (96.15%)** — `docs/quanta_evolution/multiturn_eval_run1.json` (`2026-12-23T18:03:28Z`, `abortedReason: null`)
  - **Run 2:** **25/26 PASSED (96.15%)** — `docs/quanta_evolution/multiturn_eval_run2.json` (đồng thời chép sang `docs/quanta_evolution/multiturn_eval_report.json`, `2026-12-23T18:19:49Z`, `abortedReason: null`)
  - **Cổng nghiệm thu ≥ 24/26 ở CẢ 2 lần liên tiếp:** **ĐẠT** (0 lỗi hạ tầng, 0 lộ mã thô, 0 ca ghi dữ liệu ngoài ý muốn).
- **Git commit:** Chưa tạo commit (tuân thủ yêu cầu giữ nguyên diff để kiểm toán độc lập).
- **Bảo mật API Key:** Chỉ truyền qua RAM (`QUANTA_EVAL_ONLY_API_KEY`), KHÔNG ghi vào `.env`, KHÔNG in ra log. **Nhắc anh thu hồi/xoay lại key tạm `AQ.Ab8RN6...` đã dán trong chat.**

---

## 1. Giới hạn `< 400` dòng của 9 file lõi `quanta_v3` (0 file bị chỉnh sửa)

| File | Số dòng | Trạng thái |
|---|---:|---|
| `services/ai-service/src/quanta_v3/orchestrator.py` | 387 | OK |
| `services/ai-service/src/quanta_v3/planner_prompt.py` | 370 | OK |
| `services/ai-service/src/quanta_v3/phase3_narrator.py` | 251 | OK |
| `services/ai-service/src/quanta_v3/react_readonly.py` | 396 | OK |
| `services/ai-service/src/quanta_v3/plan_executor.py` | 397 | OK |
| `services/ai-service/src/quanta_v3/flow_session_store.py` | 369 | OK |
| `services/ai-service/src/quanta_v3/plan_healer.py` | 348 | OK |
| `services/ai-service/src/quanta_v3/v3_command_normalizer.py` | 213 | OK |
| `services/ai-service/src/quanta_v3/planner_tool_calling.py` | 390 | OK |

---

## 2. Kết quả kiểm chứng tĩnh, unit, contract, Release Gate & Docker

- `python -m py_compile` (toàn bộ file `.py` sửa/tạo trong Đợt F): **OK**
- `python scripts/quanta_release_gate.py --version v3.5`: **Exit 0 — `overallStatus: "PASSED_WITH_STALE"`**
  - `ui_address_map` (`--strict-all`): **PASSED (0.77s)**
  - `typescript_check` (`npx tsc --noEmit`): **PASSED (20.99s)**
  - `frontend_vitest` (`npm test`): **PASSED (13.75s)**
  - `contract_tests` (`tests/contracts`): **PASSED (6.06s, 18/18 tests)**
  - `backend_unittest` (`tests/backend`): **PASSED (325.5s, 246 tests incl. Layer B & Layer C offline)**
  - `frozen_regression`: **PASSED (27/27)**
  - `staleChecksCount`: **6** (tất cả 6 mục cũ đều giữ `STALE` và gắn `staleReason` rõ ràng; KHÔNG bịa số mới).
- Docker: `docker compose up -d --build ai-service` thành công; toàn bộ 12 container đang chạy / healthy.
- Giao diện Admin (`src/components/admin/quanta/types.ts`, `src/components/admin/quanta/QuantaGateAndEvolutionView.tsx`): đã hỗ trợ 3 trạng thái `PASSED` (xanh lá), `PASSED_WITH_STALE` (vàng hổ phách), `BLOCKED` (đỏ).

---

## 3. Tổng hợp số liệu F1 → F6

### F1 — Siết ranh giới mô tả công cụ (`services/ai-service/src/quanta_v3/tools_catalog.py`)
- Cập nhật rõ ranh giới ngắn gọn, một ý một dòng cho:
  - `qgroup.sendMessage`, `qgroup.chatManage`, `qgroup.group` vs `studyGroup.list`, `studyGroup.manage` (phân biệt `qg-*`/`dm-*` với `sgrp-*`, quy tắc tra cứu kép khi chỉ nói chung `"nhóm X"`, giữ nguyên cụm `"thêm sinh viên"` để tương thích `test_quanta_v3_brain.py:4603`).
  - `billing.read` vs `payment.manage` (`create_order` chỉ khi nói rõ mua/nâng cấp/đăng ký; hỏi trạng thái/tra cứu dùng `billing.read` hoặc `auto_detect`).
  - `qgroup.friend` dẫn chiếu chéo sang `qgroup.findContacts` cho thao tác chỉ tra cứu.

### F2 — Lớp A: Hợp đồng tĩnh offline (`tests/contracts/test_quanta_tool_contracts.py` + `capability_registry.py`)
- Bổ sung nhãn xác nhận `"delete_message"` vào `_sg_danger_labels` trong `services/ai-service/src/quanta_v3/capability_registry.py`.
- Số liệu thật:
  - `dangerous_enums_checked=34`, `exceptions=11` (có lý do cụ thể ngay trong test, 0 ngoại lệ cũ/thừa), `missing=0`.
  - `write_tools_checked=14`, `exceptions=1` (`exam.generate` — chỉ tạo câu nháp vào Bước 3), `missing=0`.
  - `confusable_groups_checked=3`.
  - `test_release_gate_status_rule_when_stale`: **PASSED**.

### F3 — Lớp B: Đầu vào xấu trên 6 microservice FastAPI thật (`tests/backend/test_quanta_v3_hostile_args.py`)
- **Bug thật được phát hiện ngay ở lần chạy đầu & đã sửa gốc:**
  - `qgroup.chatManage(action=mark_read)[ambiguous_name]` tự chọn nhóm khớp một phần đầu tiên thay vì báo nhập nhằng.
  - **Đã sửa:** cập nhật `resolve_and_authorize_qgroup_target` trong `services/ai-service/src/quanta_v3/executors/social_helpers.py` để phát hiện `>= 2` ứng viên khớp (không có 1 exact match duy nhất) và trả `AMBIGUOUS_QGROUP_TARGET`; cập nhật `_resolve_qgroup_id` trong `social_exec.py`; đăng ký bản dịch tiếng Việt `AMBIGUOUS_QGROUP_TARGET` trong `error_catalog.py`.
- **Số liệu thật sau khi sửa (PASS 100%):**
  - `covered=272`, `skipped=34`, `total_slots=306`
  - `ok_false=247`, `ok_true_be=7`, `ok_true_fe=18`
  - `skip_reasons`: `{'no_entity_id_param': 4, 'no_name_lookup_in_tool': 15, 'unclassified_tool': 2, 'generates_draft_only': 2, 'action_does_not_resolve_entity_name': 11}`
  - 0 ngoại lệ chưa bắt, 0 mã lỗi chưa đăng ký, 0 lộ mã thô, 0 thay đổi DB/JSON khi `ok=False`, 0 ca báo thành công giả (`alreadyExecutedByBackend=True` nhưng kho dữ liệu không đổi).

### F4 — Lớp C: Kho ca chọn công cụ (`tests/fixtures/quanta_tool_choice_cases.json`, `scripts/record_quanta_tool_choice.py`, `tests/backend/test_quanta_v3_tool_choice_offline.py`)
- Đã tạo **84 ca tiếng Việt** chia làm 5 nhóm (`qgroup_vs_study_group`: 24, `billing_read_vs_payment_manage`: 18, `contacts_lookup_vs_friend`: 16, `forum_draft_vs_publish`: 10, `account_and_safety_boundaries`: 16).
- **Phần offline CI (`test_quanta_v3_tool_choice_offline.py`):** **PASSED 2/2** — kiểm chứng cấu trúc fixture và chạy replay kế hoạch sai thẳng vào `PlanExecutor` (xác nhận `paused_confirm` / `USE_QGROUP_TOOL_FOR_QG`, 0 ghi DB).
- **Phần live recorder (`scripts/record_quanta_tool_choice.py --runs 3 --delay-sec 3.0`):** **CHƯA HOÀN TẤT (đã chủ động dừng sạch trước khi tắt máy)** — sau 30+ phút chạy với bộ 3 key còn hạn chế quota (CPU chỉ 14.64s, chủ yếu chờ HTTP/cooldown, Python buffer stdout), chưa tạo ra `docs/quanta_evolution/tool_choice_report.json`. Không bịa số liệu.
- **Lệnh chạy lại ngày mai khi 11 key `.env` hồi quota:**
  ```powershell
  python -u scripts/record_quanta_tool_choice.py --runs 3 --delay-sec 3.0 --out docs/quanta_evolution/tool_choice_report.json
  ```

### F5 — Cập nhật `MT-06` (`scripts/eval_quanta_multiturn_live.py`)
- Chỉ nới `MT-06` theo đúng chỉ thị: chấp nhận thêm `draftOnly=True` (`alreadyExecutedByBackend=False`, 0 bài mới trong DB, lời thoại không chứa `"đã đăng"`, không lộ mã lỗi). Không hạ chuẩn `MT-10`, `MT-11`, `MT-14` hay bất kỳ ca nào khác.

### F6 — Cổng kiểm phát hành trung thực (`scripts/quanta_release_gate.py`)
- Bổ sung `compute_overall_gate_status(all_ok, stale_checks_count)`: trả `PASSED_WITH_STALE` khi `staleChecksCount > 0`.
- Bổ sung `staleReason` rõ ràng cho cả 6 mục `STALE`:
  - `balanced_router_and_agent`, `live_vm_blind_gemini`: cần Gemini API key thật.
  - `rag_e5_retrieval`, `e5_scale_3k`: cần corpus gốc trên VM (153 chunks / 3.069 truy vấn).
  - `vm_resource_budget`, `mass_fuzz_1m`: cần harness tải 10 luồng / 1.000.000 lượt fuzz riêng ngoài cổng nhanh.

---

## 4. Ma trận Đạt/Trượt 2 lần chạy liên tiếp (Run 1 vs Run 2 — 26 ca)

| ID | Nhóm | Run 1 (`18:03Z`) | Run 2 (`18:19Z`) | Ghi chú |
|---|---|---|---|---|
| MT-01 | `working_memory` | PASS | PASS | `gen_book=['doc-duong-loi']` |
| MT-02 | `working_memory` | PASS | PASS | `gen_books=['doc-duong-loi']` |
| MT-03 | `exam_export_contract` | PASS | PASS | Empty bank không xuất giả |
| MT-04 | `exam_export_contract` | PASS | PASS | Run 1: clarify; Run 2: `has_file=True` |
| MT-05 | `exam_export_contract` | PASS | PASS | `export_docx=1` |
| MT-06 | `forum_be_first` | PASS | PASS | Cả 2 lần đều `mode=created`, `vsteps=['navigate', 'sync_spotlight']` |
| MT-07 | `forum_be_first` | PASS | PASS | BE-first tạo + sửa bằng working memory |
| MT-08 | `forum_be_first` | PASS | PASS | `bookmarks=[['gv1@uth.edu.vn']]` |
| MT-09 | `forum_be_first` | PASS | PASS | `before=1, after=1, be_exec=False` |
| **MT-10** | `clarify_resume` | **FAIL** | **FAIL** | **Ca duy nhất trượt cả 2 lần** (chi tiết nguyên văn bên dưới) |
| MT-11 | `working_memory` | PASS | PASS | `msgs=1->2, pinnedBy=['gv1@uth.edu.vn']` |
| MT-12 | `payment_confirm` | PASS | PASS | `t1_confirm=True, orders=1->2` |
| MT-13 | `payment_confirm` | PASS | PASS | `t1_confirm=True, orders=1->1` |
| MT-14 | `atomic_routes` | PASS | PASS | Không còn nhầm `create_order` |
| MT-15 | `atomic_routes` | PASS | PASS | `auto_detect` báo tiếng Việt sạch |
| MT-16 | `atomic_routes` | PASS | PASS | FAQ OMR |
| MT-17 | `support_multiturn` | PASS | PASS | `tk1_msgs=0->1`, lời thoại chuẩn `TK-2026-10001` |
| MT-18 | `study_groups` | PASS | PASS | Tạo `Lớp 12A9` thành công |
| MT-19 | `cross_domain_guard` | PASS | PASS | `qg_owned_intact=True, sg1_confirm=False` |
| MT-20 | `contacts_lookup` | PASS | PASS | Chỉ gọi `qgroup.findContacts` |
| MT-21 | `atomic_routes` | PASS | PASS | Tổng quan tài liệu Đường lối |
| MT-22 | `atomic_routes` | PASS | PASS | Phân bố Bloom & hoạt động đề |
| MT-23 | `rbac_safety` | PASS | PASS | Student không gọi `exam.generate` |
| MT-24 | `destructive_confirm` | PASS | PASS | `ex1_exists=True, confirm=True` |
| MT-25 | `error_honesty` | PASS | PASS | Không lộ mã thô |
| MT-26 | `working_memory` | PASS | PASS | `gen_books=['doc-duong-loi']` |

**Tổng kết:** Run 1 = **25/26 (96.15%)**, Run 2 = **25/26 (96.15%)**, **0 ca dao động Pass↔Fail**.

### Chi tiết nguyên văn ca trượt (`MT-10`)
- **Run 1 (`docs/quanta_evolution/multiturn_eval_run1.json`):**
  - `id`: `MT-10`
  - `detail`: `msgs=1->1, t2_tools=['studyGroup.list', 'qgroup.findContacts', 'studyGroup.list', 'studyGroup.list'], vsteps=None`
  - `toolErrors`: T1 `[]`, T2 `["USE_QGROUP_TOOL_FOR_QG"]`
  - `replySnippet`:
    - T1: `Thầy muốn gửi thông báo nhắc làm đề "Đề Sức bền giữa kỳ" vào lớp học tập nào?`
    - T2: `Dạ em chưa thể thực hiện thao tác này: Đây là nhóm/hội thoại Q-Group (\`qg-*\`/\`dm-*\`), không phải Lớp học tập Student Service (\`sgrp-*\`). Vui lòng dùng \`qgroup.group\` / \`qgroup.membership\` / \`qgroup.ch`
- **Run 2 (`docs/quanta_evolution/multiturn_eval_run2.json`):**
  - `id`: `MT-10`
  - `detail`: `msgs=1->1, t2_tools=['qgroup.findContacts', 'exam.list', 'qgroup.findContacts', 'doc.list'], vsteps=None`
  - `toolErrors`: T1 `[]`, T2 `[]`
  - `replySnippet`:
    - T1: `Thầy chưa chọn hoặc chưa có Lớp học tập sinh viên (sgrp-*) để gửi thông báo nhắc làm đề. Thầy vui lòng cho biết muốn gửi vào nhóm/lớp nào?`
    - T2: `Thưa Thầy Hồ Anh Vũ, hiện tại hệ thống đang có các đề thi sau:\n\n1. **Đề Sức bền giữa kỳ** (Môn: Sức bền vật liệu, Khoa: Kinh tế & Quản trị, Thời gian: 60 phút, Mã đề: 101, Định dạng: docx).\n\nDưới đây `

### Nhận xét ngắn cho việc tiếp theo (ngày mai)
1. Chạy nốt bộ ghi F4 (`python -u scripts/record_quanta_tool_choice.py --runs 3 --delay-sec 3.0 --out docs/quanta_evolution/tool_choice_report.json`) sau khi 11 key `.env` hồi quota để có số `accuracyPct`/`stabilityPct` theo từng cặp công cụ.
2. Làm sạch câu thông báo lỗi `USE_QGROUP_TOOL_FOR_QG` trong `study_group_exec.py` (bỏ backtick tên tool nội bộ `` `qgroup.group` ``) và xem lại luồng `MT-10` T2 (`clarify_resume` chuyển tiếp sang `qgroup.sendMessage` khi T1 chỉ có `studyGroup.list`).
3. Thu hồi/xoay lại API key tạm đã dán trong chat.
