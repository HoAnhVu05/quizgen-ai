# Kế Hoạch Go-To-Market (GTM) & Beta Pilot — QuizGen AI

> **Phạm vi:** Lộ trình đưa QuizGen AI từ buổi **thuyết trình lớp học & chạy thử Pilot (`≤ 50` giảng viên/sinh viên)** lên mô hình tăng trưởng tự nhiên cho giảng viên đại học Việt Nam.

---

## 1. Chiến lược 3 Chặng Ra mắt (Phased Rollout)

| Chặng | Tên giai đoạn | Quy mô mục tiêu | Trọng tâm hoạt động | Điều kiện qua chặng (Gate) |
| :---: | :--- | :---: | :--- | :--- |
| **Chặng 1** | **Class Demo & Internal QA** *(Hiện tại)* | `6 – 50` người (thầy cô + sinh viên lớp HKDN) | Quét sạch lỗi trên 1.295 nút UI + 100 câu Quanta; demo live upload PDF → đối soát RAG → xuất OMR/Word + Huddle LiveKit | Pass ≥ 95% checklist; 0 lỗi Critical (`1 - Khẩn cấp`) |
| **Chặng 2** | **Closed Faculty Pilot (Beta có kiểm soát)** | `50 – 200` giảng viên & 1–2 Bộ môn thí điểm (UTH) | Cấp miễn phí hoặc giá test tượng trưng; thu feedback thực tế khi soạn đề thi giữa kỳ/cuối kỳ; đo CSAT & tốc độ OCR/AI | ≥ 70% giảng viên pilot xuất ít nhất 1 đề thi hoàn chỉnh; Uptime ≥ 99% |
| **Chặng 3** | **Public Commercial Launch** | `500 – 10.000+` giảng viên cá nhân & đa trường ĐH | Admin bấm **1-click chuyển sang `Production Pricing`** (`79k/tháng`, `590k/năm`, `4.99M/năm`), mở cổng PayOS tự động hoàn toàn & thông báo `online.gov.vn` | Hoàn tất checklist Pháp lý (Trục B4) & Paid API/VM |

---

## 2. Kịch bản Thuyết trình & Chạy thử trong Lớp (≤ 50 người)

Để tránh nghẽn đồng loạt Free Tier Gemini API hoặc Gmail SMTP khi cả lớp 40–50 người truy cập cùng lúc:
1. **Chuẩn bị trước giờ G (T-30 phút):**
   - Đánh thức Azure VM (ngoài khung sleep `21:00–07:00 GMT+7`), kiểm tra `https://api-quizgenai.hoanhvu.id.vn/health` và 11 container Docker đều `Up/healthy`.
   - Chuẩn bị sẵn `3–5` file giáo trình PDF/DOCX gọn (`5–15` trang/file, dung lượng `< 5MB`) chia sẻ trên **Thư viện Giáo trình Mở** để người tham dự có thể sinh câu hỏi ngay mà không cần chờ upload OCR 50 trang cùng lúc.
   - Dự phòng tối thiểu **3–5 API keys Gemini** trong biến `GEMINI_API_KEYS` để cơ chế xoay vòng key tự động gánh tải khi nhiều bạn bấm Sinh câu hỏi AI cùng lúc.
2. **Luồng trải nghiệm khuyến nghị cho người dự (15 phút):**
   - Đăng ký/đăng nhập (hoặc Google OAuth) → chọn 1 sách mẫu trong **Thư viện chung** → chạy **Bước 2 (Sinh 5–10 câu Bloom)** → qua **Bước 3 xem trích dẫn trang gốc (RAG Split-View)** → qua **Bước 4 xuất thử Tờ đề A4 + Phiếu OMR** → thử hỏi **Quanta AI** 1–2 câu mở nhanh màn hình hoặc xem **Q-Group**.
3. **Thu thập phản hồi:** Mọi lỗi hoặc góp ý của thầy cô/sinh viên ghi nhận qua **Trung tâm Hỗ trợ (`support-service`)** ngay trên web để demo luôn vòng đời Ticket ở **Admin Portal**.

---

## 3. Phễu Chuyển đổi Tăng trưởng (Product-Led Growth Funnel)

QuizGen AI áp dụng mô hình **Product-Led Growth (PLG)** — để sản phẩm tự chứng minh giá trị trước khi thu tiền:
1. **Thu hút (Acquisition):**
   - Giảng viên chia sẻ bài viết/mẫu đề trên **Diễn đàn Học thuật** nội bộ hoặc mời đồng nghiệp vào **Hội nhóm Q-Group** để cùng thẩm định đề thi và gọi Huddle.
   - Nội dung hướng dẫn thực chiến (*"Cách tạo đề thi A4 kèm phiếu chấm OMR từ giáo trình PDF"*, *"Xuất gói QTI 2.1 lên Canvas/Moodle"*).
2. **Kích hoạt (Activation — "Aha Moment"):**
   - Giảng viên thấy hệ thống trích dẫn **đúng số trang & đoạn văn bản gốc** ở Bước 3 (khác hẳn việc ChatGPT trả lời chung chung không kiểm chứng được).
3. **Chuyển đổi (Conversion `FREE` → `PRO`):**
   - Gói `FREE` cho thử tối đa `3` giáo trình, `50` câu/tháng (chỉ mức Bloom 1 & 2), `2` đề/tháng.
   - Khi cần **đủ 4 cấp Bloom (Vận dụng/Phân tích)** cho kỳ thi thật, đảo **tới 8 mã đề**, xuất **QTI 2.1 lên LMS trường**, hoặc hết hạn mức `50` câu → hệ thống gợi ý nâng cấp gói **`PRO_MONTH` (`79.000đ`)** hoặc **`PRO_YEAR` (`590.000đ`)** quét VietQR nâng cấp tức thì trong 10 giây.
4. **Mở rộng lên Bộ môn (Bottom-Up B2B):**
   - Khi một Bộ môn có 3–5 giảng viên đã dùng `PRO` lẻ, Trưởng Bộ môn nâng cấp lên **`ENTERPRISE` (`4.990.000đ/năm`)** để dùng chung ngân hàng câu hỏi và bật dấu **Thẩm định Trưởng Bộ môn (`HOD`)**.
