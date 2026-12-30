# Quanta AI — Root-Cause Architecture & Anti-Band-Aid Rules (Mandatory)

Mọi phiên làm việc AI và kỹ sư khi sửa lỗi hoặc phát triển tính năng cho Quanta AI **BẮT BUỘC** tuân thủ nguyên tắc: **sửa từ gốc kiến trúc, CẤM TUYỆT ĐỐI sửa kiểu "bịt lỗ cho cái áo"**.

1. **Cấm sửa theo từng câu mẫu hoặc nút đơn lẻ ("Bịt lỗ áo"):**
   - **CẤM** thêm `regex` / `if-else` từ khóa cục bộ chỉ để xử lý một câu chat cụ thể vừa lỗi (ví dụ: không hardcode riêng cho `"tiktok"`, `"thư viện dùng chung"`, `"đau bụng"`, hay thêm câu mẫu bắt chữ từng trường hợp vào `verify_and_sanitize_reply`).
   - Nếu một lỗi xảy ra ở 1 nút, 1 tab hoặc 1 câu nói, phải đặt câu hỏi: *"Tại sao toàn bộ lớp tình huống cùng loại này lại lỗi?"* và giải quyết chung cho cả lớp đó.

2. **Mọi bản sửa Quanta phải giải quyết đúng gốc ở 1 trong 4 tầng kiến trúc:**
   - **Tầng 1 — Tri thức & Khám phá UI sống (`quantaUIAddressMap.json` -> Phase 1 Planner):**
     Mọi nút, thẻ `<a>` link, modal và tab con mới/cũ phải được Planner tự tìm thấy thông qua cơ chế tra cứu tổng quát (`lookup_ui_addresses` / `build_planner_ui_candidates` trên toàn bộ UI Map gồm cả `app.sidebar`, `app.header` và sub-tab), tuyệt đối không liệt kê tay từng phần tử vào code Python.
   - **Tầng 2 — Hợp đồng Schema & Tham số đầu vào (`tools_catalog.py` + Planner Rule):**
     - Mọi hành động ghi dữ liệu (`forum.managePost`, `qgroup.sendMessage`, `support.prepareTicket`, `exam.*`, `doc.*`) khi thiếu tham số nội dung do người dùng cung cấp **BẮT BUỘC hỏi lại (`mode: "clarify"`)**, CẤM để LLM tự sáng tác nội dung gửi vào DB.
     - Công cụ hỗ trợ (`support.prepareTicket`) chỉ kích hoạt khi có yêu cầu hỗ trợ/báo lỗi hệ thống thật sự, không tự kích hoạt khi người dùng đang phủ định hoặc góp ý về câu trả lời trước.
   - **Tầng 3 — Command Execution dùng chung (`src/services/quantaCommands/*`):**
     Xử lý đồng nhất cho mọi phần tử cùng kiểu (ví dụ: hỗ trợ `tab` cho mọi màn hình qua sự kiện chuẩn `quanta:switch-screen-tab`, hỗ trợ nút bấm tay và Quanta gọi chung `runCommand`).
   - **Tầng 4 — Grounded Narrator (`orchestrator.py` + `llm_runtime.py`):**
     Câu trả lời cuối phải bám sát `ExecutionResult` thật (`actions`, `stepOutputs`, `ok`/`error`). Khi `actions` rỗng, cấm trả lời đã mở link/đã chuyển màn hình/đã thao tác giao diện; bộ kiểm duyệt phải đồng bộ với cả `virtual_hands` (`v3_command`) lẫn legacy action.

3. **Kiểm chứng tổng quát bắt buộc:**
   - Mỗi lần sửa gốc kiến trúc cho Quanta phải viết/cập nhật test trong `tests/backend/` và/hoặc `tests/frontend/` bao phủ **nhiều biến thể đầu vào tổng quát** (nhiều nút/tab/tình huống khác nhau cùng cơ chế), rồi mới build lại `ai-service` và chạy toàn bộ test suite.

4. **Kỷ luật kiểm toán Quanta theo luồng dữ liệu & ca biên thực chiến:**
   - **Lần trọn luồng End-to-End:** Khi audit hoặc sửa bất kỳ hành vi nào của Quanta, bắt buộc đọc xuyên suốt cả chuỗi cầu nối: `AIChatCopilot` (ngữ cảnh/history gửi đi) → `orchestrator` → `Planner` / `Routing` → `Preconditions` & `state_snapshot` → `Executors` / `OpenAPI Bridge` → `Narrator` & `Verifier` → `QuantaUIBridge` / `QuantaTreeRunner` / `QuantaDOMOperator` (`v3_command` & `syncDomain`). Không bỏ sót file chuyển tiếp trung gian.
   - **Ma trận kiểm thử ca xấu (Anti Happy-Path):** Mọi đợt sửa Quanta bắt buộc rà đủ các ca biên: hội thoại nhiều lượt đổi ý đột ngột, thực thể trùng tên hoặc không tồn tại, màn hình hiện tại khác màn hình đích, lỗi `401/403/404/500` từ microservice, và tương thích ngược với dữ liệu/session cũ trong `FlowSessionStore`, `localStorage`, `episodic_memory`.
   - **Hậu kiểm góc nhìn người dùng cuối:** Sau khi xác nhận logic không lỗi, phải soi lại câu chữ Narrator, thẻ xác nhận `PAUSED_CONFIRM`, chip chọn disambiguation và trạng thái DOM thật sau khi Bàn tay ảo thực thi để đảm bảo không dư thừa, mâu thuẫn hay gây hiểu nhầm.
