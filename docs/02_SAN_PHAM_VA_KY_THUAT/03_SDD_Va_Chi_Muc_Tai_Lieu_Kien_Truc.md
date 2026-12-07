# SDD & Chỉ Mục Tài Liệu Kiến Trúc Hệ Thống — QuizGen AI

> **Mục đích:** Cung cấp bức tranh kiến trúc tổng thể hợp nhất của QuizGen AI và làm **bảng chỉ mục trỏ về toàn bộ các file đặc tả chi tiết đang được giữ nguyên tại thư mục gốc** (nhằm bảo toàn tương thích 100% cho các script kiểm định tự động như `[SCRUM-90]` và `[SCRUM-94]`).

---

## 1. Sơ đồ Kiến trúc Hạ tầng & Luồng Dữ liệu (Production Architecture)

```mermaid
flowchart TB
    USR["Giảng viên / Admin (Browser)"] -->|HTTPS| CFP["Cloudflare Pages<br>(React Vite Static Bundle)"]
    USR -->|HTTPS / WSS| CFT["Cloudflare Zero Trust Tunnel<br>(cloudflared --profile tunnel)"]

    subgraph VM["Azure VM — Docker Compose (127.0.0.1:8000 / Internal Network quizgen-network)"]
        CFT --> GW["api-gateway (:8000)<br>Reverse Proxy · Rate Limit · Huddle WS"]

        GW --> AUTH["auth-service (:8001)"]
        GW --> DOC["document-service (:8002)"]
        GW --> RAG["rag-service (:8003)"]
        GW --> AI["ai-service (:8004)"]
        GW --> EXAM["exam-service (:8005)"]
        GW --> ADM["admin-service (:8006)"]
        GW --> PAY["payment-service (:8007)"]
        GW --> SUP["support-service (:8008)"]

        AUTH & DOC & RAG & AI & EXAM & ADM & PAY & SUP --> PG[("PostgreSQL 16-alpine (:5433)<br>Multi-schema DB + 16 Migrations")]
        GW & AUTH & DOC & AI & ADM --> RD[("Redis 7-alpine (:6379)<br>Cache · Rate Limit · PubSub")]
        RAG --> CH[("ChromaDB Volume<br>/app/data/chroma")]
    end

    AI -.->|API Key Rotation| GEM["Google Gemini 2.5 Flash"]
    AUTH & PAY -.->|SMTP TLS 587| GMAIL["Gmail SMTP"]
    PAY -.->|VietQR / Webhook| PAYOS["PayOS / MB Bank"]
    USR -.->|WebRTC Media| LK["LiveKit Cloud"]
```

---

## 2. Cấu trúc Dữ liệu Multi-Schema & Quy trình Migration PostgreSQL 16

Hệ thống sử dụng một cụm **PostgreSQL 16** duy nhất nhưng cô lập theo schema riêng (`auth`, `documents`, `rag`, `ai`, `exams`, `payments`, `admin`, `support`, `public`) thông qua `shared/db_compat.py` (tương thích kép với SQLite khi chạy unit test cục bộ).

| Thứ tự init (`/docker-entrypoint-initdb.d/`) | File nguồn trong `database/migrations/` | Nội dung chính |
| :---: | :--- | :--- |
| `00` | `database/init.sql` | Khởi tạo các schemas nền & extensions |
| `01` – `07` | `01_auth_service.sql` … `07_exam_audit_and_distribution_indexes.sql` | Bảng lõi của Auth, Document, RAG, AI, Exam + index audit/Bloom |
| `08` – `10` | `08_[SCRUM-58]_...`, `09_[SCRUM-62]_...`, `10_[SCRUM-84]_...` | Audit câu hỏi, B-Tree indexes tổng hợp, Google OAuth & Reset OTP |
| `11` | `11_[SCRUM-90]_questions_multimodal_images_and_latex.sql` | Thêm cột `image_url`, `has_formula`, `image_caption` cho câu hỏi đa phương thức |
| `12` – `13` | `12_[SCRUM-105]_support_service.sql`, `12_[SCRUM-94]_views_and_cascade_cleanup_triggers.sql` | Hệ thống Support Tickets/FAQ + Views (`auth.v_user_activity_summary`, `exams.v_bloom_distribution_stats`) & Cascade Cleanup Triggers |
| `14` – `16` | `13_payment_service.sql`, `14_admin_service.sql`, `15_social_and_parity_columns.sql` | Thanh toán PayOS/Webhook Idempotency, Admin Configs/RBAC, Q-Group/Forum parity |
| `17` | `database/seeds/01_seed_academic_data.sql` | Dữ liệu học thuật khởi tạo |

> **Giải thích cơ chế script `[SCRUM-90]` & `[SCRUM-94]`:** Hai script Python `scripts/[SCRUM-90]_test_db_multimodal_questions.py` và `scripts/[SCRUM-94]_test_db_views_and_stress.py` thực hiện **6 kịch bản kiểm tra tích hợp (docs-as-code)**: ngoài kiểm tra file `.sql`, SQLAlchemy ORM, `docker-compose.yml` và chạy thử SQLite in-memory / 50 luồng đồng thời, hai script này **đọc trực tiếp `DATABASE_SPECIFICATION.md` ở thư mục gốc** để xác nhận từ điển dữ liệu đã được cập nhật khớp với code. Vì vậy toàn bộ file `*_SPECIFICATION.md` gốc được **giữ nguyên vị trí tại thư mục gốc** và lập chỉ mục dưới đây.

---

## 3. Chỉ Mục Tra Cứu Nhanh Các Tài Liệu Đặc Tả Tại Thư Mục Gốc

| Chủ đề cần xem | Tên tài liệu gốc (Click mở trực tiếp) | Nội dung chi tiết bên trong |
| :--- | :--- | :--- |
| **Stack & Thư viện** | [`TECH_STACK.md`](../../TECH_STACK.md) | Chi tiết phiên bản React, FastAPI, Docker, Python/Node libraries |
| **Kiến trúc CSDL Tổng quan** | [`DATABASE_ARCHITECTURE_SPECIFICATION.md`](../../DATABASE_ARCHITECTURE_SPECIFICATION.md) | Phân tách schema giữa các microservices, luồng đồng bộ |
| **Từ điển Dữ liệu & Master DDL** | [`DATABASE_SPECIFICATION.md`](../../DATABASE_SPECIFICATION.md) | Bảng, cột, khóa ngoại, index, Views & Triggers (`v2.7`, `[SCRUM-90]`, `[SCRUM-94]`) |
| **Frontend & Các màn hình** | [`FRONTEND_ARCHITECTURE_AND_SCREENS.md`](../../FRONTEND_ARCHITECTURE_AND_SCREENS.md) | Cấu trúc thư mục `src/`, các luồng màn hình Giảng viên & Admin |
| **Phân quyền UI & Vai trò** | [`RBAC_UI_ROLE_SPECIFICATION.md`](../../RBAC_UI_ROLE_SPECIFICATION.md) | Quy định quyền `lecturer`, `head_of_department`, `admin` |
| **Hướng dẫn Tích hợp Backend** | [`BACKEND_INTEGRATION_GUIDE.md`](../../BACKEND_INTEGRATION_GUIDE.md) | Quy ước gọi REST/Gateway giữa Client và các services |
| **Đặc tả Document Service** | [`DOCUMENT_SERVICE_SPECIFICATION.md`](../../DOCUMENT_SERVICE_SPECIFICATION.md) | Upload, OCR, Chunking, Q-Group & Forum APIs |
| **Đặc tả RAG Service** | [`RAG_SERVICE_SPECIFICATION.md`](../../RAG_SERVICE_SPECIFICATION.md) | ChromaDB Indexing, Embedding & Semantic Retrieval |
| **Đặc tả Exam Service** | [`EXAM_SERVICE_SPECIFICATION.md`](../../EXAM_SERVICE_SPECIFICATION.md) | Ngân hàng câu hỏi, Fisher-Yates, Word/OMR/QTI 2.1 |
| **Đặc tả Payment Service** | [`PAYMENT_SERVICE_SPECIFICATION.md`](../../PAYMENT_SERVICE_SPECIFICATION.md) | Gói cước, VietQR/PayOS, Webhook Idempotency *(giá thương mại tham chiếu bản mới tại PRD)* |
| **Đặc tả Support Service** | [`SUPPORT_SERVICE_SPECIFICATION.md`](../../SUPPORT_SERVICE_SPECIFICATION.md) | Tickets, Đính kèm, FAQ, AI Auto-Suggest & CSAT |
| **SRS bản nền v2.8** | [`TAI_LIEU_DAC_TA_YEU_CAU_PHAN_MEM_SRS.md`](../../TAI_LIEU_DAC_TA_YEU_CAU_PHAN_MEM_SRS.md) | Bản đặc tả lịch sử `v2.8` (được nâng cấp lên [`SRS v3.0`](./02_SRS_v3.0_Dac_Ta_Yeu_Cau_Phan_Mem.md)) |
| **Quy ước Làm việc Nhóm** | [`TEAM_WORKING_CONVENTION.md`](../../TEAM_WORKING_CONVENTION.md) & [`AGENTS.md`](../../AGENTS.md) | Quy tắc commit `[SCRUM-xx]`, Git hygiene, Quanta UI Address Map |
