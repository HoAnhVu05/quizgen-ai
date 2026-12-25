# Báo cáo ĐỢT 4 — Sổ năng lực (Capability Registry), Script kiểm phủ (`--scope=lecturer`) & Playwright Runner (0 Gemini)

- **Ngày thực hiện:** 2026-12-25
- **Phạm vi:** CHỈ Web Giảng Viên (`--scope=lecturer`). Không đụng `src/components/admin/`, `AdminPortalScreen.tsx`, hay `student_portal`. Không nối Sổ năng lực vào Planner (mục `4.4` giữ hoãn đến khi nhóm Q-Group xanh 100%).
- **Trạng thái cổng kiểm:** Toàn bộ cổng Đợt 4 **ĐẠT (0 lỗi)**; không dùng quota Gemini; chưa commit git.

## 1. Các file tạo mới & chỉnh sửa

| File | Hành động | Số dòng | Mục đích |
|---|---|---:|---|
| [quantaCapabilityRegistry.json](file:///d:/HKDN/Quizgen%20AI/src/config/quantaCapabilityRegistry.json) | Tạo mới | — | Sổ năng lực v1.0.0 (`scope: "lecturer"`, 4 nhóm Đợt 5–8, 8 capability khởi đầu, `closedGroups: []`, `exceptions: []`) |
| [check_capability_coverage.cjs](file:///d:/HKDN/Quizgen%20AI/scripts/check_capability_coverage.cjs) | Tạo mới | 441 | Phân loại 4 nhóm trên 2086 phần tử, kiểm schema/verb/risk/confirm/closedGroups, xuất danh sách loại trừ |
| [package.json](file:///d:/HKDN/Quizgen%20AI/package.json) | Sửa | +1 | Thêm script `check:capability` |
| [test_quanta_capability_registry.py](file:///d:/HKDN/Quizgen%20AI/tests/contracts/test_quanta_capability_registry.py) | Tạo mới | 158 | Contract test: 0 unclassified, `write_irreversible => requiresConfirm`, đối xứng động từ 2 chiều, negative checks, `generate.main.openCheckSelector` |
| [quanta_capability_fixtures.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_capability_fixtures.py) | Tạo mới | 128 | 7 fixture kế hoạch cố định (0 Gemini) cho runner |
| [run_quanta_capability_runner.py](file:///d:/HKDN/Quizgen%20AI/scripts/run_quanta_capability_runner.py) | Tạo mới | 406 | Playwright Runner đi qua `PlanExecutor` -> `exec_ui_open_view` -> `_normalize_v3_command` -> FE `quantaCommandRegistry.runCommand` |
| [ui_whitelist.py](file:///d:/HKDN/Quizgen%20AI/services/ai-service/src/quanta_v3/ui_whitelist.py) | Sửa | +6/-1 | Fix Bug #1: không fallback về `visibleTestIds` cũ khi `safe_ctx["visibleTestIds"]` là `[]` |
| [quantaDOMOperator.ts](file:///d:/HKDN/Quizgen%20AI/src/services/quantaDOMOperator.ts) | Sửa | +1/-1 | Fix Bug #2: `humanType("", { mode: "replace" })` phải gọi `setElValue('')` cả khi visual mode ON |
| [quantaUIAddressMap.json](file:///d:/HKDN/Quizgen%20AI/src/config/quantaUIAddressMap.json) | Sửa | +1/-1 | Fix Bug #3: sửa `generate.main.openCheckSelector` dùng ID thật `aigen-header-tab-generate-btn` & `aigen-header-tab-history-btn` |
| [quantaTreeRunner.ts](file:///d:/HKDN/Quizgen%20AI/src/services/quantaTreeRunner.ts) | Sửa | +15/-2 | Fix Bug #4: chờ hydrate tối đa 2.5s và không gõ ID nội bộ (`qg-...`, `dm-...`, ...) vào ô tìm kiếm |
| [test_quanta_dot4_runner_bugs.py](file:///d:/HKDN/Quizgen%20AI/tests/backend/test_quanta_dot4_runner_bugs.py) | Tạo mới | 79 | Test RED→GREEN cho Bug #1 |
| [quantaDot4HumanTypeClear.test.ts](file:///d:/HKDN/Quizgen%20AI/tests/frontend/quantaDot4HumanTypeClear.test.ts) | Tạo mới | 64 | Test RED→GREEN cho Bug #2 và Bug #4 |
| [capability_scope_audit.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_scope_audit.json) | Xuất tự động | — | Danh sách đầy đủ `admin` (711) và `student` (86) bị loại để người dùng đối chiếu |
| [capability_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_report.json) | Xuất tự động | — | Báo cáo JSON kết quả chạy Playwright Capability Runner |

**Lưu ý độ dài file:** Cả 9 file lõi `quanta_v3` đều **KHÔNG bị chỉnh sửa** và giữ nguyên `< 400` dòng (`orchestrator.py` 397, `plan_executor.py` 396, `react_readonly.py` 396, `planner_tool_calling.py` 390, `planner_prompt.py` 378, `flow_session_store.py` 367, `plan_healer.py` 348, `phase3_narrator.py` 252, `v3_command_normalizer.py` 220). Hai script mới hơi vượt nhẹ ngưỡng 400 (`check_capability_coverage.cjs` 441 dòng, `run_quanta_capability_runner.py` 406 dòng) — sẽ tách helper gọn nếu cần ở Đợt 5.

## 2. Định dạng Sổ năng lực (`src/config/quantaCapabilityRegistry.json`)

- Trường gốc: `version`, `scope: "lecturer"`, `uiVerbsRef`, `closedGroups: []`, `groups` (4 nhóm Đợt 5–8), `capabilities` (8 capability mẫu), `exceptions: []`.
- Mỗi capability gồm: `capabilityId` (kebab-case duy nhất), `group`, `nameVi`, `path` (`backend_tool` hoặc `ui_sequence` tham chiếu `quantaUIVerbs.json`), `params` (`required`, `optional`, `schema` có giá trị biên min/mid/max), `preconditions`, `expected`, `risk` (`read` | `write_reversible` | `write_irreversible`), `requiresConfirm` (cưỡng bức `true` khi `risk === "write_irreversible"`), `elementIds`, `verifiedByRunner`.
- 8 capability khởi đầu: `qgroup-open-room-and-star`, `qgroup-search-conversations`, `qgroup-send-message-backend`, `qgroup-dissolve-group-backend` (`write_irreversible`, `requiresConfirm: true`), `chain-upload-to-qgroup-select`, `chain-bank-to-forum-search`, `chain-dashboard-to-generate`, `bank-configure-exam-codes`.

## 3. Phân loại phạm vi 2086 phần tử & Số lượng chưa phủ

Từ `npm run check:capability` và [capability_scope_audit.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_scope_audit.json):

- **Tổng UI map:** `2086`
  - `lecturer`: **`1289`** (đã phủ: **`20`**, ngoại lệ: **`0`**, chưa phủ: **`1269`**)
  - `admin` (ngoài phạm vi): **`711`** = `admin_portal` (694) + `extra_admin_shared` (15 nút `nav-admin-*` / `topheader-admin-*`) + `extra_admin_lecturer_screen` (2 nút `dashboard-hero-admin-bank-btn`, `dashboard-hero-admin-review-btn`)
  - `student` (ngoài phạm vi): **`86`** = `student_portal` (35) + `extra_student_shared` (4 nút `nav-student-*`) + `student_component_file` (47 phần tử trong `src/components/student/` gắn dưới `qgroup.sidebar`)
  - **`unclassified`: `0`**

### Chưa phủ theo nhóm Đợt 5–8

| Đợt | Group | Tổng | Đã phủ | Ngoại lệ | Chưa phủ |
|---|---|---:|---:|---:|---:|
| Đợt 5 | `qgroup` | 286 | 10 | 0 | 276 |
| Đợt 6 | `exam_4step` | 586 | 7 | 0 | 579 |
| Đợt 7 | `community` | 115 | 2 | 0 | 113 |
| Đợt 8 | `account_support_shared` | 302 | 1 | 0 | 301 |

### Chưa phủ theo màn hình (`lecturer`)

| Màn hình | Group | Tổng | Đã phủ | Chưa phủ |
|---|---|---:|---:|---:|
| `qgroup` | `qgroup` | 286 | 10 | 276 |
| `*` (dùng chung) | `account_support_shared` | 182 | 0 | 182 |
| `bank` | `exam_4step` | 185 | 3 | 182 |
| `upload` | `exam_4step` | 152 | 0 | 152 |
| `generate` | `exam_4step` | 135 | 4 | 131 |
| `review` | `exam_4step` | 114 | 0 | 114 |
| `forum` | `community` | 67 | 2 | 65 |
| `login` | `account_support_shared` | 60 | 0 | 60 |
| `study_groups` | `community` | 48 | 0 | 48 |
| `register` | `account_support_shared` | 27 | 0 | 27 |
| `support` | `account_support_shared` | 25 | 0 | 25 |
| `dashboard` | `account_support_shared` | 8 | 1 | 7 |

## 4. 4 lỗi thật bị Runner bắt ra & sửa tận gốc (RED → GREEN)

1. **Bug #1 (`ui_whitelist.py:847-852` — Backend):** Sau `navigate`, `plan_step_helpers.py` gán `visibleTestIds = []`, nhưng `safe_ctx.get("visibleTestIds") or snap_glob_ctx.get("visibleTestIds")` coi `[]` là falsy nên rơi về ID cũ của màn hình trước, gây `UI_ELEMENT_NOT_VISIBLE` giả cho mọi chuỗi liên màn hình.
   - *RED → GREEN:* `test_quanta_dot4_runner_bugs.py` (2/2 FAIL → 2/2 OK).
2. **Bug #2 (`src/services/quantaDOMOperator.ts:652` — Frontend):** `humanType(el, "", { mode: "replace" })` khi visual mode ON (`delay > 0`) chạy 0 vòng lặp và bỏ qua `setElValue('')`, trả `ok: true` nhưng ô input vẫn giữ giá trị cũ.
   - *RED → GREEN:* `quantaDot4HumanTypeClear.test.ts` (nhận `'__CAP_PW_QG__'` thay vì `''` → PASS).
3. **Bug #3 (`src/config/quantaUIAddressMap.json` — UI Map):** `generate.main.openCheckSelector` trỏ vào ID không tồn tại `aigen-header-tab-config-btn`, khiến việc bấm tab quay lại ở màn `generate` thất bại sau 8s. Đã đổi sang `aigen-header-tab-generate-btn` và `aigen-header-tab-history-btn`.
   - *RED → GREEN:* `test_generate_main_open_check_selector_uses_real_tab_ids` (FAIL → OK).
4. **Bug #4 (`src/services/quantaTreeRunner.ts:801-824` — Frontend):** `selectDynamicItem` không chờ danh sách hydrate bất đồng bộ và gõ thẳng mã nội bộ (`qg-...`) vào ô tìm kiếm người dùng ngay ở 0ms, làm `KÊNH CHUYÊN MÔN` bị lọc về 0. Đã bổ sung chờ hydrate 2.5s và bỏ qua việc gõ ID nội bộ vào ô tìm kiếm.
   - *RED → GREEN:* `quantaDot4HumanTypeClear.test.ts` (nhận `'qg-cap-hydrate-1'` trong ô search → `''`, 2/2 PASS).

**Ghi chú cho Đợt 5 (chưa sửa trong Đợt 4):**
- `services/document-service/src/routers/qgroups.py:567-568` mặc định `isStudyChannel = True` khi payload `POST /documents/qgroups` bỏ trống trường này (`storage_helpers.py:180` có pop lại cho `qg-*`, nhưng với ID khác có thể gây lẫn kênh học tập). Runner đã truyền tường minh `isStudyChannel: false`; nên kiểm tra hợp đồng này kỹ ở Đợt 5.

## 5. Kết quả Playwright Capability Runner (0 Gemini, Chromium thật)

Nguồn: [capability_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_report.json) (`2026-12-25T03:42:37Z`, `durationSec: 27.46`, `geminiCalls: 0`).

- **Tổng:** **`7/7 PASS`** (`failed: 0`, `skipped: 0`, `overallStatus: "PASS"`)
- **Ma trận 6 động từ UI:** `navigate: PASS`, `wait_for: PASS`, `select_item: PASS`, `click: PASS`, `type: PASS`, `set_value: PASS`
- **Dọn dữ liệu & Ổn định:** `cleanupOk: true` (đã xác nhận 0 dòng `__CAP_PW_QG__` trong PostgreSQL), `pageErrors: []`, `http500s: []`

| Ca kiểm | Nhóm | Trạng thái | Lệnh backend phát ra | Kiểm chứng DOM |
|---|---|---|---|---|
| `cap_qgroup_open_room_and_star` | `sample_capability` | PASS | `ui.openView`, 4× `ui.interact` | `chatHeaderTitle='__CAP_PW_QG__'` |
| `verb_matrix_type_qgroup_search` | `verb_matrix` | PASS | 2× `ui.interact` | `qgroupSearchValue='__CAP_PW_QG__'` |
| `verb_matrix_set_value_qgroup_search` | `verb_matrix` | PASS | `ui.interact` | `qgroupSearchValue=''` |
| `verb_matrix_bank_set_value_and_type` | `verb_matrix` | PASS | `ui.openView`, 3× `ui.interact` | `bankHeader={'codeCount': '2', 'title': 'Kỳ thi giữa kỳ CAP'}` |
| `chain_upload_to_qgroup` | `cross_screen_chain` | PASS | `ui.openView`, 2× `ui.interact` | `chatHeaderTitle='__CAP_PW_QG__'` |
| `chain_bank_to_forum` | `cross_screen_chain` | PASS | `ui.openView`, 2× `ui.interact` | `forumState={'feedVisible': True, 'searchVal': 'CAP_CHAIN_TEST'}` |
| `chain_dashboard_to_generate` | `cross_screen_chain` | PASS | `ui.openView`, 3× `ui.interact` | `generateTabVisible=True` |

## 6. Kết quả toàn bộ cổng kiểm cuối Đợt 4

- `python -m py_compile` (các file `.py` mới/sửa): **0 lỗi**
- `cmd /c "npm run check:capability"`: **exit 0** (`unclassified: 0`, `20` phủ, `0` ngoại lệ, `1269` chưa phủ)
- `cmd /c "npm run check:ui-map"`: **PASSED** (`141` zones, `2086` phần tử, `0` lỗi)
- `cmd /c "npx tsc --noEmit"`: **exit 0**
- `cmd /c "npm test"`: **19/19 file, 132/132 tests PASSED**
- `tests/contracts`: **28/28 OK** (16.032s)
- `tests/backend/test_quanta_dot4_runner_bugs.py`: **2/2 OK** (0.044s)
- `tests/backend/test_quanta_dot3_*.py`: **7/7 OK** (1.146s)
- Docker rebuild `docker compose up -d --build ai-service`: **exit 0**; đã kiểm bên trong container `quizgen-ai-service` thấy `generate.main.openCheckSelector` đã cập nhật đúng. *(Trạng thái health vừa khởi động `health: starting` tại giây thứ 6 sau recreate; 11/12 container còn lại `healthy`.)*

## 7. Mục CHƯA kiểm chứng & Rủi ro còn lại

- **1269 phần tử `lecturer` chưa phủ** (sẽ kiểm dần và đóng theo Đợt 5 → Đợt 9; không báo hoàn thành toàn hệ thống ở Đợt 4).
- **2 capability `backend_tool` mẫu** (`qgroup-send-message-backend`, `qgroup-dissolve-group-backend`) chưa chạy trong runner Đợt 4 (`verifiedByRunner: false`) — sẽ kiểm cùng toàn nhóm Q-Group ở Đợt 5.
- **Mục 4.4 (nối Sổ năng lực vào Planner):** CHƯA thực hiện theo đúng chỉ thị (đợi nhóm Q-Group xanh 100%).
- **Chưa kiểm lại `latest_gate.json`:** giữ nguyên theo nguyên tắc không tự cập nhật gate khi chưa có số đo mới.
- **Rủi ro nhẹ:** 2 script kiểm thử/phủ mới (`check_capability_coverage.cjs` 441 dòng, `run_quanta_capability_runner.py` 406 dòng) hơi vượt ngưỡng 400 dòng. Chú ý kiểm tra kỹ danh sách `extra_admin_lecturer_screen` (2 nút) và `student_component_file` (47 phần tử) trong [capability_scope_audit.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_scope_audit.json) trước khi sang Đợt 5.

## 8. Đề nghị duyệt trước khi sang Đợt 5

Đề nghị người dùng rà soát:
1. Định dạng [quantaCapabilityRegistry.json](file:///d:/HKDN/Quizgen%20AI/src/config/quantaCapabilityRegistry.json)
2. Danh sách loại trừ `admin`/`student` trong [capability_scope_audit.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_scope_audit.json)
3. Kết quả runner [capability_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_report.json) (`7/7 PASS`, 4 lỗi gốc đã sửa)

Sau khi người dùng xác nhận duyệt, sẽ bắt đầu **Đợt 5 — Q-Group (286 phần tử `lecturer`)**.
