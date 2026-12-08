---
trigger: always_on
description: Quy định bắt buộc gắn ID địa chỉ duy nhất cho mọi nút bấm/ô nhập trên giao diện QuizGen AI và đăng ký vào File Địa Chỉ Quanta
---

# Quanta UI Address Registry & Unique Element ID Rules

Mọi phiên làm việc AI hoặc kỹ sư khi **tạo mới hoặc chỉnh sửa giao diện tương tác** trong `src/components/` PHẢI tuân thủ tuyệt đối các quy tắc sau để Bàn tay ảo Quanta tra cứu chính xác 100%, không tìm mò theo chữ hiển thị:

1. **Bắt buộc gắn ID địa chỉ duy nhất (`data-testid`):**
   - Mọi phần tử tương tác (`<button>`, `<a>`, `<input>`, `<textarea>`, `<select>`, `[role="button"]`, hoặc thẻ `div`/`span` có `onClick`/`cursor-pointer`) khi thêm mới hoặc sửa đổi ĐỀU PHẢI có `data-testid` theo quy ước kebab-case:
     `<feature>-<zone>-<action>`
     (Ví dụ: `forum-post-like-btn`, `forum-edit-save-btn`, `qgroup-header-huddle-btn`, `profile-avatar-upload-btn`).
   - **TUYỆT ĐỐI KHÔNG đặt trùng `data-testid`** với bất kỳ ID nào đã tồn tại trong `src/config/quantaUIAddressMap.json` hoặc trong `src/components/`.
   - Có thể chạy nhanh lệnh kiểm tra & gợi ý tên không trùng:
     `node scripts/check_ui_address_map.cjs --suggest <feature> <zone> <action>`

2. **Bắt buộc gắn ID động cho danh sách dữ liệu lặp (`Dynamic Items`):**
   - Mọi thẻ đại diện cho 1 đối tượng dữ liệu sống (bạn bè, nhóm chat, bài viết diễn đàn, giáo trình, đề thi, câu hỏi) PHẢI gắn kèm thuộc tính định danh bản thể:
     - Hội nhóm / Bạn bè Q-Group: `data-group-id={group.id}` (và `data-partner-email` nếu là chat 1-1)
     - Bài viết Diễn đàn: `data-post-id={post.id}`
     - Giáo trình / Tài liệu: `data-doc-id={doc.id}`
     - Đề thi / Câu hỏi: `data-exam-id={exam.id}` / `data-question-id={q.id}`
   - Không đặt `window.confirm` / `window.alert` / `window.prompt` gốc trình duyệt cho các luồng tương tác mới; phải dùng React Modal có `data-testid` chuẩn.

3. **Bắt buộc cập nhật "File Địa Chỉ" (`src/config/quantaUIAddressMap.json`):**
   - Ngay khi thêm nút/ô nhập mới hoặc Cửa/Modal/Menu mới (`zone`), PHẢI bổ sung ngay mục tương ứng vào `src/config/quantaUIAddressMap.json`:
     - Với `zones` (nếu là màn hình/menu/modal mới): khai báo `screen`, `parentZone`, `openTriggerId`, `openCheckSelector`, `containerSelector`.
     - Với `elements`: khai báo `id` (trùng với `data-testid`), `zone`, `label` (**BẮT BUỘC viết bằng tiếng Việt tự nhiên, rõ chức năng nút/ô làm gì và đúng cách người dùng hay gọi khi chat**, tối thiểu 8 ký tự — ví dụ: `"Nút xuất đề thi PDF kèm phiếu OMR"`, `"Ô chọn mức độ ưu tiên phiếu hỗ trợ"`; **TUYỆT ĐỐI CẤM** đặt `label` máy móc như `"Thao tác <tên id>"`, `"btn"`, hoặc copy nguyên tên biến tiếng Anh), `type` (`button` | `menu_trigger` | `modal_trigger` | `input` | `textarea` | `select` | `range` | `checkbox` | `dynamic_item` | `heading`), `selector`, `file`, và `inputMode` (`replace` | `append`) nếu là ô nhập liệu.
     - **Tự động nhận diện ở Quanta:** Backend tự đọc `src/config/quantaUIAddressMap.json` theo thời gian thực (`mtime` cache). Khi bạn thêm nút/ô nhập/zone đúng quy tắc này, Quanta tự nhìn thấy ID mới và tự điều khiển được bằng `click` / `type` / `set_value` / `select_item` / `wait_for` mà KHÔNG cần sửa code Quanta.

4. **Kiểm chứng bắt buộc & Khóa cứng Git/Build:**
   - Sau khi sửa UI trong `src/components/` (gồm cả `src/components/admin/` và `AdminPortalScreen.tsx`) hoặc `src/config/quantaUIAddressMap.json`, PHẢI chạy:
     `node scripts/check_ui_address_map.cjs --strict-all` (hoặc `npm run check:ui-map`)
   - Lệnh này cũng đã được khóa cứng trong `.githooks/pre-commit` và `npm run build`: nếu thiếu `data-testid`, trùng ID, sai `zone`, hoặc chưa khai báo vào `quantaUIAddressMap.json` ở bất kỳ màn hình User hay Admin nào, Git commit & build sẽ bị **từ chối ngay**.
   - Đảm bảo **0 lỗi**, rồi mới chạy `cmd /c "npx tsc --noEmit"`.
