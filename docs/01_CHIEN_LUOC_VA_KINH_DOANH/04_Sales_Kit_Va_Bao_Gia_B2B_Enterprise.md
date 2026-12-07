# Sales Kit & Proposal B2B — Gói Khoa & Bộ Môn (`ENTERPRISE`)

> **Đối tượng sử dụng:** Ban Chủ nhiệm Khoa, Trưởng Bộ môn (`Head of Department — HOD`), Trung tâm Khảo thí & Đảm bảo chất lượng Trường Đại học / Cao đẳng.  
> **Đầu mối tư vấn & Demo B2B:** Hồ Anh Vũ (Leader Quality One Team) · SĐT `0364591363` · Email `vuha3608@ut.edu.vn`.

---

## 1. Thư Ngỏ Chào Giải pháp (1-Minute Pitch cho Trưởng Bộ môn)

> **Vấn đề các Bộ môn đang gặp:** Mỗi học kỳ giảng viên phải tự soạn lại đề thi từ đầu, ngân hàng câu hỏi phân tán trên file Word cá nhân, khó kiểm soát tỷ lệ chuẩn đầu ra theo thang Bloom và rất vất vả khi cần trộn nhiều mã đề hoặc chấm phiếu OMR / nhập lên LMS Moodle-Canvas.
>
> **Giải pháp QuizGen AI Enterprise:** Trang bị cho toàn Bộ môn một **Ngân hàng Câu hỏi & Giáo trình Dùng chung**, nơi AI hỗ trợ sinh câu hỏi **có trích dẫn trang giáo trình gốc để phản biện**, **Trưởng Bộ môn đóng dấu thẩm định trực tiếp**, kiểm soát **Ma trận độ phủ Bloom** toàn học phần và xuất bản hàng loạt **Word / PDF A4 + OMR / QTI 2.1** — với chi phí chỉ **`4.990.000đ/năm`** cho cả Bộ môn (~`415.000đ/tháng`).

---

## 2. Gói `ENTERPRISE` Bao Gồm Những Gì? (Khớp Mã Nguồn Hệ Thống)

| Quyền lợi trong code (`payment-service` & `admin-service`) | Giá trị thực tế cho Khoa / Bộ môn |
| :--- | :--- |
| **Ngân hàng Giáo trình & Câu hỏi không giới hạn** | Lưu tập trung giáo trình PDF/DOCX (`max_documents = 999999`), không giới hạn số câu hỏi & số đề thi xuất ra hàng tháng (`max_questions_month`, `max_exams_month = 999999`) |
| **Phân quyền Trưởng Bộ môn (`head_of_department`)** | Hiển thị huy hiệu & nút **Thẩm định / Thu hồi thẩm định Bộ môn** trên từng giáo trình/ngân hàng câu hỏi chia sẻ |
| **Đầy đủ 4 cấp tư duy Bloom & Ma trận Đề** | Báo cáo độ phủ câu hỏi theo chương mục & 4 mức *Nhận biết → Thông hiểu → Vận dụng → Phân tích*, hỗ trợ cấu hình **Blueprint đa phần** (trắc nghiệm + tự luận + điền khuyết + đúng/sai) |
| **Xuất chuẩn Khảo thí & LMS đa định dạng** | Xuất **QTI 2.1 & XML** (Canvas/Moodle), trộn tối đa **8 mã đề Fisher-Yates**, xuất **Tờ đề A4 + Phiếu tô trắc nghiệm OMR** |
| **Cộng tác Bộ môn trên Q-Group & Huddle thoại** | Phòng thảo luận chuyên môn riêng của Bộ môn, gửi kèm giáo trình/bộ đề ngay trong khung chat & gọi thoại Huddle LiveKit |
| **Hạn mức AI tập trung (`15.000.000` tokens)** | Đủ phục vụ biên soạn ngân hàng đề cho cả năm học; hỗ trợ ký hợp đồng, xuất chứng từ và đào tạo sử dụng trực tiếp |

---

## 3. Lộ trình Triển khai 4 Tuần cho Một Khoa / Bộ môn

| Giai đoạn | Thời gian | Hoạt động cụ thể | Kết quả bàn giao |
| :--- | :---: | :--- | :--- |
| **Tuần 1 — Khởi tạo & Nhập tài khoản** | Ngày 1–3 | Admin import hàng loạt danh sách giảng viên của Bộ môn qua file Excel (`AdminImportUsersModal`), gán quyền `head_of_department` cho Trưởng Bộ môn và `ENTERPRISE` cho cả nhóm | 100% giảng viên có tài khoản & quyền dùng chung |
| **Tuần 2 — Số hóa Giáo trình & Đào tạo 60 phút** | Ngày 4–10 | Tập huấn trực tuyến/trực tiếp 60 phút; đưa bộ giáo trình chuẩn của các học phần lên Thư viện Bộ môn để vector hóa RAG | Đủ bộ tài liệu nguồn cho các môn trọng điểm |
| **Tuần 3 — Thẩm định Chéo & Soạn Ngân hàng Đề** | Ngày 11–21 | Giảng viên sinh câu hỏi + đối soát trang gốc Bước 3; Trưởng Bộ môn rà soát độ phủ Bloom & đóng dấu thẩm định; kiểm thử xuất QTI/OMR | Hoàn thành ngân hàng câu hỏi thử nghiệm đầu tiên |
| **Tuần 4 — Nghiệm thu & Vận hành Chính thức** | Ngày 22–28 | Tổng hợp số liệu qua Admin Dashboard, chốt biên bản nghiệm thu, bàn giao kênh hỗ trợ ưu tiên SLA ≤ 2–4 giờ | Vận hành ổn định xuyên suốt các kỳ thi học kỳ |

---

## 4. Chính sách Báo giá & Hợp đồng B2B

1. **Gói Khoa / Bộ môn Tiêu chuẩn (`ENTERPRISE`):** **`4.990.000đ / năm`** (trọn gói 365 ngày, thanh toán chuyển khoản theo hợp đồng hoặc VietQR có xuất chứng từ).
2. **Chính sách Dùng thử Trước khi Ký (`Pilot 14 ngày`):** Bộ môn được cấp tài khoản dùng thử thực tế **14 ngày** cho tối đa `5–10` giảng viên với 1 học phần mẫu trước khi quyết định ký hợp đồng năm.
3. **Tùy biến Mở rộng Quy mô Trường (Custom Enterprise):** Khi quy mô vượt quá 1 Khoa hoặc cần thêm `token_limit` AI lớn hơn (`30M – 100M tokens/năm`) / tên miền riêng / SLA riêng, hai bên chốt phụ lục hợp đồng theo mức tiêu thụ thực tế.
4. **Thông tin liên hệ đặt lịch Demo 20 phút:**
   - **Người phụ trách:** Hồ Anh Vũ *(Leader Quality One Team)*
   - **Điện thoại / Zalo:** `0364591363`
   - **Email:** `vuha3608@ut.edu.vn`
