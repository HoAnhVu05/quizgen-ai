# Báo cáo Đợt 5B — Thu hẹp Ngoại lệ & Đóng sổ Q-Group (`closedGroups: ["qgroup"]`)

- **Ngày thực hiện:** 2026-12-25
- **Phạm vi:** Web Giảng Viên (`--scope=lecturer`), **không sửa** `src/components/admin/`, `AdminPortalScreen.tsx`, hay `student_portal`.
- **Quota Gemini sử dụng:** **0** (`geminiCalls = 0`).
- **Git commit:** Chưa commit theo đúng quy tắc chờ duyệt.
- **Trạng thái `latest_gate.json`:** Không chỉnh sửa.

---

## 1. Kết quả tổng thể Đợt 5B (Đo kép A1)

| Chỉ số | Sau Đợt 5 | Sau Đợt 5B | Thay đổi |
| --- | ---: | ---: | ---: |
| Tổng phần tử trong `quantaUIAddressMap.json` | — | **2109** | Đã thêm `+6` ID thật, dọn `8` ID chết |
| Phần tử `lecturer` | 1306+ | **1306** | Đã tách `6` ID sinh viên sang `student` |
| Phần tử `admin` (loại trừ) | 711 | **711** | `admin_portal=694`, `extra_admin_shared=15`, `extra_admin_lecturer_screen=2` |
| Phần tử `student` (loại trừ) | 86 | **92** | `+6` phần tử `{isStudent ? ...}` chuyển từ Q-Group sang `student` |
| Phần tử `unclassified` | 0 | **0** | Đạt |
| **Q-Group (`[dot5] qgroup`) — Tổng** | 304 | **295** | `-6` student, `-8` ghost chết, `-1` chuyển `study_groups`, `+6` ID thật mới |
| **Q-Group — Khai báo trong sổ (`declared`)** | — | **285** | `0` chỉ khai báo mà chưa chạm |
| **Q-Group — Runner xác nhận (`verified`, A1)** | 194 | **285** | **`+91`** phần tử PASS thật trên Chromium |
| **Q-Group — Ngoại lệ** | 109 (từ chối) | **10** | **Giảm 99 ngoại lệ** (đúng ngưỡng `≤ 10` bất khả kháng) |
| **Q-Group — Chưa xác nhận** | — | **0** | **`[CLOSED]`** (`closedGroups: ["qgroup"]`) |
| **Toàn Web Giảng Viên — Khai báo / Runner xác nhận** | — | **295 / 292** | `chỉ khai báo=3` (`exam_4step=2`, `account_support_shared=1`), `chưa xác nhận=1004` |

Nguồn số liệu:
- [capability_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_report.json) — 1 lần chạy Playwright nguyên vẹn duy nhất: **`11/11 PASS | verifiedElements=292 | domMissingTid=23 | domMissingMap=0 | cleanupOk=True | pageErrors=0 | http500s=1`**.
- [capability_scope_audit.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_scope_audit.json)
- [quantaCapabilityRegistry.json](file:///d:/HKDN/Quizgen%20AI/src/config/quantaCapabilityRegistry.json) — `32` capabilities, `10` exceptions (`approvedByUser: true`), `closedGroups: ["qgroup"]`.

---

## 2. Phân loại lại & Dọn dẹp UI Address Map

1. **Chuyển `6` phần tử `{isStudent ? ...}` sang nhóm `student`** trong [capability_classifier.cjs](file:///d:/HKDN/Quizgen%20AI/scripts/capability_classifier.cjs):
   - `qgroup-study-student-code-input`, `qgroup-study-student-join-submit-btn` (`CreateOrJoinStudyGroupModal.tsx`)
   - `qgroup-chat-start-assignment-btn`, `qgroup-chat-open-history-btn` (`StudyAssignmentChatCard.tsx`)
   - `study-history-my-review-btn`, `study-history-start-btn` (`StudyHistoryModal.tsx`)
2. **Chuyển `1` phần tử sang đúng nhóm Đợt 7 (`lecturer.study_groups`):**
   - `lecturer-sg-live-monitor-btn` (`LecturerStudyGroupsScreen.tsx:964`).
3. **Bổ sung `6` ID thật còn thiếu vào [quantaUIAddressMap.json](file:///d:/HKDN/Quizgen%20AI/src/config/quantaUIAddressMap.json):**
   - `qgroup-menu-channel-settings-btn` (`qgroup.header_menu`)
   - `study-history-review-filter-{all,wrong,correct,essay,pending}-btn` (`qgroup.sidebar`)
4. **Xóa `8` ID mồ côi đã kiểm tra 0 tham chiếu toàn repo (`.tsx/.ts/.py`):**
   - `lecturer-monitor-refresh-btn`, `qgroup-study-mobile-back-btn`, `qgroup-study-right-assignments-btn`, `qgroup-study-right-chat-btn`, `study-inspect-review-back-btn`, `study-inspect-review-filter-all-btn`, `study-inspect-review-filter-correct-btn`, `study-inspect-review-filter-wrong-btn`.

---

## 3. Các lỗi gốc đã sửa (RED → GREEN)

1. **`ToastContainer.tsx`** — Toast ở `top-5 right-5 z-50` chắn thao tác header / modal xác nhận (`qgroup-header-huddle-btn`, `qgroup-header-copy-code-btn`, `qgroup-confirm-cancel-btn`): dời sang `fixed bottom-5 left-5 z-[260] flex flex-col space-y-2 pointer-events-none` → `0 POINTER_INTERCEPTED`, `confirm=True`.
2. **`ChatHeader.tsx`** — Prop `onOpenChannelSettings` đã nối từ `QGroupScreen.tsx` nhưng không có nút mở `ChannelSettingsModal`: thêm nút `qgroup-menu-channel-settings-btn` trong menu header → toàn bộ 11 điều khiển `ChannelSettingsModal` (`10` trong capability mới + `qgroup-settings-disband-btn`) đạt `PASS`.
3. **`ChannelDetailsModal.tsx`** — Nút mời nhanh gắn index động `qgroup-details-quick-invite-${fIdx}-btn`: chuẩn hóa thành `data-testid="qgroup-details-quick-invite-btn"` kèm `data-partner-email={f.email}`.
4. **`StudyHistoryModal.tsx`** — `study-history-class-scores-btn` gọi thẳng `void handleOpenAnalytics(a.id)`, mở được analytics/xuất file/xem & chấm tự luận nội tuyến.
5. **`QGroupScreen.tsx`** — Truyền `mode="all"` cho `<AssignmentLiveMonitorModal>` để tab `study-inspect-tab-overview-btn` mở được.
6. **Lệch tên ID trong suite `CreateOrJoinStudyGroupModal`:** đối chiếu đúng JSX thật (`qgroup-study-modal`, `qgroup-study-join-co-code-input`, `qgroup-study-join-co-submit-btn`, `qgroup-study-modal-cancel-btn`) → cả 4 `PASS`.
7. **Sửa 3 điểm cuối để đạt `285/295` & `domMissingMap=0`:**
   - [quanta_qgroup_study_suite.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_qgroup_study_suite.py): reset cả `attempt-review-section-select="all"` và `attempt-review-question-select="all"` trước khi lọc `essay` → mở và điền PASS `attempt-review-manual-score-input`, `attempt-review-manual-comment-input`.
   - [quanta_qgroup_peer_suite.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_qgroup_peer_suite.py): bấm trực tiếp `qgroup-menu-details-btn` khi menu header đang mở (bỏ `Escape` + click lặp làm menu tự đóng) → `qgroup-details-leave-btn` đạt `PASS`.
   - [quanta_dom_sweeper.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_dom_sweeper.py): đăng ký 3 tiền tố nút lời mời kết bạn động (`qgroup-friend-colleague-accept-btn-`, `qgroup-invite-accept-friend-btn-`, `qgroup-invite-reject-friend-btn-`) → `domMissingMap=0`.

Test tái hiện: [quantaDot5bUiFixes.test.ts](file:///d:/HKDN/Quizgen%20AI/tests/frontend/quantaDot5bUiFixes.test.ts) (`2/2 PASS`) và [quantaDot5FabOverlap.test.ts](file:///d:/HKDN/Quizgen%20AI/tests/frontend/quantaDot5FabOverlap.test.ts) (`1/1 PASS`).

---

## 4. Dữ liệu cô lập & Dọn sạch (`cleanupOk: true`)

- Suite seed [quanta_dot5b_seed.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_dot5b_seed.py) chỉ tạo tài khoản giả `@cap-pw.local` và bản ghi `__CAP_PW_*` (`qg-cap-peer-owned`, `qg-cap-transfer`, `sgrp-cap-co`, `asg-cap-pw-1`, `att-cap-pw-1`, `fr-cap-pw-2`), **0 đụng tài khoản hay phòng người thật**.
- Teardown xác nhận `COUNT(*)=0` trên `social.*`, `student.*`, và `auth.users` (`cleanupOk=True`).

---

## 5. Danh sách đúng 10 Ngoại lệ Bất khả kháng (`approvedByUser: true`)

| # | `elementId` | Lý do kỹ thuật khách quan |
| ---: | --- | --- |
| 1 | `qgroup-ai-summary-ack-btn` | Modal AI Summary chỉ mở sau khi gọi Gemini API (tuân thủ nguyên tắc 0 quota Gemini). |
| 2 | `qgroup-ai-summary-close-btn` | Modal AI Summary chỉ mở sau khi gọi Gemini API (tuân thủ nguyên tắc 0 quota Gemini). |
| 3 | `qgroup-huddle-banner-join-btn` | Chỉ hiện khi có người dùng khác đang mở phòng Huddle WebRTC song song. |
| 4 | `qgroup-huddle-banner-join-mobile-btn` | Bản mobile của banner tham gia Huddle khi có người dùng khác đang mở phòng Huddle. |
| 5 | `qgroup-huddle-mini-unlock-audio-btn` | Chỉ hiện khi trình duyệt chặn autoplay âm thanh LiveKit (không xảy ra trên Chromium headless có fake media). |
| 6 | `qgroup-huddle-unlock-audio-btn` | Chỉ hiện khi trình duyệt chặn autoplay âm thanh LiveKit (không xảy ra trên Chromium headless có fake media). |
| 7 | `qgroup-incoming-huddle-accept-btn` | Hộp thoại cuộc gọi Huddle đến cần 2 phiên trình duyệt WebRTC song song trực tuyến. |
| 8 | `qgroup-incoming-huddle-decline-btn` | Hộp thoại cuộc gọi Huddle đến cần 2 phiên trình duyệt WebRTC song song trực tuyến. |
| 9 | `qgroup-textbook-empty-upload-btn` | Nút tải giáo trình rỗng chỉ render khi DB có 0 giáo trình (DB hiện có `>= 50` giáo trình). |
| 10 | `study-inspect-back-btn` | Chỉ render khi caller truyền prop `onBack` (`AdminQGroupTab` có truyền; `AssignmentLiveMonitorModal` của giảng viên không truyền). |

---

## 6. Kết quả Quét DOM A2 (`dom_sweep_report.json`)

- Số trạng thái quét: **37**
- Tổng phần tử tương tác quan sát: **2806**
- **`MISSING_IN_UI_MAP`: `0`**
- **`MISSING_TESTID`: `23`** — **0 `<button>`, 0 `<input>`, 0 `<select>`, 0 `<a>`**; toàn bộ 23 mục là thẻ `div`/`span` hiển thị avatar, tên người dùng, nhãn `"Trưởng nhóm"`/`"Bạn"`, và dòng xem trước `"Đang trả lời ..."` kế thừa `cursor-pointer` từ thẻ cha.
- Kiểm tra thuộc tính định danh động (`dynamicRecordChecks`): **3/3 OK**
  - `qgroup_channel_items`: `[data-group-id]` → `found=1, ok=True`
  - `qgroup_dm_items`: `[data-group-id]`, `[data-partner-email]` → `found=1, ok=True`
  - `qgroup_textbook_cards`: `[data-doc-id]` → `found=50, ok=True`

---

## 7. Minh bạch cảnh báo runtime duy nhất (`http500s=1`)

- Trong lần chạy Playwright cuối (`task-3762`), runner ghi nhận:
  - `pageErrors=0`
  - **`http500s=1`**: `503 http://localhost:3000/api/v1/ai/token-quota?user_id=lec-001&email=lecturer%40vnu.edu.vn`
- Đối chiếu log `quizgen-api-gateway` và `quizgen-ai-service` trong 5 phút gần nhất không thấy lỗi `500/502/503` (mọi request `/token-quota` tiếp theo trả `200 OK`; có thể là một lỗi kết nối tạm thời qua proxy Vite trong nhịp `page.reload()`). Giữ nguyên con số trung thực `http500s=1`, không ẩn khỏi báo cáo.

---

## 8. Kết quả Cổng kiểm & Trần `< 400` dòng

| Cổng kiểm | Kết quả |
| --- | --- |
| `node scripts/check_capability_coverage.cjs --scope=lecturer --export-excluded ...` | **EXIT 0** |
| `npm run check:capability` (`closedGroups: ["qgroup"]`) | **EXIT 0** |
| `node scripts/check_capability_coverage.cjs --scope=lecturer --group=qgroup --strict` | **EXIT 0** (`[dot5] qgroup: tổng=295 \| khai báo=285 \| xác nhận=285 \| chỉ khai báo=0 \| ngoại lệ=10 \| chưa xác nhận=0 [CLOSED]`) |
| `npm run check:ui-map` | **EXIT 0** (`2109` phần tử, `1413/1413` nút, `0` lỗi/cảnh báo) |
| `npx tsc --noEmit` | **EXIT 0** |
| `npm test` (Vitest) | **EXIT 0** (`21/21` files, **`135/135` tests passed**) |
| `python -m unittest discover -s tests/contracts -p "test_*.py"` | **EXIT 0** (`29/29` tests, `H2-MATRIX pass=132 fail=0`, `G3-AST leaks=0`) |
| `python -m unittest discover -s tests/backend -p "test_quanta_dot*.py"` | **EXIT 0** (`18/18` tests OK) |
| `python -m unittest discover -s tests/backend -p "test_qgroup_persistence_and_join.py"` | **EXIT 0** (`4/4` tests OK) |
| `docker compose up -d --build ai-service` | **EXIT 0**, `12/12` container `healthy` |

### Kiểm tra `< 400` dòng
- **9 file lõi `quanta_v3` (theo guardrail `test_quanta_v3_hardening.py` & `test_quanta_v3_brain.py`):**
  `orchestrator.py` (397), `plan_executor.py` (396), `react_readonly.py` (396), `planner_tool_calling.py` (390), `planner_prompt.py` (378), `flow_session_store.py` (367), `plan_healer.py` (348), `phase3_narrator.py` (252), `v3_command_normalizer.py` (220) — **tất cả `< 400`**.
- **11 script runner/checker:**
  `check_capability_coverage.cjs` (318), `quanta_qgroup_runner_suite.py` (295), `quanta_dot5b_seed.py` (284), `quanta_runner_core.py` (276), `quanta_qgroup_study_suite.py` (207), `run_quanta_capability_runner.py` (200), `quanta_qgroup_modal_suite.py` (197), `quanta_qgroup_peer_suite.py` (184), `quanta_dom_sweeper.py` (137), `quanta_capability_fixtures.py` (128), `capability_classifier.cjs` (114) — **tất cả `< 400`**.

---

## 9. Đề nghị duyệt

Kính mời anh duyệt đóng sổ nhóm **`qgroup`** (`285/295` xác nhận A1 + `10` ngoại lệ bất khả kháng + `domMissingMap=0` + `cleanupOk=True`) và cho phép bắt đầu **Đợt 6 — Sinh đề 4 bước (`exam_4step`: `upload`, `generate`, `review`, `bank`)**.
