# Bộ Hồ Sơ Công Ty & Sản Phẩm QuizGen AI (`docs/`)

> **Đơn vị thực hiện:** **Quality One Team (QOT) — Nhóm 1** (Đề tài `C7`: *Sinh câu hỏi trắc nghiệm và bài tập từ giáo trình*)  
> **Website Production / Beta:** `https://quizgenai.hoanhvu.id.vn` · **API Gateway:** `https://api-quizgenai.hoanhvu.id.vn`  
> **Mục tiêu bộ hồ sơ:** Hợp nhất đầy đủ cả **Trục A (Sản phẩm & Kỹ thuật)**, **Tài liệu Cầu nối** và **Trục B (Chiến lược, Kinh doanh, Vận hành & Pháp lý)** theo đúng chuẩn công ty SaaS.

---

## Bản đồ Tổng quan 5 Phân khu Hồ sơ

- **Bản đồ gốc Trục A & Trục B:** [`00_BAN_DO_HO_SO_CONG_TY_VA_SAN_PHAM.md`](./00_BAN_DO_HO_SO_CONG_TY_VA_SAN_PHAM.md) ([`.pdf`](./00_BAN_DO_HO_SO_CONG_TY_VA_SAN_PHAM.pdf))

### 1. Phân khu `01_CHIEN_LUOC_VA_KINH_DOANH/` *(Trục B1 & B2)*
| STT | Tài liệu | Nội dung chính |
| :---: | :--- | :--- |
| 1 | [`01_Business_Brief_Va_Lean_Canvas.md`](./01_CHIEN_LUOC_VA_KINH_DOANH/01_Business_Brief_Va_Lean_Canvas.md) | Cơ cấu QOT (6 thành viên), chân dung 2 tệp KH (B2C Giảng viên / B2B Khoa-Bộ môn), đối chiếu đối thủ & Lean Canvas |
| 2 | [`02_Mo_Hinh_Tai_Chinh_Unit_Economics.md`](./01_CHIEN_LUOC_VA_KINH_DOANH/02_Mo_Hinh_Tai_Chinh_Unit_Economics.md) | Chi phí thực tế (Azure Credit, `.id.vn`, Gemini Free/Paid theo token), **định giá bình dân `79k/590k`**, Break-even & **Thiết kế Admin 1-Click `Beta Test ↔ Production`** |
| 3 | [`02_Mo_Hinh_Tai_Chinh_Unit_Economics.csv`](./01_CHIEN_LUOC_VA_KINH_DOANH/02_Mo_Hinh_Tai_Chinh_Unit_Economics.csv) | Bảng số liệu Unit Economics & 3 kịch bản quy mô (mở thẳng trên Google Sheets / Excel) |
| 4 | [`03_Ke_Hoach_Go_To_Market_Beta_Pilot.md`](./01_CHIEN_LUOC_VA_KINH_DOANH/03_Ke_Hoach_Go_To_Market_Beta_Pilot.md) | Kịch bản Demo lớp học `≤ 50` người, Pilot Bộ môn & phễu Product-Led Growth |
| 5 | [`04_Sales_Kit_Va_Bao_Gia_B2B_Enterprise.md`](./01_CHIEN_LUOC_VA_KINH_DOANH/04_Sales_Kit_Va_Bao_Gia_B2B_Enterprise.md) | Thư chào giải pháp, quyền lợi `ENTERPRISE` (`4.990.000đ/năm`), lộ trình triển khai 4 tuần cho Khoa/Bộ môn |

### 2. Phân khu `02_SAN_PHAM_VA_KY_THUAT/` *(Cầu nối & Trục A1, A2, A4)*
| STT | Tài liệu | Nội dung chính |
| :---: | :--- | :--- |
| 1 | [`01_PRD_Va_Ma_Tran_Goi_Cuoc.md`](./02_SAN_PHAM_VA_KY_THUAT/01_PRD_Va_Ma_Tran_Goi_Cuoc.md) | Luồng giá trị 4 bước, 3 vai trò (`lecturer`, `head_of_department`, `admin`), Ma trận quota 4 gói & Backlog ưu tiên |
| 2 | [`02_SRS_v3.0_Dac_Ta_Yeu_Cau_Phan_Mem.md`](./02_SAN_PHAM_VA_KY_THUAT/02_SRS_v3.0_Dac_Ta_Yeu_Cau_Phan_Mem.md) | Nâng cấp SRS `v2.8 → v3.0`: đủ `api-gateway` + `8` services (`8000`–`8008`), Huddle LiveKit, Quanta Copilot, 2FA & Studio |
| 3 | [`03_SDD_Va_Chi_Muc_Tai_Lieu_Kien_Truc.md`](./02_SAN_PHAM_VA_KY_THUAT/03_SDD_Va_Chi_Muc_Tai_Lieu_Kien_Truc.md) | Sơ đồ hệ thống 12 container, 16 file SQL Migration PostgreSQL 16 & **Bảng trỏ tới toàn bộ file `*_SPECIFICATION.md` tại thư mục gốc** |
| 4 | [`04_Ops_Runbook_Deploy_Backup_Rollback.md`](./02_SAN_PHAM_VA_KY_THUAT/04_Ops_Runbook_Deploy_Backup_Rollback.md) | Vận hành Azure VM + GHCR + Cloudflare Tunnel, pre-deploy `pg_dump`, off-site Telegram, auto-rollback & danh mục `.env` |

### 3. Phân khu `03_KIEM_THU_VA_CHAT_LUONG/` *(Trục A3)*
| STT | Tài liệu | Nội dung chính |
| :---: | :--- | :--- |
| 1 | [`01_KE_HOACH_MANUAL_TESTING_VA_QUANTA_BENCHMARK.md`](./03_KIEM_THU_VA_CHAT_LUONG/01_KE_HOACH_MANUAL_TESTING_VA_QUANTA_BENCHMARK.md) ([`.pdf`](./03_KIEM_THU_VA_CHAT_LUONG/01_KE_HOACH_MANUAL_TESTING_VA_QUANTA_BENCHMARK.pdf)) | Kế hoạch QA 4 Tester + 100 câu Quanta Benchmark & quy trình đồng bộ Dev |
| 2 | [`02_HUONG_DAN_KY_THUAT_DEV2_ADMIN.md`](./03_KIEM_THU_VA_CHAT_LUONG/02_HUONG_DAN_KY_THUAT_DEV2_ADMIN.md) | Hướng dẫn Dev 2 chạy Docker PostgreSQL 16 local, fix tab `7_Dev_Admin` & vượt mọi cổng CI/SonarQube |
| 3 | [`03_Bao_Cao_Kiem_Thu_UAT_Va_Bao_Mat_Mau.md`](./03_KIEM_THU_VA_CHAT_LUONG/03_Bao_Cao_Kiem_Thu_UAT_Va_Bao_Mat_Mau.md) | Tổng hợp 4 tầng QA (`1.295` mục UI + `100` câu Quanta + Vitest/Backend + `[SCRUM-90]`/`[SCRUM-94]`) & Trivy/Bandit/ZAP/SonarQube |
| 4 | [`qa_manual/google_sheets_two_way_sync.gs`](./03_KIEM_THU_VA_CHAT_LUONG/qa_manual/google_sheets_two_way_sync.gs) | Google Apps Script đồng bộ 2 chiều 9-tab + đồng bộ ảnh `CellImage` & Zoom Popup |

### 4. Phân khu `04_VAN_HANH_VA_HUONG_DAN_SU_DUNG/` *(Cầu nối & Trục B3)*
| STT | Tài liệu | Nội dung chính |
| :---: | :--- | :--- |
| 1 | [`01_User_Manual_Giang_Vien.md`](./04_VAN_HANH_VA_HUONG_DAN_SU_DUNG/01_User_Manual_Giang_Vien.md) | Cẩm nang Giảng viên từng bước: Đăng nhập → Bước 1–4 → Q-Group Huddle → Quanta AI → VietQR |
| 2 | [`02_Admin_Guide_Quan_Tri_Vien.md`](./04_VAN_HANH_VA_HUONG_DAN_SU_DUNG/02_Admin_Guide_Quan_Tri_Vien.md) | Cẩm nang Quản trị viên: 2FA, Thanh Header Admin, Users/RBAC, Duyệt VietQR, Kiểm duyệt & Tickets |
| 3 | [`03_SOP_CSKH_Support_Va_Doi_Soat_VietQR.md`](./04_VAN_HANH_VA_HUONG_DAN_SU_DUNG/03_SOP_CSKH_Support_Va_Doi_Soat_VietQR.md) | Cam kết SLA Ticket (`≤ 2h` / `4h` / `24h`), quy trình 4 bước CSKH & xử lý ngoại lệ chuyển khoản VietQR/PayOS |

### 5. Phân khu `05_PHAP_LY_VA_TUAN_THU/` *(Trục B4)*
| STT | Tài liệu | Nội dung chính |
| :---: | :--- | :--- |
| 1 | [`01_Dieu_Khoan_Su_Dung_Terms_Of_Service.md`](./05_PHAP_LY_VA_TUAN_THU/01_Dieu_Khoan_Su_Dung_Terms_Of_Service.md) | Quyền & nghĩa vụ, trách nhiệm bản quyền giáo trình & miễn trừ kiểm tra chuyên môn AI |
| 2 | [`02_Chinh_Sach_Bao_Mat_Luat_91_2025.md`](./05_PHAP_LY_VA_TUAN_THU/02_Chinh_Sach_Bao_Mat_Luat_91_2025.md) | Chính sách bảo vệ dữ liệu cá nhân theo Luật số `91/2025/QH15` |
| 3 | [`03_Chinh_Sach_Thanh_Toan_Va_Hoan_Huy.md`](./05_PHAP_LY_VA_TUAN_THU/03_Chinh_Sach_Thanh_Toan_Va_Hoan_Huy.md) | Phân biệt Beta vs Production, gia hạn, hoàn tiền 100% trong `7 ngày` (token `≤ 15%`) |
| 4 | [`04_Checklist_Thong_Bao_Bo_Cong_Thuong.md`](./05_PHAP_LY_VA_TUAN_THU/04_Checklist_Thong_Bao_Bo_Cong_Thuong.md) | Checklist 4 cổng: HKD/Pháp nhân, Hóa đơn, `online.gov.vn`, Paid Keys trước ngày Go-Live |

---

> **Lưu ý quan trọng về cấu trúc thư mục gốc:** Các tệp đặc tả kỹ thuật ban đầu như [`DATABASE_SPECIFICATION.md`](../DATABASE_SPECIFICATION.md), [`TECH_STACK.md`](../TECH_STACK.md), [`PAYMENT_SERVICE_SPECIFICATION.md`](../PAYMENT_SERVICE_SPECIFICATION.md)... vẫn được **giữ nguyên tại thư mục gốc** để không làm gián đoạn các kịch bản kiểm định tự động như `scripts/[SCRUM-90]_test_db_multimodal_questions.py` và `scripts/[SCRUM-94]_test_db_views_and_stress.py`.
