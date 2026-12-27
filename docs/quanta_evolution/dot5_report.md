# Báo cáo ĐỢT 5 — Cơ chế A1/A2, Rà ranh giới (B), Sửa lỗi gốc Q-Group & Phủ Q-Group

- **Ngày thực hiện:** 2026-12-25
- **Phạm vi:** CHỈ Web Giảng Viên (`--scope=lecturer`). Không sửa `src/components/admin/`, `AdminPortalScreen.tsx`, hay `student_portal`. Không dùng quota Gemini. Không commit git. Không sửa `latest_gate.json`. Không đưa `qgroup` vào `closedGroups` vì còn 109 ngoại lệ chờ anh duyệt.

---

## Phần B — Đối chiếu ranh giới `admin` (711) / `student` (86) & Tách file `< 400` dòng

### B1. Bảng phân loại ngoài phạm vi (kèm chứng cứ mã nguồn)

| Nhóm loại trừ | Số lượng | Thành phần & Lý do (dòng mã đã xác minh) | Giảng viên có thấy không? |
|---|---:|---|---|
| `admin_portal` | **694** | 38 zone gắn `screen: "admin_portal"` | Không |
| `extra_admin_shared` (`nav-admin-*`) | **8** | `src/components/Sidebar.tsx:630` — chỉ render khi `isSystemAdmin` | Không |
| `extra_admin_shared` (`topheader-admin-*`) | **7** | `src/components/TopHeader.tsx:97-100` — chỉ render khi `showAdminHeader = isAdmin \|\| isAdminScreen` | Không |
| `extra_admin_lecturer_screen` (`dashboard-hero-admin-*`) | **2** | `src/components/DashboardScreen.tsx:869` — bọc `{role === 'admin' && ...}` (`dashboard-hero-admin-review-btn`, `dashboard-hero-admin-bank-btn`) | Không |
| **Tổng `admin`** | **711** | | |
| `student_portal` | **35** | 2 zone gắn `screen: "student_portal"` | Không |
| `extra_student_shared` (`nav-student-*`) | **4** | `src/components/Sidebar.tsx:192,554` — bọc `{isStudent ? ...}` | Không |
| `student_component_file` (`src/components/student/*`) | **47** | `StudentStudyGroupWorkspace.tsx` (14), `SebExamRunnerModal.tsx` (18), `StudentAssignmentPopupModal.tsx` (3), `SebQuestionBody.tsx` (12) | *(Lưu ý: `QGroupScreen.tsx:2487` có mount `SebExamRunnerModal` khi `sebAttempt` khác null nếu giảng viên bấm làm thử đề)* |
| **Tổng `student`** | **86** | | |
| **Tổng `unclassified`** | **0** | Không còn phần tử nào chưa phân loại trên toàn `2111` phần tử | |

- **2 phần tử ranh giới giữ trong `qgroup` nhưng ghi ngoại lệ:** `qgroup-study-student-code-input` và `qgroup-study-student-join-submit-btn` (`src/components/qgroup/CreateOrJoinStudyGroupModal.tsx:278,467`) — đều bọc `{isStudent ? ...}`, đã ghi vào `registry.exceptions` (`approvedByUser: false`) để anh quyết định chuyển sang `student` hay giữ ngoại lệ.
- Danh sách đầy đủ từng ID: [capability_scope_audit.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_scope_audit.json).

### B2. Xác nhận tách file `< 400` dòng (18/18 OK)

- **Đã tách:** `check_capability_coverage.cjs` (`441L → 318L`) + [capability_classifier.cjs](file:///d:/HKDN/Quizgen%20AI/scripts/capability_classifier.cjs) (`97L`).
- **Đã tách:** `run_quanta_capability_runner.py` (`406L → 196L`) + [quanta_runner_core.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_runner_core.py) (`304L`) + [quanta_dom_sweeper.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_dom_sweeper.py) (`134L`) + [quanta_qgroup_runner_suite.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_qgroup_runner_suite.py) (`264L`) + [quanta_qgroup_modal_suite.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_qgroup_modal_suite.py) (`170L`) + [quanta_qgroup_study_suite.py](file:///d:/HKDN/Quizgen%20AI/scripts/quanta_qgroup_study_suite.py) (`143L`).
- **9 file lõi `quanta_v3` (không sửa file nào):** `orchestrator.py` (397), `plan_executor.py` (396), `react_readonly.py` (396), `planner_tool_calling.py` (390), `planner_prompt.py` (378), `flow_session_store.py` (367), `plan_healer.py` (348), `phase3_narrator.py` (252), `v3_command_normalizer.py` (220).

---

## Phần A1 — Hai con số riêng: "Khai báo trong sổ" vs "Đã được runner xác nhận"

Nguồn: `npm run check:capability` (đọc trực tiếp [capability_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_report.json), 1 lần chạy duy nhất không cắt ghép).

- **Tổng UI map:** `2111` (tăng **`+25`** so với `2086` của Đợt 4 do A2 phát hiện & đăng ký `+16` nút tĩnh Q-Group, `+2` container click được Q-Group, `+7` nút `nav-*` dùng chung ở Sidebar).
- **`lecturer`:** **`1314`** (`admin: 711`, `student: 86`, `unclassified: 0`).
- **Capabilities trong sổ:** `29`.

| Phạm vi | Tổng | Khai báo trong sổ | **Runner xác nhận (A1)** | Chỉ khai báo (chưa chạm) | Ngoại lệ (`approvedByUser: false`) | Chưa xác nhận |
|---|---:|---:|---:|---:|---:|---:|
| **Q-Group (`dot5`)** | **304** | **196** | **195** | 0 | **109** | 0 |
| `exam_4step` (`dot6`) | 586 | 7 | 5 | 2 | 0 | 581 |
| `community` (`dot7`) | 115 | 2 | 2 | 0 | 0 | 113 |
| `account_support_shared` (`dot8`) | 309 | 1 | 0 | 1 | 0 | 309 |
| **Tổng Web Giảng Viên** | **1314** | **206** | **202** | **3** | **109** | **1003** |

- **So sánh với Đợt 4:**
  - Trước Đợt 5 (Đợt 4, chưa tách A1): báo `1269` phần tử chưa phủ (tổng lecturer `1289`, `20` chỉ khai báo).
  - Sau Đợt 5 (áp dụng A1 nghiêm ngặt + A2 thêm `+25` phần tử): tổng lecturer `1314`; **runner thực sự xác nhận `202` phần tử (`195` Q-Group + `7` liên màn hình khác)**; `109` phần tử Q-Group ghi ngoại lệ chờ duyệt; **`1003` phần tử chưa xác nhận** (thuộc Đợt 6–8).
  - **Giải thích 109 ngoại lệ Q-Group** (`registry.exceptions`, tất cả `approvedByUser: false`, ghi lý do riêng từng ID trong [quantaCapabilityRegistry.json](file:///d:/HKDN/Quizgen%20AI/src/config/quantaCapabilityRegistry.json)):
    - `qgroup.sidebar` (45): các màn hình chấm bài/giám sát/lịch sử/soạn bài giao khi lớp có sinh viên nộp bài & thi SEB (`attempt-review-*`, `study-inspect-*`, `lecturer-*`, `study-history-*`, `qgroup-chat-*`), cộng `qgroup-sidebar-toggle-hidden-btn` (chỉ hiện khi có phòng bị ẩn), `qgroup-study-mobile-back-btn`, `qgroup-study-right-*`.
    - `qgroup.settings_modal` (11): `ChannelSettingsModal` tách biệt với `ChannelDetailsModal`; chưa bổ sung nhánh mở riêng trong runner.
    - `qgroup.details_modal` (7) / `qgroup.direct_add_modal` (7) / `qgroup.friend_modal` (6) / `qgroup.create_group_modal` (3) / `qgroup.transfer_owner_modal` (5): yêu cầu có tài khoản giảng viên thứ 2 thật (tránh gửi lời mời/thông báo cho người dùng thật).
    - `qgroup.study_create_modal` (6): gồm 2 nút `isStudent` (`qgroup-study-student-code-input`, `qgroup-study-student-join-submit-btn`) và 4 nút tab/cancel chưa khớp tên hoặc chưa chạm riêng (`qgroup-study-join-co-*`, `qgroup-study-modal`, `qgroup-study-modal-cancel-btn`).
    - `qgroup.header_menu` (5): `chat-header-leave-btn` (chỉ hiện khi không phải chủ phòng), `group-invite-*` (4 phần tử modal mời qua link).
    - `qgroup.ai_summary_modal` (2): cần gọi Gemini (giữ 0 quota).
    - `qgroup.incoming_huddle_modal` (2) + banner Huddle `qgroup.chat_stream` (2): cần người dùng thứ 2 đang gọi Huddle song song.
    - `qgroup-huddle-unlock-audio-btn` & `qgroup-huddle-mini-unlock-audio-btn` (2): chỉ hiện khi trình duyệt chặn autoplay âm thanh.
    - `qgroup-composer-cancel-reply-btn` (1): cần bấm nút Trả lời trên dòng tin nhắn.
    - `qgroup-confirm-cancel-btn` (1): bị toast của `TransferOwnerModal` góc trên phải tạm che menu ngay trước bước kiểm Hủy xác nhận.
    - `qgroup-huddle-mini-leave-btn` (1): suite phóng to mini-bar rồi bấm `qgroup-huddle-leave-btn`.
    - `qgroup-textbook-empty-upload-btn` (1): chỉ hiện khi kho giáo trình rỗng.
    - `qgroup-study-member-approve-all-btn` (1): chỉ hiện khi có sinh viên chờ duyệt.
    - `qgroup-study-settings-leave-btn` (1): chỉ hiện khi không phải chủ lớp.

---

## Phần A2 — Kết quả Quét chéo DOM Chromium thật

Nguồn: [dom_sweep_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/dom_sweep_report.json).

- **Đã sửa & giảm mạnh:**
  - `MISSING_IN_UI_MAP`: **`237` (lần chạy đầu) → `20` (sau đăng ký 16 nút Q-Group & lọc prefix động) → `0` (lần chạy cuối!)**
    - Đã đăng ký **`+16`** nút tĩnh Q-Group (`emoji-picker-cat-*-btn` ×8, `qgroup-details-tab-*-btn` ×2, `qgroup-study-settings-tab-*-btn` ×3, `study-history-filter-*-btn` ×3).
    - Đã đăng ký **`+7`** nút dùng chung `Sidebar.tsx` (`nav-dashboard-btn`, `nav-qgroup-btn`, `nav-forum-btn`, `nav-upload-btn`, `nav-generate-btn`, `nav-review-btn`, `nav-bank-btn`).
  - `MISSING_TESTID`: **`338` (lần chạy đầu) → `16` (lần chạy cuối!)**
    - Đã sửa thật trong JSX + UI map: **`+2`** container click được:
      - [PinnedMessagesBar.tsx](file:///d:/HKDN/Quizgen%20AI/src/components/qgroup/PinnedMessagesBar.tsx#L46-L59): thêm `role="button"`, `data-testid="qgroup-pinned-jump-btn"`.
      - [TextbookPickerModal.tsx](file:///d:/HKDN/Quizgen%20AI/src/components/qgroup/TextbookPickerModal.tsx#L472-L490): thêm `role="button"`, `data-testid="qgroup-textbook-card-item"` (dùng lại `data-doc-id={tb.id}` sẵn có).
    - Còn lại **`16`** phần tử không mang `data-testid` (toàn bộ là avatar/tên người gửi hoặc thanh sóng âm thanh bên trong `ChatMessageRow` / `ChatHeader` / `Sidebar` / `AudioMessagePlayer`, không phải nút nghiệp vụ bị sót; không tuyên bố "0 sót toàn bộ").
- **Kiểm tra thuộc tính định danh động (3/3 ĐẠT):**
  - `qgroup_channel_items` (`[data-group-id]`): `found=1, ok=true`
  - `qgroup_dm_items` (`[data-group-id]`, `[data-partner-email]`): `found=1, ok=true`
  - `qgroup_textbook_cards` (`[data-doc-id]`): `found=50, ok=true`

---

## Phần C — Các lỗi thật phát hiện & sửa tận gốc (RED → GREEN)

1. **Lỗi Backend (`services/document-service/src/routers/qgroups.py:567-568`) — `isStudyChannel = True` mặc định:**
   - **Kết luận:** **LỖI THẬT.** Khi tạo phòng không phải DM (`id` không bắt đầu bằng `qg-`/`sgrp-`) và bỏ trống `isStudyChannel`, backend gán mặc định `isStudyChannel = True`, làm `ChannelSidebar` ẩn phòng khỏi `KÊNH CHUYÊN MÔN`.
   - **Sửa gốc:** đổi thành `str(item_copy.get("id") or "").strip().lower().startswith("sgrp-")`.
   - **RED → GREEN:** [test_quanta_dot5_qgroup_fixes.py](file:///d:/HKDN/Quizgen%20AI/tests/backend/test_quanta_dot5_qgroup_fixes.py) (`1 FAIL → 2/2 OK`); `test_qgroup_persistence_and_join.py` (`4/4 OK`). Đã rebuild `quizgen-document-service`.

2. **Lỗi UX thật (`src/components/copilot/useDraggableFab.ts` + `AIChatCopilot.tsx`) — Nút nổi Quanta AI đè nút Gửi Q-Group:**
   - **Phát hiện bởi Playwright:** Ở viewport `1440×900`, `copilot-fab-open-btn` mặc định ở `bottom: 24px; right: 16px` chặn thẳng click vào `qgroup-composer-send-btn` và `qgroup-composer-cancel-recording-btn`.
   - **Sửa gốc:** thêm `getDefaultFabStyle(currentScreen)` nâng nút nổi lên `bottom: 132px` khi ở màn hình `qgroup` (chưa kéo vị trí).
   - **RED → GREEN:** [quantaDot5FabOverlap.test.ts](file:///d:/HKDN/Quizgen%20AI/tests/frontend/quantaDot5FabOverlap.test.ts) (`FAIL → PASS`).

3. **Phát hiện UX cần theo dõi (chưa sửa trong Đợt 5):** Toast thông báo ở `fixed top-5 right-5 z-50` có thể tạm che nút `qgroup-header-huddle-btn` / menu header bên phải ngay sau thao tác lỗi (vd `TransferOwnerModal` khi nhóm chỉ có 1 thành viên).

---

## Phần D — Kết quả Runner, Cổng kiểm & Mục chưa kiểm chứng

- **Playwright Runner ([capability_report.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/capability_report.json), 0 Gemini, 1 lần chạy duy nhất):**
  - `10/10` suite **PASS** (`qgroup_modals_and_huddle` có `huddle=True`, `confirm=False` do toast chồng lấn đã nêu trung thực ở trên).
  - `verifiedElements`: **`202 PASS, 0 FAIL`**.
  - `cleanupOk: true` (0 dòng `__CAP_PW_*` còn lại trong `social.*` và `student.*`), `pageErrors: []`, `http500s: []`.
  - *(Lưu ý kỹ thuật nhỏ: sau khi runner hoàn tất, mình sửa thêm lỗi TypeScript trùng thuộc tính `data-doc-id` & tên trường `size`/`totalPages` trong `TextbookPickerModal.tsx:472-490` — `tsc` đã kiểm lại xanh ngay bên dưới.)*
- **Cổng kiểm cuối:**
  - `python -m py_compile`: **0 lỗi**
  - `npm run check:capability`: **exit 0** (`unclassified: 0`, `declared: 206`, `verified: 202`, `exceptions: 109`, `unverified: 1003`)
  - `npm run check:ui-map`: **PASSED** (`141` zones, `2111` phần tử, `0` lỗi)
  - `npx tsc --noEmit`: **exit 0** (0 lỗi)
  - `npm test`: **20/20 file, 133/133 tests PASSED**
  - `tests/contracts`: **29/29 OK**
  - `tests/backend`: `test_quanta_dot5_qgroup_fixes.py` (**2/2 OK**), `test_qgroup_persistence_and_join.py` (**4/4 OK**), `test_quanta_dot4_runner_bugs.py` (**2/2 OK**), `test_quanta_dot3_*.py` (**7/7 OK**)
  - Rebuild Docker: `quizgen-document-service` và `quizgen-ai-service` đã build & restart thành công.
- **Mục CHƯA kiểm chứng:** 109 ngoại lệ Q-Group liệt kê ở Phần A1 (sẽ chỉ đóng khi anh duyệt hoặc dựng thêm môi trường 2 tài khoản + seed attempt SEB), và `1003` phần tử thuộc Đợt 6–8. Không tuyên bố "không sót nút nào".

**Dừng sau Đợt 5 — chờ anh duyệt danh sách ngoại lệ (109 mục), bảng ranh giới `admin`/`student` và báo cáo này trước khi sang Đợt 6.**
