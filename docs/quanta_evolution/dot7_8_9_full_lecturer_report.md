# Báo cáo Chặng 2 (Turbo 5 Subagents — Đợt 7 + 8 + 9): Phủ 100% Web Giảng Viên Quanta AI

- **Ngày hoàn tất:** 2026-12-25
- **Phạm vi:** Hoàn tất `exam_4step` (`511/511`), khóa dứt điểm 3 vết nhỏ `qgroup`, và phủ toàn bộ `425`+ phần tử còn lại của Web Giảng Viên (`forum`, `study_groups`, `support`, `dashboard`, `*` dùng chung, `login`, `register`) bằng **5 subagent chạy song song** + **Đa trình duyệt song song (`Parallel Shards`)**.
- **Không chạm:** `src/components/admin/`, `AdminPortalScreen.tsx`, `student_portal`, `latest_gate.json`. **Không `git commit`**, **không `git add .`**.

---

## 1. Bảng Phủ A1 Toàn Web Giảng Viên (`khai báo` vs `đã được runner xác nhận`)

Nguồn: `node scripts/check_capability_coverage.cjs --scope=lecturer --export-excluded docs/quanta_evolution/capability_scope_audit.json` đối chiếu `docs/quanta_evolution/capability_report.json`.

- **Tổng UI map (`quantaUIAddressMap.json`):** `2064` phần tử / `137` zones (`0` lỗi, `0` cảnh báo).
- **Phân loại vai trò:** `lecturer: 1259` | `admin (loại): 713` | `student (loại): 92` | `unclassified: 0`.
- **Tổng hợp Web Giảng Viên:**
  - **Khai báo trong sổ (`declared`):** **`1192`** (`45` capabilities)
  - **Runner xác nhận thật A1 (`verifiedByRunner: true` + `via="pipeline:*"`):** **`1192`** (**`100%`** các phần tử đang chạy!)
  - **Chỉ khai báo (chưa chạm):** **`0`**
  - **Ngoại lệ (`exceptions`):** **`67`** (`10` `qgroup` đã duyệt + `57` chưa duyệt chờ anh quyết định)
  - **Chưa xác nhận (`unverified`):** **`0`**
  - **`observeCount`:** **`0`** (tuyệt đối không dùng `observe` cho phần tử tương tác)

### Theo nhóm Đợt 5–8

| Nhóm | Tổng | Khai báo | Xác nhận A1 | Ngoại lệ | Chưa xác nhận | Trạng thái |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `[dot5] qgroup` | `299` | `289` | **`289`** | `10` (đã duyệt) | `0` | **`[CLOSED]`** (`--strict` EXIT 0) |
| `[dot6] exam_4step` | `511` | `511` | **`511`** (`100.00%`) | **`0`** | `0` | **`[CLOSED]`** (`--strict` EXIT 0) |
| `[dot7] community` | `124` | `75` | **`75`** | `49` (component mồ côi) | `0` | Chờ anh duyệt |
| `[dot8] account_support_shared` | `325` | `317` | **`317`** | `8` (`7` dead UI + `1` ErrorBoundary) | `0` | Chờ anh duyệt |
| **Tổng Web Giảng Viên** | **`1259`** | **`1192`** | **`1192`** | **`67`** | **`0`** | **`chưa xác nhận = 0`** |

### Theo từng màn hình (12 màn hình)

| Màn hình | Nhóm | Tổng | Khai báo | Xác nhận A1 | Ngoại lệ | Chưa xác nhận |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `qgroup` | `qgroup` | `299` | `289` | **`289`** | `10` | `0` |
| `upload` | `exam_4step` | `96` | `96` | **`96`** | `0` | `0` |
| `generate` | `exam_4step` | `106` | `106` | **`106`** | `0` | `0` |
| `review` | `exam_4step` | `116` | `116` | **`116`** | `0` | `0` |
| `bank` | `exam_4step` | `193` | `193` | **`193`** | `0` | `0` |
| `forum` | `community` | `75` | `75` | **`75`** | `0` | `0` |
| `study_groups` | `community` | `49` | `0` | `0` | `49` (mồ côi) | `0` |
| `dashboard` | `account_support_shared` | `10` | `10` | **`10`** | `0` | `0` |
| `support` | `account_support_shared` | `33` | `33` | **`33`** | `0` | `0` |
| `*` (dùng chung) | `account_support_shared` | `192` | `191` | **`191`** | `1` | `0` |
| `login` | `account_support_shared` | `63` | `56` | **`56`** | `7` | `0` |
| `register` | `account_support_shared` | `27` | `27` | **`27`** | `0` | `0` |

---

## 2. Nguồn gốc Báo cáo Gộp & Hiệu năng Song Song (Minh bạch 100%)

Không có thay đổi mã nguồn nào giữa lượt chạy `task-5630` và `task-5637`. Kết quả gộp tại `docs/quanta_evolution/capability_report.json` được tạo bằng `--merge-shards` trên đúng 10 shard PASS:

- **9 shard từ lượt song song 3 worker `task-5637`** (`wall = 630.6s`, `cumulative = 1457.51s`, **tăng tốc `2.31×`**):
  - `exam_6b_bank`: EXIT 0 | `exam_6b_steps123`: EXIT 0 (`aigen-prompt-preset-chip-btn` PASS!) | `exam_6b_special`: EXIT 0 (`geminiCalls = 2`) | `exam_p1`: EXIT 0
  - `community_forum`: EXIT 0 | `community_study_support`: EXIT 0
  - `shared_shell_profile_billing`: EXIT 0 | `shared_preview_copilot`: EXIT 0 | `auth_login_register`: EXIT 0
- **Shard `qgroup` từ lượt `task-5630`** (chạy trên cùng mã nguồn):
  - `qgroup`: EXIT 0 **`11/11 PASS`**, `verified = 296 (be_fe = 248, guarded = 48, observe = 0)`, `directAdd = True, transfer = True, leave = True, coLeave = True`.
  - *Ghi chú trung thực về contention:* Ở lượt 3 worker (`task-5637`), `qgroup` bị lỗi duy nhất `qgroup_peer_social_transfer_leave` (`directAdd=False`, đạt `10/11`, `120/121` toàn suite) do tranh chấp CPU/mạng khi 3 trình duyệt cùng chạy bước lookup; ở 1 worker (`task-5630`) và 2 worker (`task-5578`, `37/37 PASS`), `qgroup` đều đạt `11/11` ổn định.
- **Tổng hợp sau `--merge-shards` (`task-5653`):**
  - **`121/121 PASS` | `0 FAIL` | `0 SKIP` | `summary.overallStatus = "PASS"`**
  - **`verifiedElementsCount = 1194`** (`pipelineBeFeCount = 1108`, `pipelineGuardedCount = 86`, `observeCount = 0`)
  - **`geminiCalls = 2`** (chỉ trong `exam_6b_special`, cấu hình tối thiểu 1 câu)
  - **`cleanupOk = true`** (`COUNT(*) = 0` trên toàn bộ bảng DB + dọn sạch Redis `*usr-cap-*` & file upload tạm)
  - **`pageErrors = 0` | `http500s = 0`**
- **Quét chéo DOM A2 (`docs/quanta_evolution/dom_sweep_report.json`):**
  - `statesSweptCount = 137` | `totalInteractiveSeen = 9496` | **`missingInUiMapCount = 0`** | `missingTestIdCount = 112` (chủ yếu là thẻ `div` thống kê nền Dashboard và thẻ profile sidebar không phải leaf interactive button).
  - **`dynamicRecordChecks`: `12/12` đều `ok: true`** (`data-group-id`, `data-partner-email`, `data-doc-id`, `data-exam-id`, `data-question-id`, `data-post-id`).

---

## 3. Toàn bộ Bug Sản Phẩm & Lỗ Hổng Kiến Trúc Đã Phát Hiện và Vá Gốc (RED → GREEN)

1. **[CRITICAL — HTTP 500] `services/support-service/src/main.py:198-207`:** `_lookup_locked_user_by_email` truy vấn sai cột `name` thay vì `full_name`, làm `POST /api/v1/support/tickets/account-unlock-request` trả HTTP 500 khi người dùng bị khóa gửi yêu cầu mở khóa. Đã sửa sang `full_name`, rebuild `quizgen-support-service`, test `tests/backend/test_support_unlock_column.py` PASS.
2. **Đứt chuỗi nhiều nút UI trên CÙNG 1 màn hình (`services/ai-service/src/quanta_v3/plan_step_helpers.py`):** Khi bước trước trong cùng plan là thao tác đổi DOM (`click`/`select_item`/`set_value`/`navigate`/tool mở UI), `build_step_execution_context` tự động xóa `visibleTestIds` cũ và suy `openModalId`, không chạm vào `plan_executor.py` (`396` dòng). Test RED → GREEN: `tests/backend/test_quanta_dot7_multistep_ui_chain.py` (`2/2 OK`).
3. **`MODAL_NOT_DIRECTLY_CLICKABLE` chặn nhầm modal đang mở (`services/ai-service/src/copilot_system_rag.py:474-498`):** Cho phép bấm nút trong `.modal` không có `openTriggerId` khi `open_modal_id` khớp zone đó hoặc nút đã hiển thị trong `visible_test_ids` (mở khóa toàn bộ 9 nút `public_profile.modal` và 7 nút `lightbox.modal`). Đã rebuild `quizgen-ai-service`, test `tests/backend/test_copilot_open_modal_clickable.py` PASS.
4. **Đóng nhầm global modal khi thao tác ngay bên trong modal (`src/services/quantaCommands/helpers.ts:118-122` & `uiCommands.ts:270-286`):** Chỉ phát `quanta:close-global-modals` khi thực sự chuyển màn hình (`current !== safeScreen`) và bỏ qua `navigateToScreen` với các zone toàn cục/modal (`app.*`, `copilot.*`, `profile.*`, `public_profile.*`, `billing.*`, `pricing.*`, `payment_qr.*`, `docpreview.*`, `lightbox.*`).
5. **Chặn tương tác bên trong Copilot Panel & Bridge HUD (`src/services/quantaTreeRunner.ts:550-705`):** Cho phép `QuantaTreeRunner` tương tác các ID `copilot.*`, `quanta-copilot*`, `copilot-*`, `markdown-*`, `maintenance-copilot-*` qua pipeline thật.
6. **Xóa lọc tìm kiếm kẹt khi `selectDynamicItem` tra bằng ID nội bộ (`src/services/quantaTreeRunner.ts:887-905`):** Tự động xóa `searchInput` cũ khi tìm `isRawInternalId` không thấy.
7. **Race condition hủy lời mời kết bạn (`src/App.tsx:3041-3084`):** `onCancelFriendRequest` trước đây không `await` lệnh hủy và không truy vấn `/documents/friend-requests?type=sent` khi `localStorage` thiếu `requestId`. Đã sửa gốc.
8. **Bug kẹt trạng thái `submitSuccess` & dropzone không phải `<label>` (`src/components/SupportCenterScreen.tsx`):** Reset `setSubmitSuccess(false)` và `setSubmitErrorMessage('')` ở cả 3 nút vào tab Tạo phiếu mới; bọc `support-create-file-input` trong `<label data-testid="support-create-file-dropzone">` (kèm reset `e.target.value = ''`); gắn `data-ticket-id={t.id}` cho thẻ phiếu hỗ trợ.
9. **Không chọn lại được cùng tên file sau khi xóa (`src/components/forum/ForumComposerModal.tsx` & `ForumEditPostModal.tsx`):** Reset `inputEl.value = ''` trong các handler chọn file/ảnh.
10. **Gỡ bỏ component mồ côi đã được duyệt (`TextbookHodBadge.tsx`):** Đã xóa `src/components/textbook/TextbookHodBadge.tsx`, re-export, và `textbook-hod-approve-item-btn` khỏi UI map/registry/contract test.
11. **Sửa 3 lỗi âm thầm trong `merge_dom_sweeps` (`scripts/quanta_merge_shards.py`):** Đọc đúng `statesSwept`, đếm đúng `MISSING_TESTID`, dedup đúng `dynamicRecordChecks` theo `(screen, check, selector)`. Test `tests/backend/test_quanta_merge_dom_sweeps.py` PASS.
12. **Khóa cây liên thông `zones` toàn bộ 12 màn hình Giảng viên (`tests/contracts/test_quanta_zone_tree_connectivity.py` — `7/7 OK`) & mở rộng `quantaUIAddressMap.json` (`137` zones, `2064` phần tử):** Sửa `dashboard.main.openCheckSelector` hỗ trợ đa vai trò (`lecturer`/`hod`/`admin`), `auth.register.openCheckSelector` trỏ vào persistent wrapper `[data-testid="register-main-screen"]`, nối `payment_qr.modal.openTriggerId = "pricing-select-pro_month-btn"`, chuyển `copilot-fab-open-btn` + `copilot-nudge-*` sang `app.global_ui`, gắn `login-email-input` / `login-password-input`, và đăng ký toàn bộ dynamic prefixes bị sweep bắt (`qgroup-unhide-group-item-btn`, `qgroup-att-download-file-item-btn`, `forum-comment-*`, `support-faq-*`, `support-csat-star-*`, `dashboard-*`, `pricing-select-free-btn`, `profile-title-opt-item-btn`, `docpreview-excel-sheet-tab-item-btn`, `login-onboarding-title-item-btn`, v.v.).
13. **Hạ tầng dọn dữ liệu 5 shard mới (`scripts/quanta_shard_cleanup.py`, `scripts/quanta_modal_probes.py`, `scripts/quanta_shard_isolation.py`, `scripts/quanta_parallel_orchestrator.py`):** Cô lập hoàn toàn `s7`–`s11_locked` với `@cap-pw.vnu.edu.vn`, dọn theo đúng thứ tự FK trên `social`, `support`, `payments`, `auth`, `ai` và kiểm `COUNT(*) == 0`.
14. **Chỉnh `type` cho 4 wrapper hiển thị/modal root (`forum-post-card`, `profile-revoke-confirm-modal`, `pricing-personal-token-card`, `quanta-confirm-modal` → `heading`):** Đúng bản chất DOM là vùng hiển thị, tương tự cách Chặng 1 chuẩn hóa 3 modal container.

### Lưu ý kỹ thuật phụ (không chặn luồng, ghi nhận để anh cân nhắc sau)
- `src/components/ForumScreen.tsx:662` (`handleDeleteComment`) và `src/components/SupportCenterScreen.tsx:780` (`support-faq-helpful-btn`) còn dùng `window.confirm` / `window.alert` gốc trình duyệt.
- `src/components/qgroup/MessageAttachmentList.tsx:119-155` (thẻ đính kèm clickable) và `src/components/SupportCenterScreen.tsx:1348` (thẻ phiếu hỗ trợ) có thể gắn thêm `data-testid` cụ thể ở đợt UX tiếp theo.

---

## 4. Danh Sách Ngoại Lệ Cuối Cùng (`67` mục — chờ anh quyết định)

### A. Đã được anh duyệt (`10` mục — `qgroup [CLOSED]`)
- `qgroup-ai-summary-ack-btn`, `qgroup-ai-summary-close-btn` (cần gọi Gemini API)
- `qgroup-huddle-banner-join-btn`, `qgroup-huddle-banner-join-mobile-btn` (cần người dùng từ xa mở Huddle)
- `qgroup-huddle-mini-unlock-audio-btn`, `qgroup-huddle-unlock-audio-btn` (chỉ hiện khi trình duyệt chặn autoplay LiveKit)
- `qgroup-incoming-huddle-accept-btn`, `qgroup-incoming-huddle-decline-btn` (cần 2 phiên trình duyệt WebRTC song song)
- `qgroup-textbook-empty-upload-btn` (chỉ hiện khi DB có 0 giáo trình)
- `study-inspect-back-btn` (chỉ render khi `AdminQGroupTab` truyền `onBack`)

### B. Chưa duyệt (`57` mục — `approvedByUser: false`, đề xuất quyết định)
1. **Component mồ côi `LecturerStudyGroupsScreen.tsx` (`49` mục `study_groups`):** Không được import/mount ở bất kỳ đâu trong `src/` (`App.tsx:359,414,2065` chuyển hướng `study_groups` → `qgroup`). *Đã xác nhận bằng ca test `s8_study_groups_redirect_orphan` PASS.* → **Đề xuất:** Xóa file `LecturerStudyGroupsScreen.tsx` + 49 mục UI map giống cách đã xử lý `TextbookHodBadge.tsx` (sẽ đưa ngoại lệ toàn Web từ `67` xuống **`18`**!).
2. **Dead UI modal cài đặt Google Client ID (`7` mục `login`):** `login-google-setup-btn`, `login-google-modal-close-btn`, `login-google-copy-origin-btn`, `login-google-client-id-input`, `login-google-clear-id-btn`, `login-google-cancel-btn`, `login-google-save-btn` (`LoginScreen.tsx:373-374,1943` luôn có `DEFAULT_GOOGLE_CLIENT_ID` khác rỗng). → **Đề xuất:** Xóa dead UI hoặc duyệt ngoại lệ.
3. **Nút tải lại `ErrorBoundary` (`1` mục `*`):** `error-boundary-reload-btn` (chỉ render khi xảy ra crash render React chưa bắt được). → **Đề xuất:** Duyệt ngoại lệ vật lý.

---

## 5. Kết quả Toàn Bộ Cổng Kiểm Cuối Cùng

| Cổng kiểm | Kết quả |
| --- | --- |
| `npm run check:ui-map` (`--strict-all`) | **EXIT 0** (`137` zones, `2064` elements, `0` lỗi, `0` cảnh báo) |
| `check_capability_coverage.cjs --scope=lecturer` | **EXIT 0** (`1192/1192` xác nhận A1, `0` chưa xác nhận, `67` ngoại lệ) |
| `check_capability_coverage.cjs --group=qgroup --strict` | **EXIT 0** (`289/299` + `10` đã duyệt, `[CLOSED]`) |
| `check_capability_coverage.cjs --group=exam_4step --strict` | **EXIT 0** (`511/511`, `0` ngoại lệ, `[CLOSED]`) |
| `npx tsc --noEmit` | **EXIT 0** (`0` lỗi) |
| `npm test` (Vitest) | **EXIT 0** (`23/23` test files, `148/148` tests PASS) |
| `tests/contracts` (`test_*.py`) | **EXIT 0** (`36/36` tests OK) |
| `tests/backend` (`test_quanta_dot*.py` + 4 hồi quy mới) | **EXIT 0** (`27/27` + `4/4` tests OK) |
| `py_compile` & giới hạn `< 400` dòng | **EXIT 0** (9 file lõi `quanta_v3` `<= 397`, toàn bộ script `< 400`) |
| `docker ps` | **`12/12` container `healthy`** (đã rebuild `ai-service`, `support-service`) |

---

---

## 6. Nghiệm Thu Đóng Sổ `[4/4 CLOSED — 100% WEB GIẢNG VIÊN]`

Cập nhật ngày **2026-12-25** theo chỉ thị `chi_thi_dong_so_chang2.md`. Đã xử lý triệt để toàn bộ hạng mục dọn dead UI, vá 2 lỗ hổng kiểm toán kỹ thuật, và đóng **4/4** nhóm Web Giảng Viên:

### A. Dọn bỏ 56 phần tử chết / mồ côi & chốt 11 ngoại lệ đã duyệt
- **Đã xóa `src/components/lecturer/LecturerStudyGroupsScreen.tsx`** cùng **`49` phần tử `lecturer-sg-*`** và `2` zones (`lecturer.study_groups`, `study_groups.create_modal`) trong `quantaUIAddressMap.json`, cập nhật `tests/contracts/test_ui_ledger_coverage.py`, `tests/contracts/test_quanta_zone_tree_connectivity.py`, `scripts/quanta_modal_probes.py`, `scripts/quanta_pipeline_driver.py`, `scripts/quanta_community_study_support_seed.py` (`ORPHANED_STUDY_GROUPS_COUNT = 0`), và `scripts/quanta_community_study_support_suite.py` (`fileRemoved=True`).
- **Đã xóa Google Setup Modal chết** khỏi `src/components/LoginScreen.tsx` (gỡ `7` ID `login-google-*`, states/handler/JSX thừa và import `Copy`, `Check`, `Settings` không còn dùng; thay mở modal trong `redirectToGoogleOAuthPage`/`startGoogleOAuthFlow` bằng `setGoogleError(...)`) và xóa `GOOGLE_SETUP_DEAD_IDS` khỏi `scripts/quanta_auth_login_register_part2_suite.py`.
- **Đã duyệt `error-boundary-reload-btn`** (`approvedByUser: true`) và khóa **`closedGroups: ["qgroup", "exam_4step", "community", "account_support_shared"]`** trong `src/config/quantaCapabilityRegistry.json` (`67 → 11` ngoại lệ, **`0` chưa duyệt**).
- **Tổng UI map mới:** `135` zones / `2008` phần tử (`lecturer: 1203` | `admin: 713` | `student: 92` | `unclassified: 0`, `0` tham chiếu `study_groups`/`lecturer-sg-` còn sót).

### B. Vá 2 lỗ hổng kiểm toán kỹ thuật (RED → GREEN, không fallback)
1. **Lỗ hổng #2 — `services/ai-service/src/quanta_v3/plan_step_helpers.py` (`253` dòng; `plan_executor.py` giữ nguyên `396` dòng):** `_infer_dom_mutation_updates` nay reset `openModalId = ""` (cả top-level lẫn `uiSnapshot.openModalId`) khi có bước `navigate` hoặc click nút đóng/hủy/quay lại (`_MODAL_DISMISS_RE`). Đã kiểm RED → GREEN tại `tests/backend/test_quanta_dot7_multistep_ui_chain.py` (`3/3 OK`) và rebuild `quizgen-ai-service` (`healthy`).
2. **Lỗ hổng #1 — `scripts/quanta_shared_preview_copilot_part2_suite.py` (`376` dòng):** Gỡ toàn bộ `5` Playwright fallback (`copilot-input-send-btn`, `copilot-input-stop-btn`, `markdown-ticket-submit-btn`, `markdown-ticket-toggle-note-btn`, `copilot-bridge-manual-btn`) và thay bằng `post_check` kiểm trạng thái DOM thật qua `_wait_tid_state`. Chạy lại riêng shard `s10`: **`9/9 PASS` | `verified=92 (be_fe=92, guarded=0, observe=0)` | `gemini=0` | `domMissingMap=0` | `cleanupOk=True` | `pageErrors=0` | `http500s=0`**.

### C. Kết quả gộp lại & 7 cổng kiểm đóng sổ cuối cùng (tất cả EXIT 0)
- **Merge 10 shards** (dùng `scratch/shard_shared_preview_copilot.json` mới nhất) → `docs/quanta_evolution/capability_report.json`: **`121/121 PASS` | `0 FAIL` | `0 SKIP` | `overallStatus="PASS"` | `verifiedElementsCount=1194` (`be_fe=1108`, `guarded=86`, `observe=0`) | `geminiCalls=2` | `cleanupOk=true` | `pageErrors=0` | `http500s=0`**.
- **DOM Sweep A2** (`docs/quanta_evolution/dom_sweep_report.json`): `statesSweptCount=137` | `totalInteractiveSeen=9483` | **`missingInUiMapCount=0`** | `missingTestIdCount=112` | **`dynamicRecordChecks: 12/12 ok`**.

| # | Cổng kiểm | Kết quả |
| --- | --- | --- |
| 1 | `npm run check:ui-map` (`--strict-all`) | **EXIT 0** (`135` zones, `2008` elements, `0` lỗi, `0` cảnh báo) |
| 2 | `check_capability_coverage.cjs --scope=lecturer --strict` (+ `--group=... --strict` 4/4 nhóm) | **EXIT 0** (`1192/1203`, `45` capabilities, `1192` A1 verified, `0` unverified, `11` ngoại lệ đã duyệt, `0` chưa duyệt, **`4/4 [CLOSED]`**) |
| 3 | `npx tsc --noEmit` | **EXIT 0** (`0` lỗi) |
| 4 | `npm test` (Vitest) | **EXIT 0** (`23/23` files, `148/148` tests PASS) |
| 5 | `tests/contracts` (`test_*.py`) | **EXIT 0** (`36/36` tests OK) |
| 6 | `tests/backend` (`test_quanta_dot*.py` + 4 hồi quy) | **EXIT 0** (`28/28` + `4/4` tests OK) |
| 7 | `docker ps` + `py_compile` (`10` file) + `< 400` dòng | **EXIT 0** (`12/12` container `healthy`, 9 file lõi `<= 397`L, `plan_step_helpers.py` `253`L, `s10_part2` `376`L) |

**DỪNG CHỜ ANH GIAO CHỈ THỊ ĐỢT 10.** *(Không đụng `admin`, `student`, `latest_gate.json`, cổng `3000`/`8000–8008`; không `git commit` / `git add .`.)*
