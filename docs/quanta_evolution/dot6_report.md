# Báo cáo Đợt 6 — Sinh đề 4 bước (`exam_4step`)

> **Trạng thái:** Đã hoàn tất **toàn bộ Đợt 6** trên **1 lượt chạy Chromium thật nguyên vẹn duy nhất** ([capability_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_report.json), `task-4647`), **chưa đóng sổ** `exam_4step` (`closedGroups` vẫn chỉ gồm `["qgroup"]`). Toàn bộ **197 ngoại lệ** của `exam_4step` đang để **`approvedByUser: false`** chờ anh duyệt trước khi đóng sổ hoặc mở rộng Đợt 6B.

---

## 1. Thống kê phần tử `exam_4step` trước / sau dọn dẹp

| Màn hình | Trước Đợt 6 | Biến động | Sau Đợt 6 | Khai báo & A1 Xác nhận (`--strict` A1) | Ngoại lệ (`approvedByUser: false`) | Chưa xác nhận |
|---|---:|---|---:|---:|---:|---:|
| `upload` | 152 | `-60` ID chết `tbqgroup-*` / `+7` ID mới (`inspect`, `share-email`, `library-inspect`, `my-use`, `my-toggle-share`, `my-delete`, `library-use`) | **99** | **76** (`80` chạm trong report, `4` chỉ `wait_for` chuyển sang ngoại lệ) | **23** | **0** |
| `generate` | 135 | Không xóa; thêm zone `aigen.assign_study_modal` (chuyển 13 `assign-study-*`) | **135** | **73** (`74` chạm trong report, `1` `aigen-card-item` chỉ `wait_for`) | **62** | **0** |
| `review` | 114 | Giữ nguyên | **114** | **74** | **40** | **0** |
| `bank` | 185 | `+2` ID động mới (`qbank-saved-assign-group-item-btn`, `qbank-export-modal-code-toggle-item-btn`) | **187** | **115** (`117` chạm trong report, `2` chỉ `wait_for` chuyển sang ngoại lệ) | **72** | **0** |
| **Tổng `exam_4step`** | **586** | **`-60` chết + `+9` mới** | **535** | **338** (**`chỉ khai báo = 0`**) | **197** | **0** |

> Ghi chú chênh lệch: trong `capability_report.json` có **345** phần tử `exam_4step` đạt `PASS` (`80 + 74 + 74 + 117`), nhưng theo chuẩn **A1 strict** (không tính `wait_for` cho `dynamic_item`/`modal_trigger`), **7** phần tử chỉ mới kiểm tra sự hiện diện (`textbook-inspect-image-lightbox`, `textbook-library-card-item`, `textbook-my-row-item`, `textbook-report-modal`, `aigen-card-item`, `qbank-export-modal`, `qbank-structure-modal`) đã được rút trung thực khỏi `elementIds` và chuyển vào `exceptions` với `approvedByUser: false`. Riêng `aigen-prompt-clear-btn` bị hụt nhịp tạm thời trong `task-4647` nên cũng được đưa vào `exceptions` (`approvedByUser: false`).

### Bảo toàn Đợt 5C (`qgroup` — `[CLOSED]`)
- **`qgroup`: `285 / 285` xác nhận + `10` ngoại lệ đã duyệt (`approvedByUser: true`) = `295 / 295` `[CLOSED]`**
- `node scripts/check_capability_coverage.cjs --scope=lecturer --group=qgroup --strict`: **EXIT 0**.

---

## 2. Kết quả 1 lượt chạy kết hợp nguyên vẹn (Core + Q-Group + Exam 4-Step)

- **Lệnh chạy:** `python -u scripts/run_quanta_capability_runner.py` (`task-4647`, 0 cắt ghép)
- **File kết quả:** [capability_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_report.json) & [dom_sweep_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/dom_sweep_report.json)
- **Thời gian:** `1271.12s` (`21m21s`) | **`geminiCalls`: `0`**
- **`summary.overallStatus`: `"PASS"`** (`37 / 37` ca PASS, `0` FAIL)
- **`verifiedElementsCount`: `638`** (**`be_fe = 576`**, **`guarded = 62`**, **`observe = 0`**)
- **`http500s`: `0`** | **`pageErrors`: `0`** | **`cleanupOk`: `true`** (đã xóa sạch `__CAP_PW_*`, `doc-cap-pw-*`, `q-cap-pw-*`, `exam-cap-pw-*`, `@cap-pw.local`, kiểm chứng `COUNT(*) == 0`).

### Phân tách `be_fe` / `guarded` / `wait_for` trên 4 màn `exam_4step`

| Màn hình | Chạm PASS | `be_fe` (tương tác thật qua BE→FE) | `guarded` (`aiCallable=false`, BE chặn chuẩn rồi FE thực thi) | `wait_for` (container/heading/readOnly) |
|---|---:|---:|---:|---:|
| `upload` | 80 / 99 | 69 | 4 | 7 |
| `generate` | 74 / 135 | 68 | 0 | 6 |
| `review` | 74 / 114 | 66 | 4 | 4 |
| `bank` | 117 / 187 | 99 | 8 | 10 |

### Kiểm chứng chuyên sâu Hạng mục 2 (E2E trên Chromium thật)
- **`exam_gen_config_sync_12`: PASS** (`toolOk=True`, `uiTotal=12`, không rơi về mặc định `20`).
- **`exam_gen_config_sync_mixed_4_6`: PASS** (`toolOk=True`, `uiTotal=10`).
- **`exam_review_patch_mcq_essay_roundtrip`: PASS** (`SINGLE_CHOICE → ESSAY` có `options: []`, `correctAnswerId: ""`, `answerMode: "WRITTEN"`, `sampleAnswer` đủ; chuyển ngược `ESSAY → SINGLE_CHOICE` có `options.length == 2`, `hasSample: false`).
- **`exam_bank_be_put_multiformat_persist`: PASS** (`PUT /questions/{id}` ghi thật vào Postgres `exams.questions`: `ESSAY|0|`).
- **`exam_bank_print_stub`: PASS** (`printCalls=1`, stub `window.print` không treo OS dialog).
- **`exam_upload_file_chooser`: PASS** (`quotaCapGuard=True`, tài khoản test Free chạm trần 3 giáo trình hiển thị cảnh báo hạn mức trung thực).

---

## 3. Kết quả quét chéo DOM A2 ([dom_sweep_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/dom_sweep_report.json))

- **Số trạng thái đã quét:** `64` | **Tổng phần tử tương tác nhìn thấy:** `3886`
- **`MISSING_IN_UI_MAP`:** **`0`** (đã phát hiện và đăng ký bù đủ **6** ID động còn thiếu: `textbook-my-use-item-btn`, `textbook-my-toggle-share-item-btn`, `textbook-my-delete-item-btn`, `textbook-library-use-item-btn`, `qbank-saved-assign-group-item-btn`, `qbank-export-modal-code-toggle-item-btn`).
- **`MISSING_TESTID` trên `exam_4step`:** **`0`** (`19` cảnh báo duy nhất đều là thẻ `div:13` / `span:6` trang trí chat bên trong Q-Group từ Đợt 5C).
- **Kiểm tra thuộc tính định danh động (`dynamicRecordChecks`: `8 / 8 ok: true`):**
  - `qgroup_channel_items` (`data-group-id`): `ok: true`
  - `qgroup_dm_items` (`data-group-id`, `data-partner-email`): `ok: true`
  - `qgroup_textbook_cards` (`data-doc-id`, 50 thẻ): `ok: true`
  - `upload` `my_tab_rows_data_doc_id` (10/10): `ok: true`
  - `upload` `library_cards_data_doc_id` (1/1): `ok: true`
  - `review` `review_items_data_question_id` (7): `ok: true`
  - `bank` `saved_exams_data_exam_id` (11): `ok: true`
  - `bank` `question_list_data_question_id` (5): `ok: true`

---

## 4. Các lỗi gốc đã phát hiện & vá dứt điểm (RED → GREEN)

1. **Dọn sạch mã chết `tbqgroup.*` trên `upload`:**
   - Xóa **8 file chết** (`TextbookQGroupTab.tsx`, `QGroupSidebar.tsx`, `QGroupChatArea.tsx`, `QGroupMessageItem.tsx`, `QGroupOwnerModal.tsx`, `QGroupAttachModals.tsx`, `QGroupActionModals.tsx`, `useTextbookQGroup.ts`), gỡ **9 zone** & **60 phần tử** `tbqgroup-*` khỏi [quantaUIAddressMap.json](file:///d:/HKDN/Quizgen%20AI/src/config/quantaUIAddressMap.json), giữ nguyên `types.ts` và type re-exports.
   - Mở rộng [test_quanta_zone_tree_connectivity.py](file:///d:/HKDN/Quizgen%20AI/tests/contracts/test_quanta_zone_tree_connectivity.py) khóa cứng cả 5 màn (`qgroup`, `upload`, `generate`, `review`, `bank`) + kiểm tra không còn `tbqgroup.*`.
2. **Nối kín cây `zones` của 4 bước:**
   - Gắn `openTriggerId` cho `textbook.inspect_modal`, `textbook.share_email_modal`, `aigen.history_preview_modal`, `qbank.question_detail_modal`; sửa `parentZone` của `textbook.lineage_modal` về `textbook.my_tab`; tách zone `aigen.assign_study_modal` (13 phần tử `assign-study-*`).
3. **Sửa gốc `patch_question` đa định dạng (FE + BE + DB):**
   - Tạo [questionPatchNormalizer.ts](file:///d:/HKDN/Quizgen%20AI/src/utils/questionPatchNormalizer.ts) và nối vào [copilotCardHandlers.ts](file:///d:/HKDN/Quizgen%20AI/src/components/copilot/copilotCardHandlers.ts), [examCommands.ts](file:///d:/HKDN/Quizgen%20AI/src/services/quantaCommands/examCommands.ts), [ReviewWorkspaceScreen.tsx](file:///d:/HKDN/Quizgen%20AI/src/components/ReviewWorkspaceScreen.tsx), [QuestionBankScreen.tsx](file:///d:/HKDN/Quizgen%20AI/src/components/QuestionBankScreen.tsx).
   - Bổ sung `options`, `correctAnswerIds` vào [tools_catalog.py](file:///d:/HKDN/Quizgen%20AI/services/ai-service/src/quanta_v3/tools_catalog.py) và hàm `_normalize_question_patch_fields` vào [exam_exec.py](file:///d:/HKDN/Quizgen%20AI/services/ai-service/src/quanta_v3/executors/exam_exec.py).
   - Thêm cột `extra_metadata JSON` (kèm auto-migration lúc startup) và `_merge_question_extra_metadata` trong [models.py](file:///d:/HKDN/Quizgen%20AI/services/exam-service/src/models.py) & [main.py](file:///d:/HKDN/Quizgen%20AI/services/exam-service/src/main.py); vá thêm bug falsy `QuestionUpdateSchema.get_correct_answer_id()` (`"" or None` trả `None`).
   - Test: [quantaDot6ExamLogicFixes.test.ts](file:///d:/HKDN/Quizgen%20AI/tests/frontend/quantaDot6ExamLogicFixes.test.ts) (**8/8 GREEN**) & [test_quanta_dot6_exam_patch.py](file:///d:/HKDN/Quizgen%20AI/tests/backend/test_quanta_dot6_exam_patch.py) (**4/4 GREEN**).
4. **Giải quyết ID động theo tiền tố `[data-testid^="..."]` trên cả BE & FE:**
   - Thêm `resolve_registered_ui_element` trong [copilot_system_rag.py](file:///d:/HKDN/Quizgen%20AI/services/ai-service/src/copilot_system_rag.py), cập nhật [ui_whitelist.py](file:///d:/HKDN/Quizgen%20AI/services/ai-service/src/quanta_v3/ui_whitelist.py) (cache trường `"selector"` để vẫn chặn chặt `UI_ELEMENT_NOT_AI_CALLABLE` cho ID động có `aiCallable: false`), và bổ sung prefix fallback trong [quantaTreeRunner.ts](file:///d:/HKDN/Quizgen%20AI/src/services/quantaTreeRunner.ts).
   - Tự động rút tiền tố `data-testid^="..."` từ UI Map trong [quanta_dom_sweeper.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_dom_sweeper.py).
5. **Khóa contract `aiCallable: false` cho nút xóa giáo trình:** bổ sung ánh xạ `"textbook-my-delete-item-btn": ("v3_tool", "doc.manage", "delete")` trong [test_ui_ledger_coverage.py](file:///d:/HKDN/Quizgen%20AI/tests/contracts/test_ui_ledger_coverage.py).
6. **Sửa race khởi tạo micro giả trên headless Chromium:** tăng chờ + `wait_for_selector('[data-testid="qgroup-composer-cycle-mic-btn"]')` trong [quanta_qgroup_runner_suite.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_qgroup_runner_suite.py).

---

## 5. Bảng phân loại 197 ngoại lệ `exam_4step` (`approvedByUser: false` — chờ anh duyệt)

| Số lượng | Nhóm lý do khách quan |
|---:|---|
| **66** | Điều khiển biên tập nội tuyến / theo điều kiện loại câu / phân trang trong `qbank.paper_preview`, `section_structure`, `question_detail_modal`, `question_list`, `saved_exams_modal` chưa mở hết ở lượt đầu — giữ `approvedByUser: false` chờ duyệt hoặc bổ sung Đợt 6B |
| **53** | Điều khiển theo ngữ cảnh / nhánh UI phụ ở `generate`, `review`, `upload` chưa chạm ở lượt đầu — giữ `approvedByUser: false` |
| **29** | `QuestionReviewCard` được render **chỉ đọc** trong `GenerationHistoryDrawer.tsx:270` (không truyền `isEditable`/`onEdit`/`onDelete`/`onRegenerate`), các nút sửa/xóa/tái sinh thẻ là props chết không thể hiển thị trên UI hiện tại |
| **8** | Thao tác gắn liền OS FileChooser / Clipboard API bị hạn chế trong headless Chromium |
| **7** | Luồng gọi AI sinh đề thật tốn quota Gemini (`aigen.progress_modal` × 4, `generate-exam-start-btn`, `review-generate-missing-btn`, `review-empty-generate-btn`) |
| **7** | Trạng thái lỗi hiếm (ảnh lỗi tải, PDF crash, thiếu file gốc) |
| **7** | Phần tử `dynamic_item`/`modal_trigger` mới xác nhận hiện diện qua `wait_for` (chưa click riêng trong lượt này) |
| **4** | Nút gửi chính thức sang hàng đợi Admin / SMTP email / lớp học thật (`appeal-submit`, `report-submit`, `share-email-submit`, `assign-study-submit`) — đã mở & nhập liệu đầy đủ nhưng không bấm gửi để tránh làm bẩn dữ liệu |
| **4** | Modal phát hiện trùng SHA-256 (`textbook.dedup_modal`) — tài khoản test Free đã chạm trần 3 giáo trình |
| **3** | Kích hoạt job OCR nền nặng / tải phiên bản tệp mới (`ocr-confirm-proceed`, `lineage-upload-*`) |
| **3** | Tiến trình upload file thật (`textbook-my-file-input`, `textbook-upload-abort-btn`, `textbook-my-guard-banner`) — bị chặn bởi trần 3 giáo trình của gói Free |
| **3** | Giao diện trạng thái rỗng (`0` câu hỏi / `0` lịch sử / `0` analytics) xung khắc với phiên test có dữ liệu |
| **2** | Nút xử lý lại font chỉ dành cho Admin (`isAdmin` trong `TextbookUploadScreen.tsx:343`) |
| **1** | Nút duyệt tài liệu chỉ dành cho vai trò Trưởng bộ môn (`textbook-hod-approve-item-btn`) |
| **1** | Nút đóng banner bảo trì QTI (`maintenance-qti-close-btn`, chỉ hiện khi tắt cờ `qti_export_enabled`) |

*(Lưu ý: `aigen-prompt-clear-btn` được ghi nhận 1 mục riêng do lệch timing trong `task-4647`; `197` là tổng chính xác từ `check:capability`.)*

---

## 6. Kết quả toàn bộ cổng kiểm

| Cổng kiểm | Kết quả |
|---|---|
| `npm run check:ui-map` | **EXIT 0** (`137` zones, `2058` elements, `1356/1356` buttons, `0` warnings) |
| `npm run check:capability` | **EXIT 0** (`khai báo=625 | xác nhận=625 | chỉ khai báo=0 | ngoại lệ=207 | chưa xác nhận=423`) |
| `node scripts/check_capability_coverage.cjs --scope=lecturer --group=qgroup --strict` | **EXIT 0** (`285/285 + 10 = 295/295 [CLOSED]`) |
| `npx tsc --noEmit` | **EXIT 0** |
| `npm test` (Vitest) | **EXIT 0** (`23/23` files, `148/148` tests) |
| `tests/contracts` | **EXIT 0** (`35/35 OK`, `H2-MATRIX pass=132 fail=0`, `G3-AST leaks=0`) |
| `tests/backend/test_quanta_dot*.py` | **EXIT 0** (`25/25 OK`) |
| Trần `< 400` dòng (9 file lõi `quanta_v3` + toàn bộ 20 script Đợt 5/6) | **ĐẠT 100%** (lớn nhất: `orchestrator.py` `397`, `quanta_pipeline_driver.py` `396`) |
| Docker Containers | **12/12 `healthy`** (`exam-service` & `ai-service` đã rebuild) |

---

**Chờ anh duyệt:** Anh xem bảng **197 ngoại lệ `approvedByUser: false`** ở Mục 5 — anh muốn **(a)** dọn nốt các props chết `aigen-card-*` & mở rộng **Đợt 6B** để nâng tỷ lệ xác nhận `exam_4step` lên ~85%+, hay **(b)** duyệt các ngoại lệ hiện tại để chốt đóng sổ `exam_4step` và sang **Đợt 7** (`community`: `forum` + `study_groups`). Em dừng tại đây, chưa commit, chưa sửa `latest_gate.json`, chưa sang Đợt 7.
