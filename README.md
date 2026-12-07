# QuizGen AI — Academic SaaS Platform (Microservices Architecture)

> **Đơn vị phát triển:** **Quality One Team (QOT) — Nhóm 1** (Đề tài `C7`: *Sinh câu hỏi trắc nghiệm và bài tập từ giáo trình*)  
> **Website Production / Beta:** `https://quizgenai.hoanhvu.id.vn` · **API Gateway:** `https://api-quizgenai.hoanhvu.id.vn`  
> **Toàn bộ Bộ Hồ sơ Công ty & Sản phẩm (Kinh doanh, Kỹ thuật, QA, Vận hành & Pháp lý):** Xem tại **[`docs/README.md`](./docs/README.md)**.

Hệ thống Web App (SaaS) chuyên sâu hỗ trợ Giảng viên Đại học & Hội đồng Khảo thí tự động hóa quy trình soạn đề thi từ giáo trình gốc (`PDF`/`DOCX`), ứng dụng **LLM (`Gemini 2.5 Flash`) + RAG (`ChromaDB`)** đối soát trích dẫn trang nguồn, chuẩn hóa **4 cấp độ tư duy Bloom**, cộng tác qua **Q-Group + Huddle LiveKit**, trợ lý ảo **Quanta AI Copilot** và thanh toán **PayOS / VietQR**.

---

## 🏛️ Sơ đồ Kiến trúc Tổng thể (12 Container Docker Compose)

```text
           [ Client Web (React 18 + Vite + Tailwind — Cloudflare Pages) ]
                                        │
                          HTTPS / WSS (Cloudflare Tunnel)
                                        ▼
                       [ API Gateway — Port 8000 (FastAPI) ]
                        CORS · Rate Limit · Huddle WS/Signaling
          ┌─────────┬──────────┬──────────┬──────────┬──────────┬──────────┬──────────┐
          ▼         ▼          ▼          ▼          ▼          ▼          ▼          ▼
      Auth Svc   Doc Svc    RAG Svc    AI Svc    Exam Svc   Admin Svc  Payment   Support
      (:8001)    (:8002)    (:8003)    (:8004)   (:8005)    (:8006)    (:8007)   (:8008)
          └─────────┴──────────┴──────────┴──────────┴──────────┴──────────┴──────────┘
                                        │
             ┌──────────────────────────┼──────────────────────────┐
             ▼                          ▼                          ▼
     [ PostgreSQL 16 ]            [ Redis 7 ]              [ ChromaDB Volume ]
   Multi-schema (:5433)      Cache · Rate Limit          Vector Embeddings (RAG)
```

---

## 📦 Danh mục Toàn bộ Services & Cổng

| Dịch vụ | Cổng | Công nghệ chính | Nhiệm vụ cốt lõi |
| :--- | :---: | :--- | :--- |
| **`client-web`** | `3000` | React 18, Vite, Tailwind, KaTeX | Dashboard, Bước 1–4 (Upload, Sinh AI, Split-View RAG, Studio Vẽ Sơ đồ/Snipper, Xuất đề OMR/QTI), Q-Group, Diễn đàn, Quanta Copilot & Cổng Admin |
| **`api-gateway`** | `8000` | FastAPI, HTTPX, WebSockets | Single Entrypoint, Reverse Proxy (`/api/v1/*`), Rate Limit, Huddle Signaling |
| **`auth-service`** | `8001` | FastAPI, JWT, Bcrypt, SMTP | Tài khoản Giảng viên/HOD/Admin, Google OAuth 2.0, Quên mật khẩu & 2FA OTP Email |
| **`document-service`** | `8002` | PyPDF, Python-docx | Upload & OCR giáo trình, Chunking, Thư viện Mở, Thẩm định HOD, Diễn đàn & Q-Group |
| **`rag-service`** | `8003` | ChromaDB, Embeddings | Lưu Vector DB, truy hồi Top-K minh chứng kèm số trang gốc |
| **`ai-service`** | `8004` | Gemini 2.5 Flash, Streaming | Sinh câu hỏi đa phần & 4 mức Bloom, xoay vòng `GEMINI_API_KEYS`, Quanta Copilot & Quota Token |
| **`exam-service`** | `8005` | Python-docx, ReportLab, QTI 2.1 | Ngân hàng câu hỏi đa phương thức, đảo 8 mã đề Fisher-Yates, xuất Word/A4 PDF+OMR/QTI XML |
| **`admin-service`** | `8006` | FastAPI, Analytics Views | Quản trị User, RBAC, Giám sát Pipeline & 9 Service, Kiểm duyệt, Audit Log, Quanta Admin |
| **`payment-service`** | `8007` | PayOS SDK, VietQR MB Bank | Gói `FREE`/`PRO`/`ENTERPRISE`, VietQR, Webhook Idempotency, VAT & Email Hóa đơn |
| **`support-service`** | `8008` | FastAPI, CSAT, AI Suggest | Phiếu hỗ trợ kỹ thuật, Đính kèm ảnh, SLA Metrics, Cẩm nang FAQ |

---

## 🚀 Hướng dẫn Khởi chạy & Kiểm chứng Nhanh

### 1. Chạy toàn bộ Backend + PostgreSQL 16 + Redis bằng Docker Compose
```bash
cp .env.example .env
docker compose up -d --build
docker compose ps
```

### 2. Chạy Giao diện Frontend (Dev Local)
```bash
npm install
npm run dev
# Truy cập: http://localhost:3000
```

### 3. Lệnh Kiểm tra Chất lượng & Tuân thủ Bắt buộc
```bash
# Kiểm tra Quanta UI Address Registry & TypeScript
npm run check:ui-map
npx tsc --noEmit

# Unit tests Frontend (Vitest) & Backend (unittest)
npm test
python -m unittest discover -s tests/backend

# Kiểm định Schema Database & Stress test ([SCRUM-90] & [SCRUM-94])
python "scripts/[SCRUM-90]_test_db_multimodal_questions.py"
python "scripts/[SCRUM-94]_test_db_views_and_stress.py"
```

---

## 📚 Tài liệu Chi tiết & Quy chuẩn Làm việc

- **Cổng Mục lục Bộ Hồ sơ (`docs/`):** [`docs/README.md`](./docs/README.md) (gồm Chiến lược & Unit Economics, PRD, SRS v3.0, SDD, Ops Runbook, UAT/Security, User/Admin Manual, SOP CSKH & Pháp lý).
- **Quy tắc Kỹ thuật & Jira/Git:** Xem [`AGENTS.md`](./AGENTS.md) và [`TEAM_WORKING_CONVENTION.md`](./TEAM_WORKING_CONVENTION.md) — mọi commit gắn mã `[SCRUM-xx]`, Pull Request nhắm nhánh `develop`, không dùng `git add .`.
