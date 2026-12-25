# Báo cáo Chặng 1 — Turbo Đợt 6B: Khóa dứt điểm Sinh đề 4 bước (`exam_4step`) & Đa trình duyệt song song (`Parallel Shards`)

- **Ngày hoàn tất:** 2026-12-25
- **Phạm vi:** `exam_4step` (`upload`, `generate`, `review`, `bank`) + nâng cấp runner chạy song song đa trình duyệt (`--shard`, `--run-parallel`, `--merge-shards`).
- **Không chạm:** `community` (Đợt 7), `account_support_shared` (Đợt 8), `src/components/admin/`, `AdminPortalScreen.tsx`, `student_portal`, `latest_gate.json`. Không commit, không `git add .`.

---

## 1. Kết quả A1 (`khai báo` vs `đã được runner xác nhận`) — Trước & Sau Đợt 6B

| Hạng mục | Trước Đợt 6B (Đợt 6) | Sau Đợt 6B | Thay đổi |
| --- | ---: | ---: | ---: |
| Tổng UI map (`quantaUIAddressMap.json`) | `2058` | **`2039`** | `-29` dead `aigen-card-*`, `+4` `EssayLinesControl`, `+4` upload `<label>`, `+2` `qgroup-study-member-*` |
| Phân loại `lecturer` / `admin` / `student` / `unclassified` | — | **`1234` / `713` / `92` / `0`** | `+2` `isAdmin` (`reprocess`), `0` unclassified |
| `exam_4step` — tổng phần tử | `536` | **`512`** | Đã gỡ `29` dead + `2` admin, thêm `4` `EssayLinesControl` + `3` upload label |
| `exam_4step` — **đã xác nhận A1 (`verifiedByRunner: true`)** | `338` | **`510`** (`99.61%`) | **`+172` phần tử xác nhận thật qua pipeline Quanta** |
| `exam_4step` — ngoại lệ (`exceptions`) | **`197`** | **`2`** (`approvedByUser: false`) | **Giảm `195` ngoại lệ (còn `≤ 10` theo mục tiêu)** |
| `exam_4step` — `upload` | — | **`96 / 97`** (`1` exc) | `1` component mồ côi `TextbookHodBadge.tsx` |
| `exam_4step` — `generate` | — | **`105 / 106`** (`1` exc) | `1` `aigen-prompt-preset-chip-btn` |
| `exam_4step` — `review` | — | **`116 / 116`** (`100%`) | `0` ngoại lệ |
| `exam_4step` — `bank` | — | **`193 / 193`** (`100%`) | `0` ngoại lệ |
| `observeCount` (tương tác ảo) | `0` | **`0`** | Chuẩn A1 tuyệt đối |
| `http500s` / `pageErrors` / `cleanupOk` | `0` / `0` / `true` | **`0` / `0` / `true`** | `COUNT(*) = 0` trên mọi bảng DB & đã dọn Redis `*usr-cap-*` |
| `geminiCalls` (thật, cấu hình tối thiểu 1 câu) | `0` | **`2`** | `generate-exam-start-btn` + `review-generate-missing-btn` |
| `closedGroups` | `["qgroup"]` | **`["qgroup"]`** | **Chưa đóng `exam_4step`** — chờ anh duyệt |

### Kết quả gộp (`docs/quanta_evolution/capability_report.json`)
- **Nguồn gộp trung thực (không che giấu nguồn gốc):**
  - 4 shard `exam_*` từ lượt song song **`task-5067`** (`exam_6b_bank`: EXIT 0, `exam_6b_steps123`: EXIT 0, `exam_6b_special`: EXIT 0 `19/20 PASS + 1 SKIP`, `exam_p1`: EXIT 0 `26/26 PASS`).
  - Shard `qgroup` từ lượt **`task-5089`** (`11/11 PASS`, EXIT 0) ngay sau khi vá selector `qgroup-unhide-group-btn-${ch_id}`.
- **Tổng hợp sau `--merge-shards` (`task-5098`):**
  - **`79/80 PASS | 0 FAIL | 1 SKIP (`hod_approve_shared_doc` — component mồ côi `TextbookHodBadge.tsx`)`**
  - **`summary.overallStatus = "PASS"`**
  - **`verifiedElementsCount = 800`** (`pipelineBeFeCount = 729`, `pipelineGuardedCount = 71`, `observeCount = 0`)
  - **`geminiCalls = 2` | `cleanupOk = true` | `pageErrors = 0` | `http500s = 0`**

### Hiệu năng Đa Trình Duyệt Song Song (`Parallel Shards`)
- **Lượt 3 worker (`task-4890`, `QUIZGEN_MAX_SHARDS=3`):** `wall = 677.93s` (~11p18s) so với `cumulative = 1790.05s` (~29p50s) → **tăng tốc `2.64×`**.
- **Lượt 2 worker (`task-5067`, `QUIZGEN_MAX_SHARDS=2`):** `wall = 1071.25s` (~17p51s) so với `cumulative = 1747.75s` (~29p08s) → **tăng tốc `1.63×`**.

---

## 2. Các Bug Thật & Lỗ Hổng Gốc Đã Phát Hiện và Vá (RED → GREEN)

1. **`services/exam-service/src/exporters/html_pdf_renderer.py` — HTTP 500 khi xuất PDF qua Chromium:**
   - Lỗi gốc: `tempfile.TemporaryDirectory.__exit__` ném `OSError: [Errno 39] Directory not empty: 'Default'` ngay cả khi Chromium đã ghi file `%PDF` hợp lệ.
   - Vá gốc: chuyển sang `tempfile.mkdtemp(prefix="qg_pdf_")` + `try/finally: shutil.rmtree(tmpdir, ignore_errors=True)`.
   - Kiểm chứng: RED → GREEN qua `tests/backend/test_pdf_renderer_cleanup.py` (`1/1 OK`), rebuild `quizgen-exam-service`, xuất PDF trong `exam_6b_bank` trả **HTTP 200** (`http500s = 0`).
2. **`scripts/quanta_shard_isolation.py` — Pydantic `EmailStr` từ chối TLD dự trữ `.local`:**
   - Lỗi gốc: `POST /api/v1/auth/login` trả HTTP 500 (`ResponseValidationError`) với `@cap-pw.local`.
   - Vá gốc: đổi domain tài khoản shard sang `@cap-pw.vnu.edu.vn`, giữ dọn dẹp cả `.local` lẫn `.vnu.edu.vn`; gán `pro` sang `plan_enterprise` (`burst_2m = 5` đủ cho test upload/dedup/abort không dính 429); bổ sung dọn `exams.user_workspace_syncs`, `documents.document_abuse_logs`, reset cờ khóa `auth.users`, và xóa Redis `*usr-cap-*`.
3. **`src/components/aigen/GenerationConfigPanel.tsx` — Vòng lặp chết `aigen-config-blueprint-bloom-fit-btn`:**
   - Lỗi gốc: `applyCountsToDefaultRatio()` cập nhật đồng thời `sliderCounts` và `onDefaultBloomRatioChange`, ngay render sau `useEffect` đè lại `sliderCounts` về `aggregateBlueprintBloom.counts` khiến `sliderSum !== blueprintTotal` không bao giờ đúng.
   - Vá gốc: thêm `skipNextSliderSyncRef` / `prevBlueprintTotalRef` bỏ qua đúng 1 nhịp sync khi chính thanh kéo thay đổi tỷ lệ. Đã xác nhận `aigen-config-blueprint-bloom-fit-btn` PASS thật.
4. **`src/components/ReviewWorkspaceScreen.tsx` — Nút `review-editor-preview-zoom-btn` ẩn cứng `opacity-0`:**
   - Lỗi gốc: `opacity-0 group-hover:opacity-100` bị `quantaDOMOperator` chặn kể cả khi hover.
   - Vá gốc: chuyển sang `opacity-85 hover:opacity-100 focus:opacity-100`. Đã xác nhận PASS (`hoverOpacity = 0.85`).
5. **`src/services/quantaTreeRunner.ts` + 4 `<label>` file chooser + `quantaUIAddressMap.json`:**
   - Vá gốc: `clickAddress()` phân giải `<input type="file">` ẩn sang `<label>` hiển thị bao quanh/`for=...`; gắn & đăng ký `diagram-upload-file-label`, `review-editor-change-image-label`, `qbank-preview-edit-upload-label`, `qbank-preview-edit-img-change-label` và 4 nút `EssayLinesControl.tsx` (`qbank-preview-lines-dec/inc/width/spacing-btn`); siết suffix `[data-testid$="-input"]` cho `qbank-preview-edit-section-input`.
6. **Dọn mã chết & phân loại đúng vai trò (`-31` phần tử):**
   - Cắt nhánh edit chết trong `src/components/aigen/QuestionReviewCard.tsx` (chỉ render read-only tại `GenerationHistoryDrawer.tsx:270`), gỡ 29 ID `aigen-card-*` chết khỏi UI map.
   - Chuyển `textbook-inspect-reprocess-banner-btn` & `textbook-inspect-reprocess-btn` (`isAdmin=true`) sang `ADMIN_ONLY_IDS` trong `scripts/capability_classifier.cjs`.
   - Sửa `type: "modal_trigger"` → `"heading"` cho `textbook-report-modal`, `qbank-structure-modal`, `qbank-export-modal`.
7. **`scripts/quanta_qgroup_runner_suite.py` — Sai selector bỏ ẩn nhóm:**
   - `ChannelSidebar.tsx:670` dùng icon button `data-testid="qgroup-unhide-group-btn-${g.id}"` không có chữ `"Bỏ ẩn"`, khiến `has_text="Bỏ ẩn"` trượt và không gọi `onUnhideGroup`. Đổi sang selector `data-testid` chính xác → `qgroup` đạt **`11/11 PASS`**.
8. **4 nút Submit thật của `exam_4step` xác nhận DB/HTTP 200:**
   - `textbook-appeal-submit-btn`: `documents.documents.appeal_status = 'pending'`.
   - `textbook-report-submit-btn`: `documents.document_reports` `count = 1, status = 'open'`.
   - `assign-study-submit-btn`: `student.study_assignments` `count = 1` trên `sgrp-cap-s4-1`.
   - `textbook-share-email-submit-btn`: `POST /api/v1/documents/documents/doc-cap-s4-ready/share-email` trả **HTTP 200**.

---

## 3. Hai Ngoại Lệ `exam_4step` Còn Lại (`approvedByUser: false` — chờ anh duyệt)

1. **`textbook-hod-approve-item-btn`** (`upload`): **Component mồ côi (`src/components/textbook/TextbookHodBadge.tsx:109`)** — chỉ được re-export ở `src/components/textbook/index.ts:11`, chưa bao giờ được import hoặc mount ở `LibraryTextbooksTab.tsx` hay bất cứ đâu trong `src/`. Cần anh quyết định: **gắn lại lên UI Thư viện cho HOD** hay **xóa component mồ côi & gỡ khỏi UI map**.
2. **`aigen-prompt-preset-chip-btn`** (`generate`): `PromptGuidanceSection.tsx:242` (`[data-testid^="aigen-prompt-preset-"]`) chưa được ghi PASS trong lượt gộp hiện tại — cần bổ sung/khớp lĩnh vực có preset ở Chặng 2.

---

## 4. Điểm Cần Lưu Ý Trung Thực Ở `qgroup [CLOSED]` (khiến `check:capability` báo 2 lỗi)

Trong quá trình quét DOM `qgroup` phát hiện thêm 3 mục nhỏ ngoài phạm vi `exam_4step` (ghi nhận trung thực, **không** giả PASS):
1. **`qgroup-study-member-reject-btn`** (mới đăng ký vào UI map đợt này cùng `qgroup-study-member-approve-btn`): `qgroup-study-member-approve-btn` đã PASS, nhưng do chỉ seed `1` sinh viên pending (`STU2_EMAIL`), nên không còn dòng pending thứ 2 để bấm từ chối (đã để `approvedByUser: false`).
2. **`qgroup-friend-batch-send-btn`**: trượt timeout 5s ở lượt `task-5089` (`FE_FAIL` không thấy nút trong `qgroup_peer` sau khi queue `PEER_LEC5`).
3. **`qgroup-unhide-group-btn-*`**: `MISSING_IN_UI_MAP = 1` ở `sweep_qgroup.json` (chưa đăng ký vào `quantaUIAddressMap.json` để tránh tạo thêm phần tử chưa xác nhận trong nhóm `[CLOSED]` trước khi anh duyệt). *(`exam_4step` có `MISSING_IN_UI_MAP = 0`.)*

---

## 5. Kết Quả Toàn Bộ Cổng Kiểm & Trần `< 400` Dòng

| Cổng kiểm | Kết quả |
| --- | --- |
| `npm run check:ui-map` (`--strict-all`) | **EXIT 0** — `137` zones, `2039` elements, `1340/1340` buttons, `0` warnings |
| `npx tsc --noEmit` | **EXIT 0** (`0` lỗi) |
| `npm test` (Vitest) | **EXIT 0** — **`23/23` files, `148/148` tests PASS** |
| `tests/backend/test_quanta_dot*.py` | **EXIT 0** — **`25/25` OK** |
| `tests/backend/test_pdf_renderer_cleanup.py` | **EXIT 0** — **`1/1` OK** (RED → GREEN) |
| `tests/contracts` (`35` tests) | **`34/35` OK** (`1` fail duy nhất: `test_checker_cli_passes_and_zero_unclassified` do 2 mục `qgroup` nêu ở Mục 4; `test_quanta_zone_tree_connectivity` 6/6, `test_ui_ledger_coverage` 3/3, `H2-MATRIX 23/23 fail=0`, `G3-AST leaks=0`) |
| `npm run check:capability` | **EXIT 1** chỉ do 2 mục `qgroup` ở Mục 4; **`exam_4step`: `510/512`, `0` chưa xác nhận, `2` ngoại lệ** |
| `docker ps` | **`12/12` containers `healthy`** (`ai-service` & `exam-service` đã rebuild) |
| Trần `< 400` dòng (9 file lõi `quanta_v3`) | **9/9 PASS** (`orchestrator` 397, `plan_executor` 396, `react_readonly` 396, `planner_tool_calling` 390, `planner_prompt` 378, `flow_session_store` 367, `plan_healer` 348, `phase3_narrator` 252, `v3_command_normalizer` 220) |
| Trần `< 400` dòng (tất cả runner/suite/seed mới & sửa) | **PASS** (`quanta_pipeline_driver` 396, `quanta_exam_dot6b_steps123_suite` 390, `quanta_exam_dot6b_special_part2_suite` 381, `quanta_exam_dot6b_special_seed` 330, `quanta_exam_dot6b_bank_part2_suite` 315, `quanta_shard_isolation` 313, `quanta_exam_dot6b_steps123_part2_suite` 311, `run_quanta_capability_runner` 310, `quanta_exam_dot6b_steps123_seed` 268, `quanta_exam_dot6b_special_suite` 237, `quanta_exam_dot6b_bank_seed` 231, `quanta_exam_dot6b_bank_suite` 227, `quanta_shard_utils` 192, `quanta_merge_shards` 184, `quanta_parallel_orchestrator` 140) |

---

## 6. Đề Xuất Duyệt Trước Khi Sang Chặng 2 (Đợt 7 + 8 + 9)

1. Anh duyệt **`2` ngoại lệ `exam_4step`** (và quyết định **gắn lại hay xóa** `TextbookHodBadge.tsx`) để em đưa `"exam_4step"` vào `closedGroups`.
2. Cho phép em xử lý gọn **3 mục nhỏ ở `qgroup`** (seed 2 sinh viên pending cho `reject-btn`, đăng ký `qgroup-unhide-group-btn`, sửa timing `qgroup-friend-batch-send-btn`) để `check:capability` và `tests/contracts` quay lại **`35/35` xanh 100%** trước khi mở Chặng 2.
