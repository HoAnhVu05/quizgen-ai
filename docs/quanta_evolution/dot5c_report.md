# Báo cáo Đợt 5C — Xác nhận Q-Group 100% qua Pipeline Quanta Thật, Liên thông Cây Zone & Cổng A1 Nghiêm ngặt

- **Ngày thực hiện:** 2026-12-25
- **Phạm vi:** Web Giảng Viên (`--scope=lecturer`), **không sửa** `src/components/admin/`, `AdminPortalScreen.tsx`, hay `student_portal`.
- **Quota Gemini sử dụng:** **0** (`geminiCalls = 0`).
- **Git commit:** Chưa commit theo quy tắc chờ duyệt.
- **`latest_gate.json`:** Không chỉnh sửa.

---

## 1. Khắc phục triệt để 3 lỗi phương pháp của Đợt 5B

| Lỗi phương pháp Đợt 5B | Cách xử lý gốc ở Đợt 5C | Bằng chứng xác nhận |
| --- | --- | --- |
| Đi vòng Playwright (`285/292` bấm trực tiếp `page.locator.click/fill`) | Xóa sạch `try_observe`, `try_click`, `try_fill`, `try_select`, `try_checkbox` khỏi [quanta_runner_core.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_runner_core.py). Mọi tương tác tính điểm A1 đi qua [quanta_pipeline_driver.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_pipeline_driver.py) (`PlanExecutor → ui_whitelist → _normalize_v3_command → quantaCommandRegistry → QuantaTreeRunner`). | **`285/285`** Q-Group có `via: "pipeline:*"` (`240` full BE→FE + `45` guarded `aiCallable=false`) |
| `try_observe` chấm PASS cho `75+` nút/ô tương tác | Cấm hoàn toàn `action: "observe"` cho phần tử tương tác. Chỉ cho phép `wait_for` với `heading`, `container`, hoặc `<input readOnly/disabled>` thật trên DOM (`domReadOnly: true`). | **`observe = 0`**, toàn bộ `11` mục `wait_for` đều là `heading`/`container`/`domReadOnly: true` |
| Cổng kiểm bỏ lọt `summary.overallStatus: "FAIL"` | Siết [check_capability_coverage.cjs](file:///d:/HKDN/Quizgen%20AI/scripts/check_capability_coverage.cjs) bắt buộc ở `--strict`: `overallStatus === "PASS"`, `via` hợp lệ (và `pipeline:be_guard+fe_treerunner` chỉ chấp nhận khi `aiCallable === false`), cấm `observe` / `wait_for` trên phần tử tương tác. | [test_quanta_capability_registry.py](file:///d:/HKDN/Quizgen%20AI/tests/contracts/test_quanta_capability_registry.py) PASS đủ test âm/dương; `--group=qgroup --strict` **EXIT 0** |

---

## 2. Sửa cây `zones` Q-Group & Contract test liên thông

Trong [quantaUIAddressMap.json](file:///d:/HKDN/Quizgen%20AI/src/config/quantaUIAddressMap.json) (`141` → **`145` zones**, `2109` phần tử):
- Nối đúng 3 zone đứt:
  - `qgroup.settings_modal` → `parentZone: "qgroup.header_menu"`, `openTriggerId: "qgroup-menu-channel-settings-btn"`
  - `qgroup.study_members` → `parentZone: "qgroup.study_settings_modal"`, `openTriggerId: "qgroup-study-settings-tab-members-btn"`
  - `qgroup.study_announcements` → `parentZone: "qgroup.study_settings_modal"`, `openTriggerId: "qgroup-study-settings-tab-announcements-btn"`
- Chuyển `qgroup.chat_stream` và `qgroup.composer` sang `parentZone: "qgroup.chat_header"`.
- Sửa `qgroup.main.openCheckSelector` thành `[data-testid="qgroup-sidebar"], [data-testid="qgroup-chat-header"]` để hoạt động đúng trên mobile (`390×844`).
- Bổ sung 4 zone mới tách khỏi `qgroup.sidebar` / `qgroup.header_menu`: `qgroup.study_history_modal`, `qgroup.study_history_quick_assign`, `qgroup.live_monitor_modal`, `qgroup.invite_link_modal`.
- Thêm contract test [test_quanta_zone_tree_connectivity.py](file:///d:/HKDN/Quizgen%20AI/tests/contracts/test_quanta_zone_tree_connectivity.py) (**3/3 OK**): kiểm tra không vòng lặp, leo về `qgroup.main`, có `openCheckSelector`, và mọi `openTriggerId` nằm đúng trong chuỗi tổ tiên `parentZone`.

---

## 3. Các lỗi gốc thật phát hiện & sửa (RED → GREEN)

1. **`QuantaTreeRunner.ensureZoneOpen` ([quantaTreeRunner.ts](file:///d:/HKDN/Quizgen%20AI/src/services/quantaTreeRunner.ts)):**
   - Bỏ qua các dropdown cha đã tự đóng phía sau modal đang mở (vd `qgroup.header_menu` khi `qgroup.study_settings_modal` đang mở).
   - Cho phép tìm `openCheckSelector` của dropdown ở `document` level khi render dạng portal/sibling.
   - Bổ sung `findVisibleSelector()` dùng `querySelectorAll` lọc `isVisible()` cho mọi selector phân tách dấu phẩy (sửa lỗi `qgroup-header-mobile-back-btn` trên mobile khi `qgroup-sidebar` đang `hidden`).
   - Hỗ trợ `setAddressValue` nguyên tử cho `date`, `time`, `datetime-local`, `color`.
2. **`QuantaDOMOperator.isVisible` ([quantaDOMOperator.ts](file:///d:/HKDN/Quizgen%20AI/src/services/quantaDOMOperator.ts)):**
   - Cho phép `<input type="range">` overlay có `opacity: 0` (thanh tua `audio-player-seek-input` nằm trên waveform) được nhận diện là hiển thị & tương tác được.
3. **`uiCommands.ts` ([uiCommands.ts](file:///d:/HKDN/Quizgen%20AI/src/services/quantaCommands/uiCommands.ts)):**
   - Chuyển tiếp đủ `targetGroupId`, `targetPartnerEmail`, `targetGroupName`, `targetPostId`, `targetPostTitle` vào `selectDynamicItem`, `setAddressValue`, `typeAddress`.
   - Test tái hiện RED → GREEN: [quantaDot5cTreeRunnerFixes.test.ts](file:///d:/HKDN/Quizgen%20AI/tests/frontend/quantaDot5cTreeRunnerFixes.test.ts) (**5/5 PASS**).
4. **`api-gateway/src/main.py` — gốc rễ toàn bộ lỗi `HTTP 503` thoáng qua ([main.py](file:///d:/HKDN/Quizgen%20AI/api-gateway/src/main.py)):**
   - `httpx.Limits(keepalive_expiry=30.0)` lớn hơn mặc định `5s` của Uvicorn gây `RemoteProtocolError` khi tái sử dụng socket rảnh (`503 /api/v1/auth/me`, `503 /api/v1/ai/token-quota`).
   - Sửa `keepalive_expiry=4.0` và retry đúng 1 lần cho `GET`/`HEAD` (không retry `POST`) trên `(httpx.RemoteProtocolError, httpx.ConnectError)`.
   - Test tái hiện RED → GREEN: [test_quanta_dot5c_gateway_keepalive.py](file:///d:/HKDN/Quizgen%20AI/tests/backend/test_quanta_dot5c_gateway_keepalive.py) (**3/3 OK**). Đã rebuild `quizgen-api-gateway` & `quizgen-ai-service` (`12/12 healthy`) → **`http500s: 0`**.

---

## 4. Kết quả lượt chạy Playwright sạch cuối cùng (`task-4064`)

Nguồn: [capability_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_report.json) (`generatedAt = 2026-12-25T05:57:24Z`, `durationSec = 609.97`, 1 lượt nguyên vẹn không cắt ghép):

- **`summary.overallStatus`: `"PASS"`** (`11/11 PASS`, `0 FAIL`, `0 SKIP`)
- **`http500s`: `0`** | **`pageErrors`: `0`** | **`cleanupOk`: `true`** (đã xóa sạch `__CAP_PW_*` và `@cap-pw.local`, kể cả `peer1..peer5`, `student1..student2`, `CAPJOIN1`, `CAPINV1`, `COJOIN1`, `COUNT(*)=0`)
- **`verifiedElements` toàn runner:** **`293`** (`be_fe = 248`, `guarded = 45`, **`observe = 0`**)
- **Phân rã minh bạch Q-Group (`295` phần tử giảng viên):**
  - **PASS qua pipeline đầy đủ BE → FE (`via: "pipeline:ui.interact"` / `file_chooser`):** **`240`**
  - **PASS qua chốt BE + FE TreeRunner (`via: "pipeline:be_guard+fe_treerunner"`, CHỈ cho `aiCallable: false`):** **`45`** (mỗi nút đều đã chứng minh BE trả `UI_ELEMENT_NOT_AI_CALLABLE` rồi mới chạy qua `QuantaTreeRunner` — giữ nguyên lớp bảo mật, 0 bypass Playwright)
  - **Ngoại lệ bất khả kháng đã anh duyệt (`approvedByUser: true`):** **`10`** (giữ nguyên đúng 10 mục từ Đợt 5B, 0 thêm mới)
  - **Chưa xác nhận:** **`0`** (`[CLOSED]`)
- **Phân rã `action` của `285` phần tử Q-Group PASS:**
  - `click`: **208** | `type`: **38** | `set_value`: **24** | `wait_for`: **11** (gồm `heading`/`container` và 3 ô `readOnly`: `qgroup-details-code-input`, `qgroup-details-owner-input`, `qgroup-study-settings-code-input`) | `select_item`: **3** | `set_input_files`: **1** | **`observe`: `0`**
- **Quét DOM A2 ([dom_sweep_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/dom_sweep_report.json)):**
  - `36` trạng thái, `2795` phần tử tương tác quan sát
  - **`MISSING_IN_UI_MAP`: `0`**
  - **`MISSING_TESTID`: `19`** (`div: 13`, `span: 6` — toàn bộ là thẻ avatar/tên/badge kế thừa `cursor-pointer`, **0** button/input/select/link)
  - `dynamicRecordChecks`: **3/3 OK** (`data-group-id`, `data-partner-email`, `data-doc-id`)

---

## 5. Toàn bộ cổng kiểm cuối

| Cổng kiểm | Kết quả |
| --- | --- |
| `node scripts/check_capability_coverage.cjs --scope=lecturer --export-excluded ...` | **EXIT 0** |
| `npm run check:capability` (`closedGroups: ["qgroup"]`) | **EXIT 0** |
| `node scripts/check_capability_coverage.cjs --scope=lecturer --group=qgroup --strict` | **EXIT 0** (`[dot5] qgroup: tổng=295 \| khai báo=285 \| xác nhận=285 \| chỉ khai báo=0 \| ngoại lệ=10 \| chưa xác nhận=0 [CLOSED]`) |
| `npm run check:ui-map` | **EXIT 0** (`145` zones, `2109` phần tử, `1413/1413` nút, `0` lỗi/cảnh báo) |
| `npx tsc --noEmit` | **EXIT 0** |
| `npm test` (Vitest) | **EXIT 0** (toàn bộ 22 files pass, `quantaDot5cTreeRunnerFixes.test.ts` **5/5 PASS** sau sửa cuối) |
| `python -m unittest discover -s tests/contracts -p "test_*.py"` | **EXIT 0** (**32/32 OK**, `H2-MATRIX pass=132 fail=0`, `G3-AST leaks=0`) |
| `python -m unittest discover -s tests/backend -p "test_quanta_dot*.py"` | **EXIT 0** (**21/21 OK**, gồm `test_quanta_dot5c_gateway_keepalive.py` **3/3 OK**) |
| `python -m unittest discover -s tests/backend -p "test_qgroup_persistence_and_join.py"` | **EXIT 0** (**4/4 OK**) |
| `docker compose up -d --build api-gateway ai-service` | **EXIT 0**, `12/12` container `healthy` |

### Trần `< 400` dòng
- **9/9 file lõi `quanta_v3`:** `orchestrator.py` (397), `plan_executor.py` (396), `react_readonly.py` (396), `planner_tool_calling.py` (390), `planner_prompt.py` (378), `flow_session_store.py` (367), `plan_healer.py` (348), `phase3_narrator.py` (252), `v3_command_normalizer.py` (220) — **tất cả `< 400`**.
- **13/13 script runner/checker:** `check_capability_coverage.cjs` (357), `quanta_dot5b_seed.py` (347), `quanta_pipeline_driver.py` (300), `quanta_qgroup_runner_suite.py` (270), `quanta_runner_core.py` (216), `run_quanta_capability_runner.py` (208), `quanta_qgroup_modal_suite.py` (187), `quanta_qgroup_peer_suite.py` (159), `quanta_qgroup_study_suite.py` (142), `quanta_dom_sweeper.py` (138), `quanta_qgroup_study_monitor_suite.py` (129), `quanta_capability_fixtures.py` (128), `capability_classifier.cjs` (114) — **tất cả `< 400`**.

---

## 6. Đề nghị duyệt

Kính mời anh duyệt **Đợt 5C** (`qgroup` đóng sổ thật theo chuẩn pipeline Quanta A1: `285/295` xác nhận qua pipeline + `10` ngoại lệ đã duyệt + `0 observe` + `overallStatus: "PASS"` + `http500s: 0` + `domMissingMap: 0`) và cho phép chuyển sang **Đợt 6 — Sinh đề 4 bước (`upload`, `generate`, `review`, `bank`)** áp dụng đúng chuẩn pipeline A1 nghiêm ngặt này ngay từ đầu.
