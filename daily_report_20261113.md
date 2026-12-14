# BÁO CÁO TIẾN ĐỘ CÔNG VIỆC HẰNG NGÀY

**Họ và tên:** Nguyễn Văn Tân  
**Mã số sinh viên (MSSV):** 060205012615  
**Ngày thực hiện:** 13/11/2026  
**Dự án:** QuizGen AI  
**Phạm vi phụ trách:** Document Service, RAG Service và Admin UI  
**Nhánh làm việc (Git Branch):** feature/upload-from-nguyentann-20261030  

---

## I. CÔNG VIỆC ĐÃ HOÀN THÀNH

Trong ngày 13/11/2026, công việc được tập trung vào đúng ba phạm vi: duy trì các chức năng xử lý tài liệu của **Document Service**, kiểm tra khả năng truy xuất và đa dạng hóa ngữ cảnh của **RAG Service**, đồng thời hoàn thiện trải nghiệm quản trị trong **Admin UI**. Không phát sinh thêm ảnh minh chứng mới; báo cáo sử dụng các hình ảnh thực tế đã có trong workspace.

### 1. Document Service - Chuẩn hóa dữ liệu đầu vào cho RAG

- Duy trì bộ lọc loại bỏ running header/footer lặp lại và số trang biệt lập trước khi tạo chunks.
- Duy trì khả năng bóc tách bảng DOCX thành Markdown Table, xử lý ô gộp, ngắt dòng trong ô và ký tự `|` để không làm hỏng cấu trúc bảng.
- Duy trì API tra cứu chunks theo khoảng trang, chương và từ khóa, có phân trang và thông tin `charCount`.
- Các cải tiến giúp nội dung học thuật được đưa vào vector database sạch hơn, hạn chế nhiễu khi truy xuất ngữ cảnh.

### 2. RAG Service - Truy xuất đa dạng và mở rộng ngữ cảnh

- Duy trì thuật toán MMR Diversity Re-ranking trong `apply_mmr_rerank`, kết hợp độ liên quan truy vấn với mức phạt trùng lặp Jaccard Token Set, hệ số λ = 0.75.
- Duy trì tham số `expand_context` của endpoint `/query-context` để lấy thêm các chunk lân cận trong cùng trang/chương.
- Duy trì endpoint `/quotas` để theo dõi số vector và token thực tế, phân loại trạng thái `optimal`, `warning` và `critical`.
- Kết quả kiểm chuẩn trước đó ghi nhận độ trễ truy vấn RAG khoảng **39.84 ms**, đáp ứng SLA dưới 200 ms.

### 3. Admin UI - Hoàn thiện không gian quản trị

- Thay nút đỏ **“Phiên Admin Đã Xác Thực 2FA”** trên thanh trên cùng bằng nút **“Kiểm tra Sức khỏe”**.
- Nút mới chuyển trực tiếp đến tab giám sát services, giúp thao tác kiểm tra sức khỏe nhanh hơn.
- Xóa mục điều hướng **“Bảo mật & Cấu hình 2FA”** khỏi sidebar; logic 2FA trong quy trình đăng nhập vẫn được giữ nguyên.
- Đổi nhãn **“Tổng quan & Chỉ số Tối cao”** thành **“Tổng quan”** và loại bỏ chữ “Tối cao” khỏi tiêu đề phân hệ quản trị.
- Loại bỏ các nhãn 2FA khỏi phần hiển thị admin, đổi tiêu đề thành **“Cổng Quản trị Hệ thống”**.
- Cố định Vite frontend chạy trên host IPv4 `127.0.0.1` để khắc phục tình trạng tiến trình Vite tồn tại nhưng trình duyệt không tải được trang.
- Khởi động và kiểm tra thành công frontend tại `http://127.0.0.1:3000/`; API Gateway cùng các service backend hoạt động trên các cổng 8000–8006.
- Chạy `npm run build` thành công sau các thay đổi giao diện.

---

## II. KHÓ KHĂN VÀ GIẢI PHÁP

### 1. Frontend không hiển thị dù tiến trình Vite vẫn tồn tại

- **Nguyên nhân:** Vite chỉ bind vào địa chỉ IPv6 `::1`, trong khi trình duyệt đang truy cập qua IPv4.
- **Giải pháp:** Cấu hình `server.host = '127.0.0.1'` trong `vite.config.ts`, khởi động lại frontend và xác nhận phản hồi HTTP 200.

### 2. Giao diện admin còn các nhãn 2FA và tên gọi không phù hợp

- **Nguyên nhân:** Sidebar và TopHeader vẫn hiển thị trạng thái 2FA, mục cấu hình 2FA và cụm từ “Tối cao”.
- **Giải pháp:** Thay nút trạng thái bằng nút kiểm tra sức khỏe, ẩn mục cấu hình 2FA khỏi điều hướng và chuẩn hóa tên gọi thành “Tổng quan”/“Quản trị hệ thống”, nhưng không xóa cơ chế bảo mật 2FA khi đăng nhập.

### 3. Kết quả RAG có thể bị lặp ngữ cảnh

- **Nguyên nhân:** Các đoạn văn lặp định nghĩa hoặc từ khóa có thể chiếm nhiều vị trí trong Top-K.
- **Giải pháp:** Sử dụng MMR kết hợp phạt trùng lặp Jaccard và mở rộng context theo chunk lân cận, bảo đảm AI nhận được ngữ cảnh đa dạng hơn.

---

## III. KIỂM TRA VÀ KẾT QUẢ

- Frontend: `http://127.0.0.1:3000/` trả về **HTTP 200**.
- API Gateway: `GET http://127.0.0.1:8000/health` trả về trạng thái **healthy**.
- Backend: các service lắng nghe trên các cổng **8000–8006**.
- Frontend build: `npm run build` **thành công**.
- Document Service và RAG Service: tiếp tục sử dụng bộ kiểm thử và kết quả kiểm chuẩn đã ghi nhận trong báo cáo trước.

---

## IV. HÌNH ẢNH MINH CHỨNG THỰC TẾ

Các hình dưới đây là ảnh đã có sẵn trong workspace, không tạo mới cho báo cáo này:

### Hình 1. Kiến trúc thực tế Document Service và RAG Service

![Kiến trúc Document và RAG](./kien_truc_backend_document_rag.png)

### Hình 2. Minh chứng kiểm thử Document Service và RAG Service

![Minh chứng kiểm thử Document và RAG](./minh_chung_kiem_thu_11112026.png)

### Hình 3. Kiến trúc tích hợp các service

![Kiến trúc tích hợp](./kien_truc_document_rag_11112026.png)

### Hình 4. Giao diện Admin Portal thực tế

![Giao diện Admin Portal](./minh_chung_kiem_thu_document_rag.png)

---

## V. TỆP VÀ THAM CHIẾU LIÊN QUAN

- [Admin UI - Sidebar](./src/components/Sidebar.tsx)
- [Admin UI - Top Header](./src/components/TopHeader.tsx)
- [Admin Portal Screen](./src/components/AdminPortalScreen.tsx)
- [Frontend App](./src/App.tsx)
- [Vite Configuration](./vite.config.ts)
- [Báo cáo ngày 12/11/2026](./daily_report_20261112.md)