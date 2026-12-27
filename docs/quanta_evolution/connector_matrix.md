# Ma trận Đầu nối Toàn bộ 23 Công cụ Quanta v3 (Tự sinh từ code)

> File này được tự sinh bởi `tests/contracts/test_connector_matrix.py` từ `WRITE_TOOL_NAMES`, `READ_TOOL_NAMES` / `V3_TOOLS` (không viết cứng danh sách).

- **Tổng công cụ phủ:** `23/23` (`14` ghi + `9` đọc)
- **Tổng số ô:** `134` (`14 × 7 = 98` ghi + `9 × 4 = 36` đọc)
- **Đạt (`✔`):** `132` (`96` ghi + `36` đọc)
- **Ngoại lệ có giải trình:** `2`
- **Thiếu (`✖`):** `0`

## 1. Bảng ma trận 14 Công cụ Ghi × 7 Đầu nối

| Công cụ | Domain & Role | CapabilitySpec | Confirm Gate (A) | Hostile Args (B) | Error Catalog (AST) | Narrator | FE Cmd & Ledger |
|---|---|---|---|---|---|---|---|
| `account.manage` | ✔ | ✔ | ✔ (1 enum) | ✔ (5/15) | ✔ (33 mã) | ✔ (5 action) | ✔ (account.manage) |
| `doc.manage` | ✔ | ✔ | ✔ (3 enum) | ✔ (48/48) | ✔ (30 mã) | ✔ (16 action) | ✔ (doc.manage) |
| `exam.export` | ✔ | ✔ | ✔ (0 enum) | ✔ (3/3) | ✔ (31 mã) | ✔ (1 action) | ✔ (exam.export) |
| `exam.generate` | ✔ | Ngoại lệ (chỉ sinh nháp) | ✔ (0 enum) | ✔ (4/6) | ✔ (31 mã) | ✔ (2 action) | ✔ (exam.generate) |
| `exam.reviewAction` | ✔ | ✔ | ✔ (3 enum) | ✔ (30/30) | ✔ (31 mã) | ✔ (10 action) | ✔ (exam.review) |
| `forum.managePost` | ✔ | ✔ | ✔ (2 enum) | ✔ (26/27) | ✔ (52 mã) | ✔ (9 action) | ✔ (forum.managePost) |
| `payment.manage` | ✔ | ✔ | ✔ (0 enum) | ✔ (6/9) | ✔ (33 mã) | ✔ (3 action) | ✔ (payment.manage) |
| `qgroup.chatManage` | ✔ | ✔ | ✔ (3 enum) | ✔ (33/33) | ✔ (52 mã) | ✔ (11 action) | ✔ (qgroup.chatManage) |
| `qgroup.friend` | ✔ | ✔ | ✔ (2 enum) | ✔ (10/12) | ✔ (52 mã) | ✔ (4 action) | ✔ (qgroup.friend) |
| `qgroup.group` | ✔ | ✔ | ✔ (4 enum) | ✔ (30/33) | ✔ (52 mã) | ✔ (11 action) | ✔ (qgroup.group) |
| `qgroup.sendMessage` | ✔ | ✔ | ✔ (0 enum) | ✔ (3/3) | ✔ (52 mã) | ✔ (4 action) | ✔ (qgroup.sendMessage) |
| `studyGroup.manage` | ✔ | ✔ | ✔ (13 enum) | ✔ (70/75) | ✔ (34 mã) | ✔ (25 action) | ✔ (studyGroup.manage) |
| `support.prepareTicket` | ✔ | ✔ | ✔ (2 enum) | ✔ (12/18) | ✔ (26 mã) | ✔ (6 action) | ✔ (support.ticket) |
| `ui.openView` | ✔ | ✔ | ✔ (0 enum) | ✔ (4/6) | ✔ (26 mã) | ✔ (10 action) | Ngoại lệ (ui.openView) |

## 2. Bảng ma trận 9 Công cụ Đọc × 4 Đầu nối

| Công cụ | Domain & Role | CapabilitySpec (`readOnly` & `none`) | Error Catalog (AST) | Service Outage Honesty |
|---|---|---|---|---|
| `billing.read` | ✔ | ✔ (readOnly) | ✔ (33 mã) | ✔ (SERVICE_UNAVAILABLE) |
| `doc.list` | ✔ | ✔ (readOnly) | ✔ (30 mã) | ✔ (SERVICE_UNAVAILABLE) |
| `doc.readPages` | ✔ | ✔ (readOnly) | ✔ (30 mã) | ✔ (SERVICE_UNAVAILABLE) |
| `doc.searchRag` | ✔ | ✔ (readOnly) | ✔ (30 mã) | ✔ (SERVICE_UNAVAILABLE) |
| `exam.list` | ✔ | ✔ (readOnly) | ✔ (31 mã) | ✔ (SERVICE_UNAVAILABLE) |
| `forum.listPosts` | ✔ | ✔ (readOnly) | ✔ (52 mã) | ✔ (SERVICE_UNAVAILABLE) |
| `qgroup.findContacts` | ✔ | ✔ (readOnly) | ✔ (52 mã) | ✔ (SERVICE_UNAVAILABLE) |
| `studyGroup.list` | ✔ | ✔ (readOnly) | ✔ (34 mã) | ✔ (SERVICE_UNAVAILABLE) |
| `web.search` | ✔ | ✔ (readOnly) | ✔ (26 mã) | ✔ (SERVICE_UNAVAILABLE) |

## 3. Danh sách ngoại lệ kỹ thuật chính đáng

| Công cụ | Đầu nối | Lý do |
|---|---|---|
| `exam.generate` | `capability_spec` | Ngoại lệ Lớp A (`WRITE_TOOL_NO_CONFIRM_EXCEPTIONS`): chỉ sinh câu hỏi nháp vào không gian duyệt Bước 3, không xóa/ghi đè đề đã lưu và không tạo đơn thanh toán. |
| `ui.openView` | `fe_and_ledger` | Lệnh điều hướng/tương tác UI thuần túy; có trong `cmd_map`, `ALL_QUANTA_COMMANDS`, `registerUiCommands` và có cơ chế riêng thay vì route ghi dữ liệu backend trong `ATOMIC_ROUTE_TO_TOOL_ACTIONS` hay nút `aiCallable=false`. |

## 4. Phân rã độ phủ đầu vào xấu (Lớp B) theo từng công cụ ghi

| Công cụ | Số action | Covered | Skipped | Lý do skip |
|---|---:|---:|---:|---|
| `account.manage` | 5 | 5 | 10 | `no_entity_id_param`: 5, `no_name_lookup_in_tool`: 5 |
| `doc.manage` | 16 | 48 | 0 | — |
| `exam.export` | 1 | 3 | 0 | — |
| `exam.generate` | 2 | 4 | 2 | `generates_draft_only`: 2 |
| `exam.reviewAction` | 10 | 30 | 0 | — |
| `forum.managePost` | 9 | 26 | 1 | `action_does_not_resolve_entity_name`: 1 |
| `payment.manage` | 3 | 6 | 3 | `no_name_lookup_in_tool`: 3 |
| `qgroup.chatManage` | 11 | 33 | 0 | — |
| `qgroup.friend` | 4 | 10 | 2 | `action_does_not_resolve_entity_name`: 2 |
| `qgroup.group` | 11 | 30 | 3 | `action_does_not_resolve_entity_name`: 3 |
| `qgroup.sendMessage` | 1 | 3 | 0 | — |
| `studyGroup.manage` | 25 | 70 | 5 | `action_does_not_resolve_entity_name`: 5 |
| `support.prepareTicket` | 6 | 12 | 6 | `no_name_lookup_in_tool`: 6 |
| `ui.openView` | 2 | 4 | 2 | `no_name_lookup_in_tool`: 2 |
