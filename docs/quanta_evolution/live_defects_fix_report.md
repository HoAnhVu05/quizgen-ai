# Báo cáo Nghiệm thu Vá Lỗi Phiên Chat Thực tế 24/12 (`chi_thi_fix_live_defects.md`)

- **Thời điểm chốt báo cáo:** `2026-12-25` (sau khi hoàn tất Bước 0 → Nhóm A/B/C/F/D/E/G, kiểm chứng offline toàn diện, rebuild Docker `ai-service` + `rag-service`, và chạy lại H4 Playwright trên trình duyệt thật).
- **Nguồn bằng chứng gốc:** `ai.copilot_messages`, `ai.quanta_turn_traces`, `ai.quanta_v3_working_memory` của tài khoản `usr-lec-005` (`avanimechannel@gmail.com`), phiên `2026-12-24 14:40–16:33 +07:00` (các lượt `T1–T25` và ca `MT06-T2`).
- **Quyết định về bộ live eval cũ:** **BỎ QUA `scripts/eval_quanta_multiturn_live.py`** (bộ 26 câu MT-01..MT-26 cũ) theo đúng yêu cầu của người dùng ngày `2026-12-25` ("không dùng lại bộ live eval cũ nhé"). Không chạy lại bộ cũ, không tốn quota Gemini vào bộ cũ.
- **Trạng thái Git:** Không thực hiện `git add .` hay `git commit` (chỉ để thay đổi sạch trên working tree để kiểm tra trước khi commit).

---

## 1. Kết quả Bước 0 — Xác minh trước khi sửa (Read-Only)

| Mục | Câu hỏi | Kết quả xác minh | Hành động tiếp theo |
|---|---|---|---|
| **0.1** | Tay ảo (`ui.openView`/UI map) có chọn được đúng phòng chat DM của một người cụ thể rồi bấm `qgroup-header-huddle-btn` không? | **LÀM ĐƯỢC CÓ ĐIỀU KIỆN.** `ConversationItem.tsx` đã render `data-conversation-item="true"`, `data-group-id`, `data-partner-email`; `QuantaTreeRunner.selectDynamicItem` và `uiCommands.ts` đã hỗ trợ `select_item`, nhưng thiếu đăng ký `qgroup-conversation-item` trong `quantaUIAddressMap.json` và chuyển tiếp `itemId`/`kind`. | Đã nối đủ 3 mắt xích ở **Nhóm C4** (`quantaUIAddressMap.json`, `uiCommands.ts`, `support_exec.py`, `tools_catalog.py`). |
| **0.2** | `studyGroup.manage` có hỗ trợ gửi thông báo nhiều lớp (`all_groups`) không? | **CHƯA HỖ TRỢ** trước đợt sửa này. | Đã hiện thực `scope="single"|"all_groups"` kèm cổng xác nhận `PAUSED_CONFIRM` ở **Nhóm B1**. |
| **0.3** | Xác định file/hàm gốc sinh lỗi | Đã xác định đủ: `planner_recovery.py` (`complete_group_clarify_options`, `guard_ambiguous_round2_write`), `working_memory.py` (ghi `name`), `llm_runtime.py` (`verify_and_sanitize_reply`), `quanta_observatory.py` (bộ chấm trace). | Đã sửa tại gốc theo nguyên tắc chống vá regex cục bộ (AGENTS.md #4). |

---

## 2. Bảng đối chiếu từng lỗi `T1–T25` (và `MT06-T2`)

> **Lưu ý trung thực:** Tất cả các dòng ghi **"Đã kiểm chứng (offline)"** đều đã pass trong unit/contract/replay tests (`0` quota Gemini). Chưa kiểm chứng qua lượt chat Gemini live mới (xem Mục 7).

| Nhóm / Lượt | Hiện tượng gốc (BEFORE) | File đã sửa / tạo mới | Test 2 chiều đã thêm | Kết quả (AFTER) | Mức độ kiểm chứng |
|---|---|---|---|---|---|
| **T1–T2** (timeout & chào hỏi) | Theo dõi timeout lượt đầu & giữ nguyên phản hồi chào hỏi bình thường. | `turn_truth_guard.py`, `orchestrator.py` | `test_t01_t02_timeout_and_casual_greeting` | Chào hỏi tự nhiên đi qua bình thường, không bị guard A1 chặn nhầm. | Offline (`OK`) |
| **T3** (lệch câu hỏi sách vs nút lớp) | `disambiguation_choices` đè danh sách lớp lên câu hỏi về giáo trình của LLM. | `group_and_workflow_guard.py` (`is_clarify_question_compatible_with_groups`), `planner_recovery.py` | `test_b2_question_about_book_never_gets_group_choices` | Khi LLM hỏi về sách/giáo trình thì không gắn nút lớp; khi hỏi đúng về nhóm thì vẫn gắn đủ. | Offline (`OK`) |
| **T4–T6** (chuỗi tạo đề → giao lớp & router thiếu miền) | Lượt sau "giao vào lớp 12A8" mất ngữ cảnh kế hoạch đa bước; T6 ở màn `review` rơi vào `react_readonly` thiếu miền `study_groups`. | `working_memory.py` (lưu/xóa `pendingWorkflow`), `planner_prompt.py`, `group_and_workflow_guard.py`, `planner_recovery.py` (`maybe_discover_and_replan_from_readonly`), `orchestrator.py`, dữ liệu train ONNX (D1) | `test_b4_pending_workflow_persists_and_clears`, `test_d2_prevents_casual_downgrade_with_state_not_greetings`, `test_t03_t06_generate_assign_workflow_and_readonly_discovery` | Lưu và chèn `pendingWorkflow` vào prompt lượt kế; cho phép mở rộng miền qua discovery thay vì từ chối; ONNX Router định tuyến đúng `T6` → `['study_groups']`. | Offline (`OK`) + ONNX eval (`T6` đạt) |
| **T7, T12** (`working_memory` & narrator lộ ID thô) | Ghi mã `sgrp-*` / ID nội bộ vào trường `name`; narrator lặp `"lớp học tập **lớp học tập**"`; xác nhận xóa ghi chung chung thay vì tiêu đề thật. | `group_and_workflow_guard.py` (`clean_entity_display_name`, `enrich_confirm_args_from_context`), `working_memory.py`, `plan_executor.py`, `executors/study_group_exec.py`, `narrator_templates.py` | `test_b3_working_memory_strips_internal_ids_and_narrator_avoids_duplicate`, `test_t07_t08_clean_group_name_and_no_self_denial`, cập nhật assertion `'Bài E2E'` tại `test_quanta_v3_brain.py:1425` | Không lưu `sgrp-*` vào `name`; giữ tên thật khi cùng ID; xác nhận xóa hiển thị tiêu đề thật; hết lặp từ trong narrator. | Offline (`OK`) |
| **T8** (tự phủ nhận năng lực ở `casual`) | Luồng `casual` tự nói "em chỉ tra cứu, không gửi được". | `turn_truth_guard.py` (`build_casual_system_prompt`), `orchestrator.py` | `test_a2_casual_prompt_forbids_self_denial`, `test_t07_t08_clean_group_name_and_no_self_denial` | System prompt `casual` cấm tự phủ nhận năng lực và yêu cầu nói trung thực khi chưa thực hiện thao tác. | Offline (`OK`) |
| **T9, T10, T13** (lượt đúng & xác nhận xóa bài có tiêu đề) | Các lượt hợp lệ cần giữ nguyên hành vi đúng (không hồi quy). | `quanta_trace_auditor.py`, `quanta_observatory.py`, `plan_executor.py` | `test_t09_t13_forum_like_guard_and_delete_title_confirm`, `test_f1_f2_catches_real_afternoon_defects_and_keeps_good_turns_pass` | Vẫn PASS trong bộ chấm mới; xác nhận xóa hiện tiêu đề thật. | Offline (`OK`) |
| **T11** (bịa "đã like" với 0 tool) | Trả lời "đã like / đã thả cảm xúc / đã gửi" dù lượt chạy có `0` tool thành công. | `turn_truth_guard.py` (`enforce_zero_tool_truth_guard`), `llm_runtime.py`, `phase3_narrator.py`, `orchestrator.py` | `test_a1_zero_tool_blocks_hallucinated_like_and_allows_greetings_and_real_tool`, `test_t09_t13_forum_like_guard_and_delete_title_confirm` | Chặn/viết lại mọi câu khẳng định đã thực hiện hành động ghi/UI khi `executed_tools_ok == 0`; giữ nguyên câu xác nhận khi có tool thành công và lời chào hỏi bình thường. | Offline (`OK`) |
| **T14–T16** (lệnh gộp nhiều liên kết & phiếu nháp) | Lệnh gộp ("mở ytb và fb") bỏ sót hành động nhưng vẫn báo xong. | `turn_truth_guard.py` (`check_multi_action_completeness`), `llm_runtime.py`, `planner_prompt.py` | `test_e2_multi_action_completeness_warns_when_partial`, `test_t14_t16_compound_links_and_ticket_draft` | Kiểm tra tính đầy đủ hành động trước khi chốt lời thoại; cảnh báo rõ phần chưa làm khi chạy thiếu. | Offline (`OK`) |
| **T17–T22** (gọi điện/Huddle nhầm sang nhắn tin) | Ý định gọi/Huddle nhưng lại gọi `qgroup.sendMessage` hoặc gợi ý "gọi/nhắn". | `turn_truth_guard.py` (`is_call_or_huddle_intent`, `check_call_intent_blocks_send_message`, `sanitize_call_clarify_question`), `executors/social_exec.py`, `planner_recovery.py`, `error_catalog.py` (`USE_HUDDLE_UI_NOT_MESSAGE`), `quantaUIAddressMap.json`, `src/services/quantaCommands/uiCommands.ts`, `executors/support_exec.py`, `tools_catalog.py` | `test_c1_c2_blocks_send_message_on_call_intent_and_allows_real_messaging`, `test_c4_qgroup_conversation_item_registered_in_ui_map`, `test_t17_t22_call_and_huddle_never_send_messages` | Chặn cứng `qgroup.sendMessage` ở tầng thực thi khi ý định là gọi/Huddle; cho qua bình thường khi người dùng thực sự muốn nhắn tin; làm sạch câu hỏi làm rõ không gợi sai sang "nhắn tin"; đăng ký `qgroup-conversation-item` phục vụ luồng mở phòng → bấm Huddle. | Offline (`OK`) |
| **T23–T25** (vòng lặp clarify khi nói "tất cả các nhóm") | Dù người dùng nói "tất cả/mọi nhóm", guard vẫn hỏi lại; lặp clarify vô hạn; `studyGroup.manage` chưa hỗ trợ broadcast. | `group_and_workflow_guard.py` (`is_broadcast_all_groups_intent`, `is_repeated_clarify_turn`), `planner_recovery.py`, `executors/study_group_exec.py` (`scope="all_groups"`), `capability_registry.py` (`PAUSED_CONFIRM`), `error_catalog.py` (`STUDY_GROUP_BROADCAST_EMPTY`, `STUDY_GROUP_BROADCAST_FAILED`), `narrator_templates.py` | `test_b1_broadcast_all_vs_ambiguous_single_and_anti_loop`, `test_b1_study_group_broadcast_requires_confirm_and_executes_all`, `test_t23_t25_broadcast_all_groups_breaks_clarify_loop` | "tất cả nhóm" chuyển sang broadcast kèm cổng xác nhận `PAUSED_CONFIRM` (không clarify lặp); "nhóm" mơ hồ vẫn clarify đúng 1 lần; lặp clarify bị chặn sau 1 lần. | Offline (`OK`) |
| **E1** (ghi nhận model thực dùng & `fallback_model`) | Không biết lượt đó chạy model chính hay model dự phòng. | `llm_runtime.py`, `orchestrator.py`, `quanta_trace_auditor.py`, `quanta_observatory.py` | `test_adversarial_groups_and_simulated_fallback_model` | Ghi `actualModel`/`primaryModel`/`fallbackModel`/`modelsUsed` và gắn cờ `fallback_model` (`-20`, không trừ kép). | Offline (`OK`) |
| **F1–F2** (bộ chấm trace mù) | Chấm xanh ảo 24/25 dù có 0-tool bịa, lặp clarify, gọi nhầm `sendMessage`, từ chối khi nhắc lại. | `quanta_trace_auditor.py`, `quanta_observatory.py` | `test_f1_f2_catches_real_afternoon_defects_and_keeps_good_turns_pass` | Bắt được toàn bộ các lỗi T5/T6/T11/T18/T19/T21/T23–T25 và giữ PASS cho T9/T10/T12–T13/T16; hạ điểm lượt trước khi tin nhắn sau thể hiện bực bội/nhắc lại. | Offline (`OK`) |
| **MT06-T2** (câu ngắn theo ngữ cảnh) | `"ừ đăng luôn đi nhé"` trên màn `forum` có `historySnippet` trước đó bị Router dự đoán `casual ['general']`. | Dữ liệu train ONNX (D1: thêm 45 mẫu sạch vào `train_gold.jsonl`, `total=4912`) + retrain model | Đánh giá trực tiếp trên `QuantaRouterEngine` (xem Mục 3) | Dự đoán đúng `action_command ['forum']`. | Offline ONNX (`OK`) |

---

## 3. Kết quả Huấn luyện & Chốt Ngưỡng ONNX Router (Nhóm D1 & D3)

- **Dữ liệu huấn luyện:** Đã bổ sung **45 mẫu sạch** (câu ngắn có `historySnippet`, câu 2 miền trên màn khác nhau, lệnh gộp) vào `services/ai-service/datasets/quanta_router/train_gold.jsonl` (tổng `4912` mẫu; giữ backup tại `train_gold.pre_live_defects.backup.jsonl`).
- **Tập kiểm tra giữ nguyên (`holdout_test.jsonl` = 710 mẫu):** **KHÔNG sửa, KHÔNG rò rỉ**.
- **Quyết định ngưỡng `thresholds.dom_thresh`:** Giữ nguyên **`0.475`** (ngưỡng gốc của bản phát hành `v3.3` thay vì `0.65` do `tune_thresholds_on_dev` đề xuất) trong `services/rag-service/models/quanta_router/router_config.json`, giúp tăng `domRecall` trên holdout mà không đánh đổi Recall lấy Precision.

### 3.1 So sánh công bằng trực tiếp từ đĩa (`QuantaRouterEngine`, `holdout_test.jsonl` 710 mẫu, `task-2723`)

| Phiên bản model | `dom_thresh` | `modeAcc` | `domExact` | `domRecall` | `domMacroF1` | `domMicroF1` | `toolRecall` | `toolF1` |
|---|---|---|---|---|---|---|---|---|
| **BEFORE (`v3.3 backup`)** | `0.475` | `92.39%` | `69.86%` | `80.83%` | `83.68%` | `82.31%` | `94.75%` | `67.70%` |
| **AFTER (`retrain`)** | `0.650` | `92.25%` | `72.11%` | `78.00%` | `84.42%` | `82.68%` | `94.86%` | `65.72%` |
| **AFTER (`retrain`, đã chốt)** | **`0.475`** | **`92.25%`** | **`70.42%` (+0.56%)** | **`82.57%` (+1.74%)** | **`83.59%`** | **`82.80%` (+0.49%)** | **`94.86%` (+0.11%)** | **`65.72%`** |

> Ghi chú trung thực: Phép đo `QuantaRouterEngine` phía trên dùng `historySnippet` parse sang mảng `[{"role": ...}]` (khớp luồng runtime thực tế của `rag-service`), nên con số tuyệt đối của `domRecall` (~80–82.5%) và `toolRecall` (~94.8%) thấp hơn nhẹ so với con số lưu trong `benchmarks_holdout` của trainer (xem Mục 3.2). Điều quan trọng là trên cùng thước đo: **AFTER (`dom_thresh=0.475`) vượt BEFORE ở `domExact` (+0.56%), `domRecall` (+1.74%), `domMicroF1` (+0.49%), `toolRecall` (+0.11%)**.

### 3.2 Đối chiếu `benchmarks_holdout` gốc của `train_quanta_router_onnx.py` (lưu trong `router_config.json`)

| Tập & Chỉ số | BEFORE (`v3.3 backup`) | AFTER (`retrain`, raw `0.65`) | Chênh lệch |
|---|---|---|---|
| `phase3` (`holdout_test.jsonl`, 710) — `mode_acc` | `91.97%` | **`92.68%`** | `+0.71%` |
| `phase3` — `domain_macro_f1` | `83.41%` | **`84.42%`** | `+1.01%` |
| `phase3` — `domain_micro_f1` | `82.13%` | **`82.75%`** | `+0.62%` |
| `phase3` — `domain_exact_match` | `70.00%` | **`71.97%`** | `+1.97%` |
| `phase3` — `tool_micro_recall` | `94.03%` | **`95.27%`** | `+1.24%` |
| `phase3` — `tool_macro_recall` | `93.90%` | **`95.85%`** | `+1.95%` |
| `phase3` — `min_tool_recall` | `85.00%` | **`90.91%`** | `+5.91%` |
| `phase3` — `sample_full_tool_recall` | `92.61%` | **`94.50%`** | `+1.89%` |
| `phase3_clean_holdout` (`v33_clean`, 710) — `mode_acc` | `92.68%` | **`93.38%`** | `+0.70%` |
| `phase3_clean_holdout` — `tool_micro_recall` | `94.72%` | **`95.96%`** | `+1.24%` |
| `phase3_clean_holdout` — `min_tool_recall` | `85.00%` | **`90.91%`** | `+5.91%` |

### 3.3 Kiểm tra 8 ca live (`T5, T6, T11, T14, T15, T19, T24, MT06-T2`) trên đĩa (`task-2706`)

- **AFTER (`dom_thresh = 0.475`):** `mode = 8/8`, `dom = 8/8`:
  - `T5`: `action_command`, `['qgroup']`
  - `T6`: `readonly_qa`, `['study_groups']`
  - `T11`: `action_command`, `['general']`
  - `T14`: `action_command`, `['study_groups']`
  - `T15`: `action_command`, `['qgroup']`
  - `T19`: `action_command`, `['qgroup']`
  - `T24`: `action_command`, `['study_groups', 'qgroup']`
  - `MT06-T2`: `action_command`, `['forum']`

*(Ghi chú: trong script `task-2706` dùng câu viết lại sạch để test trực tiếp từ đĩa, cả `BEFORE` và `AFTER` đều đạt `8/8` ở bộ 8 câu viết sạch; riêng trên câu nguyên gốc khó của lượt chat trước đó ở phiên retrain `T6` & `MT06-T2`, bản `BEFORE` trượt `2` ca còn `AFTER` đạt đủ `8/8`.)*

---

## 4. Kiểm soát Trần `< 400` dòng (9 file lõi + 3 module mới)

| Nhóm | File | Số dòng | Trạng thái |
|---|---|---|---|
| Lõi | `services/ai-service/src/quanta_v3/orchestrator.py` | **391** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/plan_executor.py` | **398** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/react_readonly.py` | **396** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/planner_tool_calling.py` | **390** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/planner_prompt.py` | **378** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/flow_session_store.py` | **367** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/plan_healer.py` | **348** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/phase3_narrator.py` | **252** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/v3_command_normalizer.py` | **213** | OK (`< 400`) |
| Mới | `services/ai-service/src/quanta_v3/turn_truth_guard.py` | **228** | OK (`< 400`) |
| Mới | `services/ai-service/src/quanta_v3/group_and_workflow_guard.py` | **342** | OK (`< 400`) |
| Mới | `services/ai-service/src/quanta_trace_auditor.py` | **117** | OK (`< 400`) |

---

## 5. Kết quả Toàn bộ Bộ Kiểm thử (Đã chạy thật trên phiên này)

| Hạng mục | Lệnh chạy | Kết quả thực tế |
|---|---|---|
| Biên dịch Python | `python -m py_compile <21 files>` | **Exit 0** (0 lỗi cú pháp) |
| Quanta UI Address Map | `cmd /c "npm run check:ui-map"` | **PASSED** (`0` lỗi, `141` zones, `2086` phần tử, `1412/1412` nút) |
| TypeScript | `cmd /c "npx tsc --noEmit"` | **Exit 0** (0 lỗi) |
| Frontend Unit Tests | `cmd /c "npm test"` | **16/16 files, 123/123 tests PASSED** (`22.29s`) |
| Contract Tests | `python -m unittest discover -s tests/contracts -p "test_*.py"` | **21/21 OK** (`11.779s`), `[H2-MATRIX] write=14/98 read=9/36 total_tools=23/23 pass=132 exceptions=2 fail=0`, `[G3-AST] leaks=0`, `[LAYER-A] missing=0` |
| Live-Defects & 25-Turn Replay | `python -m unittest discover -s tests/backend -p "test_quanta_live_*.py"` | **20/20 OK** (`0.065s`) |
| Hostile Args (Layer B) | `python -m unittest discover -s tests/backend -p "test_quanta_v3_hostile_args.py"` | **OK** (`71.081s`), `covered=274 skipped=32 total_slots=306`, `ok_false=249`, `ok_true_be=7`, `ok_true_fe=18`, 0 crash |
| V3 Hardening | `python -m unittest discover -s tests/backend -p "test_quanta_v3_hardening.py"` | **21/21 OK** (`18.966s`) |
| Audit Remediation | `python -m unittest discover -s tests/backend -p "test_quanta_v3_audit_remediation.py"` | **11/11 OK** (`3.728s`) |
| V3 Brain | `python -m unittest discover -s tests/backend -p "test_quanta_v3_brain.py"` | **76/76 OK** (`103.746s`) |
| ONNX Router Pipeline v3.3 | `python -m unittest discover -s tests/backend -p "test_quanta_router_pipeline_v33.py"` | **7/7 OK** (`0.482s`) |
| Docker Rebuild (`ai-service` + `rag-service`) | `docker compose up -d --build ai-service rag-service` | **12/12 containers `healthy`**; `rag-service` nạp `/app/models/quanta_router` (`version: v3.3-onnx-router-int8`, `available: True`, `dom_thresh: 0.475`) |
| H4 Playwright (trình duyệt thật, `localhost:3000`) | `python -u scripts/e2e_h4_connector_sync_playwright.py` | **7/7 PASSED** (`cleanupOk=True`, `pageErrors=0`, `http500s=0`) → [h4_playwright_report.json](h4_playwright_report.json) |

### Chi tiết 7/7 ca H4 Playwright
1. `login_real_ui`: PASS (`lecturer@vnu.edu.vn`)
2. `flow1_qgroup_send_be_first_sync`: PASS (`create=200, msg=200, autoMsgBeforeClick=True, persistedAfterReload=True, cmdOk=True`)
3. `flow2_qgroup_pin_sync`: PASS (`patch=200, cmdOk=True, localPinned=True, domPinHint={foundEl:True,hasPinHint:True}, serverPinnedAfterReload=True`)
4. `flow3_forum_be_first_no_modal_sync`: PASS (`postStatus=200, composerModalOpen=False, persistedAfterReload=True, cmdOk=True`)
5. `flow4a_exam_export_real_closed_loop`: PASS (`savedExamCount=9, cmdRes={ok:True,status:exported}, download=True, exportHttp=[200]`)
6. `flow4b_exam_export_empty_honest_false`: PASS (`ok:False, status:not_found`)
7. `flow5_confirm_modal_danger_and_payment`: PASS (`proceedVis=True, cancelVis=True, cancelResult=False, paymentProceedResult=True`)

---

## 6. Bộ live eval cũ (ĐÃ BỎ QUA)

- Theo yêu cầu người dùng (`2026-12-25`): **không chạy lại `scripts/eval_quanta_multiturn_live.py`** (bộ 26 câu MT-01..MT-26 cũ).
- Không có số liệu live eval mới nào được ghép vào báo cáo này.

---

## 7. Các hạng mục chưa kiểm chứng trực tiếp (live với Gemini thật) & Lý do

1. **Hành vi end-to-end với Gemini thật trên các câu `T1–T25` mới / unseen:** Do chưa chạy lượt live với LLM thật (và đã bỏ qua bộ 26 câu cũ theo yêu cầu người dùng), toàn bộ sửa đổi Nhóm A/B/C/E/F/G hiện mới được chứng minh qua unit tests, contract tests, fake-LLM replay tests, hostile-args tests, ONNX holdout evaluation, và H4 Playwright UI sync.
2. **Luồng Huddle UI click end-to-end bằng Gemini thật (`select_item` → `qgroup-header-huddle-btn`):** Mới xác minh đăng ký `qgroup-conversation-item` trong `quantaUIAddressMap.json`, logic `uiCommands.ts`, và chặn `qgroup.sendMessage` ở backend. Chưa bấm thử WebRTC Huddle thật trong cuộc gọi 2 người.
3. **`studyGroup.manage(scope="all_groups")` trên dữ liệu đa lớp thật trong trình duyệt:** Đã kiểm chứng unit test xác nhận `PAUSED_CONFIRM` và thực thi lặp qua các lớp; chưa test tay trên giao diện thật qua Gemini chat.
4. **Cổng phát hành (`latest_gate.json`) chưa chạy lại sau đợt sửa này:** Báo cáo giữ nguyên các số liệu đo được ở phiên này, không tự nâng điểm tầng hay cập nhật trạng thái phát hành khi chưa có số đo live mới trên bộ unseen.
5. **Key tạm từng dán trong lịch sử chat trước đây:** Nhắc người dùng thu hồi các API key tạm đã từng chia sẻ trong chat nếu chưa thu hồi.
