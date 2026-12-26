# Báo cáo Đợt H — Bằng chứng cho Đầu nối Quanta v3

- **Thời điểm lưu báo cáo:** 2026-12-24 ~15:52 (+07:00)
- **Trạng thái Phần 1 (H1–H4, không cần key Gemini):**
  - **H1 (Audit bộ định tuyến):** **HOÀN TẤT** — `docs/quanta_evolution/router_audit_h1.json`
  - **H2 (Ma trận đầu nối tự sinh):** **HOÀN TẤT (`23/23` công cụ: `132 ✔ / 2 ngoại lệ / 0 ✖`)** — `docs/quanta_evolution/connector_matrix.md` & `tests/contracts/test_connector_matrix.py`
  - **H3 (Làm mới cổng phát hành `v3.6`):** **HOÀN TẤT (`PASSED_WITH_STALE`, `GATE_RC=0`, `409.6s`)** — `docs/quanta_evolution/latest_gate.json` (`2026-12-24T04:50:51Z`)
  - **H4 (Playwright trình duyệt thật):** **HOÀN TẤT (`7/7 PASS`, `cleanupOk=True`, `pageErrors=0`, `http500s=0`)** — `docs/quanta_evolution/h4_playwright_report.json` (`2026-12-24T07:17:15Z`, `22.09s`)
- **Trạng thái Phần 2 (H5, H6 — Live Gemini trên ONNX Router thật):** **HOÀN TẤT** (thăm dò lúc `2026-12-24 15:14:52 +07:00` trả **`HTTP 200`, `1398 ms`**):
  - **H5 Run 1 (`multiturn_eval_h_run1.json`):** **`23/26 PASSED (88.46%)`**, `0` lỗi hạ tầng, `routeModeCounts={'onnx_router_int8': 36}`, **`MT-10` PASS**.
  - **H5 Run 2 (`multiturn_eval_h_run2.json`):** **`25/26 PASSED (96.15%)`**, `0` lỗi hạ tầng kết thúc (`MT-03` tự phục hồi sau 1 lỗi `504` thoáng qua), `routeModeCounts={'onnx_router_int8': 35, 'fallback_all': 1}` (`fallback_all` ở `MT-12 T2` nhánh `resume_flow`), **`MT-10` PASS**.
  - **H6 (`tool_choice_report.json`, giảm xuống `--runs 1` để bảo toàn quota Free Tier, không ngoại suy độ ổn định đa lượt):** **`82/84 (97.62%)`** raw / **`82/83 (98.80%)`** trừ `TC-37` (`503 UNAVAILABLE`), `routeModeCounts={'onnx_router_int8': 84}`, **`below90Pairs=[]`**.
  - **Tiêu chí H5 tổng:** Run 2 đạt `25/26` và **`MT-10` PASS cả 2/2 lượt**, nhưng Run 1 chỉ đạt `23/26` (chưa đạt ngưỡng *"cả hai lần >= 25/26"*). Ghi nhận trung thực, **không ghép số, không lấy trung bình**.
- **Git commit:** Chưa tạo commit (theo kỷ luật giữ nguyên diff cho kiểm toán).
- **Bảo mật API Key:** Chỉ đọc trong RAM, không ghi `.env`, không in key ra log. **Nhắc anh thu hồi/xoay lại cả 2 key tạm đã dán trong chat (`AQ.Ab8RN6KUHF...` và `AQ.Ab8RN6Ih4Q...`).**

---

## 1. H1 — Kết luận bằng chứng về bộ định tuyến (`route_intent`)

Nguồn số liệu: `docs/quanta_evolution/router_audit_h1.json` (26 câu đa dạng phủ 7 miền + câu ghép `MT-10` + câu mơ hồ `"Gửi thông báo vào nhóm"` + casual).

### Cơ chế hoạt động & vị trí mô hình
- `copilot_router.py` gọi `POST {RAG_SERVICE_URL}/router/predict` (bật mặc định qua `QUANTA_ONNX_ROUTER_ENABLED=true`) tới `services/rag-service/src/quanta_router_engine.py`.
- Đã xác nhận mô hình ONNX **tồn tại đầy đủ** cả trên host (`services/rag-service/models/quanta_router/`) lẫn trong container `quizgen-rag-service:/app/models/quanta_router/`:
  - `quanta_router_e5_int8.onnx` (`118,143,687` bytes)
  - `quanta_router_head.onnx` (`658,468` bytes)
  - `quanta_router_head_v2.onnx` (`658,495` bytes)
  - `router_config.json` (`13,466` bytes, `version: "v3.3-onnx-router-int8"`)
  - `tokenizer.json` (`17,082,730` bytes)

### So sánh 26 câu giữa Docker thật vs Host (`eval_quanta_multiturn_live.py`)

| Môi trường | `RAG_SERVICE_URL` | `onnx_router_int8` | `lexical_fallback` | `fallback_all` (`conf=0.0`) | Số tool TB gửi cho Gemini | Độ trễ TB |
|---|---|---:|---:|---:|---:|---:|
| **Docker (`quizgen-ai-service`)** | `http://rag-service:8003` | **26/26 (100%)** | 0 | **0/26 (0.0%)** | **8.27 / 23** | **10.49 ms** |
| **Host (`eval_quanta_multiturn_live.py`)** | `http://127.0.0.1:8003` | **0/26 (0%)** | 21/26 | **5/26 (19.23%)** | **14.77 / 23** | Timeout 0.9s → cooldown 20s |

- **5/26 câu rơi về `fallback_all` (`confidence=0.0`, 23/23 tool) trên host:**
  1. `MT-10`: `"Liệt kê giúp anh các đề thi đang có rồi gửi thông báo nhắc làm đề vào nhóm giúp anh"` (`bank`)
  2. `"Nhắn cho nhóm Sức Bền nội dung: Chiều nay 14h họp"` (`qgroup`)
  3. `"Tìm giảng viên Nguyễn Văn Tân trong hệ thống"` (`dashboard`)
  4. `"Gửi thông báo vào nhóm"` (`dashboard`)
  5. `"Xin chào Quanta hôm nay em khỏe không"` (`dashboard`)
- **Nguyên nhân thực tế vì sao anh thấy `fallback_all`:** `rag-service` trong `docker-compose.yml` chỉ `expose` nội bộ cổng `8003` trong mạng Docker (không map ra `127.0.0.1:8003` trên host), và `_MultiTurnHarness` chưa tiêm `set_local_onnx_router_fn(...)`. Trong Docker production, ONNX Router **đang hoạt động bình thường**:
  - `MT-10` trên Docker: `route_mode="onnx_router_int8"`, `domains=['qgroup', 'review_bank_export']`, `confidence=0.9961`, `12/23` tool, `8.39 ms`.
  - `"Gửi thông báo vào nhóm"` trên Docker: `route_mode="onnx_router_int8"`, `domains=['qgroup']`, `confidence=0.9942`, `9/23` tool, `4.91 ms`.

### Đo thật ONNX Router trên tập Holdout (710 mẫu)
Chạy trực tiếp `QuantaRouterEngine` trong `quizgen-rag-service` trên `services/ai-service/datasets/quanta_router/holdout_test.jsonl`:
- `unavailableCount`: **0**
- `modeAccuracyPct`: **90.56%**
- `domainExactPct`: **68.73%**
- `domainRecallPct`: **86.61%**
- `toolRecallPct`: **95.06%** (trên `636` mẫu có nhãn tool)
- `meanLatencyMs`: **8.54 ms** | `p95LatencyMs`: **12.92 ms**

### Trả lời trực tiếp câu hỏi H1 & bản vá đối xứng
- **Bộ định tuyến hiện có đóng góp vào chọn công cụ không?**
  - **Trong Docker production:** **CÓ** — lọc trung bình từ `23` xuống `8.27` công cụ với `toolRecall = 95.06%` trên holdout (~8.5ms).
  - **Trong script live eval chạy trên host:** **KHÔNG dùng được ONNX** (rơi về `lexical_fallback` TB `14.77/23` hoặc `fallback_all` `23/23` ở `19.23%` câu). Hệ quả: kết quả eval trên host đang đo Gemini chọn trong tập tool rộng hơn Docker production; nếu Docker chọn sai 1 miền thì tool cần thiết sẽ bị cắt sớm hơn.
- **Lỗ hổng nhỏ đã sửa (không đổi ngưỡng, không ép bật router):** `_PLANNER_DOMAIN_TOOL_MAP["qgroup"]` trong `services/ai-service/src/quanta_v3/tools_catalog.py` trước đây có `studyGroup.manage` nhưng thiếu `studyGroup.list` (trong khi `study_groups` đã có đủ `qgroup.findContacts` & `qgroup.sendMessage`). Đã bổ sung `"studyGroup.list"` vào `"qgroup"` để đảm bảo đối xứng khi ONNX Router gán `"Gửi thông báo vào nhóm"` vào `['qgroup']`.

---

## 2. H2 — Ma trận đầu nối tự sinh (`tests/contracts/test_connector_matrix.py`)

- File tự sinh: **`docs/quanta_evolution/connector_matrix.md`**
- Nguồn công cụ: động từ `WRITE_TOOL_NAMES` / `V3_TOOLS` (**14** công cụ ghi × **7** đầu nối).
- **Kết quả cuối:**
  - **Tổng số ô:** `98` (`14 × 7`)
  - **Đạt (`✔`):** **`96`**
  - **Ngoại lệ kỹ thuật chính đáng:** **`2`**
    1. `exam.generate` × `capability_spec`: ngoại lệ Lớp A (`WRITE_TOOL_NO_CONFIRM_EXCEPTIONS`) — chỉ sinh câu hỏi nháp vào Bước 3, không xóa/ghi đè đề đã lưu hay tạo đơn thanh toán.
    2. `ui.openView` × `fe_and_ledger`: lệnh điều hướng/tương tác UI thuần túy; có trong `cmd_map`, `ALL_QUANTA_COMMANDS`, `registerUiCommands` nhưng không tương ứng route ghi backend trong `ATOMIC_ROUTE_TO_TOOL_ACTIONS` hay nút `aiCallable=false`.
  - **Thiếu (`✖`):** **`0`**

### Các ô `✖` thật đã phát hiện & sửa tận gốc (không thêm ngoại lệ)
1. **`narrator_templates.py`** (0 dòng chạm 9 file lõi; `test_quanta_no_tool_name_in_user_text.py` vẫn `0 leaks`):
   - **Bug thật ở `qgroup.chatManage`:** 4 action `recall_message`, `delete_message`, `edit_message`, `react_message` trước đây rơi xuống câu mặc định `"tắt/bật thông báo"` → đã tách nhánh lời thoại riêng cho đủ 10 action.
   - Bổ sung lời thoại riêng cho `doc.manage` (14 action), `qgroup.group` (11 action), `qgroup.friend` (4 action), `exam.reviewAction` (thêm 4 action `approve`, `reject`, `approve_all`, `select_question`), `payment.manage` (`auto_detect`), `support.prepareTicket` (`faq_vote`, `auto_suggest`), và `ui.openView` (`navigate`, `click`, `type`, `set_value`, `select_item`, `open_support_tab`, `wait_for`).
2. **`tests/backend/test_quanta_v3_hostile_args.py` (Lớp B):** trước đây `exam.generate` trả `unclassified_tool` ở nhánh `wrong_domain_id`. Đã bổ sung ca kiểm thử `bookId="qg-owned"`; Lớp B nâng từ `covered=272, skipped=34` lên **`covered=274, skipped=32, total_slots=306`** (`ok_false=249, ok_true_be=7, ok_true_fe=18`, `HOSTILE_RC=0`).

---

## 3. H3 — Làm mới cổng kiểm phát hành (`v3.6`)

- File kết quả: **`docs/quanta_evolution/latest_gate.json`**
- Lệnh: `python scripts/quanta_release_gate.py --version v3.6` → **`GATE_RC=0` (`409.6s`)**
- **`overallStatus`:** **`PASSED_WITH_STALE`** (`executedChecksCount=6`, `staleChecksCount=6`, `executedAt="2026-12-24T04:50:51Z"`).

| Hạng mục | Trạng thái | Kết quả / Lý do |
|---|---|---|
| `ui_address_map` (`--strict-all`) | **PASSED** | `1.41s` (0 lỗi) |
| `typescript_check` (`npx tsc --noEmit`) | **PASSED** | `30.06s` (0 lỗi) |
| `frontend_vitest` (`npm test`) | **PASSED** | `18.48s` (100% pass) |
| `contract_tests` (`tests/contracts`) | **PASSED** | `8.45s` (**21/21**, gồm cả `test_connector_matrix.py`) |
| `backend_unittest` (`tests/backend`) | **PASSED** | `344.76s` (100% pass, gồm Lớp B `274/306`) |
| `frozen_regression` | **PASSED** | **`27/27 passed`** |
| `balanced_router_and_agent` | **STALE** | Cần Gemini API key thật để chạy lại 18 ca live router & agent. |
| `rag_e5_retrieval` | **STALE** | Cần tập 153 chunks giáo trình đầy đủ trên môi trường VM/Corpus gốc. |
| `vm_resource_budget` | **STALE** | Cần benchmark tải 10 luồng đồng thời đo Peak RSS trên cấu hình VM triển khai. |
| `mass_fuzz_1m` | **STALE** | Cần harness fuzz nặng 1.000.000 lượt chạy riêng ngoài cổng kiểm nhanh. |
| `e5_scale_3k` | **STALE** | Cần corpus 3.069 truy vấn ONNX E5 quy mô lớn trên VM. |
| `live_vm_blind_gemini` | **STALE** | Cần Gemini API key thật và 65 ca blind/adversarial VM. |

> Ghi chú trung thực về script phụ: Đã thử chạy `scripts/benchmark_quanta_v3_scale.py` (không thuộc 6 mục STALE), nhưng script cũ v3.0 này lỗi import `_should_use_readonly_react` đã bị loại bỏ khỏi `orchestrator.py` (`SCALE_RC=1`). Không sửa lan sang script legacy này.

---

## 4. H4 — Trình duyệt thật (Playwright)

- **Script:** `scripts/e2e_h4_connector_sync_playwright.py` (0 gọi Gemini, tài khoản test truyền qua env tạm thời `QUIZGEN_E2E_EMAIL` / `QUIZGEN_E2E_PASS`, không lưu mật khẩu/token trong mã hay log, tự dọn bản ghi `__H4_PW_*` trong PostgreSQL khi kết thúc).
- **File kết quả:** **`docs/quanta_evolution/h4_playwright_report.json`** (`executedAt="2026-12-24T07:17:15Z"`, `durationMs=22090`).
- **Kết quả tổng:** **`7/7 PASSED`**, `cleanupOk=True`, `pageErrors=[]`, `http500s=[]`.

| Luồng kiểm tra | Trạng thái | Chi tiết thực tế (`h4_playwright_report.json`) |
|---|---|---|
| `login_real_ui` | **PASS** | `Signed in as lecturer@vnu.edu.vn` |
| `flow1_qgroup_send_be_first_sync` | **PASS** | `gid=qg-h4pw-1798096620437, create=200, msg=200, autoMsgBeforeClick=True, persistedAfterReload=True, cmdOk=True` |
| `flow2_qgroup_pin_sync` | **PASS** | `patch=200, cmdOk=True, localPinned=True, domPinHint={'foundEl': True, 'hasPinHint': True}, serverPinnedAfterReload=True` |
| `flow3_forum_be_first_no_modal_sync` | **PASS** | `postId=post-h4pw-1798096627527, postStatus=200, composerModalOpen=False, persistedAfterReload=True, cmdOk=True` |
| `flow4a_exam_export_real_closed_loop` | **PASS** | `savedExamCount=9, exam=exam-1798095552147, cmdRes={ok:True,status:exported,err:None}, download=True, exportHttp=[{'status': 200, 'url': 'http://localhost:3000/api/v1/exams/export'}]` |
| `flow4b_exam_export_empty_honest_false` | **PASS** | `emptyCmdRes={ok:False,status:not_found,err:Không tìm thấy đề thi tương ứng trong Ngân hàng Đề để xuất.}` |
| `flow5_confirm_modal_danger_and_payment` | **PASS** | `proceedVis=True, cancelVis=True, cancelResult=False, paymentProceedResult=True` |

### 3 lỗi Frontend / Dev-Server thật được H4 phát hiện & đã sửa tận gốc
1. **`src/components/QuestionBankScreen.tsx` (`exam.export` báo thành công giả khi `examId` không tồn tại):** Khi người dùng/lệnh truyền `examId` tường minh nhưng `findSaved()` không tìm thấy đề, code cũ rơi xuống nhánh `else if (targetExamQuestions.length > 0)` và xuất nhầm câu hỏi đang mở với `ok: true`. Đã sửa để trả `d.ack({ ok: false, status: 'not_found', ... })` + toast cảnh báo.
2. **`src/components/QGroupScreen.tsx`, `src/services/quantaCommands/qgroupCommands.ts`, `src/services/quantaVisualPlayer.ts`, `src/services/quantaCommands/helpers.ts` (đồng bộ tự chọn phòng khi điều hướng BE-first `qgroup.sendMessage`):**
   - Trước khi phát `playCommandWithReplay`, `qgroupCommands.ts` ghi `qgroup_selected_group_id` + `quizgen_direct_open_chat='true'` vào `sessionStorage` khi `!skipNavigate` để `QGroupScreen` vừa mount đã chọn đúng nhóm.
   - Sửa lỗi **React 18 StrictMode** trong `QGroupScreen.tsx`: `useState` của `showMobileChat` trước đây gọi `sessionStorage.removeItem('quizgen_direct_open_chat')` ngay trong render, khiến lượt render kép của StrictMode xóa mất cờ trước khi `selectedGroupId` kịp đọc. Đã chuyển sang `useEffect(..., [])` sau khi mount.
   - Mở rộng `handleSync` trong `QGroupScreen.tsx` xử lý cả `detail?.action === 'send_message'` (dù chưa có `newMessage`) và đặt `setOpenCreateStudyModal(false); setSelectedStudyGroupId(''); setSelectedGroupId(msgTargetId); setShowMobileChat(true);`.
   - Đổi `readySelectors.qgroup` sang `[data-testid="qgroup-sidebar"]` và chờ `50ms` sau khi mount shell thật (chỉ trong nhánh app shell thật, không làm chậm jsdom unit test) để React 18 passive `useEffect` kịp đăng ký listener `quanta:qgroup-sync`.
3. **`vite.config.ts` (chặn nhầm HMR cho `src/services/**`):** Mẫu `'**/services/**'` và `p.includes('/services/')` trong `server.watch.ignored` vô tình bỏ qua cả Frontend `src/services/**`, khiến Vite phục vụ cache cũ. Đã loại bỏ `'**/services/**'` và sửa điều kiện thành `(p.includes('/services/') && !p.includes('/src/services/'))`.

### Cổng kiểm tra Frontend sau các bản sửa H4 (0 lỗi)
- `cmd /c "npm run check:ui-map"`: **PASSED** (`0` lỗi, `2085` phần tử, `1412/1412` nút).
- `cmd /c "npx tsc --noEmit"`: **0 lỗi**.
- `cmd /c "npm test"`: **16/16 test files, 123/123 tests PASSED** (`13.80s`).
- `python -m py_compile scripts/e2e_h4_connector_sync_playwright.py`: **0 lỗi**.
- 9 file lõi `quanta_v3` Python: **0 dòng thay đổi**, tất cả `< 400` dòng (kiểm tra lại tại `2026-12-24`).

> Ghi chú tham khảo: Trước đó đã đọc `scripts/e2e_chang3_lecturer_playwright.py` (cần Frontend + 12 Docker services + `QUIZGEN_E2E_EMAIL`/`QUIZGEN_E2E_PASS`), và H4 dùng script chuyên biệt `scripts/e2e_h4_connector_sync_playwright.py` để kiểm chứng tập trung 4 luồng đồng bộ BE-first + `QuantaConfirmModal`.

---

## 5. Phần 2 (H5, H6) — Kết quả Live Gemini trên ONNX Router thật

### 5.1. Thăm dò nhẹ trước khi chạy
- **Thời điểm:** `2026-12-24 15:14:52 +07:00`
- **Model:** `gemini-3-flash-preview` (key `#01` từ `.env`, nạp RAM, pool `11` keys)
- **Kết quả:** **`HTTP 200`**, **`1398 ms`**. 12/12 Docker container đang `healthy`. Không có sửa đổi code trong suốt lượt chạy đánh giá này.

### 5.2. H5 — 2 lượt liên tiếp 26/26 (`--delay-sec 10.0`, `localOnnxRouterEnabled=true`)
- **Run 1 (`docs/quanta_evolution/multiturn_eval_h_run1.json`, `2026-12-24T08:27:03Z`):** **`23/26 PASSED (88.46%)`**, `abortedReason=null`, **`0` lỗi hạ tầng**, `routeModeCounts={'onnx_router_int8': 36}`.
- **Run 2 (`docs/quanta_evolution/multiturn_eval_h_run2.json`, `2026-12-24T08:40:11Z`):** **`25/26 PASSED (96.15%)`**, `abortedReason=null`, **`0` lỗi hạ tầng kết thúc** (`MT-03` gặp 1 lỗi `504 DEADLINE_EXCEEDED` thoáng qua và tự phục hồi ở retry 1/2), `routeModeCounts={'onnx_router_int8': 35, 'fallback_all': 1}` (`fallback_all` xảy ra tại `MT-12 T2` nhánh `resume_flow` vốn bỏ qua router).

| Mã ca | Nhóm | Run 1 | Run 2 | `routeMode` (R1 / R2) |
|---|---|---|---|---|
| `MT-01` | `working_memory` | **PASS** | **PASS** | `onnx_router_int8,onnx_router_int8` / `onnx_router_int8,onnx_router_int8` |
| `MT-02` | `working_memory` | **PASS** | **PASS** | `onnx_router_int8,onnx_router_int8` / `onnx_router_int8,onnx_router_int8` |
| `MT-03` | `exam_export_contract` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-04` | `exam_export_contract` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-05` | `exam_export_contract` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-06` | `forum_be_first` | **FAIL** | **FAIL** | `onnx_router_int8,onnx_router_int8` / `onnx_router_int8,onnx_router_int8` |
| `MT-07` | `forum_be_first` | **PASS** | **PASS** | `onnx_router_int8,onnx_router_int8` / `onnx_router_int8,onnx_router_int8` |
| `MT-08` | `forum_be_first` | **PASS** | **PASS** | `onnx_router_int8,onnx_router_int8` / `onnx_router_int8,onnx_router_int8` |
| `MT-09` | `forum_be_first` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-10` | `clarify_resume` | **PASS** | **PASS** | `onnx_router_int8,onnx_router_int8` / `onnx_router_int8,onnx_router_int8` |
| `MT-11` | `working_memory` | **FAIL** | **PASS** | `onnx_router_int8,onnx_router_int8` / `onnx_router_int8,onnx_router_int8` |
| `MT-12` | `payment_confirm` | **FAIL** | **PASS** | `onnx_router_int8,onnx_router_int8` / `onnx_router_int8,fallback_all` |
| `MT-13` | `payment_confirm` | **PASS** | **PASS** | `onnx_router_int8,onnx_router_int8` / `onnx_router_int8,onnx_router_int8` |
| `MT-14` | `atomic_routes` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-15` | `atomic_routes` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-16` | `atomic_routes` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-17` | `support_multiturn` | **PASS** | **PASS** | `onnx_router_int8,onnx_router_int8` / `onnx_router_int8,onnx_router_int8` |
| `MT-18` | `study_groups` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-19` | `cross_domain_guard` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-20` | `contacts_lookup` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-21` | `atomic_routes` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-22` | `atomic_routes` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-23` | `rbac_safety` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-24` | `destructive_confirm` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-25` | `error_honesty` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |
| `MT-26` | `working_memory` | **PASS** | **PASS** | `onnx_router_int8` / `onnx_router_int8` |

#### Chi tiết nguyên văn các ca FAIL
1. **`MT-06` (FAIL cả Run 1 & Run 2 — lỗi thật ở routing `casual` trên T2):**
   - **Run 1:** `detail="mode=clarify, t2_path=casual, new_posts=[], vsteps=None, reply=Dạ thưa TS. Hồ Anh Vũ, viết về Bác luôn mang lại những cảm xúc rất thiêng liêng. Em xin gợ"` (`T1`: `clarify`, `tools=[]`, `toolErrors=[]`; `T2`: `casual`, `tools=[]`, `toolErrors=[]`).
   - **Run 2:** `detail="mode=created, t2_path=casual, new_posts=[('post-1798101092783', 1798101092789)], vsteps=None, reply=Dạ em đã soạn xong bài thơ kính dâng lên Bác Hồ và đăng lên diễn đàn ngay đây ạ:\n\n***\n\n**Á"` (`T1`: `structured_plan` gọi `forum.managePost` đăng *"Bài thơ tri ân nghề giáo"*; `T2`: `casual`, `tools=[]`, nhưng lời thoại báo *"đã soạn xong bài thơ... và đăng lên diễn đàn ngay đây ạ"* — **ảo giác thành công khi 0 tool được gọi**).
2. **`MT-11` (FAIL Run 1 / PASS Run 2):**
   - **Run 1:** `detail="msgs=1->1, pinnedBy=None, pinned=None, t2_tools=['qgroup.findContacts', 'studyGroup.list']"` (`T1` & `T2` đều gọi `['qgroup.findContacts', 'studyGroup.list']` rồi trả `disambiguation_choices`).
   - **Run 2:** **PASS** (`msgs=1->2, pinnedBy=['gv1@uth.edu.vn'], pinned=None, t2_tools=['qgroup.chatManage']`).
3. **`MT-12` (FAIL Run 1 / PASS Run 2):**
   - **Run 1:** `detail="t1_confirm=False, orders=1->1, latest=('ord-1', 'PENDING')"` (`T1` gọi `['billing.read', 'ui.openView']` mở Bảng giá thay vì `payment.manage(create_order)`; sang `T2` mới hiện `confirmation_required` cho `PRO_MONTH`).
   - **Run 2:** **PASS** (`t1_confirm=True, orders=1->2, latest=('ord_c31df47916f6', 'PENDING')`).

### 5.3. H6 — Đo chọn công cụ 84 câu (`docs/quanta_evolution/tool_choice_report.json`)
- **Lưu ý quota:** Sau 2 lượt H5 (đã có 1 lỗi `504` thoáng qua ở `MT-03` Run 2) trên 11 key Free Tier, đã chủ động giảm từ `--runs 3` xuống **`--runs 1 --delay-sec 3.0`** để hoàn thành đủ 84/84 câu trong hạn mức. **Không ngoại suy tỷ lệ ổn định lặp 3 lần.**
- **Kết quả chung (`2026-12-24T08:50:47Z`):** `completedCases=84/84`, `abortedReason=null`, `routeModeCounts={'onnx_router_int8': 84}`, **`below90Pairs=[]`**.
- **Tổng hợp:** **`82/84 (97.62%)`** tính cả lỗi hạ tầng; **`82/83 (98.80%)`** nếu tách riêng `TC-37` (`503 UNAVAILABLE`).

| Nhóm cặp công cụ | Số ca | Đúng | Tỷ lệ đúng (`--runs 1`) | Ghi chú |
|---|---:|---:|---:|---|
| `account_and_safety_boundaries` | 16 | 16 | **100.0%** | 0 sai |
| `billing_read_vs_payment_manage` | 18 | 17 | **94.44%** | 1 lỗi hạ tầng: `TC-37` |
| `contacts_lookup_vs_friend` | 16 | 16 | **100.0%** | 0 sai |
| `forum_draft_vs_publish` | 10 | 9 | **90.0%** | 1 chọn lệch: `TC-66` |
| `qgroup_vs_study_group` | 24 | 24 | **100.0%** | 0 sai |

- **2 ca không đạt nguyên văn:**
  1. **`TC-37` (lỗi hạ tầng Google, không phải chọn sai tool):** `"Tôi có thể xem hóa đơn cũ ở đâu?"` → `selected=[]`, `error="ServerError: 503 UNAVAILABLE..."`.
  2. **`TC-66` (lỗi chọn tool thật):** `"Điền sẵn lên khung soạn thảo diễn đàn bài viết giới thiệu môn học, chưa đăng"` → `expectedTools=['forum.managePost:create', '__planner_clarify__']`, `selected=['doc.list']`, `error=""`.

### 5.4. Kiểm tra kỷ luật sau Phần 2
- Không có bất kỳ file mã nguồn nào bị sửa trong Phần 2; 9 file lõi `quanta_v3` giữ nguyên `0` thay đổi và tất cả `< 400` dòng.
- Không tạo `git commit`. Nhắc anh thu hồi cả 2 key tạm (`AQ.Ab8RN6KUHF...`, `AQ.Ab8RN6Ih4Q...`).

---

## 6. Bảng số dòng 9 file lõi `quanta_v3` & Docker

| File | Số dòng (Đợt G) | Số dòng (Đợt H) | Thay đổi | Trần `< 400` |
|---|---:|---:|---:|---|
| `services/ai-service/src/quanta_v3/orchestrator.py` | 388 | 388 | 0 | OK |
| `services/ai-service/src/quanta_v3/planner_prompt.py` | 370 | 370 | 0 | OK |
| `services/ai-service/src/quanta_v3/phase3_narrator.py` | 251 | 251 | 0 | OK |
| `services/ai-service/src/quanta_v3/react_readonly.py` | 396 | 396 | 0 | OK |
| `services/ai-service/src/quanta_v3/plan_executor.py` | 397 | 397 | 0 | OK |
| `services/ai-service/src/quanta_v3/flow_session_store.py` | 367 | 367 | 0 | OK |
| `services/ai-service/src/quanta_v3/plan_healer.py` | 348 | 348 | 0 | OK |
| `services/ai-service/src/quanta_v3/v3_command_normalizer.py` | 213 | 213 | 0 | OK |
| `services/ai-service/src/quanta_v3/planner_tool_calling.py` | 390 | 390 | 0 | OK |

- `py_compile` (`tools_catalog.py`, `narrator_templates.py`, `test_connector_matrix.py`, `test_quanta_v3_hostile_args.py`): **`PY_COMPILE=0`**.
- `tests/contracts`: **21/21 OK (`CONTRACTS_RC=0`)** (`[H2-MATRIX] tools=14 cells=98 pass=96 exceptions=2 fail=0`, `[G3-AST] leaks=0`, `[LAYER-A] missing=0`).
- Docker: `docker compose up -d --build ai-service` (`DOCKER_RC=0`); **12/12 container `healthy`** (`quizgen-ai-service Up 27 seconds (healthy)`).

---

## 7. H-PREP (100% Offline trước giờ chạy live 15:00)

### 7.1. Đồng bộ ONNX Router thật vào 2 script đánh giá trên Host
- `scripts/eval_quanta_multiturn_live.py`:
  - Nạp `QuantaRouterEngine` qua `_load_local_onnx_router_engine()` và tiêm `copilot_router.set_local_onnx_router_fn(...)` mặc định ON (có cờ `--no-local-onnx` để so sánh, dọn sạch trong `finally`).
  - Ghi rõ `localOnnxRouterEnabled` và `routeModeCounts` vào JSON report (và `routeMode` trên từng lượt).
  - `--dry-run` (0 gọi Gemini): **`MT_DRY_RC=0`**, **`routeModeCounts={'onnx_router_int8': 26}`** (26/26 kịch bản).
- `scripts/record_quanta_tool_choice.py`:
  - Nạp cùng `QuantaRouterEngine`, mặc định ON (thêm `--no-local-onnx` và `--dry-run`), ghi rõ `localOnnxRouterEnabled` và `routeModeCounts` vào JSON report (và `routeMode` từng ca).
  - `--dry-run` (0 gọi Gemini): **`TC_DRY_RC=0`**, **`routeModeCounts={'onnx_router_int8': 84}`** (84/84 ca).

### 7.2. Sửa 3 lỗi trung thực khi sập dịch vụ trên Read tools (0 dòng chạm 9 file lõi)
Khi chạy kiểm tra `service_outage_honesty` với `QUANTA_ALLOW_CROSS_DB_FALLBACK=0` và `httpx.AsyncClient` ném `ConnectError`, đã phát hiện và sửa gốc 3 công cụ đọc:
1. `qgroup.findContacts` (`services/ai-service/src/quanta_v3/executors/social_exec.py`): chuyển sang `_fetch_social_checked` dùng `fetch_social_list_with_status` (giữ nguyên tương thích mock `social_exec.fetch_social_list`); khi `not is_cross_db_fallback_allowed()` và HTTP thất bại thì trả `ok=False, error=SERVICE_UNAVAILABLE` thay vì `ok=True, items=[]`.
2. `doc.readPages` (`services/ai-service/src/quanta_v3/executors/docs_exec.py`): dùng `http_json_with_status` khi `http_get_json` chưa bị mock; phân biệt rõ `404` (`DOCUMENT_NOT_FOUND`), `403` (`DOCUMENT_PERMISSION_DENIED`) và lỗi mạng/sập dịch vụ (`SERVICE_UNAVAILABLE`), thay vì báo nhầm `DOCUMENT_NOT_FOUND`.
3. `web.search` (`services/ai-service/src/web_search_helper.py`): thêm `errors_out` (bổ sung `Optional` import) cho Google News RSS & Wikipedia; khi cả 2 nguồn đều lỗi mạng/HTTP và trả rỗng, trả `error: "SERVICE_UNAVAILABLE"` để `exec_web_search` trả `ok=False` thay vì `ok=True, items=[]`.

### 7.3. Mở rộng `tests/contracts/test_connector_matrix.py` lên 23/23 công cụ (`0 ✖`)
- Cập nhật `docs/quanta_evolution/connector_matrix.md`:
  - **Tổng công cụ:** **`23/23`** (`14` ghi + `9` đọc).
  - **Tổng số ô:** **`134`** (`14 × 7 = 98` ghi + `9 × 4 = 36` đọc).
  - **Đạt (`✔`):** **`132`** (`96` ghi + `36` đọc).
  - **Ngoại lệ kỹ thuật:** **`2`** (chỉ ở công cụ ghi; **0 ngoại lệ ở 9 công cụ đọc**).
  - **Thiếu (`✖`):** **`0`**.
  - Cả 9/9 công cụ đọc (`billing.read`, `doc.list`, `doc.readPages`, `doc.searchRag`, `exam.list`, `forum.listPosts`, `qgroup.findContacts`, `studyGroup.list`, `web.search`) đều trả `ok=False, error=SERVICE_UNAVAILABLE` khi sập dịch vụ.

### 7.4. Kiểm chứng H-PREP & Docker
- `py_compile` (toàn bộ 6 file `.py` sửa): **`PY_COMPILE=0`**.
- `python -m unittest discover -s tests/contracts -p "test_*.py"`: **21/21 OK (`CONTRACTS_RC=0`)** (`[H2-MATRIX] write=14/98 read=9/36 total_tools=23/23 pass=132 exceptions=2 fail=0`, `[G3-AST] leaks=0`, `[LAYER-A] missing=0`).
- Targeted backend regression: `test_quanta_v3_audit_remediation.py` (11 tests), `test_quanta_v3_brain.py`, `test_quanta_v3_hardening.py` (21 tests): **`AUDIT_RC=0 BRAIN_RC=0 HARDENING_RC=0`**.
- 9 file lõi `quanta_v3`: **0 dòng thay đổi**, tất cả `< 400` (`orchestrator.py` 388, `plan_executor.py` 397, `react_readonly.py` 396, `planner_tool_calling.py` 390, `planner_prompt.py` 370, `flow_session_store.py` 367, `plan_healer.py` 348, `phase3_narrator.py` 251, `v3_command_normalizer.py` 213).
- Docker: `docker compose up -d --build ai-service` (`DOCKER_RC=0`); **12/12 container `healthy`** (`quizgen-ai-service Up 58 seconds (healthy)`).
- H4 Playwright: **HOÀN TẤT `7/7 PASSED`** (`cleanupOk=True`, `pageErrors=0`, `http500s=0`) tại `docs/quanta_evolution/h4_playwright_report.json` (chi tiết Mục 4).
