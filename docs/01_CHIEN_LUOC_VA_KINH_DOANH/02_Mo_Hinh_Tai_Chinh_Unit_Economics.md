# Mô Hình Tài Chính & Unit Economics — QuizGen AI

> **Phạm vi:** Tính toán thực tế chi phí hạ tầng, chi phí AI theo `token_limit` trong mã nguồn [`services/payment-service/src/main.py`](../../services/payment-service/src/main.py#L200-L257), đề xuất bảng giá thương mại **"Bình dân cho Giảng viên"** và thiết kế **Chế độ Chạy thử ↔ Chạy thực tế (1-click Admin Switch)** để đồng bộ giữa giai đoạn Pilot HKDN (`≤ 50` người) và Thương mại hóa quy mô lớn.

---

## 1. Bóc tách Chi phí Vận hành Thực tế (Real Infrastructure & API Cost)

### 1.1. Giai đoạn Hiện tại: Demo / Thuyết trình Lớp & Beta Pilot (`≤ 50` người dùng)

| Hạng mục | Nhà cung cấp & Gói đang dùng | Chi phí thực chi/tháng | Giới hạn kỹ thuật & Ghi chú |
| :--- | :--- | :---: | :--- |
| **Máy chủ Backend (9 container + PostgreSQL + Redis)** | **Azure for Students** (`$100` credit) + lịch sleep ban đêm `21:00–07:00 GMT+7` | **`0 đ`** *(trừ credit ~$15–$35/tháng)* | Credit đủ duy trì ~3–6 tháng chạy pilot không tốn tiền mặt |
| **Frontend Static & CDN/SSL** | Cloudflare Pages + Cloudflare Zero Trust Tunnel (`cloudflared`) | **`0 đ`** | Băng thông tĩnh & TLS miễn phí |
| **Tên miền quốc gia** | `quizgenai.hoanhvu.id.vn` (`.id.vn` hỗ trợ miễn phí 2 năm) | **`0 đ`** | Miễn phí 24 tháng đầu; từ năm 3 ~`50.000đ/năm` |
| **AI Generation & Quanta Copilot** | Google Gemini (`gemini-2.5-flash`) — **Free Tier xoay vòng nhiều API Key** (`GEMINI_API_KEYS`) | **`0 đ`** | Đủ đáp ứng ≤ 50 người dùng demo/test; có rủi ro RPM/RPD nếu dùng đồng loạt |
| **Gọi thoại Huddle (Q-Group)** | **LiveKit Cloud Free Tier** | **`0 đ`** | Có giới hạn giờ gọi / băng thông miễn phí theo tháng |
| **Email OTP & Hóa đơn VietQR** | **Gmail SMTP** (App Password) | **`0 đ`** | Giới hạn `~500 email/ngày` |
| **Cổng thanh toán VietQR** | **PayOS Open Banking** + MB Bank | **`0 đ`** | Miễn phí duy trì tài khoản; tiền vào trực tiếp ngân hàng |
| **Tổng chi phí tiền mặt (Pilot ≤ 50 người)** | | **`0 đ/tháng`** | *Vận hành trọn vẹn toàn bộ hệ thống trên hạ tầng sinh viên* |

### 1.2. Giai đoạn Thương mại Quy mô vừa (`500 – 2.000` người dùng active) & Quy mô lớn

Khi chuyển sang chạy 24/7 không sleep và vượt giới hạn Free Tier, hệ thống phát sinh **2 nhóm chi phí**:
1. **Chi phí Cố định (Fixed Cost — Dự kiến ~`3.000.000đ/tháng` cho cụm 500–2.000 user):**
   - Azure VM / VPS Production (8 vCPU / 16GB RAM hoặc 2 node tách DB): ~`1.500.000đ/tháng`.
   - LiveKit Cloud gói trả phí (~`$50/tháng` khi vượt ngưỡng gọi nhóm): ~`1.275.000đ/tháng`.
   - Dịch vụ Email Transactional chuyên dụng (Resend / Brevo / AWS SES) + Backups off-site: ~`225.000đ/tháng`.
   - Tên miền `.id.vn` (từ năm thứ 3): ~`4.200đ/tháng` (`50.000đ/năm`).
2. **Chi phí Biến đổi AI (Variable Cost theo `token_limit` khi dùng Gemini Paid Tier):**
   - Với `gemini-2.5-flash` trên hạ tầng trả phí (quy đổi USD ~`25.500đ`), prompt RAG dài ở Bước 2 & Quanta có tỷ trọng trung bình ~75% input tokens + 25% output/reasoning tokens.
   - Áp dụng **đơn giá dự phòng bảo toàn**: **`20.000đ / 1.000.000 tokens`** *(đã bao gồm biên dự phòng rủi ro khi bật reasoning và retry)*.
   - **Hệ số sử dụng thực tế (Utilization Rate):**
     - `FREE`: đa số người dùng test 20%–50% hạn mức (`200k` tokens) → chi phí trung bình ~`1.600đ/tháng`, tối đa trần ~`4.000đ/tháng`.
     - `PRO_MONTH`: hạn mức `2.000.000` tokens/tháng, thực tế trung bình giảng viên dùng ~45% (`900k` tokens ≈ `18.000đ/tháng`), tối đa trần `40.000đ/tháng`.
     - `PRO_YEAR`: cần chuẩn hóa hạn mức từ `3.000.000` lên **`2.500.000 tokens/tháng`** (tức `30M tokens/năm` nếu tính cả năm, trung bình dùng ~`1.000.000` tokens/tháng ≈ `20.000đ/tháng`).
     - `ENTERPRISE`: `15.000.000 tokens/năm` (hoặc cấp theo cụm `1.25M/tháng` dùng chung) → tối đa trần `300.000đ/năm` nếu tổng năm, hoặc `3.600.000đ/năm` nếu cấp `15M/tháng` (tính theo `payment-service` hiện tại `token_limit = 15.000.000` là tổng gói 365 ngày → max `300.000đ/năm` chi phí AI).

---

## 2. Đánh giá Độ lệch Giá Hiện tại & Đề xuất Bảng Giá Thương mại Chuẩn

Hiện tại trong repository có **2 mức giá đang vênh nhau**:
- Trong code thật [`services/payment-service/src/main.py`](../../services/payment-service/src/main.py#L211-L254): `PRO_MONTH = 2.000đ`, `PRO_YEAR = 5.000đ` *(để QA/Demo dễ quét mã chuyển khoản thật)*.
- Trong tài liệu spec cũ [`PAYMENT_SERVICE_SPECIFICATION.md`](../../PAYMENT_SERVICE_SPECIFICATION.md): từng ghi nháp `199.000đ/tháng` và `990.000đ/năm`.

**Đánh giá thực tế định vị "Bình dân cho Giảng viên Việt Nam tự mua":**
- Mức `199.000đ/tháng` (~2,4 triệu/năm) là **hơi cao** với giảng viên tự chi trả cho một công cụ soạn đề theo học kỳ.
- Mức đề xuất tối ưu chuyển đổi & vẫn có lãi an toàn ngay cả trên API trả phí là **`79.000đ/tháng`** và **`590.000đ/năm`**:

| Mã gói (`code`) | Giá Chạy thử (Beta/QA hiện tại) | Giá Thương mại Đề xuất | Hạn mức Token AI chuẩn | Chi phí AI TB/tháng (Paid Tier) | Chi phí AI Trần (100% quota) | Biên gộp TB | Biên gộp Tối thiểu (dùng full 100%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`FREE`** | `0 đ` | **`0 đ`** | `200.000` / tháng | `1.600 đ` | `4.000 đ` | `-1.600 đ` *(CAC)* | `-4.000 đ` |
| **`PRO_MONTH`** | `2.000 đ` | **`79.000 đ / tháng`** | `2.000.000` / tháng | `18.000 đ` | `40.000 đ` | **`+61.000 đ (77,2%)`** | **`+39.000 đ (49,4%)`** |
| **`PRO_YEAR`** | `5.000 đ` | **`590.000 đ / năm`** *(~49.167đ/th)* | `2.500.000` / tháng *(hoặc 30M/năm)* | `20.000 đ / th` (`240k/năm`) | `50.000 đ / th` *(nếu tính 3M cũ = 60k/năm)* | **`+350.000 đ/năm (59,3%)`** | Dương mạnh nếu kiểm soát 2,5M/tháng |
| **`ENTERPRISE`** | `4.990.000 đ / năm` | **`4.990.000 đ / năm`** *(~415.833đ/th)* | `15.000.000` / năm *(hoặc nâng gói tùy HĐ)* | `180.000 đ / năm` | `300.000 đ / năm` | **`> 90%`** | **`> 90%`** |

> **Lưu ý chuẩn hóa trường `token_limit` cho `PRO_YEAR`:** Trong code hiện tại `PRO_YEAR` đang đặt `token_limit = 3.000.000`. Khi mở bán thật, cần ghi rõ đây là hạn mức chu kỳ **tháng** (`3.000.000 tokens/tháng`, reset mỗi tháng trong 12 tháng) hay **tổng năm** để tránh người dùng hiểu nhầm hoặc xài hết trong 1 tháng. Theo Unit Economics trên, **khuyến nghị đặt `3.000.000 tokens/tháng` hoặc `24.000.000 tokens/năm`** kèm giới hạn chống spam (`max_questions_month = 1.500` câu/tháng) → ở mức dùng thực tế giảng viên (~1M tokens/tháng), vẫn có lãi gộp **`~59%`**, còn nếu chọn cấp trọn gói **`24.000.000 tokens/năm`** (`~480k` trần tuyệt đối cho cả năm, giả định dùng 60% = `288k`), gói `590.000đ/năm` **an toàn tuyệt đối, không bao giờ lỗ ngay cả khi user cày hết 100% hạn mức**.

---

## 3. Phân tích Điểm Hòa Vốn (Break-Even) & Kịch bản Quy mô

Giả định tỷ lệ người dùng trả phí hỗ trợ cho `N` tài khoản `FREE` đang hoạt động (tỷ lệ chuyển đổi bảo thủ **`5%` trả phí**, tức cứ `19` user `FREE` có `1` user trả phí — chi phí hỗ trợ `19` user `FREE` = `19 × 1.600đ ≈ 30.400đ/tháng`):

1. **Kịch bản 1 — Thuyết trình / Pilot Lớp học (`≤ 50` người):**
   - Tiền mặt cố định = `0đ` (Credit Azure + Free Tier). Chỉ cần không lạm dụng API key Free Tier thì **0đ rủi ro tài chính**.
2. **Kịch bản 2 — Thương mại Vừa (`Fixed Cost = 3.000.000đ/tháng`, VM 24/7 + LiveKit Pro + Email):**
   - Mỗi user `PRO_MONTH` (`79.000đ`) đóng góp biên sau AI là `+61.000đ` (hoặc `+30.600đ` nếu gánh thêm 19 user `FREE` dùng thử).
   - **Điểm hòa vốn (nếu chỉ tính user `PRO_MONTH` gánh thêm 19 `FREE`):** `3.000.000 / 30.600 ≈ 98` user `PRO_MONTH` (tức hệ thống ~`1.960` tổng user đăng ký), **HOẶC** chỉ cần **`10` Khoa/Bộ môn `ENTERPRISE` (`4.990.000đ/năm`) + `30` user `PRO`** là **hòa vốn và bắt đầu có lãi ròng**.
3. **Kịch bản 3 — Mở rộng Quy mô Lớn (`10.000 – 100.000+` người dùng):**
   - Khi chạm ngưỡng > 5.000 user, `payment-service` chuyển sang **PayOS Auto-Webhook 100%** (giảm tải duyệt tay), hạ tầng chuyển cụm Load Balancer + Managed PostgreSQL + Redis Cluster + LiveKit Enterprise + Paid Gemini Batch/Flash (~`25–45 triệu đ/tháng` cho 50.000 user, trong đó với `5%` trả phí = `2.500` giảng viên `PRO` thu về ~`125–197 triệu đ/tháng`).
   - Toàn bộ số liệu chi tiết 3 kịch bản được lưu kèm tại [`02_Mo_Hinh_Tai_Chinh_Unit_Economics.csv`](./02_Mo_Hinh_Tai_Chinh_Unit_Economics.csv).

---

## 4. Thiết kế Kiến trúc "Admin 1-Click Chuyển Chế độ Chạy thử ↔ Chạy Thực tế"

Để giải quyết bài toán **vừa dễ test/thuyết trình với giá vài nghìn, vừa sẵn sàng bật chế độ thương mại thật chỉ bằng 1 cú click ở Admin** mà không phải sửa code cứng trong `payment-service` và không làm rối chính sách hoàn tiền:

### 4.1. Lưu trữ Cấu hình Hai Chế độ (Dual Pricing Profiles)
Sử dụng chính bảng `admin.admin_configs` đã tồn tại trong `admin-service` & được `payment-service` đọc sẵn:
- Khóa `pricing_mode`: `"beta_test"` *(mặc định lúc QA/thuyết trình)* hoặc `"production"` *(thương mại hóa thật)*.
- Khóa `pricing_profiles`:
  ```json
  {
    "beta_test": {
      "PRO_MONTH": { "price_vnd": 2000, "token_limit": 2000000 },
      "PRO_YEAR":  { "price_vnd": 5000, "token_limit": 3000000 },
      "ENTERPRISE": { "price_vnd": 4990000, "token_limit": 15000000 }
    },
    "production": {
      "PRO_MONTH": { "price_vnd": 79000, "token_limit": 2000000 },
      "PRO_YEAR":  { "price_vnd": 590000, "token_limit": 24000000 },
      "ENTERPRISE": { "price_vnd": 4990000, "token_limit": 15000000 }
    }
  }
  ```

### 4.2. Hành vi Đồng bộ Toàn hệ thống khi Bấm Nút 1-Click ở Admin

```mermaid
flowchart LR
    A["Admin Portal → Tab Gói cước & Doanh thu"] --> B["Nút chuyển: Chế độ Chạy thử ↔ Chế độ Thực tế"]
    B --> C{"Chuyển sang Thực tế?"}
    C -- Có --> D["Kiểm tra 5 cổng sẵn sàng + Xác thực PIN Admin 6 số"]
    D --> E["Cập nhật plans.price_vnd & token_limit sang Production"]
    E --> F["Ẩn banner Beta · Đơn hàng mới đánh dấu is_test_order=false · Kích hoạt chính sách hoàn tiền 7 ngày"]
    C -- Về Chạy thử --> G["Áp giá 2.000đ / 5.000đ · Hiện banner Beta · Đơn mới gắn nhãn TEST"]
```

1. **Tách bạch sổ doanh thu (`is_test_order`):** Mọi đơn phát sinh khi `pricing_mode = "beta_test"` tự gắn cờ `is_test_order = true` để biểu đồ doanh thu thật & xuất bảng kê VAT ở Admin không bị cộng nhầm tiền test 2.000đ.
2. **Bảo toàn quyền lợi người đã mua trước đó:** Ai nâng cấp trong lúc `beta_test` vẫn dùng bình thường hết chu kỳ thử nghiệm (hoặc Admin chọn reset sau thuyết trình), không bị trừ thêm tiền khi bật `production`.
3. **Minh bạch pháp lý & giao diện (`PricingPlansModal.tsx`):** Khi `pricing_mode = "beta_test"`, modal Bảng giá tự hiển thị nhãn *"Chế độ Thử nghiệm Pilot (Giá tượng trưng kiểm thử VietQR)"*; khi bật `production`, tự động hiển thị giá thương mại và link *"Chính sách thanh toán & hoàn tiền trong 7 ngày"*.

> *(Ghi chú triển khai: Thiết kế này sẽ được đưa vào backlog lập trình sau khi hoàn tất đợt kiểm thử QA hiện tại; trong lúc QA đang chạy, code [`services/payment-service/src/main.py`](../../services/payment-service/src/main.py) vẫn giữ nguyên giá `2.000đ / 5.000đ` để Tester 2 kiểm thử VietQR).*
