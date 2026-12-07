# Business Brief & Lean Canvas — QuizGen AI (Quality One Team / Nhóm 1)

> **Mã đề tài:** `C7` — *Sinh câu hỏi trắc nghiệm và bài tập từ giáo trình*  
> **Đơn vị thực hiện:** **Quality One Team (QOT) — Nhóm 1**  
> **Website chạy thật (Beta Pilot):** `https://quizgenai.hoanhvu.id.vn` | **API Gateway:** `https://api-quizgenai.hoanhvu.id.vn`  
> **Cập nhật:** Tháng 12/2026

---

## 1. Tóm tắt Điều hành (Executive Summary)

**QuizGen AI** là nền tảng Academic SaaS giúp giảng viên đại học và hội đồng khảo thí tạo đề thi trắc nghiệm/tự luận trực tiếp từ giáo trình gốc (`PDF`, `DOCX`), có **đối soát minh chứng trang nguồn chống AI bịa đặt (RAG Grounding)**, chuẩn hóa **4 cấp độ tư duy Bloom** (*Nhận biết, Thông hiểu, Vận dụng, Phân tích*), cộng tác chuyên môn qua **Hội nhóm Q-Group + Huddle thoại thời gian thực (LiveKit)** và xuất bản ngay **Đề thi A4 + Phiếu tô OMR + 8 mã đề đảo Fisher-Yates + gói QTI 2.1 (Canvas/Moodle)**.

Trong giai đoạn **Học kỳ Doanh nghiệp (HKDN) & Pilot lớp học (`≤ 50` giảng viên/sinh viên)**, hệ thống đã vận hành đầy đủ trên kiến trúc Microservices (`api-gateway` + `8` microservices + `PostgreSQL 16` + `Redis` + `ChromaDB` + `Cloudflare Tunnel`). Mục tiêu của tài liệu này là chốt bài toán kinh doanh, lợi thế cạnh tranh thật và cơ cấu tổ chức **Quality One Team (QOT)** để chuẩn bị chuyển đổi mượt từ bản Demo Pilot sang bản Thương mại hóa.

---

## 2. Cơ cấu Đội ngũ Sáng lập & Điều phối (Quality One Team — Nhóm 1)

| STT | Thành viên | MSSV / CCCD | Vai trò sản phẩm & Kỹ thuật | Liên hệ |
| :---: | :--- | :---: | :--- | :--- |
| **1** | **Hồ Anh Vũ** *(Leader)* | `060205013608` | Product Owner, Fullstack Lead, DevOps/Azure VM, AI/Quanta Architect & Đầu mối CSKH | `vuha3608@ut.edu.vn` · `0364591363` |
| **2** | **Nguyễn Văn Tân** | `060205012615` | Backend & Admin Portal Lead (Admin Analytics, RBAC, Payment VietQR, Support Sync) | `nguyentann0804@gmail.com` · `0945870308` |
| **3** | **Nguyễn Đức Cường** | `054205001431` | Database Architecture (PostgreSQL 16 Views/Triggers/Stress Test), QA Admin Nội dung & Quanta 100-Prompt Benchmark | `cuongnd1431@ut.edu.vn` · `0935323913` |
| **4** | **Huỳnh Hồ Hiệu Hiệu** | `058305002228` | QA Lead Luồng Khảo thí Giảng viên (Login, Giáo trình Bước 1 → Xuất đề OMR/QTI Bước 4, Studio Vẽ Sơ đồ) | `hieuhieu22112005@gmail.com` · `0389673532` |
| **5** | **Bích Đàng Bảo Hân** | `060305003000` | QA Lead Luồng Cộng tác & Thanh toán (Header, Q-Group Huddle, Diễn đàn, VietQR, Hỗ trợ, Quanta UI) | `hanbich1506@gmail.com` · `0364562487` |
| **6** | **Ngô Phạm Công Đức** | `052205015692` | QA Lead Mảng Admin Vận hành & Bảo mật 2FA (2FA, Pipeline 9 Service, Doanh thu, Users/RBAC) | `ducngo.180305@gmail.com` · `0326264736` |

---

## 3. Hai Tệp Khách hàng Mục tiêu (Customer Segments)

### 3.1. Phân khúc 1 — Giảng viên cá nhân (B2C / Prosumer)
- **Chân dung:** Giảng viên Đại học / Cao đẳng / Trung tâm luyện thi tự soạn đề kiểm tra giữa kỳ, cuối kỳ, ngân hàng câu hỏi theo từng chương giáo trình PDF.
- **Nỗi đau (Pain):**
  - Mất 4–8 tiếng/lần để đọc lại giáo trình 300 trang, gõ câu hỏi, chia tỷ lệ Bloom và căn chỉnh đề Word 4 mã không lỗi định dạng.
  - Dùng ChatGPT/Gemini phổ thông dễ bị **"ảo giác" (bịa kiến thức ngoài giáo trình)**, sai công thức LaTeX, không có tính năng đảo mã đề chuẩn xác hay xuất OMR/QTI.
- **Khả năng chi trả:** Tự bỏ tiền túi nên cần mức giá **bình dân** (ngang chi phí công cụ làm việc hằng tháng cho giảng viên: `79.000đ/tháng` hoặc `590.000đ/năm`).

### 3.2. Phân khúc 2 — Khoa, Bộ môn & Trung tâm Khảo thí (B2B Enterprise)
- **Chân dung:** Trưởng Bộ môn (`HOD`), Ban Chủ nhiệm Khoa cần chuẩn hóa ngân hàng câu hỏi dùng chung cho 10–50 giảng viên cùng giảng dạy 1 môn học.
- **Nỗi đau (Pain):**
  - Thiếu công cụ duyệt chất lượng câu hỏi tập trung (*Thẩm định Trưởng bộ môn*), thiếu ma trận kiểm tra độ phủ Bloom toàn học phần, khó phối hợp chỉnh sửa giữa các giảng viên cùng môn.
  - Yêu cầu bảo mật nội bộ, hợp đồng, hóa đơn và chuyển giao đào tạo.
- **Khả năng chi trả:** Ngân sách Bộ môn/Khoa (`4.990.000đ/năm` trở lên tùy quy mô).

---

## 4. Phân tích Đối thủ & Lợi thế Cạnh tranh Độc nhất (USP)

| Tiêu chí | ChatGPT / Gemini thuần | Quizizz / Kahoot | **QuizGen AI (QOT)** |
| :--- | :---: | :---: | :---: |
| **Bám sát giáo trình gốc & Trích trang minh chứng (RAG Split-View)** | Kém (dễ bịa ngoài sách) | Không tự tạo từ PDF dài chuẩn học thuật | **Mạnh — ChromaDB Top-K + Đối soát 2 màn hình Bước 3** |
| **Ma trận Đề thi Đa phần & 4 cấp Bloom** | Phải tự nhắc bằng prompt thủ công | Chỉ phân loại mức độ cơ bản | **Blueprint Builder + Phân tích độ phủ Bloom tự động** |
| **Công thức Toán/Lý/Hóa & Sơ đồ kỹ thuật** | Chỉ trả text thô, hay vỡ khi paste Word | Không có Studio vẽ mạch/phân tử | **LaTeX Toolbar + PDF Snipper + Studio (Desmos/GeoGebra/Circuit/MolView)** |
| **Xuất đề thi chuyên nghiệp (Word, A4 OMR, QTI 2.1 LMS, 8 mã đề)** | Không | Thiên về gamification trong lớp | **Xuất 1-click Word, A4 + Phiếu tô OMR, QTI 2.1 Canvas/Moodle** |
| **Cộng tác học thuật & Thẩm định Trưởng bộ môn (HOD)** | Không | Chia sẻ link đơn lẻ | **Q-Group chat + LiveKit Huddle thoại + Dấu duyệt HOD** |
| **Trợ lý AI điều khiển thao tác (Quanta Copilot)** | Chat chữ thụ động | Không | **1.099+ phần tử UI định danh chính xác (`quantaUIAddressMap`)** |
| **Chi phí cho giảng viên Việt Nam** | ~520.000đ/tháng (ChatGPT Plus) | ~$10–$20/tháng (~255k–510k) | **Miễn phí khởi đầu · PRO 79.000đ/tháng (590k/năm)** |

---

## 5. Lean Canvas — Bảng Tổng hợp Mô hình Kinh doanh

| 1. Vấn đề (Problem) | 4. Giải pháp (Solution) | 3. Giá trị Độc nhất (UVP) | 9. Lợi thế Khó sao chép (Unfair Advantage) | 2. Phân khúc Khách hàng |
| :--- | :--- | :--- | :--- | :--- |
| 1. Soạn & đảo đề trắc nghiệm chuẩn Bloom tốn nhiều giờ.<br>2. AI phổ thông hay bịa nội dung ngoài giáo trình.<br>3. Khó ghép hình cắt PDF, công thức LaTeX, phiếu OMR & QTI 2.1. | Quy trình khép kín 4 bước: Upload OCR → Sinh AI theo Blueprint & Bloom → Đối soát RAG Split-View → Đóng gói 8 mã đề Word/OMR/QTI + Q-Group Huddle & Quanta AI. | **"Từ giáo trình PDF đến tờ đề A4 chuẩn khảo thí & phiếu OMR trong 3 phút — mọi câu hỏi đều có trích dẫn trang nguồn kiểm chứng."** | 1. Kiến trúc RAG đối chiếu trang gốc Bước 3 + PDF Snipper + Studio đa ngành.<br>2. Trợ lý Quanta điều khiển trực tiếp 86 vùng giao diện.<br>3. Quy trình kiểm soát chất lượng QA + CI/CD bảo mật chặt chẽ. | **Early Adopters:** Giảng viên & Trưởng bộ môn đang giảng dạy tại các trường ĐH/CĐ (khởi điểm từ mạng lưới UTH).<br>**B2B:** Khoa / Bộ môn ĐH. |
| **8. Chỉ số Đo lường (Key Metrics)** | | **5. Kênh Tiếp cận (Channels)** | | **7. Cơ cấu Chi phí (Cost Structure)** |
| - Tỷ lệ kích hoạt (Activation): ≥ 70% user mới sinh được ít nhất 1 bộ đề.<br>- Tỷ lệ chuyển đổi `FREE → PRO`: mục tiêu 5%–10%.<br>- Tỷ lệ giữ chân học kỳ sau.<br>- CSAT hỗ trợ & tỷ lệ thành công Quanta ≥ 90%. | | - Pilot trực tiếp tại lớp học & Bộ môn trường ĐH.<br>- Diễn đàn chia sẻ học liệu ngay trong web & Q-Group đồng nghiệp.<br>- Cộng đồng giảng viên trên Zalo/Facebook & SEO bài hướng dẫn QTI/OMR. | | - **Cố định (Pilot):** `$0` tiền mặt nhờ Azure `$100` credit + `.id.vn` free 2 năm + Free Tier AI/LiveKit/SMTP/PayOS.<br>- **Biến đổi (Thương mại):** Gemini API theo token + VM Azure + LiveKit + Email Transactional *(chi tiết ở File 02)*. |

### 6. Dòng Doanh thu (Revenue Streams)
1. **Gói `PRO_MONTH` & `PRO_YEAR` (B2C Giảng viên):** Thu tự động qua **PayOS / VietQR MB Bank** (hoặc admin duyệt thủ công fallback).
2. **Gói `ENTERPRISE` (B2B Khoa / Bộ môn / Trường):** Hợp đồng năm (`4.990.000đ/năm`), mở không giới hạn đề, ngân hàng câu hỏi dùng chung và phân quyền Trưởng bộ môn.
