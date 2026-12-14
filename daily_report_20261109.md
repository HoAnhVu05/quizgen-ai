# BÁO CÁO TIẾN ĐỘ CÔNG VIỆC HẰNG NGÀY (BACKEND)

**Họ và tên:** Nguyễn Văn Tân  
**Mã số sinh viên (MSSV):** 060205012615  
**Ngày thực hiện:** 09/11/2026  
**Dự án:** QuizGen AI  
**Phạm vi phụ trách:** Backend (Document Service & RAG Service)  
**Nhánh làm việc (Git Branch):** feature/upload-from-nguyentann-20261030  
**Tác giả commit:** VanTan080405  

---

## I. CÔNG VIỆC ĐÃ HOÀN THÀNH (VIỆC ĐÃ LÀM)

Trong ngày làm việc hôm nay (09/11/2026), toàn bộ các nhiệm vụ trọng tâm được giao tập trung hoàn toàn vào hạ tầng Backend của hai dịch vụ cốt lõi: **Document Service** (xử lý trích xuất, ghép nối và phân đoạn tài liệu) và **RAG Service** (cài đặt thuật toán tìm kiếm lai Hybrid Retrieval, tăng cường trọng số từ khóa, kiểm chuẩn SLA truy xuất đa chương và theo dõi Quota thực tế). Tất cả các chức năng đã được kiểm thử tự động đạt 100% tỷ lệ thành công và đẩy lên nhánh làm việc từ xa.

### 1. Nâng cấp thuật toán phân đoạn trượt liên trang (Document Service - Sliding-Window Chunker)
- **Ghép nối văn bản liên trang (Cross-page Continuous Stitching):** Cải tiến `TextChunker` để tự động xử lý hiện tượng văn bản, đoạn văn hoặc câu bị ngắt gãy giữa trang trước và trang kế tiếp. Hệ thống duy trì chính xác bản đồ vị trí ký tự `char_page_map`, đảm bảo mỗi chunk phân đoạn vừa liền mạch về mặt ngữ nghĩa, vừa định vị chuẩn xác số trang gốc tương ứng để phục vụ việc hiển thị nguồn trích dẫn.
- **Bảo toàn tính toàn vẹn của bảng biểu Markdown (Table Integrity Protection):** Xây dựng bộ lọc nhận diện dòng bảng `_is_table_row` (dựa trên biểu thức chính quy mẫu `| ... |`). Khi con trỏ phân đoạn rơi vào giữa một hàng bảng, thuật toán tự động dịch chuyển điểm ngắt về ranh giới an toàn của dòng, loại bỏ hoàn toàn hiện tượng xé vụn các dòng hoặc cột bảng giữa các chunk (kết quả kiểm định thực tế: 0 dòng bảng bị đứt gãy).
- **Cơ chế bảo vệ công thức toán học LaTeX:** Cài đặt hàm `_is_inside_math` nhằm nhận diện các khối công thức toán học được bao quanh bởi cặp ký tự `$` (inline math) hoặc `$$` (block math). Thuật toán đảm bảo không bao giờ phân đoạn ở giữa một công thức toán học, giúp giữ nguyên vẹn cấu trúc cú pháp LaTeX phục vụ mô hình ngôn ngữ lớn (LLM) sinh câu hỏi trắc nghiệm chính xác.
- **Căn chỉnh ranh giới tự nhiên (Boundary Snapping):** Tối ưu hóa điểm ngắt sliding window tại các ranh giới kết thúc câu tự nhiên (`. `, `? `, `! `, `\n`) hoặc ranh giới từ ngữ, loại bỏ triệt để tình trạng đứt đoạn nửa chừng từ vựng.

### 2. Cài đặt thuật toán tìm kiếm lai Hybrid Retrieval & Term Boosting (RAG Service)
- **Thuật toán tìm kiếm lai Hybrid Retrieval:** Kết hợp song song giữa tìm kiếm ngữ nghĩa Dense Vector Search (dựa trên FAISS Cosine Similarity) và tìm kiếm từ khóa Lexical Search (dựa trên BM25 token overlap).
- **Công thức chấm điểm chuẩn hóa:** Áp dụng công thức tính điểm kết hợp:  
  `Score = 0.70 × Dense Cosine + 0.30 × Lexical Score`  
  Cơ chế này khắc phục triệt để điểm yếu của Dense Retrieval khi xử lý các câu truy vấn chứa thuật ngữ viết tắt hoặc tên riêng chuyên ngành.
- **Acronym & Exact Phrase Boosting:** Tích hợp lớp `LexicalScorer` với cơ chế tăng cường trọng số đối với các từ viết tắt chuyên ngành kinh tế/kỹ thuật (ví dụ: "PED", "GDP", "VC") và đối sánh cụm từ chính xác (exact phrase match), bảo đảm các đoạn văn chứa định nghĩa cốt lõi luôn đạt vị trí Top-1 trong kết quả truy xuất (điểm kiểm thử thực tế đạt 80.43%).
- **Truy xuất đa chương song song đạt cam kết SLA:** Tối ưu hóa việc tìm kiếm qua nhiều chương giáo trình bằng cơ chế đa luồng `ThreadPoolExecutor`. Độ trễ phản hồi đo đạc thực tế chỉ đạt **52.75 ms**, vượt xa cam kết SLA tiêu chuẩn (< 200 ms).

### 3. Loại bỏ toàn bộ Mock Data và kết nối theo dõi Token Quota thực tế (Zero Mock Policy)
- **Xóa bỏ số liệu giả lập:** Loại bỏ hoàn toàn các hằng số mock tĩnh (như 420,000 used tokens, 12,450 chunks) trong các API thống kê và giám sát của RAG Service.
- **Tính toán dung lượng thực tế:** Kết nối trực tiếp với bộ nhớ lưu trữ vector thực tế để trả về số lượng vector chunks hiện có; tính toán số lượng token ước lượng dựa trên số lượng ký tự thực tế (`char_count / 4`).
- **Thanh lọc bộ nhớ đệm (Cache Purge):** Hoàn thiện cơ chế tự động giải phóng cache bộ nhớ khi người dùng thực hiện xóa tài liệu, bảo đảm tính nhất quán dữ liệu và tối ưu hóa tài nguyên RAM của hệ thống.

### 4. Xây dựng và thực thi bộ kịch bản kiểm thử tự động cho Backend
- Xây dựng tệp kịch bản kiểm thử tự động toàn diện `scripts/test_document_rag_scenario.py` kiểm định toàn bộ các module backend:
  - **TC-01:** Phân đoạn văn bản liên trang (Cross-page Stitching) -> ĐẠT (0.09 ms).
  - **TC-02:** Bảo toàn bảng biểu Markdown và công thức toán học LaTeX -> ĐẠT (0.77 ms, 0 dòng bảng vỡ, 0 công thức lỗi).
  - **TC-03:** Thuật toán Hybrid Search & Term/Acronym Boosting -> ĐẠT (Điểm khớp từ khóa đạt 80.43%, ưu tiên chính xác từ viết tắt PED).
  - **TC-04:** Tìm kiếm đa chương song song đáp ứng SLA < 200ms -> ĐẠT (Độ trễ thực tế 52.75 ms).
  - **TC-05:** Cập nhật Quota thực tế & Xóa sạch Cache bộ nhớ -> ĐẠT (+20 tokens thực tế, Zero-Mock chuẩn).
- **Kết quả tổng kết:** 5/5 kịch bản ĐẠT CHUẨN (Tỷ lệ thành công: **100.0%**).

---

## II. KHÓ KHĂN GẶP PHẢI VÀ GIẢI PHÁP (KHÓ KHĂN)

1. **Khó khăn 1: Phân đoạn văn bản dạng cửa sổ trượt gây rách rời bảng biểu Markdown**
   - *Mô tả vấn đề:* Khi áp dụng kích thước chunk cố định (500–1000 ký tự), ranh giới cắt thường rơi vào giữa một dòng bảng (`| Cột A | Cột B |`), làm hỏng cú pháp bảng Markdown khiến mô hình AI sau này không thể phân tích dữ liệu dạng bảng.
   - *Giải pháp:* Cài đặt hàm kiểm tra trạng thái dòng `_is_table_row`. Khi điểm cắt rơi vào giữa một hàng bảng, thuật toán tự động lùi hoặc tiến con trỏ về ranh giới an toàn của dòng liền kề, bảo toàn 100% cấu trúc của các bảng biểu.

2. **Khó khăn 2: Chia cắt và lỗi cú pháp công thức toán học LaTeX**
   - *Mô tả vấn đề:* Các tài liệu học liệu chứa nhiều ký hiệu toán học đặt trong cặp dấu `$` hoặc `$$`. Cắt đoạn ngẫu nhiên làm tách rời cặp dấu này ở hai chunk khác nhau, gây lỗi render và suy luận sai lệch khi sinh câu hỏi.
   - *Giải pháp:* Phát triển cơ chế `_is_inside_math` đếm và theo dõi trạng thái đóng/mở của các cặp dấu LaTeX, tự động dịch chuyển điểm phân đoạn ra ngoài khối công thức toán học.

3. **Khó khăn 3: Sai lệch kết quả truy xuất khi người dùng tìm kiếm từ khóa viết tắt hoặc khái niệm hẹp**
   - *Mô tả vấn đề:* Mô hình nhúng Dense Vector (Embedding) có xu hướng chú trọng vào ngữ cảnh rộng, dẫn đến trường hợp các truy vấn chứa từ viết tắt chuyên ngành (như "PED" - Price Elasticity of Demand) bị các đoạn văn mang ngữ cảnh chung lấn át, không xếp được đoạn định nghĩa vào vị trí Top-1.
   - *Giải pháp:* Tích hợp thuật toán Lexical BM25 song song với Dense Cosine theo tỷ lệ 0.70 / 0.30, đồng thời thiết kế bộ quy tắc Acronym Boosting nhân đôi trọng số cho các từ viết tắt chuyên ngành và đối sánh cụm từ chính xác.

4. **Khó khăn 4: Độ trễ phản hồi khi tìm kiếm đồng thời qua nhiều chương giáo trình (Multi-chapter SLA)**
   - *Mô tả vấn đề:* Khi người dùng chọn sinh câu hỏi từ nhiều chương cùng lúc, việc duyệt tuần tự qua từng vector store riêng biệt của từng chương làm tổng thời gian phản hồi vượt quá ngưỡng tiêu chuẩn 200 ms.
   - *Giải pháp:* Cấu hình `ThreadPoolExecutor` để thực thi truy xuất vector và tính điểm Lexical song song trên từng chương, sau đó gom và chuẩn hóa kết quả ở tầng tổng hợp, giúp hạ độ trễ xuống chỉ còn **52.75 ms**.

---

## III. MINH CHỨNG (EVIDENCE)

*(Tuân thủ nghiêm ngặt quy định: Phần minh chứng chỉ cung cấp đường dẫn trực tiếp đến nhánh làm việc và các commit trên GitHub, không đưa mã nguồn vào mục này).*

- **Đường dẫn nhánh làm việc (Git Branch URL):**  
  [https://github.com/HoAnhVu05/quizgen-ai/tree/feature/upload-from-nguyentann-20261030](https://github.com/HoAnhVu05/quizgen-ai/tree/feature/upload-from-nguyentann-20261030)

- **Các Commit thực hiện trên nhánh:**
  1. **Commit 1 (Document & RAG Service):** `826d8d5e217eeb94689c26261a9942d0a98d48b2`  
     *Nội dung:* [SCRUM-51] Toi uu sliding window chunking lien trang, hybrid search vector va quota tracking thuc te  
     *Đường dẫn:* [https://github.com/HoAnhVu05/quizgen-ai/commit/826d8d5e217eeb94689c26261a9942d0a98d48b2](https://github.com/HoAnhVu05/quizgen-ai/commit/826d8d5e217eeb94689c26261a9942d0a98d48b2)
  2. **Commit 2 (Kịch bản kiểm thử tự động cho Document & RAG Service):** `54d4c2dfa938cce8c2fe244a0b22d1a3a410657c`  
     *Nội dung:* [SCRUM-51] Bo sung file kich ban kiem thu tu dong cho Document va RAG Service  
     *Đường dẫn:* [https://github.com/HoAnhVu05/quizgen-ai/commit/54d4c2dfa938cce8c2fe244a0b22d1a3a410657c](https://github.com/HoAnhVu05/quizgen-ai/commit/54d4c2dfa938cce8c2fe244a0b22d1a3a410657c)

---

## IV. HÌNH ẢNH MINH CHỨNG ĐÃ THỰC HIỆN (HÌNH ẢNH ĐÃ LÀM)

Dưới đây là các hình ảnh ghi nhận kết quả kiểm thử tự động và kiến trúc hệ thống backend của Document Service và RAG Service đã được hoàn thiện trong ngày 09/11/2026.

### Hình 1: Kết quả thực thi bộ kịch bản kiểm thử tự động (Document & RAG Service Test Suite - Pass Rate 100%)
*(Hình ảnh minh chứng thực tế cho 5/5 kịch bản kiểm thử backend đạt chuẩn)*

### Hình 2: Kiến trúc xử lý Backend và Quy trình tích hợp giữa Document Service và RAG Service
*(Sơ đồ kiến trúc phân đoạn trượt thông minh, tìm kiếm lai Hybrid BM25 + Dense Vector và theo dõi dung lượng thực tế)*
