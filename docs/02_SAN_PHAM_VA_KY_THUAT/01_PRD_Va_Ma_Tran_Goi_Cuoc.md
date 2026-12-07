# PRD & Ma Trận Gói Cước Sản Phẩm — QuizGen AI

> **Vai trò tài liệu:** Cầu nối trực tiếp giữa **Kinh doanh / Vận hành** ([`01_Business_Brief_Va_Lean_Canvas.md`](../01_CHIEN_LUOC_VA_KINH_DOANH/01_Business_Brief_Va_Lean_Canvas.md)) và **Kỹ thuật / QA** ([`02_SRS_v3.0_Dac_Ta_Yeu_Cau_Phan_Mem.md`](./02_SRS_v3.0_Dac_Ta_Yeu_Cau_Phan_Mem.md)).  
> **Nguồn đối chiếu code:** [`services/payment-service/src/main.py`](../../services/payment-service/src/main.py#L91-L290) & [`src/App.tsx`](../../src/App.tsx).

---

## 1. Mục tiêu Sản phẩm & Luồng Giá trị Cốt lõi (Core Value Loop)

```mermaid
flowchart LR
    B1["Bước 1: Upload Giáo trình<br>(PDF/DOCX OCR + Vector RAG)"] --> B2["Bước 2: Cấu hình & Sinh AI<br>(Ma trận Blueprint + 4 mức Bloom)"]
    B2 --> B3["Bước 3: Đối soát Minh chứng<br>(Split-View trang nguồn + LaTeX/Snipper/Studio)"]
    B3 --> B4["Bước 4: Đóng gói & Xuất đề<br>(8 mã đề + Word/PDF OMR + QTI 2.1)"]
    B4 --> COL["Cộng tác Q-Group (Huddle LiveKit)<br>& Diễn đàn Học thuật + Quanta AI"]
```

---

## 2. Phân vai Người dùng (Personas & Roles)

| Vai trò trong hệ thống (`role`) | Đối tượng thực tế | Màn hình truy cập chính | Quyền hạn đặc trưng |
| :--- | :--- | :--- | :--- |
| **`lecturer`** | Giảng viên cá nhân | Dashboard + Bước 1→4 + Q-Group + Diễn đàn + Hỗ trợ + Quanta AI | Upload sách cá nhân, sinh đề trong hạn mức gói `FREE`/`PRO`, thảo luận Q-Group & Diễn đàn |
| **`head_of_department`** | Trưởng Bộ môn (`HOD`) | Toàn bộ màn hình Giảng viên + Huy hiệu/Thẩm định Bộ môn | Đóng dấu/Thu hồi thẩm định học liệu Bộ môn (`TextbookHodBadge`), chia sẻ ngân hàng câu hỏi chung |
| **`admin`** | Quản trị viên Khảo thi / Vận hành | Toàn bộ Web + **Cổng Admin (`AdminPortalScreen`)** + **2FA OTP Email** | Quản trị User, RBAC, Duyệt VietQR & Gói cước, Kiểm duyệt Diễn đàn/Q-Group/Kho sách, Xử lý Ticket, Quanta Admin |

---

## 3. Ma trận Gói cước & Hạn mức Kỹ thuật (Subscription & Quota Matrix)

> **Quan trọng:** Hệ thống phân biệt rõ **Chế độ Chạy thử Pilot (`beta_test` — đang bật trong code để QA test VietQR thật)** và **Chế độ Thương mại (`production` — áp dụng khi Admin bấm chuyển sang Thực tế)**.

| Thuộc tính kỹ thuật (`plans` table) | `FREE` (Trải nghiệm) | `PRO_MONTH` (PRO Tháng) | `PRO_YEAR` (PRO 1 Năm) | `ENTERPRISE` (Khoa / Bộ môn) |
| :--- | :---: | :---: | :---: | :---: |
| **Mã gói (`code`)** | `FREE` | `PRO_MONTH` | `PRO_YEAR` | `ENTERPRISE` |
| **Giá Chạy thử (`beta_test` trong code)** | `0 đ` | `2.000 đ` | `5.000 đ` | `4.990.000 đ` |
| **Giá Thương mại đề xuất (`production`)** | `0 đ` | **`79.000 đ / tháng`** | **`590.000 đ / năm`** *(~49,2k/th)* | **`4.990.000 đ / năm`** |
| **Thời hạn (`duration_days`)** | Vĩnh viễn (`0`) | `30` ngày | `365` ngày | `365` ngày |
| **Số giáo trình (`max_documents`)** | `3` file (`≤ 10MB`) | Không giới hạn (`999999`, `≤ 50MB`) | Không giới hạn (`999999`) | Không giới hạn dùng chung (`999999`) |
| **Câu hỏi AI/tháng (`max_questions_month`)** | `50` câu | `1.000` câu | `1.000` câu/tháng *(đề xuất `1.500`)* | Không giới hạn (`999999`) |
| **Số đề xuất/tháng (`max_exams_month`)** | `2` đề Word/PDF | Không giới hạn (`999999`) | Không giới hạn (`999999`) | Không giới hạn (`999999`) |
| **Đảo mã đề Fisher-Yates** | Tối đa `2` mã đề | Tối đa `8` mã đề | Tối đa `8` mã đề | Tối đa `8+` mã đề |
| **Cấp độ Bloom (`allow_full_bloom`)** | `false` *(chỉ Bloom 1 & 2)* | `true` *(đầy đủ 4 cấp Bloom)* | `true` *(đầy đủ 4 cấp Bloom)* | `true` *(đầy đủ 4 cấp + ma trận Khoa)* |
| **Xuất LMS QTI 2.1 (`allow_qti_export`)** | `false` | `true` | `true` | `true` |
| **Hạn mức Token AI (`token_limit`)** | `200.000` | `2.000.000` | Hiện code: `3.000.000` *(Prod đề xuất `24.000.000/năm`)* | `15.000.000` |
| **Hỗ trợ & Chính sách hoàn tiền** | Hỗ trợ Ticket tiêu chuẩn | Ưu tiên Ticket · Hoàn `7 ngày` (Prod) | Ưu tiên Ticket · Hoàn `7 ngày` (Prod) | Hợp đồng, VAT & đào tạo trực tiếp |

---

## 4. Lộ trình Tính năng Kế tiếp (Product Backlog Roadmap)

| Mức độ | Hạng mục tính năng | Lý do nghiệp vụ | Phụ thuộc kỹ thuật |
| :---: | :--- | :--- | :--- |
| **P0** | **Hoàn tất Đợt UAT 1.395 mục & Quanta 100 câu** | Đảm bảo 0 lỗi Critical trước buổi thuyết trình HKDN & Pilot | Google Sheet QA + Dev 1 / Dev 2 |
| **P1** | **Nút 1-Click `Chế độ Chạy thử ↔ Thực tế` trong Admin** | Chuyển mượt từ giá test `2k/5k` sang giá bán thật `79k/590k` không cần sửa code/restart | `admin.admin_configs` + `payment-service` |
| **P1** | **Gắn Link Pháp lý & Banner Beta trên UI** | Tuân thủ Luật 91/2025/QH15 & minh bạch trạng thái test trước khi mở thu tiền | `LoginScreen.tsx`, `PricingPlansModal.tsx`, `Footer` |
| **P2** | **Tách hàng đợi OCR/AI bất đồng bộ & Paid Gemini Key** | Tránh nghẽn Free Tier RPM khi vượt `50` user đồng thời | `ai-service` Redis Queue + Paid API Key |
