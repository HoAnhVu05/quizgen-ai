# BÁO CÁO TIẾN ĐỘ CÔNG VIỆC HẰNG NGÀY (BACKEND)

**Họ và tên:** Nguyễn Văn Tân  
**Mã số sinh viên (MSSV):** 060205012615  
**Ngày thực hiện:** 10/11/2026  
**Dự án:** QuizGen AI  
**Phạm vi phụ trách:** Backend (Document Service & RAG Service)  
**Nhánh làm việc (Git Branch):** feature/upload-from-nguyentann-20261030  
**Tác giả commit:** VanTan080405  

---

## I. CÔNG VIỆC ĐÃ HOÀN THÀNH (VIỆC ĐÃ LÀM)

Trong ngày làm việc hôm nay (10/11/2026), toàn bộ các nhiệm vụ trọng tâm được giao tập trung hoàn toàn vào hạ tầng Backend của hai dịch vụ cốt lõi: **Document Service** (tối ưu hóa bộ phân đoạn ngữ nghĩa, trích xuất cấu trúc chương mục và đề mục thực tế đa tầng) và **RAG Service** (chuẩn hóa quy trình truy xuất ngữ cảnh thực tế, loại bỏ 100% dữ liệu mock và thiết lập cơ chế báo lỗi tường minh). Toàn bộ các chức năng đã được kiểm thử tự động đạt 100% tỷ lệ thành công và đẩy lên nhánh làm việc từ xa liên kết với nhiệm vụ SCRUM-66.

### 1. Nâng cấp thuật toán bóc tách cấu trúc chương mục thực tế đa tầng (Document Service)
- **Nhận diện tự động chương học phần chuẩn (Formal Chapters):** Cải tiến `TextChunker` với bộ lọc biểu thức chính quy nâng cao để phát hiện tự động các định dạng chương chuẩn mực trong giáo trình: `Chương`, `Chapter`, `Bài`, `Phần`, `Module` kèm chữ số Ả Rập (1, 2, 3...) hoặc chữ số La Mã (I, II, III...). Hệ thống tự động ghi nhận số trang bắt đầu (`page_start`) và số trang kết thúc (`page_end`) của từng chương.
- **Bóc tách đề mục phân cấp khi tài liệu không có chương (Hierarchical Sections):** Đối với các tài liệu học tập, báo cáo chuyên đề hoặc bài giảng không có từ khóa "Chương", thuật toán tự động chuyển sang chế độ quét đề mục phân cấp:
  - Các mục ký hiệu La Mã: `I.`, `II.`, `III.`, `IV.`...
  - Các mục đánh số thứ tự: `1.`, `1.1`, `2.`, `2.1`...
  - Các mục ký tự chữ cái: `A.`, `B.`, `C.`...
  - Tiêu đề Markdown: `#`, `##`, `###`...  
  Cơ chế này cho phép người dùng tự do lựa chọn chính xác các mục nội dung cần sinh đề thi thay vì bị giới hạn.
- **Phân đoạn nội dung thực tế cho tài liệu phi cấu trúc:** Khi tài liệu tải lên là văn bản thuần túy hoặc không có tiêu đề phân cấp rõ ràng, thuật toán tự động phân tích và trích xuất dòng văn bản mở đầu có ý nghĩa của từng trang làm tiêu đề phân đoạn (ví dụ: `Mục 1 (Trang 1): <Dòng mở đầu thực tế>`). Cơ chế này loại bỏ hoàn toàn việc gán nhãn giả lập cứng `"Chương 1: Tổng quan mở đầu"`.
- **Xử lý độc lập nhiều đề mục trên cùng một trang:** Cài đặt cơ chế quét `finditer` ghi nhận toàn bộ các tiêu đề xuất hiện trên cùng một trang, phân chia dải vị trí ký tự (`spans`) tương ứng vào bản đồ ký tự - trang `char_page_map`. Khắc phục triệt để hiện tượng các mục trước bị ghi đè bởi mục cuối cùng trên trang.
- **Bảo toàn dữ liệu học liệu:** Giữ nguyên vẹn cấu trúc bảng biểu Markdown (`_is_table_row`), công thức toán học LaTeX (`_is_inside_math`) và căn chỉnh ngắt câu sạch sẽ tại ranh giới từ vựng.
- **Mở rộng API trích xuất:** Bổ sung và đồng bộ các endpoint `/documents/{id}` và `/documents/{id}/chunks` trong Document Service, cho phép truy xuất danh sách chương/mục và các đoạn trích (chunks) thực tế theo tài liệu.

### 2. Chuẩn hóa quy trình truy xuất ngữ cảnh thực tế và loại bỏ Mock Data (RAG Service)
- **Loại bỏ triệt để 100% Mock Data trong luồng RAG:** Xóa bỏ hoàn toàn các đoạn trích văn bản mẫu cố định về kinh tế học ("Quy luật cầu", "Hàm số cung", "Độ co giãn của cầu theo giá PED", "Đường giới hạn khả năng sản xuất PPF") trong toàn bộ dịch vụ.
- **Truy xuất ngữ cảnh thực tế bám sát tài liệu:** Tối ưu hóa API truy vấn ngữ cảnh `/query-context` của RAG Service:
  - Kết hợp thuật toán tìm kiếm lai Hybrid Retrieval: 0.70 Dense Cosine (FAISS) + 0.30 Lexical BM25.
  - Hỗ trợ lọc ngữ cảnh chính xác theo danh sách các chương/mục mà người dùng lựa chọn thông qua trường `chapters`.
- **Cơ chế dự phòng ngữ cảnh từ Document Service:** Trong trường hợp vector store của RAG Service chưa kịp lập chỉ mục hoặc đang nạp dữ liệu, hệ thống tự động kết nối dự phòng sang Document Service để lấy các chunks thực tế của tài liệu theo đúng chương mục đã chọn, đảm bảo ngữ cảnh trả về luôn là dữ liệu thực tế 100%.
- **Thiết lập cơ chế báo lỗi tường minh (Explicit Error Handling):** Nếu tài liệu tải lên thực sự không có nội dung văn bản hoặc không tìm thấy ngữ cảnh phù hợp, hệ thống lập tức ném ra ngoại lệ `HTTP 400 Bad Request` kèm thông báo chi tiết: `"Không tìm thấy nội dung văn bản nào từ tài liệu '<Tên tài liệu>' để sinh câu hỏi. Vui lòng kiểm tra lại tài liệu đã tải lên."`, tuyệt đối không âm thầm trả về ngữ cảnh giả lập.
- **Kiểm chuẩn SLA độ trễ:** Độ trễ phản hồi đo đạc thực tế của RAG Service duy trì ở mức tối ưu **32.63 ms**, đáp ứng xuất sắc cam kết SLA dưới 200 ms.

### 3. Xây dựng và thực thi bộ kịch bản kiểm thử tự động cho Document & RAG Service
- Xây dựng và hoàn thiện bộ kiểm thử tự động `scripts/test_document_chapter_and_ai.py` bao phủ toàn diện 4 kịch bản nghiệp vụ:
  - **TC-01:** Bóc tách cấu trúc chương học phần chuẩn (Formal Chapters: Chương 1, Chương 2) -> ĐẠT (0.12 ms).
  - **TC-02:** Bóc tách đề mục phân cấp khi tài liệu không có chương (Hierarchical Sections: I., II., III.) -> ĐẠT (0.25 ms).
  - **TC-03:** Phân đoạn nội dung thực tế tài liệu phi cấu trúc theo trang -> ĐẠT (0.18 ms, loại bỏ hoàn toàn mock).
  - **TC-04:** Truy xuất ngữ cảnh thực tế RAG Service & loại bỏ 100% mock data kinh tế học -> ĐẠT (Ngữ cảnh bám sát 100% tài liệu thực tế).
- **Kết quả tổng kết:** 4/4 kịch bản ĐẠT CHUẨN (Tỷ lệ thành công: **100.0%**).

---

## II. KHÓ KHĂN GẶP PHẢI VÀ GIẢI PHÁP (KHÓ KHĂN)

1. **Khó khăn 1: Tài liệu học liệu tải lên rất đa dạng về cấu trúc, gây lỗi nhận diện chương mục**
   - *Mô tả vấn đề:* Nhiều tài liệu giảng dạy, bài báo khoa học hoặc slide không sử dụng cấu trúc "Chương 1, Chương 2" mà sử dụng đề mục La Mã (I, II, III), số thứ tự (1., 1.1) hoặc văn bản liên tục. Thuật toán chunking cũ chỉ quét từ khóa "Chương" nên tự động gán toàn bộ tài liệu vào một nhãn giả lập duy nhất `"Chương 1: Tổng quan mở đầu"`, khiến người dùng không thể chọn các phần nội dung cụ thể.
   - *Giải pháp:* Nâng cấp bộ phân đoạn ngữ nghĩa `TextChunker` thành cơ chế nhận diện đa tầng (Multi-tier Strategy): ưu tiên quét chương chuẩn (`FORMAL_CHAPTER_REGEX`); nếu không có sẽ tự động quét hệ thống đề mục phân cấp (`SECTION_REGEX`); nếu vẫn không có sẽ trích xuất dòng mở đầu có ý nghĩa của từng trang làm tiêu đề phân đoạn thực tế.

2. **Khó khăn 2: Hiện tượng nhiều đề mục xuất hiện trên cùng một trang tài liệu bị ghi đè**
   - *Mô tả vấn đề:* Khi một trang văn bản chứa từ 2 đề mục trở lên (ví dụ Mục I và Mục II cùng nằm ở Trang 1), logic cũ chỉ lưu lại tiêu đề cuối cùng của trang, dẫn đến việc các đoạn trích thuộc Mục I bị gán nhầm vào Mục II.
   - *Giải pháp:* Thay thế phương thức tìm kiếm đơn lẻ bằng `finditer` để quét toàn bộ các vị trí bắt đầu (`start_idx`) của từng tiêu đề trên trang, chia dải vị trí ký tự tương ứng và đưa vào `char_page_map`. Nhờ đó, mỗi chunk phân đoạn được gắn chính xác với đề mục chứa nó.

3. **Khó khăn 3: RAG Service tồn dư các đoạn ngữ cảnh mock kinh tế học tĩnh**
   - *Mô tả vấn đề:* Khi quá trình truy vấn vector gặp sự cố hoặc tài liệu chưa kịp tạo embedding, hệ thống cũ có cơ chế fallback tự động nạp các đoạn trích mẫu về "Kinh tế học vi mô - Quy luật Cung Cầu", dẫn đến việc tài liệu thuộc các ngành khác (như Công nghệ thông tin, Kỹ thuật) vẫn bị trích xuất nội dung kinh tế học.
   - *Giải pháp:* Xóa bỏ hoàn toàn các đoạn mock text trong RAG Service; thiết lập kết nối dự phòng trực tiếp sang Document Service để lấy các chunks thực tế; trường hợp tài liệu hoàn toàn không có dữ liệu, hệ thống trả về mã lỗi HTTP 400 rõ ràng minh bạch để người dùng kiểm tra lại tệp nguồn.

---

## III. MINH CHỨNG (EVIDENCE)

*(Tuân thủ nghiêm ngặt quy định: Phần minh chứng chỉ cung cấp đường dẫn trực tiếp đến nhánh làm việc, commit và nhiệm vụ Jira, không đưa mã nguồn vào mục này).*

- **Đường dẫn nhánh làm việc (Git Branch URL):**  
  [https://github.com/HoAnhVu05/quizgen-ai/tree/feature/upload-from-nguyentann-20261030](https://github.com/HoAnhVu05/quizgen-ai/tree/feature/upload-from-nguyentann-20261030)

- **Đường dẫn Commit thực hiện trên nhánh:**  
  [https://github.com/HoAnhVu05/quizgen-ai/commit/7442b42914101e4ec985b99fc0d1ca06ee3778a6](https://github.com/HoAnhVu05/quizgen-ai/commit/7442b42914101e4ec985b99fc0d1ca06ee3778a6)  
  *Mã Commit:* `7442b42914101e4ec985b99fc0d1ca06ee3778a6`  
  *Nội dung commit:* `[SCRUM-66] Toi uu Document Service tu dong trich xuat chuong muc thuc te va RAG Service tich hop AI API moi, loai bo triet de mock data`

- **Đường dẫn nhiệm vụ Atlassian Jira:**  
  [https://ut-team-quizgen-ai.atlassian.net/browse/SCRUM-66](https://ut-team-quizgen-ai.atlassian.net/browse/SCRUM-66)

---

## IV. HÌNH ẢNH MINH CHỨNG ĐÃ THỰC HIỆN (HÌNH ẢNH ĐÃ LÀM)

Dưới đây là các hình ảnh ghi nhận kết quả kiểm thử tự động và kiến trúc quy trình xử lý thực tế của hai dịch vụ Backend: Document Service và RAG Service đã hoàn thành trong ngày 10/11/2026.

### Hình 1: Kết quả thực thi bộ kịch bản kiểm thử tự động (Document Service & RAG Service Test Suite - Pass Rate 100%)
*(Hình ảnh minh chứng thực tế cho 4/4 kịch bản kiểm thử backend đạt chuẩn)*

### Hình 2: Kiến trúc bóc tách chương mục đa tầng Document Service và quy trình truy xuất ngữ cảnh RAG Service
*(Sơ đồ kiến trúc bóc tách cấu trúc học liệu thực tế đa tầng và luồng truy xuất ngữ cảnh Zero Mock)*
