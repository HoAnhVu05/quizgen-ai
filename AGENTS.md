# QuizGen AI — Engineering & Quanta UI Rules (Mandatory for All Engineers & AI Agents)

Mọi kỹ sư và mọi công cụ AI (Antigravity, Cursor, Codex, Claude Code, Copilot...) khi làm việc trên repository này **BẮT BUỘC** tuân thủ đầy đủ 4 bộ quy tắc sau:

1. **Quanta UI Address Registry (`data-testid` + `quantaUIAddressMap.json`):**
   - Xem chi tiết tại [quanta-ui-address-rules.md](.agents/rules/quanta-ui-address-rules.md).
   - Mọi `<button>`, `<a>`, `<input>`, `<textarea>`, `<select>`, `[role="button"]` mới hoặc sửa trong **toàn bộ `src/components/` (cả màn hình User lẫn Admin Portal)** PHẢI có `data-testid` duy nhất (kebab-case `<feature>-<zone>-<action>`) và đăng ký ngay vào `src/config/quantaUIAddressMap.json` kèm **`label` tiếng Việt rõ nghĩa chức năng thực tế** (CẤM viết máy móc như `"Thao tác <id>"` hay `"btn"`).
   - Mọi thẻ dữ liệu lặp PHẢI giữ nguyên/gắn thuộc tính định danh (`data-group-id`, `data-post-id`, `data-doc-id`, `data-exam-id`, `data-question-id`). KHÔNG tự ý đổi tên hoặc xóa các `data-testid` đang có.
   - Quy tắc này được **khóa cứng kỹ thuật toàn ứng dụng (`--strict-all`)** qua `npm run check:ui-map`, `npm run build`, và `.githooks/pre-commit`.
   - **Giới hạn kích thước file (`<= 400` dòng):** Mọi file `.py`/`.ts`/`.tsx` mới không vượt `400` dòng và không phình thêm file legacy trong `scripts/file_size_baseline.json` (khóa cứng qua `npm run check:file-size`, `.githooks/pre-commit` và CI; dùng `--ratchet-down` khi đã tách gọn).

2. **Workspace Coordination, Git & Jira Hygiene:**
   - Xem chi tiết tại [quizgen-workspace-rules.md](.agents/rules/quizgen-workspace-rules.md).
   - KHÔNG tự ý chạy hoặc tắt server đang chạy trên cổng `3000`, `8000`–`8008`.
   - TUYỆT ĐỐI KHÔNG dùng `git add .` hoặc `git add -A`; chỉ `git add <đúng các file phiên hiện tại sửa>`.
   - Luôn chạy `git pull --rebase --autostash origin develop` trước khi push nếu remote có commit mới, và gắn mã `[SCRUM-xx]` theo Jira.
   - Chạy kiểm chứng trước khi hoàn tất: `npm run check:ui-map`, `cmd /c "npx tsc --noEmit"`, và `python -m py_compile` cho file Python.

3. **Security, Reliability, Docker Non-Root & CI/CD Compatibility:**
   - Xem chi tiết tại [security-ci-compatibility-rules.md](.agents/rules/security-ci-compatibility-rules.md).
   - Tuân thủ chuẩn làm sạch dữ liệu `localStorage`/URL (`safeStorageValue.ts`, `URL` + `searchParams`), `.sort((a, b) => a.localeCompare(b))`, `void` cho Promise, và KHÔNG dùng `xlsx`.
   - Container Docker chạy `USER appuser` (`non-root`) + `HEALTHCHECK` + `requirements.lock` (`--require-hashes`); mọi dữ liệu runtime ghi trong `/app/data/`, KHÔNG dùng `datetime.utcnow()`, KHÔNG sync `open()`/`subprocess` trong `async def`.
   - Cộng tác viên phát triển qua nhánh tách từ `develop` -> Pull Request (không cần SSH VM), chỉ merge vào `main` sau khi qua `npm test`, `python -m unittest discover -s tests/backend`, `check:ui-map` và `tsc --noEmit`.

4. **Quanta Root-Cause Architecture & Anti-Band-Aid Policy:**
   - Xem chi tiết tại [quanta-root-cause-architecture-rules.md](.agents/rules/quanta-root-cause-architecture-rules.md).
   - **CẤM TUYỆT ĐỐI** sửa Quanta kiểu "bịt lỗ cho cái áo" (thêm regex/từ khóa cục bộ cho từng câu chat hay từng nút lẻ). Mọi lỗi phải xử lý ở gốc kiến trúc (UI Map discovery tổng quát vào Phase 1 Planner, Schema/Clarify contract chống AI tự bịa tham số, Shared Command Execution cho cả tab/link, và Grounded Narrator bám sát `ExecutionResult`).
