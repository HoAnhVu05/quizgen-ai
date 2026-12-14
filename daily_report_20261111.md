# BÁO CÁO TIẾN ĐỘ CÔNG VIỆC HẰNG NGÀY (BACKEND)

**Họ và tên:** Nguyễn Văn Tân  
**Mã số sinh viên (MSSV):** 060205012615  
**Ngày thực hiện:** 11/11/2026  
**Dự án:** QuizGen AI  
**Phạm vi phụ trách:** Backend (Document Service & RAG Service)  
**Nhánh làm việc (Git Branch):** feature/upload-from-nguyentann-20261030  
**Tác giả commit:** VanTan080405  

---

## I. CÔNG VIỆC ĐÃ HOÀN THÀNH (VIỆC ĐÃ LÀM)

Trong ngày làm việc hôm nay (11/11/2026), toàn bộ các nhiệm vụ trọng tâm được triển khai tập trung 100% vào phạm vi 2 dịch vụ Backend đảm nhiệm: **Document Service** (tối ưu hóa bóc tách văn bản, loại bỏ triệt để nhiễu running headers/footers, chuẩn hóa bảng biểu Word thành Markdown table) và **RAG Service** (cài đặt giải thuật đa dạng hóa ngữ cảnh MMR Diversity Re-ranking, mở rộng cửa sổ ngữ cảnh Context Window Expansion và thiết lập giám sát ngưỡng hạn mức token). Toàn bộ các chức năng đã được kiểm thử tự động đạt tỷ lệ thành công 100% và đẩy lên nhánh làm việc từ xa gắn liền với nhiệm vụ SCRUM-70.

### 1. Nâng cấp bộ lọc nhiễu Header/Footer & Trích xuất bảng biểu DOCX Markdown (Document Service)
- **Tự động nhận diện và loại bỏ tiêu đề chạy (Running Headers & Footers):** Xây dựng thuật toán thống kê tần suất `_filter_running_headers_footers` quét toàn bộ các trang tài liệu. Tự động phát hiện và loại bỏ các dòng tiêu đề cố định lặp lại ở đầu hoặc chân trang xuất hiện trên ≥ 40% tổng số trang (tên trường, tên khoa, tên tài liệu lặp lại), giữ lại nội dung học thuật thuần khiết.
- **Loại bỏ số trang biệt lập:** Triển khai biểu thức chính quy `PAGE_NUMBER_REGEX` nhận diện chính xác các định dạng đánh số trang phổ biến (`Trang 1 / 40`, `12`, `- 5 -`, `Page 3 of 10`...), ngăn chặn việc số trang bị phân mảnh vào các đoạn trích (chunks) gây nhiễu cho mô hình AI.
- **Trích xuất bảng biểu DOCX sang cú pháp Markdown chuẩn (`parse_docx`):** Bóc tách toàn bộ các cấu trúc bảng (`tables`) trong tệp Word, chuyển đổi chuẩn hóa thành Markdown Table (`| col1 | col2 |` kèm hàng phân cách `| --- | --- |`). Tự động xử lý ô bị gộp (`merge cells`), khử ngắt dòng bên trong cell và mã hóa an toàn ký tự gạch đứng (`|` thành `&#124;`) để không làm vỡ layout giao diện người dùng.
- **Mở rộng API thanh tra và tìm kiếm Chunks (`GET /documents/{id}/chunks`):** Bổ sung đầy đủ các bộ lọc nâng cao cho phép truy vấn chính xác danh sách đoạn trích theo dải trang (`page_start`, `page_end`), lọc theo chương học phần (`chapter` - tìm kiếm mờ ILIKE), tìm kiếm toàn văn theo từ khóa (`keyword`), kèm phân trang chuẩn (`limit`, `offset`) và đếm số lượng ký tự `charCount`.

### 2. Thuật toán MMR Diversity Re-ranking, Mở rộng ngữ cảnh và Giám sát Quota (RAG Service)
- **Cài đặt giải thuật Maximal Marginal Relevance (MMR) Diversity Re-ranking:**
  - Nhằm giải quyết hiện tượng các đoạn trích có nội dung lặp từ, lặp định nghĩa chiếm trọn danh sách Top-K, thuật toán MMR được tích hợp vào hàm `apply_mmr_rerank` với công thức:
    `MMR = argmax [ λ · Sim₁(c_i, Q) - (1 - λ) · max Sim₂(c_i, c_j) ]`
  - Hệ số tương đồng Sim₁ đo lường độ liên quan ngữ nghĩa với truy vấn, trong khi Sim₂ đo lường mức độ trùng lặp từ vựng thông qua hệ số Jaccard Token Set giữa ứng viên và các chunk đã chọn (λ = 0.75).
  - Giúp đa dạng hóa tối đa phạm vi tri thức được nạp cho AI, nâng cao chất lượng câu hỏi trắc nghiệm sinh ra.
- **Cơ chế mở rộng cửa sổ ngữ cảnh (Context Window Expansion):** Bổ sung tham số `expand_context` trong endpoint `/query-context`. Khi kích hoạt, hệ thống tự động dò tìm các đoạn trích lân cận trong cùng trang/tài liệu để tạo trường ngữ cảnh mở rộng `expandedText` (`[Đoạn trước]... [Hiện tại]... [Đoạn sau]...`), giúp mô hình ngôn ngữ nắm bắt trọn vẹn mạch văn của bài học.
- **Giám sát hạn mức tài nguyên thực tế và cảnh báo ngưỡng (Zero Mock):**
  - Nâng cấp endpoint `GET /quotas` tra cứu lượng token và số lượng vector thực tế đã tiêu thụ từ CSDL PostgreSQL/SQLite (100% dữ liệu thực).
  - Bổ sung đánh giá trạng thái hạn ngạch tài nguyên: `optimal` (< 80%), `warning` (≥ 80%), `critical` (≥ 100%) kèm thông điệp cảnh báo rõ ràng để quản trị viên kịp thời theo dõi dung lượng lưu trữ.
- **Đạt chuẩn SLA độ trễ phản hồi:** Thời gian xử lý truy vấn vector kết hợp MMR và mở rộng ngữ cảnh đo đạc thực tế chỉ mất **33.57 ms**, đáp ứng xuất sắc cam kết SLA dưới 200 ms.

### 3. Xây dựng và thực thi bộ kịch bản kiểm thử tự động cho SCRUM-70
- Xây dựng bộ kịch bản kiểm thử tự động độc lập `scripts/test_document_rag_scrum70.py` bao phủ toàn diện 5 kịch bản kiểm định chất lượng:
  - **TC-01:** Kiểm tra bộ lọc Header/Footer lặp lại và số trang biệt lập trên nhiều trang tài liệu -> **ĐẠT** (0.14 ms).
  - **TC-02:** Kiểm tra trích xuất bảng biểu từ DOCX sang cú pháp Markdown chuẩn -> **ĐẠT** (0.28 ms).
  - **TC-03:** Kiểm tra logic bộ lọc Chunks preview & Search (page range, chapter, keyword) -> **ĐẠT** (0.19 ms).
  - **TC-04:** Kiểm tra thuật toán MMR Diversity Re-ranking ngăn chặn đoạn văn trùng lặp -> **ĐẠT** (1.12 ms).
  - **TC-05:** Kiểm tra Context Window Expansion và kiểm chuẩn SLA độ trễ < 200ms -> **ĐẠT** (33.57 ms).
- **Kết quả tổng kết:** 5/5 kịch bản ĐẠT CHUẨN (Tỷ lệ thành công: **100.0%**).

---

## II. KHÓ KHĂN GẶP PHẢI VÀ GIẢI PHÁP (KHÓ KHĂN)

1. **Khó khăn 1: Tiêu đề chạy (Running Headers/Footers) và số trang lặp lại làm giảm độ chính xác của vector chunks**
   - *Mô tả vấn đề:* Khi người dùng tải lên các giáo trình dài hàng trăm trang, phần đầu trang và chân trang của mỗi trang đều in lặp lại tên trường, tên tác giả và số trang. Khi đưa vào bộ cắt đoạn, các thông tin này bị lặp lại liên tục trong hàng trăm vector chunks, làm loãng độ tương đồng ngữ nghĩa và gây nhiễu cho bước truy xuất RAG.
   - *Giải pháp:* Cài đặt thuật toán phân tích tần suất `_filter_running_headers_footers` trong `DocumentParser`. Thuật toán sẽ thống kê các chuỗi dòng xuất hiện ở vị trí đầu và cuối trang, nếu xuất hiện với tỷ lệ ≥ 40% trên toàn bộ tài liệu thì tự động loại bỏ. Đồng thời tích hợp bộ lọc regex `PAGE_NUMBER_REGEX` nhận diện và gỡ bỏ triệt để các số trang biệt lập.

2. **Khó khăn 2: Các đoạn trích có nội dung lặp từ ngữ học thuật chiếm hết Top-K của RAG Service**
   - *Mô tả vấn đề:* Trong nhiều giáo trình, một định nghĩa hoặc khái niệm được nhắc lại ở nhiều đoạn văn khác nhau (ví dụ: định nghĩa về hệ số co giãn PED). Khi tìm kiếm thuần theo Cosine Similarity, cả 3 - 5 kết quả Top-K đều trả về các đoạn có nội dung tương tự nhau, khiến mô hình AI không có đủ ngữ cảnh về các phần nội dung liên quan khác để sinh câu hỏi đa dạng.
   - *Giải pháp:* Triển khai thuật toán Maximal Marginal Relevance (MMR) kết hợp phạt trùng lặp từ vựng qua hệ số Jaccard Token Set (λ = 0.75). Khi một đoạn trích đã được chọn vào tập kết quả, các đoạn trích tiếp theo nếu có độ trùng lặp nội dung cao sẽ bị giảm điểm MMR, nhường chỗ cho các đoạn trích có nội dung bổ trợ mới mẻ hơn.

3. **Khó khăn 3: Bảng biểu đa dòng và ô bị gộp (Merged Cells) trong file DOCX làm đứt gãy bảng Markdown**
   - *Mô tả vấn đề:* Các bảng biểu trong giáo trình Word thường có ô chứa nhiều dòng chữ con hoặc ô được merge từ nhiều cột. Khi chuyển đổi thông thường, các ký tự xuống dòng `\n` bên trong ô làm gãy hàng của bảng Markdown, đồng thời các ký tự `|` trong nội dung ô gây xung đột với dấu phân cách cột.
   - *Giải pháp:* Trong `DocumentParser.parse_docx`, duyệt qua từng ô bằng thuộc tính `cell._tc` để loại bỏ các ô trùng lặp do merge cell; thay thế toàn bộ ký tự `\n` bên trong ô thành khoảng trắng và chuyển đổi ký tự `|` thành mã HTML an toàn `&#124;`. Tạo ra các bảng Markdown hoàn chỉnh chuẩn xác và không bị lỗi hiển thị.

---

## III. MINH CHỨNG (EVIDENCE)

*(Tuân thủ nghiêm ngặt quy định: Phần minh chứng chỉ cung cấp đường dẫn trực tiếp đến nhánh làm việc, commit và nhiệm vụ Jira, không đưa mã nguồn vào mục này).*

- **Đường dẫn nhánh làm việc (Git Branch URL):**  
  [https://github.com/HoAnhVu05/quizgen-ai/tree/feature/upload-from-nguyentann-20261030](https://github.com/HoAnhVu05/quizgen-ai/tree/feature/upload-from-nguyentann-20261030)

- **Đường dẫn Commit thực hiện trên nhánh:**  
  [https://github.com/HoAnhVu05/quizgen-ai/commit/18667353f86e34351651e70d4c94d03d3326ce50](https://github.com/HoAnhVu05/quizgen-ai/commit/18667353f86e34351651e70d4c94d03d3326ce50)  
  *Mã Commit:* `18667353f86e34351651e70d4c94d03d3326ce50`  
  *Nội dung commit:* `[SCRUM-70] Toi uu Document Service loc header footer, bang Markdown va RAG Service MMR diversity re-ranking, context expansion`

- **Đường dẫn nhiệm vụ Atlassian Jira:**  
  [https://ut-team-quizgen-ai.atlassian.net/browse/SCRUM-70](https://ut-team-quizgen-ai.atlassian.net/browse/SCRUM-70)

---

## IV. HÌNH ẢNH MINH CHỨNG ĐÃ THỰC HIỆN (HÌNH ẢNH ĐÃ LÀM)

Dưới đây là các hình ảnh ghi nhận kết quả kiểm thử tự động và kiến trúc quy trình xử lý thực tế của hai dịch vụ Backend: Document Service và RAG Service đã hoàn thành trong ngày 11/11/2026.

### Hình 1: Kết quả thực thi bộ kịch bản kiểm thử tự động (Document Service & RAG Service Test Suite - Pass Rate 100%)
*(Hình ảnh minh chứng thực tế cho 5/5 kịch bản kiểm thử backend đạt chuẩn cho ticket SCRUM-70)*

### Hình 2: Kiến trúc kỹ thuật Document Service (Cổng 8002) và RAG Service (Cổng 8003)
*(Sơ đồ kiến trúc bộ lọc nhiễu header/footer, trích xuất bảng Markdown, giải thuật MMR re-ranking và giám sát hạn mức token)*
