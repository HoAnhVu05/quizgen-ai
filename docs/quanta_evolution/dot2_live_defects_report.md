# Báo cáo Nghiệm thu Đợt 2 — Vá 5 Lỗi Mới Từ 3 Tài Khoản Test Sáng 25/12 (`chi_thi_dot2_5_loi_sang_25_12.md`)

- **Thời điểm chốt báo cáo:** `2026-12-25` (sau khi hoàn tất Đợt 2: tái hiện ĐỎ trước → vá tận gốc → xác nhận XANH → cố định hồi quy → chạy toàn bộ suite → rebuild `ai-service`).
- **Nguồn bằng chứng:** `ai.copilot_messages`, `ai.quanta_turn_traces`, `ai.generation_jobs` của `usr-lec-qt02`, `usr-lec-qt04`, `usr-lec-qt05` sáng `25/12/2026 (08:46–09:15 +07:00)`.
- **Trạng thái Git:** Không `git add .`, không `git commit`. Không đụng cổng `3000` hay `8000–8008`.
- **Cổng phát hành (`latest_gate.json`):** Giữ nguyên, không tự nâng điểm tầng khi chưa có số đo live mới.

---

## 1. Bằng chứng ĐỎ → XANH cho từng lỗi

### 1.1 Tổng hợp bằng chứng kiểm tra `ai.generation_jobs` (Lỗi 1)
Trước khi sửa, kiểm tra trực tiếp bảng `ai.generation_jobs` phát hiện thêm chi tiết gốc rất quan trọng:
- `job-20261225021140-df7ad8` (`09:11:40`, `qt05`, `tb-055`): `total_requested=12`, `bloom_matrix={4,5,2,1}`, **`status=failed`** (`"Tác vụ bị gián đoạn khi máy chủ khởi động lại."` — trùng thời điểm rebuild `09:12`).
- `job-20261225021231-dbd873` (`09:12:31`, `qt05`, `tb-055`): **`total_requested=20`, `total_generated=20`, `bloom_matrix={8,8,4,0}`** — đúng bằng state mặc định của Bước 2 khi thiếu `mcqCount` / không ghi đè stale blueprint!
- `job-20261225021458-07d141` (`09:14:58`, `qt05`, `tb-055`): `total_requested=12`, `total_generated=12` (lần chạy lại thành công sau khi gửi lại lệnh).
- Trong đợt vá này đã đảm bảo kiểm tra `WHERE status='processing'` = `0 rows` trước khi rebuild `ai-service`.

### 1.2 Bảng ĐỎ trước khi sửa → XANH sau khi sửa

| Hạng mục | File đã sửa / tạo mới | Test 2 chiều đã thêm | Kết quả **ĐỎ trước khi sửa** | Kết quả **XANH sau khi sửa** |
|---|---|---|---|---|
| **Lỗi 1** — Yêu cầu 12 câu nhưng ra 20 câu | `services/ai-service/src/quanta_v3/executors/exam_exec.py`, `src/utils/examGenerationCounts.ts` (mới), `src/services/quantaCommands/examCommands.ts`, `src/components/AIGenerationScreen.tsx` | `test_defect1_question_count_12_populates_mcq_count_and_preserves_mixed` + `tests/frontend/examGenerationCounts.test.ts` (4 tests) | BE: `AssertionError: None != 12` (`mcqCount` bị thiếu trong payload `questionCount=12`). FE: module `examGenerationCounts` chưa tồn tại. | **PASS** — `questionCount=12` luôn map rõ `mcqCount=12` ở cả `blueprint` và `ui_workflow`; `mcqCount=4, essayCount=6` ⇒ `questionCount=10`; không nêu số câu giữ mặc định `20`; FE ghi đè stale blueprint & hậu kiểm lệch số câu (`countMismatch` + toast cảnh báo). |
| **Lỗi 2** — `data-testid` rò vào `questionId` / `exam_id` | `services/ai-service/src/quanta_v3/input_and_entity_guard.py` (mới, `validate_and_resolve_entity_ids`), `services/ai-service/src/quanta_v3/error_catalog.py`, `services/ai-service/src/quanta_v3/executors/__init__.py` | `test_defect2_ui_testid_blocked_or_mapped_to_real_entity_id` + contract test `test_entity_id_params_reject_ui_testids` (39 params) | `AssertionError: None != 'INVALID_ENTITY_ID_IS_UI_TESTID'` (`exam.list` nhận thẳng `review-list-item-q-40244-1-btn`). | **PASS** — chặn tại 1 điểm duy nhất ở `execute_domain_tool` dựa trên `load_ui_whitelist()` + hình thái DOM ID (không hardcode prefix từng nút); ánh xạ an toàn về `q-40244-1` khi `ctx` có duy nhất 1 thực thể khớp biên token; trả `INVALID_ENTITY_ID_IS_UI_TESTID` khi không ánh xạ được; ID thật đi qua bình thường. |
| **Lỗi 3** — Câu phàn nàn làm chạy lại tool ghi | `services/ai-service/src/quanta_v3/input_and_entity_guard.py` (`is_post_action_complaint_or_discrepancy`, `guard_complaint_blocks_write_replay`), `services/ai-service/src/quanta_v3/working_memory.py` (`lastWriteTurn`), `services/ai-service/src/quanta_v3/planner_recovery.py` | `test_defect3_complaint_blocks_write_replay_but_explicit_command_runs` + replay `test_dot2_morning_25_12_regressions_and_alo` | `AssertionError: 'lastWriteTurn' not found in {'lastDoc': ...}`. | **PASS** — phàn nàn sau `exam.generate` chặn **0 lần gọi tool ghi** và chuyển `clarify` tóm tắt thao tác vừa chạy; lệnh rõ ràng `"tạo lại đề 12 câu giải tích"` vẫn chạy bình thường. |
| **Lỗi 4** — Gõ `"h"` kích hoạt `exam.generate` | `services/ai-service/src/quanta_v3/input_and_entity_guard.py` (`is_low_signal_input`, `guard_low_signal_or_unmatched_clarify_write`), `services/ai-service/src/quanta_v3/group_and_workflow_guard.py`, `services/ai-service/src/quanta_v3/orchestrator.py`, `services/ai-service/src/quanta_v3/planner_recovery.py` | `test_defect4_low_signal_or_unmatched_clarify_blocks_write` + replay `test_dot2_morning_25_12_regressions_and_alo` | `AssertionError: ['forum', 'qgroup', 'study_groups', 'docs_generate'] is not None` (`should_prevent_casual_downgrade("h", ...)` ép sang `action_command`). | **PASS** — `"h"` và `"hnnthhgnht"` bị chặn ở cả router downgrade guard lẫn trước thực thi tool ghi (`0` lần gọi `exam.generate`, hỏi lại kèm lựa chọn chờ); trả lời khớp `"Toán kỹ thuật - 2013.pdf"` vẫn chạy bình thường. |
| **Lỗi 5** — Fallback model không gắn cờ | `services/ai-service/src/quanta_v3/llm_runtime.py` | `test_defect5_fallback_model_flag_uses_configured_primary` | `AssertionError: 'gemini-2.5-flash' != 'gemini-3-flash-preview'` (`primaryModel` bị lấy từ `unique_cands[0]` sau khi `generator.model_name` đã bị promote do cooldown). | **PASS** — so với `configured_primary` lấy từ `get_quanta_model_ladder(primary_model=None, role=role_norm)`; khi chạy `gemini-2.5-flash` thay cho `gemini-3-flash-preview` thì gắn `fallbackModel=True` → `evaluate_quanta_turn` trả `SUSPECT` (`<= 80`); khi trùng model chính thì không gắn cờ. |
| **Lỗi phụ (`qt02`)** — Lặp chữ `"xuất đề **đề thi**"` | `services/ai-service/src/quanta_v3/narrator_templates.py` | `test_defect5_bonus_exam_export_no_duplicate_de_thi` | `AssertionError: 'đề **đề thi**' unexpectedly found in 'dạ em đang mở bước 4 ngân hàng đề để chuẩn bị xuất đề **đề thi** (định dạng **docx**) cho thầy/cô ạ.'` | **PASS** — khi `examTitle` rỗng hoặc bằng `"đề thi"` thì xuất `"xuất đề thi (định dạng **DOCX**)"`; khi có tên đề thật (`"Đề giữa kỳ 2026"`) thì giữ nguyên tên đề. |
| **Quan sát `"alo"` (`qt04`)** — Ép `"alo"` sang `docs_generate` | `services/ai-service/src/quanta_v3/group_and_workflow_guard.py` (`_PURE_CASUAL_CHITCHAT_RE`) | `test_observation_qt04_alo_stays_casual_without_self_denial` + replay `test_dot2_morning_25_12_regressions_and_alo` | **Tái hiện được cả trên code mới!** `AssertionError: ['docs_generate'] is not None` (`"alo"` chưa nằm trong danh sách chào hỏi thuần). | **PASS** — `"alo"` giữ nguyên luồng `casual`, không ép sang `docs_generate`, không gọi `studyGroup.list`, prompt `casual` cấm tự phủ nhận năng lực. |

- Tổng kết ĐỎ trước khi sửa: `tests/backend/test_quanta_dot2_live_defects.py` → **`7/7 FAILED`** (`Ran 7 tests in 2.515s`).
- Tổng kết XANH sau khi sửa: `tests/backend/test_quanta_dot2_live_defects.py` → **`7/7 OK`** (`Ran 7 tests in 0.117s`), `tests/frontend/examGenerationCounts.test.ts` → **`4/4 PASSED`** (`6ms`).

---

## 2. Kiểm soát Trần `< 400` dòng (9 file lõi + 4 module guard)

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
| Guard (mới Đợt 2) | `services/ai-service/src/quanta_v3/input_and_entity_guard.py` | **338** | OK (`< 400`) |
| Guard | `services/ai-service/src/quanta_v3/turn_truth_guard.py` | **228** | OK (`< 400`) |
| Guard | `services/ai-service/src/quanta_v3/group_and_workflow_guard.py` | **348** | OK (`< 400`) |
| Auditor | `services/ai-service/src/quanta_trace_auditor.py` | **117** | OK (`< 400`) |

---

## 3. Kết quả Toàn bộ Bộ Kiểm thử Offline & Build

| Hạng mục | Lệnh | Kết quả thực tế |
|---|---|---|
| Biên dịch Python | `python -m py_compile <13 files>` | **Exit 0** (0 lỗi) |
| Quanta UI Address Map | `cmd /c "npm run check:ui-map"` | **PASSED** (`0` lỗi, `141` zones, `2086` phần tử, `1412/1412` nút) |
| TypeScript | `cmd /c "npx tsc --noEmit"` | **Exit 0** (0 lỗi) |
| Frontend Unit Tests | `cmd /c "npm test"` | **17/17 files, 127/127 tests PASSED** (`14.10s`) |
| Contract Tests | `python -m unittest discover -s tests/contracts -p "test_*.py"` | **22/22 OK** (`11.463s`), `[H2-MATRIX] write=14/98 read=9/36 total_tools=23/23 pass=132 exceptions=2 fail=0`, `[G3-AST] leaks=0`, `[LAYER-A] missing=0`, `[DOT2-CONTRACT] entity_id_params_checked=39` |
| Đợt 2 Live-Defects Suite | `python -m unittest discover -s tests/backend -p "test_quanta_dot2_live_defects.py"` | **7/7 OK** (`0.117s`) |
| Live Replay Suites (25 turns + Đợt 2 + fixes) | `python -m unittest discover -s tests/backend -p "test_quanta_live_*.py"` | **21/21 OK** (`0.046s`) |
| Hostile Args (Layer B) | `python -m unittest discover -s tests/backend -p "test_quanta_v3_hostile_args.py"` | **OK** (`70.447s`), `covered=274 skipped=32 total_slots=306`, `ok_false=249`, `ok_true_be=7`, `ok_true_fe=18`, 0 crash |
| V3 Hardening | `python -m unittest discover -s tests/backend -p "test_quanta_v3_hardening.py"` | **21/21 OK** (`18.571s`) |
| Audit Remediation | `python -m unittest discover -s tests/backend -p "test_quanta_v3_audit_remediation.py"` | **11/11 OK** (`3.656s`) |
| V3 Brain | `python -m unittest discover -s tests/backend -p "test_quanta_v3_brain.py"` | **76/76 OK** (`98.687s`) |
| Rebuild `ai-service` | `docker compose up -d --build ai-service` | **Built & Recreated thành công** (0 job `processing` bị ngắt) |

---

## 4. Phần chưa kiểm chứng trực tiếp với Gemini live thật

1. **Chưa chạy lượt chat Gemini thật mới** (theo kỷ luật Đợt 2 không tốn quota Gemini và không dùng lại bộ live eval cũ). Các thay đổi của 5 lỗi + `"alo"` + `"xuất đề **đề thi**"` mới được xác minh qua unit test 2 chiều, contract test, hostile args, replay test và build Docker `ai-service`.
2. **Hậu kiểm `countMismatch` trên trình duyệt thật Bước 2 (`AIGenerationScreen.tsx`)** chưa bấm sinh đề trực tiếp bằng Gemini thật trên giao diện sau sửa. *(Lưu ý: `npm run dev` trên cổng `3000` tự nhận code `.ts/.tsx` mới mà không cần khởi động lại.)*
3. **Không cập nhật `latest_gate.json` và không nâng điểm tầng** cho đến khi có số đo từ phiên test live mới của các bạn test hoặc bộ unseen eval mới.
