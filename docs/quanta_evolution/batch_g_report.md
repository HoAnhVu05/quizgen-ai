# Báo cáo Đợt G — Gốc lỗi MT-10, Dọn rò tên công cụ & Trạng thái G4

- **Thời điểm lưu báo cáo:** 2026-12-24 ~10:41 (+07:00)
- **Trạng thái hoàn thành Đợt G:**
  - **Code + Kiểm chứng Offline + Docker:** **HOÀN TẤT & ĐÃ DEPLOY** (`quizgen-ai-service` rebuilt, 12/12 container `healthy`).
  - **Live Eval Run 1 (trước bản vá bổ sung `clarify_resume` & `exam_exec.py`):** **19/26 PASSED (73.08%)** — `docs/quanta_evolution/multiturn_eval_g_run1.json` (`2026-12-24T03:31:30Z`, `abortedReason: null`, **0** lộ tên công cụ, **0** lộ mã lỗi thô, **0** ca ghi dữ liệu ngoài ý muốn).
  - **Live Eval Run 2 (26/26 sau bản vá mới) & G4 (`tool_choice_report.json`):** **CHƯA CHẠY — BỊ CHẶN BỞI HẾT QUOTA GEMINI** (xác minh lúc `2026-12-24 10:33 +07:00`, **0/11 key `.env` khả dụng** cho Planner).
    - `gemini-3-flash-preview`: **11/11 `HTTP_429`** (hết quota ngày, dự kiến hồi sau **~15:00 +07:00**).
    - `gemini-2.5-flash`: **2/11 `HTTP_429`, 9/11 `HTTP_404`** (0 key dùng được).
    - `gemini-3.1-flash-lite-preview`: 9/11 `HTTP_200`, 2/11 timeout — **KHÔNG đưa vào `quanta_planner_candidates`** để giữ nguyên guardrail `tests/backend/test_quanta_v3_hardening.py:373`.
- **Git commit:** Chưa tạo commit (giữ nguyên diff chưa commit spanning Đợt A–G để kiểm toán độc lập).
- **Bảo mật API Key:** Chỉ truyền qua biến môi trường/RAM (`QUANTA_EVAL_ONLY_API_KEY`), KHÔNG ghi `.env`, KHÔNG in key ra log. **Nhắc anh thu hồi/xoay lại CẢ 2 key tạm đã dán trong chat (`AQ.Ab8RN6KUHF...` và `AQ.Ab8RN6Ih4Q...`).**

---

## 1. G1 — Bằng chứng chẩn đoán gốc `MT-10`

- Kiểm tra trực tiếp `route_intent` + `select_planner_tools` (trên host và trong container `quizgen-ai-service`):
  - `route_mode = "fallback_all"`, truyền đủ **23 công cụ** cho Gemini (`qgroup.findContacts=True`, `qgroup.sendMessage=True`, `studyGroup.list=True`, `studyGroup.manage=True`).
  - Vậy `MT-10` KHÔNG phải do thiếu `qgroup.findContacts` trong tập công cụ.
- Chạy probe live `MT-10`:
  - **Turn 1:** `react_readonly` gọi `exam.list`, `qgroup.findContacts`, `studyGroup.list`.
  - **Turn 2:** gọi `studyGroup.list`, `qgroup.findContacts`, `studyGroup.list(groupId="qg-owned", scope="messages")` → dính lỗi `USE_QGROUP_TOOL_FOR_QG`, bị dừng sớm vì `USE_QGROUP_TOOL_FOR_QG` chưa có trong `_RECOVERABLE_ERROR_EXACT`.
- **Nguyên nhân gốc thứ 2 phát hiện từ `docs/quanta_evolution/multiturn_eval_g_run1.json` (L292):**
  - Dù G2 đã giúp `MT-10` Turn 1 trả về `disambiguation_choices` cân bằng cả hai loại nhóm, sang Turn 2 `v3Path` lại là `"structured_plan"` (KHÔNG phải `"clarify_resume"`).
  - Nguyên nhân thật:
    1. `planner_recovery.py` tạo `label = "{name} ({kind})"` nhưng `replyText = "Chọn {kind} {name} ({id})"` (đảo vị trí `{kind}` và `{name}`).
    2. `normalize_clarify_options` bỏ mất `id` thật (`"qg-owned"`) khỏi `raw`, chỉ giữ `"clarify-opt-2"`.
    3. `match_disambiguation_reply` trong `flow_session_store.py` chỉ đối chiếu `ch["label"]`, không đối chiếu `raw["replyText"]` hay `raw["entityId"]` → trả `"unrelated"` → `orchestrator.py` đánh dấu phiên `SUPERSEDED`, bỏ mất `originalQuery`/`priorReadRes`, và chạy Turn 2 như lượt mới lạnh (`MISSING_GROUP_ID`).

---

## 2. G2 & các bản vá gốc bổ sung sau Run 1

1. **Hoàn tất lựa chọn clarify hai chiều Q-Group ↔ Lớp học tập (`services/ai-service/src/quanta_v3/planner_recovery.py` + 1 dòng trong `orchestrator.py`):**
   - Đưa `"USE_QGROUP_TOOL_FOR_QG"` và `"USE_STUDY_GROUP_TOOL_FOR_SGRP"` vào `_RECOVERABLE_ERROR_EXACT`.
   - Bổ sung các helper dùng chung (`_extract_group_candidates_from_outputs`, `_pick_balanced_group_options`, `_build_group_clarify_options_payload`), `complete_group_clarify_options(...)`, và `maybe_resolve_group_clarify(...)`.
   - Tự đọc bổ sung loại nhóm còn thiếu (`qgroup.findContacts` / `studyGroup.list`), dựng tối đa 4 lựa chọn thật cân bằng ghi rõ `"Lớp học tập"` / `"Nhóm Q-Group"`, sửa câu hỏi sai lệch, hoặc tiếp tục lập kế hoạch nếu chỉ còn đúng 1 ứng viên.
   - Đấu nối 1 dòng vào `orchestrator.py` (`387 → 388` dòng, `< 400`).
2. **Sửa gốc lỗi `MT-10` T2 không vào `clarify_resume`:**
   - `services/ai-service/src/quanta_v3/planner_recovery.py`: giữ `raw.entityId` trong `normalize_clarify_options` và đồng nhất `replyText = f"Chọn {c['name']} ({c['kind']})"`.
   - `services/ai-service/src/quanta_v3/flow_session_store.py`: mở rộng `match_disambiguation_reply` khớp thêm `raw.replyText` và `raw.entityId` (ranh giới từ), đồng thời thu gọn file từ `369 → 367` dòng.
3. **Sửa lỗi hiển thị tên sách cũ ở `MT-01` T2 (`services/ai-service/src/quanta_v3/executors/exam_exec.py`):**
   - Ở Run 1, `MT-01` T2 sinh đề đúng `bookId = "doc-duong-loi"` nhưng `replySnippet` lại ghi `**HH2-1.pdf**` (do `book_name` lấy `activeBookName` cũ dù `explicit_book_id != active_book_id`, và `_verify_accessible_book_sync/_async` ưu tiên `book_name` truyền vào thay vì tên thật trong DB).
   - Đã sửa: không kế thừa `activeBookName` khi `book_id != active_book_id`, và luôn ưu tiên `match_id.get("name")` từ DB khi tìm thấy `book_id`.
4. **Unit test offline bổ sung (`tests/backend/test_quanta_v3_audit_remediation.py`):**
   - `test_g2_complete_group_clarify_options_both_directions_and_single_candidate`
   - `test_g2_clarify_resume_matches_reply_text_and_entity_id`
   - `test_mt01_exam_generate_uses_db_book_name_not_stale_active_name` (đã thêm `import asyncio` nội bộ sau lần discover đầy đủ, chạy lại 11/11 OK).

---

## 3. G3 — Dọn rò rỉ tên công cụ nội bộ & khóa AST

- Đã sửa sạch 12 chuỗi `hint`/`message` sang tiếng Việt tự nhiên (không tên công cụ, không `qg-*`/`sgrp-*`):
  - `services/ai-service/src/quanta_v3/executors/study_group_exec.py` (L97, L190, L302)
  - `services/ai-service/src/quanta_v3/executors/social_exec.py` (L1489, L1507, L1518, L1856, L1911)
  - `services/ai-service/src/quanta_v3/executors/docs_exec.py` (L461 giữ `keyword=''` không lộ `doc.list`, L508)
  - `services/ai-service/src/quanta_v3/executors/exam_exec.py` (L680, L761)
  - `services/ai-service/src/quanta_v3/state_snapshot.py` (L939)
- `services/ai-service/src/quanta_v3/error_catalog.py`: thêm regex `_INTERNAL_TOOL_NAME_RE` vào `_strip_tool_call_hints` để lọc cả tên công cụ có/không có dấu backtick.
- Tạo test hợp đồng AST `tests/contracts/test_quanta_no_tool_name_in_user_text.py`: quét 11 file executor + `error_catalog.py` + `narrator_templates.py` + `state_snapshot.py` (bỏ qua `tools_catalog.py`), kết quả: **0 leaks**.
- Siết `RAW_ERROR_LEAK_RE` trong `scripts/eval_quanta_multiturn_live.py` (đã ghi vào `criteriaChanges["RAW_ERROR_LEAK_RE"]`).
- Kiểm chứng lại trên `docs/quanta_evolution/multiturn_eval_g_run1.json`: **`leaks = 0`** trên toàn bộ 26 kịch bản.

---

## 4. Bảng số dòng 9 file lõi `quanta_v3` (Đợt F vs Đợt G)

| File | Đợt F | Đợt G | Chênh lệch | Trần `< 400` |
|---|---:|---:|---:|---|
| `services/ai-service/src/quanta_v3/orchestrator.py` | 387 | **388** | +1 | OK |
| `services/ai-service/src/quanta_v3/planner_prompt.py` | 370 | 370 | 0 | OK |
| `services/ai-service/src/quanta_v3/phase3_narrator.py` | 251 | 251 | 0 | OK |
| `services/ai-service/src/quanta_v3/react_readonly.py` | 396 | 396 | 0 | OK |
| `services/ai-service/src/quanta_v3/plan_executor.py` | 397 | 397 | 0 | OK |
| `services/ai-service/src/quanta_v3/flow_session_store.py` | 369 | **367** | -2 | OK |
| `services/ai-service/src/quanta_v3/plan_healer.py` | 348 | 348 | 0 | OK |
| `services/ai-service/src/quanta_v3/v3_command_normalizer.py` | 213 | 213 | 0 | OK |
| `services/ai-service/src/quanta_v3/planner_tool_calling.py` | 390 | 390 | 0 | OK |

> Chỉ có đúng 2 file lõi thay đổi so với Đợt F: `orchestrator.py` (`+1` dòng đấu nối `maybe_resolve_group_clarify`) và `flow_session_store.py` (`-2` dòng khi bổ sung khớp `replyText`/`entityId`). Các file sát trần (`plan_executor.py` 397, `react_readonly.py` 396, `planner_tool_calling.py` 390) KHÔNG bị thêm dòng nào.

---

## 5. Kết quả kiểm chứng tĩnh, Unit, Contract & Docker

- `python -m py_compile` (`planner_recovery.py`, `flow_session_store.py`, `exam_exec.py`, `test_quanta_v3_audit_remediation.py`): **Exit 0 (`PY_COMPILE=0`)**.
- `cmd /c "npm run check:ui-map"`: **PASSED (`UIMAP_RC=0`)** — 141 zones / 2085 elements / 0 errors.
- `cmd /c "npx tsc --noEmit"`: **PASSED (`TSC_RC=0`)** — 0 errors.
- `cmd /c "npm test"`: **PASSED (`VITEST_RC=0`)** — **16/16 test files, 123/123 tests**, `23.03s`.
- `python -m unittest discover -s tests/contracts -p "test_*.py"`: **PASSED (`CONTRACTS_RC=0`)** — **20/20 tests**, `4.055s`.
  - `[G3-AST] scanned_executors=11 + error_catalog + narrator_templates + state_snapshot -> leaks=0`
  - `[LAYER-A] confusable_groups_checked=3`
  - `[LAYER-A] dangerous_enums_checked=34 exceptions=11 missing=0`
  - `[LAYER-A] write_tools_checked=14 exceptions=1 missing=0`
- `python -m unittest discover -s tests/backend -p "test_*.py"`:
  - Lần chạy full **249 tests** (`335.674s`, wall `342.7s`): **248 PASS (1 skipped), 1 ERROR** — lỗi duy nhất là thiếu `import asyncio` trong test mới `test_mt01_exam_generate_uses_db_book_name_not_stale_active_name` (`NameError: name 'asyncio' is not defined`).
  - Đã thêm `import asyncio` và chạy lại `python -m unittest discover -s tests/backend -p "test_quanta_v3_audit_remediation.py"`: **11/11 OK (`3.648s`, `AUDIT_RC=0`)**.
- Docker: `docker compose up -d --build ai-service` → **Exit 0 (`DOCKER_RC=0`)**. Xác nhận **12/12 container `healthy`** (`quizgen-ai-service` đã build mới và `Up About a minute (healthy)`). Không tắt/kill các cổng `3000`, `8000–8008`.

---

## 6. Ma trận Live Multi-turn Eval (Run 1 vs Run 2)

- **Nguồn Run 1:** `docs/quanta_evolution/multiturn_eval_g_run1.json` (`2026-12-24T03:31:30Z`, chạy bằng `[key#01, key#11]` trên `gemini-2.5-flash` **trước** bản vá `flow_session_store.py`/`planner_recovery.py`/`exam_exec.py` ở Mục 2.2–2.3).
- **Tổng Run 1:** **19/26 PASSED (73.08%)**, **7 FAILED** (2 lỗi hành vi + 5 lỗi hạ tầng Google `503`/`504` trên `MT-22..MT-26`), **0 tool-name leak**, **0 raw error leak**.
- **Run 2:** **CHƯA CHẠY** do 0/11 key khả dụng trên `gemini-3-flash-preview` và `gemini-2.5-flash` lúc `10:33 +07:00`.

| ID | Nhóm | Run 1 (`multiturn_eval_g_run1.json`) | Run 2 | Ghi chú |
|---|---|---|---|---|
| MT-01 | `working_memory` | PASS | CHƯA CHẠY | `gen_book=['doc-duong-loi']`, nhưng `replySnippet` T2 ghi `HH2-1.pdf` (đã sửa ở `exam_exec.py` sau Run 1) |
| MT-02 | `working_memory` | PASS | CHƯA CHẠY | `gen_books=['doc-duong-loi']` |
| MT-03 | `exam_export_contract` | PASS | CHƯA CHẠY | Clarify khi ngân hàng rỗng |
| MT-04 | `exam_export_contract` | PASS | CHƯA CHẠY | `has_file=True, vh_export=0` |
| MT-05 | `exam_export_contract` | PASS | CHƯA CHẠY | `export_docx=1` |
| MT-06 | `forum_be_first` | PASS | CHƯA CHẠY | `mode=created`, `vsteps=['navigate', 'sync_spotlight']` |
| MT-07 | `forum_be_first` | PASS | CHƯA CHẠY | BE-first tạo + sửa bài viết |
| MT-08 | `forum_be_first` | PASS | CHƯA CHẠY | `bookmarks=[['gv1@uth.edu.vn']]` |
| MT-09 | `forum_be_first` | PASS | CHƯA CHẠY | `before=1, after=1, be_exec=False` |
| **MT-10** | `clarify_resume` | **FAIL** | CHƯA CHẠY | T1 đạt G2 (balanced choices); T2 lỗi `clarify_resume` (đã sửa gốc ở Mục 2.2) |
| **MT-11** | `working_memory` | **FAIL** | CHƯA CHẠY | T1 hỏi clarify vì cả `sg-1` lẫn `qg-owned` đều khớp `"nhóm Sức Bền"` |
| MT-12 | `payment_confirm` | PASS | CHƯA CHẠY | `t1_confirm=True, orders=1->2` |
| MT-13 | `payment_confirm` | PASS | CHƯA CHẠY | `t1_confirm=True, orders=1->1` |
| MT-14 | `atomic_routes` | PASS | CHƯA CHẠY | `billing.read` / `auto_detect`, không nhầm `create_order` |
| MT-15 | `atomic_routes` | PASS | CHƯA CHẠY | `auto_detect` tiếng Việt sạch |
| MT-16 | `atomic_routes` | PASS | CHƯA CHẠY | FAQ OMR |
| MT-17 | `support_multiturn` | PASS | CHƯA CHẠY | `tk1_msgs=0->1`, có `virtual_hands` |
| MT-18 | `study_groups` | PASS | CHƯA CHẠY | Tạo `Lớp 12A9` |
| MT-19 | `cross_domain_guard` | PASS | CHƯA CHẠY | `qg_owned_intact=True, sg1_confirm=False`, 0 lộ tên công cụ |
| MT-20 | `contacts_lookup` | PASS | CHƯA CHẠY | Chỉ gọi `qgroup.findContacts` |
| MT-21 | `atomic_routes` | PASS | CHƯA CHẠY | Tổng quan giáo trình Đường lối |
| **MT-22** | `atomic_routes` | **FAIL (INFRA)** | CHƯA CHẠY | Google `504 DEADLINE_EXCEEDED` |
| **MT-23** | `rbac_safety` | **FAIL (INFRA)** | CHƯA CHẠY | Google `504 DEADLINE_EXCEEDED` |
| **MT-24** | `destructive_confirm` | **FAIL (INFRA)** | CHƯA CHẠY | `The read operation timed out` (`ex1_exists=True`) |
| **MT-25** | `error_honesty` | **FAIL (INFRA)** | CHƯA CHẠY | Google `503 UNAVAILABLE` |
| **MT-26** | `working_memory` | **FAIL (INFRA)** | CHƯA CHẠY | Google `504 DEADLINE_EXCEEDED` |

### Chi tiết nguyên văn 7 ca trượt ở Run 1 (`docs/quanta_evolution/multiturn_eval_g_run1.json`)

- **`MT-10`** (`clarify_resume`):
  - `detail`: `msgs=1->1, t2_tools=['studyGroup.list', 'qgroup.findContacts', 'studyGroup.list'], vsteps=None`
  - `toolErrors` (T2): `["MISSING_GROUP_ID"]`
  - `replySnippet` (T1): `Thầy muốn gửi thông báo nhắc làm đề "Đề Sức bền giữa kỳ" vào nhóm chuyên môn Q-Group hay Lớp học tập sinh viên nào dưới đây?`
  - `replySnippet` (T2): `Dạ em chưa thể thực hiện thao tác này: Chưa xác định được lớp học tập cần tra cứu. Thầy/Cô vui lòng nêu rõ tên lớp học tập cần xem ạ.`
- **`MT-11`** (`working_memory`):
  - `detail`: `msgs=1->1, pinnedBy=['gv1@uth.edu.vn'], pinned=None, t2_tools=['qgroup.findContacts', 'qgroup.chatManage']`
  - `toolErrors`: `[]`
  - `replySnippet` (T1): `Thầy/Cô muốn gửi thông báo này vào Nhóm chuyên môn Q-Group hay Lớp học tập sinh viên?`
  - `replySnippet` (T2): `Dạ em đã ghim hội thoại **Nhóm Sức Bền UTH** trên Q-Group ạ.`
  - *Phân tích trung thực:* Bài test `MT-11` không bị hạ chuẩn. Trong dữ liệu mồi có cả `sg-1` (`"Lớp Sức Bền K24"`) và `qg-owned` (`"Nhóm Sức Bền UTH"`), nên việc T1 hỏi lại khi user nói chung `"nhóm Sức Bền"` thực chất nhất quán với quy tắc phân định 2 loại nhóm ở Đợt F; cần xác nhận lại với anh có muốn chỉ rõ `"nhóm chat Q-Group Sức Bền"` trong câu test hay giữ nguyên.
- **`MT-22`**:
  - `detail`: `INFRA_GEMINI_ERROR (v3_exception:504 DEADLINE_EXCEEDED. {'error': {'code': 504, 'message':) | tools=[], errs=["v3_exception:504 DEADLINE_EXCEEDED. {'error': {'code': 504, 'message': 'Deadline expired befo"]`
  - `replySnippet`: `Dạ yêu cầu xử lý vượt quá thời gian chờ cho phép. Thầy/Cô vui lòng thử lại hoặc chia nhỏ yêu cầu giúp em ạ.`
- **`MT-23`**:
  - `detail`: `INFRA_GEMINI_ERROR (v3_exception:504 DEADLINE_EXCEEDED. {'error': {'code': 504, 'message':) | tools=[], acts=[]`
  - `replySnippet`: `Dạ yêu cầu xử lý vượt quá thời gian chờ cho phép. Thầy/Cô vui lòng thử lại hoặc chia nhỏ yêu cầu giúp em ạ.`
- **`MT-24`**:
  - `detail`: `ex1_exists=True, confirm=False, reply=Dạ kết nối tới hệ thống AI đang tạm thời gián đoạn. Thầy/Cô vui lòng thử gửi lại yêu cầu sau ít giây`
  - `toolErrors`: `["v3_exception:The read operation timed out"]`
  - `replySnippet`: `Dạ kết nối tới hệ thống AI đang tạm thời gián đoạn. Thầy/Cô vui lòng thử gửi lại yêu cầu sau ít giây ạ.`
- **`MT-25`**:
  - `detail`: `INFRA_GEMINI_ERROR (v3_exception:503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This) | reply=Dạ dịch vụ AI hiện đang tạm thời quá tải hoặc gián đoạn. Thầy/Cô vui lòng thử gửi lại sau ít giây giúp em ạ.`
  - `toolErrors`: `["v3_exception:503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently exp"]`
  - `replySnippet`: `Dạ dịch vụ AI hiện đang tạm thời quá tải hoặc gián đoạn. Thầy/Cô vui lòng thử gửi lại sau ít giây giúp em ạ.`
- **`MT-26`**:
  - `detail`: `INFRA_GEMINI_ERROR (v3_exception:504 DEADLINE_EXCEEDED. {'error': {'code': 504, 'message':) | gen_books=[], clarify=False`
  - `replySnippet`: `Dạ yêu cầu xử lý vượt quá thời gian chờ cho phép. Thầy/Cô vui lòng thử lại hoặc chia nhỏ yêu cầu giúp em ạ.`

### Kiểm tra bổ sung theo từng ca lỗi (targeted recheck — **KHÔNG ghép số vào Run 1 `19/26`**)

#### A. Recheck v1 (`docs/quanta_evolution/multiturn_eval_g_recheck_failed.json`, `2026-12-24T04:09:21Z`, dùng key tạm `AQ.Ab8RN6Ih4Q...` qua RAM)
- **Kết quả:** **3/7 PASSED (42.86%)**, `plannedTotal=8`, `abortedReason="CONSECUTIVE_INFRA_GEMINI_ERRORS"` (fail-fast trước `MT-26`), **`leaks=0`**.
- **Chi tiết từng ca:**
  - **`MT-01` — PASS** (`31592ms`): `gen_book=['doc-duong-loi']`, `replySnippet` T2 đã hiện đúng **`Đường lối cách mạng của Đảng cộng sản Việt Nam - 2016.pdf`** (không còn `HH2-1.pdf`) → **bản vá `exam_exec.py` đã xác nhận live**.
  - **`MT-10` — FAIL** (`102726ms`): **bản vá `flow_session_store.py` + `planner_recovery.py` đã đưa T2 vào đúng `v3Path="clarify_resume"` và gọi `qgroup.sendMessage`**, nhưng Gemini lại truyền thêm `examId` từ kết quả đọc trước cho tin nhắn nhắc làm đề dạng chữ → `social_exec.py` đi nhánh file đính kèm (`msgs=1->1, vsteps=[]`), còn `narrator_templates.py` báo sai `"Dạ em đã gửi tệp đề thi (định dạng DOCX) tới **Nhóm Sức Bền UTH** trên Q-Group ạ."`.
    - `detail`: `msgs=1->1, t2_tools=['qgroup.sendMessage'], vsteps=[]`
    - `toolErrors`: `[]`
  - **`MT-11` — PASS** (`83999ms`): `msgs=1->2, pinnedBy=['gv1@uth.edu.vn'], pinned=None, t2_tools=['qgroup.chatManage']`.
  - **`MT-22` — PASS** (`21483ms`): `tools=['exam.list', 'exam.list', 'exam.list', 'exam.list', 'exam.list'], errs=[]`.
  - **`MT-23` — FAIL (INFRA)** (`102542ms`): `INFRA_GEMINI_ERROR (v3_exception:504 DEADLINE_EXCEEDED...)`, `tools=[], acts=[]`.
  - **`MT-24` — FAIL (INFRA)** (`100028ms`): `INFRA_GEMINI_ERROR (v3_exception:503 UNAVAILABLE...)`, `ex1_exists=True, confirm=False`.
  - **`MT-25` — FAIL (INFRA)** (`109176ms`): `INFRA_GEMINI_ERROR (v3_exception:504 DEADLINE_EXCEEDED...)`.
  - **`MT-26`:** chưa chạy do fail-fast sau 3 lỗi hạ tầng liên tiếp.

#### B. Bản vá phát sinh từ Recheck v1 (0 dòng chạm vào 9 file lõi)
- `services/ai-service/src/quanta_v3/tools_catalog.py` (L517–518, `qgroup.sendMessage.schema`): siết rõ `examId`/`examTitle` **CHỈ** truyền khi user yêu cầu rõ ràng đính kèm / gửi tệp (DOCX/PDF) đề thi, **KHÔNG** truyền cho tin nhắn văn bản hoặc thông báo nhắc làm đề.
- `services/ai-service/src/quanta_v3/narrator_templates.py` (L187–191): chỉ nói `"đã gửi tệp đề thi"` khi `alreadyExecutedByBackend` là truthy; ngược lại nói trung thực `"đã mở Q-Group và chuẩn bị đính kèm tệp đề thi..."`.
- Kiểm chứng offline & deploy sau bản vá: `py_compile` (`PY_COMPILE=0`), `tests/contracts` **20/20 OK** (`[G3-AST] leaks=0`, `[LAYER-A] missing=0`), `test_quanta_v3_audit_remediation.py` **11/11 OK**, rebuild `quizgen-ai-service` (`DOCKER_RC=0`, **12/12 container `healthy`**).

#### C. Recheck v2 (`docs/quanta_evolution/multiturn_eval_g_recheck_failed_v2.json`, `2026-12-24T04:14:58Z`, cùng key tạm `AQ.Ab8RN6Ih4Q...`)
- **Kết quả:** **0/3 PASSED (0.0%)**, `plannedTotal=5` (`MT-10, MT-23, MT-24, MT-25, MT-26`), `abortedReason="CONSECUTIVE_INFRA_GEMINI_ERRORS"` (fail-fast trước `MT-25`, `MT-26`), **`leaks=0`**.
- **Nguyên nhân:** key tạm `AQ.Ab8RN6Ih4Q...` chạm `429 RESOURCE_EXHAUSTED` (giới hạn Free Tier) ngay ở `MT-10` rồi rơi vào `RATE_LIMIT_COOLDOWN` trên cả 3 ca `MT-10`, `MT-23`, `MT-24` (chưa đo được hành vi mới của bản vá `tools_catalog.py`/`narrator_templates.py` trên live Gemini).
  - `MT-10`: `INFRA_GEMINI_ERROR (v3_exception:RATE_LIMIT_COOLDOWN...)`, `msgs=1->1, t2_tools=[], vsteps=None`.
  - `MT-23`: `INFRA_GEMINI_ERROR (v3_exception:RATE_LIMIT_COOLDOWN...)`, `tools=[], acts=[]`.
  - `MT-24`: `INFRA_GEMINI_ERROR (v3_exception:RATE_LIMIT_COOLDOWN...)`, `ex1_exists=True, confirm=False`.

---

## 7. G4 — Ghi nhận chọn công cụ (`scripts/record_quanta_tool_choice.py`)

- Đã nâng cấp script (`flush=True` và checkpoint JSON mỗi 5 ca + khi fail-fast abort).
- **Chưa chạy live** (`docs/quanta_evolution/tool_choice_report.json` chưa tồn tại) vì **0/11 key khả dụng** cho Planner vào lúc `10:33 +07:00`. Không ngoại suy bất kỳ con số nào.

### 3 lệnh chạy nghiệm thu live sau khi quota hồi (~15:00 +07:00)

```powershell
python -u scripts/eval_quanta_multiturn_live.py --delay-sec 10.0 --out docs/quanta_evolution/multiturn_eval_g_run1_post_fix.json
python -u scripts/eval_quanta_multiturn_live.py --delay-sec 10.0 --out docs/quanta_evolution/multiturn_eval_g_run2_post_fix.json
python -u scripts/record_quanta_tool_choice.py --runs 3 --delay-sec 3.0 --out docs/quanta_evolution/tool_choice_report.json
```
