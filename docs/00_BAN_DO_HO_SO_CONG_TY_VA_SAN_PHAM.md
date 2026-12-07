# Bản Đồ Hồ Sơ Công Ty & Sản Phẩm QuizGen AI (Trục A & Trục B)

> Tài liệu tham chiếu tổng thể: Xuất phát từ **các mảng công việc thật của một công ty sản phẩm số (SaaS)** để xác định đúng bộ tài liệu cần tạo, ai viết, ai đọc và lộ trình làm trong tương lai.

---

## 1. Sơ đồ Tổng thể: Công ty làm việc gì → Sinh ra tài liệu đó

```mermaid
flowchart TD
    ROOT["CÔNG TY SẢN PHẨM SỐ QUIZGEN AI"]

    ROOT --> TRUCA["TRỤC A: LÀM RA SẢN PHẨM (Product & Tech)"]
    ROOT --> BRIDGE["TÀI LIỆU CẦU NỐI (Product <-> Business)"]
    ROOT --> TRUCB["TRỤC B: MANG ĐI KINH DOANH (Business, GTM, Ops & Legal)"]

    subgraph A["TRỤC A - Đội PM, UI/UX, Dev, QA, DevOps"]
        A1["1. Định nghĩa sản phẩm & nghiệp vụ"] --> A1D["PRD / SRS (Đặc tả yêu cầu)"]
        A2["2. Thiết kế giao diện & kiến trúc"] --> A2D["UI/UX Figma + SDD + ERD + API Docs"]
        A3["3. Kiểm thử chất lượng & bảo mật"] --> A3D["Test Plan + Test Cases + UAT + Security Report"]
        A4["4. Triển khai & vận hành hệ thống"] --> A4D["Deployment Guide + Ops Runbook + Backup/Rollback"]
    end

    subgraph M["CẦU NỐI - Giao thoa 2 Trục"]
        M1["PRD (Bài toán kinh doanh -> Danh sách tính năng)"]
        M2["Ma trận gói cước (Giá & quyền lợi -> Quota code)"]
        M3["User Manual & Admin Guide (Product viết -> CSKH/Marketing dùng)"]
    end

    subgraph B["TRỤC B - Founder, Tài chính, Marketing, Sales, CSKH, Pháp chế"]
        B1["1. Chiến lược & Tài chính (Nghĩ trước khi đốt tiền)"] --> B1D["Lean Canvas + Phân tích đối thủ + Financial Model Excel + Pitch Deck"]
        B2["2. Tiếp thị & Bán hàng (Kéo khách & chốt đơn)"] --> B2D["Go-To-Market / Marketing Plan + Sales Kit B2B & Báo giá"]
        B3["3. Vận hành khách hàng (Giữ khách ở lại)"] --> B3D["SOP CSKH + Quy trình duyệt đơn VietQR & xử lý Ticket"]
        B4["4. Pháp lý & Tuân thủ (Lá chắn an toàn)"] --> B4D["ToS + Privacy Policy (Luật 91/2025) + Hoàn hủy + Bộ Công Thương"]
    end

    TRUCA --> A1
    TRUCA --> A2
    TRUCA --> A3
    TRUCA --> A4

    BRIDGE --> M1
    BRIDGE --> M2
    BRIDGE --> M3

    TRUCB --> B1
    TRUCB --> B2
    TRUCB --> B3
    TRUCB --> B4
```

---

## 2. Lộ trình triển khai theo thời gian (Từ Ý tưởng → Thương mại hóa)

```mermaid
flowchart LR
    P1["Giai đoạn 1: Định hình & Tính tiền (Trục B1)"] --> P2["Giai đoạn 2: Xây dựng & Kiểm thử (Trục A)"]
    P2 --> P3["Giai đoạn 3: Cầu nối & Pháp lý (Bridge + Trục B4)"]
    P3 --> P4["Giai đoạn 4: Ra mắt, Bán hàng & Vận hành (Trục B2 + B3)"]

    P1 -.-> N1["Lean Canvas / Đối thủ / Financial Model & Giá gói"]
    P2 -.-> N2["SRS / SDD / ERD / Test & Security / Ops Runbook"]
    P3 -.-> N3["User Manual / Admin Guide / ToS / Privacy Policy"]
    P4 -.-> N4["Go-To-Market / Sales Kit B2B / SOP CSKH & VietQR"]
```

---

## 3. Chi tiết Trục A — Mảng Sản phẩm & Kỹ thuật

*Mục tiêu: Tạo ra sản phẩm chạy thật, ổn định, bảo mật, bàn giao/bảo trì được khi đổi người.*

| Bộ phận / Việc thật | Tài liệu sinh ra | Hiện trạng QuizGen AI trong repo | Việc cần làm tiếp |
| :--- | :--- | :--- | :--- |
| **PM / BA:** Chốt tính năng, luồng nghiệp vụ, nút bấm, điều kiện | **PRD & SRS** (theo chuẩn ISO/IEC/IEEE 29148) | Đã có `TAI_LIEU_DAC_TA_YEU_CAU_PHAN_MEM_SRS.md` (`v2.8`, 18/11/2026) | Cập nhật lên `v3.0`: bổ sung `support-service` (cổng 8008), Q-Group Huddle (LiveKit), Quanta Copilot & UI Map, đồng bộ giá gói cước |
| **UI/UX & Tech Lead:** Vẽ giao diện, kiến trúc hệ thống, CSDL, API | **UI/UX Design + SDD + ERD + API Docs** (chuẩn IEEE 1016) | Đã có `TECH_STACK.md`, `DATABASE_ARCHITECTURE_SPECIFICATION.md`, `DATABASE_SPECIFICATION.md`, `FRONTEND_ARCHITECTURE_AND_SCREENS.md`, `RBAC_UI_ROLE_SPECIFICATION.md`, `BACKEND_INTEGRATION_GUIDE.md`, 5 file `*_SERVICE_SPECIFICATION.md`, `README.md` | Gom vào 1 thư mục `docs/`, cập nhật `README.md` và SDD phản ánh đủ `api-gateway` + 8 services; API dùng OpenAPI `/docs` của FastAPI |
| **QA / Tester:** Kiểm thử chức năng, hiệu năng, bảo mật trước khi phát hành | **Test Plan, Test Cases, UAT & Security Report** (chuẩn ISO/IEC/IEEE 29119-3) | Đã có `tests/frontend/*.test.ts`, `tests/backend/test_db_compat.py`, các file `scripts/test_*.py` và CI security (`.github/workflows/security-quality.yml`) | Viết 1 file tổng hợp ma trận Test Cases + biên bản UAT nghiệm thu + kết quả `Trivy / Bandit / npm audit / OWASP ZAP / SonarQube` |
| **DevOps / SRE:** Đưa web lên server, backup dữ liệu, xử lý sập | **Deployment Guide & Ops Runbook** | Đã có `.github/workflows/deploy.yml`, `deploy/azure/deploy_vm.sh`, `setup-vm.sh` | Viết 1 file `Ops_Runbook.md` tóm tắt cách deploy `ghcr.io`, backup PostgreSQL gửi Telegram, rollback khi lỗi healthcheck và danh sách `.env` |

---

## 4. Nhóm Tài liệu Cầu nối (Giao thoa giữa Trục A & Trục B)

| Tài liệu | Bên tạo (Nguồn) | Bên dùng (Đích) | Ý nghĩa với QuizGen AI |
| :--- | :--- | :--- | :--- |
| **1. PRD (Tài liệu yêu cầu sản phẩm)** | Kinh doanh + PM | Designer + Dev + QA | Dịch nhu cầu giảng viên/trường học thành tính năng ưu tiên (MVP → Pro → Enterprise) |
| **2. Ma trận Gói cước & Hạn mức** | Kinh doanh + Pháp lý | Backend (`payment-service`) + Sales | Chốt giá & giới hạn dung lượng/câu hỏi/token giữa `FREE`, `PRO_MONTH`, `PRO_YEAR`, `ENTERPRISE` |
| **3. User Manual & Admin Guide** | Product / QA | Marketing + Sales + CSKH + Khách hàng | Hướng dẫn giảng viên (upload giáo trình → sinh đề → đối soát RAG → xuất Word/OMR/QTI) và Admin (duyệt VietQR, xử lý ticket) |

---

## 5. Chi tiết Trục B — Mảng Mang sản phẩm đi Kinh doanh

*Mục tiêu: Đảm bảo sản phẩm có người dùng, thu được tiền, có lãi và vận hành đúng pháp luật.*

### Cụm B1: Chiến lược & Tài chính *(Nghĩ trước khi đốt tiền)*
1. **Business Model / Lean Canvas + Phân tích đối thủ:**
   * Chốt 2 tệp khách hàng: **Giảng viên cá nhân (B2C/Prosumer)** và **Khoa/Bộ môn/Trường ĐH (B2B)**.
   * Đối chiếu USP với **ChatGPT/Gemini thuần** (chống ảo giác nhờ RAG trích trang giáo trình, đúng ma trận Bloom, xuất sẵn Word/OMR/QTI 2.1) và **Quizizz/Kahoot** (tập trung tạo đề khảo thí học thuật chuyên sâu).
2. **Financial Model & Unit Economics (File Excel):**
   * Tính chi phí cố định/tháng (Azure VM chạy 9 container + DB, domain, dịch vụ LiveKit/Email).
   * Tính chi phí biến đổi/user dựa trên `token_limit` thực tế (`FREE`: 200k tokens, `PRO_MONTH`: 2M, `PRO_YEAR`: 3M, `ENTERPRISE`: 15M).
   * Giải quyết độ lệch giá hiện tại (code `services/payment-service/src/main.py` đang để giá test `2.000đ / 5.000đ`, trong khi `PAYMENT_SERVICE_SPECIFICATION.md` ghi `199.000đ / 990.000đ`) và tính **điểm hòa vốn (Break-even)**.
3. **Pitch Deck (Tùy chọn):** Chỉ lập khi tham gia cuộc thi khởi nghiệp hoặc gọi vốn đầu tư.

### Cụm B2: Tiếp thị & Bán hàng *(Kéo khách & Chốt đơn)*
4. **Go-To-Market (GTM) & Marketing Plan:**
   * Chiến lược ra mắt thực tế cho EdTech: Pilot miễn phí tại Khoa/Bộ môn trường mình → thu hút user qua gói `FREE` → chuyển đổi lên `PRO` khi cần xuất QTI 2.1 / đủ 4 cấp Bloom / nhiều mã đề.
5. **Sales Kit & Proposal B2B:**
   * Slide giới thiệu + Bảng báo giá + Quy trình triển khai cho gói `ENTERPRISE` (4.990.000đ/năm hoặc tùy chỉnh theo quy mô Khoa/Trường, hợp đồng & hóa đơn).

### Cụm B3: Vận hành khách hàng *(Giữ khách & Xử lý hằng ngày)*
6. **SOP CSKH & Vận hành thanh toán:**
   * Quy trình xử lý ticket từ `support-service` (SLA phản hồi, phân loại lỗi kỹ thuật vs lỗi thanh toán).
   * Quy trình đối soát VietQR/PayOS khi webhook chậm hoặc khách chuyển sai nội dung `QUIZGEN <MÃ_ĐƠN>`.

### Cụm B4: Pháp lý & Tuân thủ *(Lá chắn bảo vệ công ty)*
7. **Điều khoản sử dụng (Terms of Service):** Quy định rõ trách nhiệm rà soát đề thi AI của giảng viên và trách nhiệm bản quyền đối với file giáo trình người dùng tự tải lên.
8. **Chính sách bảo mật dữ liệu cá nhân (Privacy Policy):** Tuân thủ **Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15** (có hiệu lực từ `01/01/2026`) và các quy định hướng dẫn liên quan.
9. **Chính sách thanh toán, gia hạn & hoàn hủy gói cước.**
10. **Thủ tục nhà nước khi thương mại hóa chính thức:** Giấy phép kinh doanh/hộ kinh doanh, hóa đơn và **Thông báo website TMĐT bán hàng** với Bộ Công Thương (`online.gov.vn` theo Nghị định 52/2013/NĐ-CP & 85/2021/NĐ-CP) trước khi mở cổng thu tiền công khai.

---

## 6. Checklist ưu tiên theo 3 Mốc tương lai

- [ ] **Mốc 1 — Hoàn thiện & Bảo vệ HKDN (Làm ngay):**
  - Gom và đồng bộ toàn bộ file Trục A (`SRS v3.0`, `SDD`, `README`, `Test & Security Report`, `Ops Runbook`) vào thư mục `docs/`.
  - Viết `Business Brief` + bảng tính `Unit Economics` giải thích cơ sở định giá gói `Free / Pro / Enterprise`.
  - Viết bản `User Manual & Admin Guide` ngắn gọn có ảnh chụp màn hình thật.
- [ ] **Mốc 2 — Chạy thử nghiệm thực tế (Beta / Pilot với giảng viên thật):**
  - Viết `Go-To-Market` bản pilot + `SOP CSKH` xử lý ticket & VietQR.
  - Gắn `Terms of Service` & `Privacy Policy` lên footer web.
- [ ] **Mốc 3 — Thương mại hóa chính thức (Go-live thu tiền thật):**
  - Chốt giá thương mại thay cho giá test `2.000đ / 5.000đ` trong `payment-service`.
  - Hoàn thiện `Sales Kit B2B` cho gói `ENTERPRISE`, `Chính sách hoàn hủy`, và làm thủ tục `online.gov.vn` + pháp nhân/hóa đơn.
