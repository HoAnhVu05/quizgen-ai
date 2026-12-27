# Báo cáo Đợt 3 — Vá Lỗi Đầu Nối Thực Thi (3A) & Tầng Não/Năng Lực (3B)

- **Chỉ thị nguồn:** [chi_thi_dot3_den_9_so_nang_luc.md](file:///C:/Users/HO%20ANH%20VU/.gemini/antigravity/brain/a5505cf8-f3b4-476e-be32-4f7230b56e48/chi_thi_dot3_den_9_so_nang_luc.md) (ĐỢT 3 ONLY — **dừng chờ người dùng duyệt trước khi sang Đợt 4**).
- **Phạm vi tuân thủ:** Web GIẢNG VIÊN. Không đụng `src/components/admin/` hay `AdminPortalScreen.tsx`. Không `git add .`, không `git commit`, không đụng cổng `3000/8000–8008`, không dùng quota Gemini, không sửa `latest_gate.json`.
- **Nguồn bằng chứng gốc:** Log `09:43–09:45` của `avanimechannel@gmail.com` (`usr-lec-005`) và `09:26–09:30` của `usr-lec-qt05`.

---

## 1. Bảng từng lỗi Đợt 3 (File sửa/tạo, Test 2 chiều, ĐỎ trước → XANH sau)

| Mục | Nguyên nhân gốc đã xác minh trên mã nguồn | File sửa / tạo mới | Test đã thêm | Kết quả **ĐỎ trước khi sửa** | Kết quả **XANH sau khi sửa** |
|---|---|---|---|---|---|
| **3A.1** — `select_item` không chuyển sang `ui.interact` & `itemTarget` đọc nhầm trường | `v3_command_normalizer.py:169` và `support_exec.py:838` hardcode tuple thiếu `"select_item"`; `uiCommands.ts:288` đọc `selector \|\| elementId \|\| kind` nên lấy `"qgroup"` thay vì `"qgroup-conversation-item"`. | `src/config/quantaUIVerbs.json` (mới — Single Source of Truth), `services/ai-service/Dockerfile`, `services/ai-service/src/quanta_v3/ui_verbs.py` (mới), `v3_command_normalizer.py`, `executors/support_exec.py`, `src/services/quantaCommands/uiCommands.ts` | `test_3a1_select_item_normalizes_to_ui_interact_with_element_id`, `quantaDot3UIAndCancel.test.ts` (2 tests), contract test `test_ui_verbs_single_source_matches_backend_and_frontend` | `RED 3A.1 commandId: ui.openView`; FE: `Failed to resolve import "../../src/config/quantaUIVerbs.json"`. | **PASS** — mọi động từ trong `quantaUIVerbs.json` (`['click', 'select_item', 'set_value', 'type', 'wait_for']`) khớp 100% BE & FE; `select_item` trả `commandId='ui.interact'`, `elementId='qgroup-conversation-item'`, `itemId='dm-1795172998430'`. |
| **3A.2** — `currentScreen` / `visibleTestIds` cũ gây `UI_ELEMENT_OFF_SCREEN` sau `navigate` | `copilot_system_rag.py:475-476` chặn `UI_ELEMENT_OFF_SCREEN` khi `cur_scr != el_screen` và `vis_set` (danh sách nút của màn `upload` cũ) còn khác rỗng. `PlanExecutor` không cập nhật `active_screen` sau bước `navigate`. | `services/ai-service/src/quanta_v3/plan_step_helpers.py` (mới: `build_step_execution_context`, `advance_active_screen`), `services/ai-service/src/quanta_v3/plan_executor.py` (rút gọn từ `398` → `396` dòng) | `test_3a2_navigate_updates_current_screen_for_subsequent_steps` (có `visibleTestIds: ["upload-dropzone-btn"]` + test chiều ngược không có `navigate`) | *(Ghi nhận trung thực)* Khi chạy không có `visibleTestIds` thì `s3` tự suy màn `qgroup` nên ra `True`; khi bổ sung đúng điều kiện trình duyệt thật (`visibleTestIds` của `upload`), code cũ ở `copilot_system_rag.py:476` trả `UI_ELEMENT_OFF_SCREEN`. | **PASS** — chuỗi `navigate('qgroup') → select_item → click('qgroup-header-huddle-btn')` từ `upload` (kèm `visibleTestIds` cũ) chạy `ok=True`; gọi thẳng `click` từ `upload` không `navigate` vẫn bị chặn `UI_ELEMENT_OFF_SCREEN`. |
| **3A.3** — Bấm Hủy bị chấm FAIL, gửi lặp 2 lần & lượt hủy thứ 2 chuyển `dashboard` | (a) `quanta_observatory.py` trừ `-22 empty_tool_miss` khi 0 tool dù là lượt hủy; (b) `quantaConfirmBus.ts` auto-resolve `false` khi trùng `sessionId` + `useCopilotActions.ts` chưa dedup; (c) `orchestrator.py` đưa lượt hủy mồ côi vào Planner. | `services/ai-service/src/quanta_observatory.py`, `src/utils/quantaConfirmBus.ts`, `src/components/copilot/useCopilotActions.ts`, `services/ai-service/src/quanta_v3/input_and_entity_guard.py` (`is_orphan_cancel_turn`), `services/ai-service/src/quanta_v3/orchestrator.py` | `test_3a3_cancel_turn_passes_auditor_and_orphan_cancel_detected` (2 chiều: hủy thật vs `"hủy kết bạn với Minh"`), `quantaDot3UIAndCancel.test.ts` (dedup `sessionId` + chặn re-open) | `RED 3A.3a verdict/score: SUSPECT 78 Câu hỏi đòi hỏi dữ liệu/thao tác nhưng không gọi tool nào`. | **PASS** — lượt hủy đạt `PASS (>= 85)`; `requestQuantaConfirmation` dedup cùng `sessionId` (không tự hủy); lượt hủy mồ côi trả lời an toàn `v3Path="cancel_noop"`, không chuyển màn hình `dashboard`. |
| **3A.4** — Xác nhận & thuyết minh broadcast thiếu 1 vế | `PlanExecutor` chỉ dựng `confirm_meta` cho bước hiện tại (`qgroup.sendMessage`), bỏ sót `studyGroup.manage` đi sau; `narrator_templates.py` chỉ đọc `steps[-1]` và đọc sai key số lượng (`deliveredCount` vs `targetCount`/`sentCount`) nên in **`0 lớp học tập`**. | `services/ai-service/src/quanta_v3/plan_step_helpers.py` (`enrich_multi_step_confirm_meta`), `services/ai-service/src/quanta_v3/plan_executor.py`, `services/ai-service/src/quanta_v3/narrator_templates.py` (`_format_multi_broadcast_reply`) | `test_3a4_broadcast_confirm_and_reply_cover_both_domains` | `RED 3A.4 reply: Dạ em đã gửi tin nhắn tới **0** lớp học tập ạ.` (mất vế Q-Group và sai số lượng!). | **PASS** — hộp `paused_confirm` nêu đủ cả **Q-Group** và **lớp học tập**; câu trả lời cuối tổng hợp đủ cả **`1` hội thoại Q-Group** lẫn **`2` lớp học tập (Lớp 12A8, Lớp 12A4)**. |
| **3B.5** — Đổi mức Bloom chỉ đổi nhãn, không biên tập nội dung | `exam.reviewAction` và `patch.bloomLevel` thiếu hướng dẫn viết lại câu hỏi/phương án/giải thích khi đổi mức Bloom. | `services/ai-service/src/quanta_v3/tools_catalog.py` | `test_3b5_patch_question_bloom_guidance_in_catalog` | `RED 3B.5 bloom desc: Nhận biết \| Thông hiểu \| Vận dụng \| Phân tích`. | **PASS** — cả `exam.reviewAction.description` và `patch.bloomLevel` đều yêu cầu biên tập/viết lại nội dung câu hỏi & đáp án khi đổi mức Bloom (trừ khi user nói rõ chỉ đổi nhãn). |
| **3B.6** — `"MỞ LẠI BÀI TẠO GẦN ĐÂY NHẤT"` bị mượn `exam.generate` & `casual` thiếu `lastWriteTurn` | `exam.generate` thiếu rào cấm dùng cho ý định mở lại/xem lại bài cũ; `build_casual_system_prompt` chưa nhận `working_memory` nên dễ chối `"Dạ không ạ!"` khi hỏi `"phải file này bạn tạo ko"`. | `services/ai-service/src/quanta_v3/tools_catalog.py`, `services/ai-service/src/quanta_v3/input_and_entity_guard.py` (`guard_reopen_intent_blocks_exam_generate`), `services/ai-service/src/quanta_v3/planner_recovery.py`, `services/ai-service/src/quanta_v3/turn_truth_guard.py`, `services/ai-service/src/quanta_v3/orchestrator.py` | `test_3b6_reopen_blocks_exam_generate_and_casual_sees_last_write_turn` (2 chiều: chặn mở lại vs cho qua `"tạo bộ đề mới 12 câu giải tích"`) | Backend chưa có `guard_reopen_intent_blocks_exam_generate` (`ImportError`). | **PASS** — chặn `exam.generate` (`0` lần gọi) cho ý định mở lại bài cũ, gợi ý Lịch sử sinh đề / Ngân hàng Đề; `casual` prompt thấy `lastWriteTurn` (`Toán kỹ thuật - 2013.pdf`, `12` câu). |
| **3B.7** — Xác nhận hồi quy Đợt 2 + `"B"` | Cố định hồi quy `"B"` 1 ký tự, mở lại bài cũ, và orphan cancel vào bộ replay 25 lượt. | `tests/backend/test_quanta_live_replay_25turns.py` | `test_3b7_single_char_B_blocked_as_low_signal` + mở rộng `test_dot2_morning_25_12_regressions_and_alo` | *(Xác nhận lại)* | **PASS** — `"B"`, `"h"`, `"hnnthhgnht"` đều bị chặn; `"2"` vẫn cho qua; `dot2+dot3` **14/14 OK**; `live_*` **21/21 OK**. |

---

## 2. Số dòng 9 file lõi & các module helper/guard (Trần `< 400`)

| Nhóm | File | Số dòng | Trạng thái |
|---|---|---|---|
| Lõi | `services/ai-service/src/quanta_v3/orchestrator.py` | **397** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/plan_executor.py` | **396** *(giảm từ 398)* | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/react_readonly.py` | **396** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/planner_tool_calling.py` | **390** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/planner_prompt.py` | **378** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/flow_session_store.py` | **367** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/plan_healer.py` | **348** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/phase3_narrator.py` | **252** | OK (`< 400`) |
| Lõi | `services/ai-service/src/quanta_v3/v3_command_normalizer.py` | **220** | OK (`< 400`) |
| Helper (mới) | `services/ai-service/src/quanta_v3/ui_verbs.py` | **68** | OK (`< 400`) |
| Helper (mới) | `services/ai-service/src/quanta_v3/plan_step_helpers.py` | **156** | OK (`< 400`) |
| Guard | `services/ai-service/src/quanta_v3/input_and_entity_guard.py` | **391** | OK (`< 400`) |
| Guard | `services/ai-service/src/quanta_v3/turn_truth_guard.py` | **245** | OK (`< 400`) |
| Guard | `services/ai-service/src/quanta_v3/group_and_workflow_guard.py` | **348** | OK (`< 400`) |
| Auditor | `services/ai-service/src/quanta_trace_auditor.py` | **117** | OK (`< 400`) |

---

## 3. Kết quả toàn bộ cổng kiểm Đợt 3

| Cổng kiểm | Lệnh | Kết quả thực tế |
|---|---|---|
| Biên dịch Python | `python -m py_compile <15 files>` | **Exit 0** (0 lỗi) |
| Quanta UI Address Map | `cmd /c "npm run check:ui-map"` | **PASSED** (`0` lỗi, `141` zones, `2086` phần tử, `1412/1412` nút) |
| TypeScript | `cmd /c "npx tsc --noEmit"` | **Exit 0** (0 lỗi) |
| Frontend Unit Tests | `cmd /c "npm test"` | **18/18 files, 130/130 tests PASSED** (`15.33s`) |
| Contract Tests | `python -m unittest discover -s tests/contracts -p "test_*.py"` | **23/23 OK** (`7.245s`), `[H2-MATRIX] 132 ✔ / 2 ngoại lệ / 0 fail`, `[G3-AST] leaks=0`, `[LAYER-A] missing=0`, `[DOT2-CONTRACT] entity_id_params_checked=39`, `[DOT3-VERBS] interact=['click', 'select_item', 'set_value', 'type', 'wait_for'] open_view_count=11` |
| Dot 2 + Dot 3 Tests | `python -m unittest discover -s tests/backend -p "test_quanta_dot*.py"` | **14/14 OK** (`0.760s`) |
| Live Replay Suites | `python -m unittest discover -s tests/backend -p "test_quanta_live_*.py"` | **21/21 OK** (`0.045s`) |
| Hostile Args (Layer B) | `python -m unittest discover -s tests/backend -p "test_quanta_v3_hostile_args.py"` | **OK** (`69.411s`), `274/306`, 0 crash |
| V3 Hardening | `python -m unittest discover -s tests/backend -p "test_quanta_v3_hardening.py"` | **21/21 OK** (`18.989s`) |
| Audit Remediation | `python -m unittest discover -s tests/backend -p "test_quanta_v3_audit_remediation.py"` | **11/11 OK** (`3.689s`) |
| V3 Brain | `python -m unittest discover -s tests/backend -p "test_quanta_v3_brain.py"` | **76/76 OK** (`99.296s`) |
| Rebuild `ai-service` | `docker compose up -d --build ai-service` | **Built & Recreated thành công** (`COPY src/config/quantaUIVerbs.json`, 0 job `processing` bị ngắt) |

---

## 4. Mục CHƯA kiểm chứng & Rủi ro còn lại

1. **Chưa kiểm chứng live với Gemini thật** cho các câu `"gọi cho Văn Tân"`, `"gọi cho Tân"` từ màn `upload`, `"gửi tin nhắn đến tất cả các nhóm: helo"` + bấm Hủy, `"đổi câu 4 sang Thông hiểu"`, `"mở lại bài tạo gần đây nhất"` — do kỷ luật Đợt 3 không đốt quota Gemini.
2. **Chưa có đường thực thi/tool chuyên biệt mở thẳng tab "Lịch sử sinh đề" (Bước 2):** hiện Đợt 3 chặn mượn `exam.generate` và hướng dẫn người dùng chọn Ngân hàng Đề / Lịch sử sinh đề; đường capability chuẩn sẽ được đăng ký & kiểm ở **Đợt 4 / Đợt 6**.
3. **Chất lượng biên tập câu hỏi khi đổi mức Bloom (`3B.5`):** mới cập nhật chỉ dẫn schema cho Gemini, chưa kiểm chứng trên output sinh bởi Gemini thật.
4. **Rủi ro kích thước file lõi:** `orchestrator.py` (397L), `plan_executor.py` (396L), `react_readonly.py` (396L), `input_and_entity_guard.py` (391L) đang sát trần `400` dòng — các đợt sau khi mở rộng cần tách module mới thay vì thêm trực tiếp vào các file này.
5. **Chưa triển khai Đợt 4** (Sổ năng lực `quantaCapabilityRegistry.json`, phân loại `--scope=lecturer`, runner Playwright) — dừng lại tại đây chờ anh duyệt Đợt 3.
