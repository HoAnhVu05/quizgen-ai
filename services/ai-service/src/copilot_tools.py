# -*- coding: utf-8 -*-
"""
Quanta Copilot Native Function Calling Tool Declarations (24 Tools: 17 Read + 7 Action):
- Read Tools (17 công cụ - chạy tự động trong ReAct loop)
- Write/Action Tools (7 công cụ - trả về Thẻ Xác Nhận Tương Tác hoặc kích hoạt Bàn tay ảo)
"""

from typing import Dict, Iterable, List, Optional
import google.generativeai as genai

T = genai.protos.Type
Schema = genai.protos.Schema
FuncDecl = genai.protos.FunctionDeclaration

READ_TOOLS = {
    "list_documents",
    "get_document_chapters",
    "get_document_status",
    "read_document_pages",
    "search_textbook_rag",
    "search_question_bank",
    "list_saved_exams",
    "generate_questions_from_doc",
    "get_my_support_tickets",
    "get_user_plan_and_quota",
    "get_qgroup_and_forum_summary",
    "lookup_qgroup_contacts",
    "list_friend_requests",
    "get_qgroup_messages",
    "list_forum_posts",
    "inspect_saved_exam",
    "lookup_ui_addresses",
    "search_chat_history",
    "save_user_memory",
    "forget_user_memory",
    "get_platform_metrics",
    "search_system_knowledge",
    "search_web",
}

ACTION_TOOLS = {
    "propose_exam_blueprint",
    "prepare_exam_import",
    "patch_question",
    "export_questions_docx",
    "prepare_support_ticket",
    "execute_virtual_hands",
}

TOOL_STATUS_LABELS: Dict[str, str] = {
    "list_documents": "Đang kiểm tra kho giáo trình...",
    "get_document_chapters": "Đang đọc mục lục các chương...",
    "get_document_status": "Đang kiểm tra tiến độ xử lý tài liệu...",
    "read_document_pages": "Đang đọc trực tiếp nội dung trang sách...",
    "search_textbook_rag": "Đang tra cứu ngữ nghĩa RAG trong giáo trình...",
    "search_question_bank": "Đang tìm kiếm trong Ngân hàng Câu hỏi...",
    "list_saved_exams": "Đang kiểm tra danh sách đề thi đã lưu...",
    "generate_questions_from_doc": "Đang sinh bộ câu hỏi trắc nghiệm từ giáo trình...",
    "propose_exam_blueprint": "Đang thiết kế ma trận đề thi 4 bước...",
    "prepare_exam_import": "Đang đóng gói bộ câu hỏi để nạp vào hệ thống...",
    "patch_question": "Đang chuẩn bị bản chỉnh sửa câu hỏi...",
    "export_questions_docx": "Đang tạo file Word (.docx) chuẩn A4...",
    "prepare_support_ticket": "Đang soạn phiếu hỗ trợ kỹ thuật...",
    "get_my_support_tickets": "Đang tra cứu lịch sử ticket hỗ trợ...",
    "get_user_plan_and_quota": "Đang kiểm tra gói cước & hạn mức...",
    "get_qgroup_and_forum_summary": "Đang kiểm tra hoạt động Q-Group & Diễn đàn...",
    "lookup_qgroup_contacts": "Đang tra cứu danh bạ bạn bè & nhóm Q-Group...",
    "search_system_lecturers": "Đang tra cứu danh bạ giảng viên toàn hệ thống...",
    "list_friend_requests": "Đang kiểm tra lời mời kết bạn & lời mời vào nhóm...",
    "get_qgroup_messages": "Đang đọc tin nhắn trò chuyện trong Q-Group...",
    "list_forum_posts": "Đang tra cứu danh sách bài viết Diễn đàn...",
    "inspect_saved_exam": "Đang đọc chi tiết câu hỏi trong đề thi đã lưu...",
    "lookup_ui_addresses": "Đang tra cứu vị trí nút & phần tử trên bản đồ hệ thống...",
    "search_chat_history": "Đang tra cứu lại lịch sử trò chuyện cũ trong trí nhớ...",
    "save_user_memory": "Đang lưu ghi nhớ dài hạn vào hồ sơ giảng viên...",
    "forget_user_memory": "Đang cập nhật lại trí nhớ theo yêu cầu...",
    "get_platform_metrics": "Quản gia đang tra cứu số liệu thống kê hệ thống...",
    "search_system_knowledge": "Đang tra cứu tri thức hệ thống & Zone Passport...",
    "search_web": "Đang tra cứu thông tin thực tế trên Internet...",
    "execute_virtual_hands": "Quanta Bàn tay ảo đang điều khiển giao diện...",
}


def _s(desc: str) -> Schema:
    return Schema(type=T.STRING, description=desc)


def _i(desc: str) -> Schema:
    return Schema(type=T.INTEGER, description=desc)


def _b(desc: str) -> Schema:
    return Schema(type=T.BOOLEAN, description=desc)


def _obj(props: Dict[str, Schema], required: Optional[List[str]] = None, desc: str = "") -> Schema:
    return Schema(type=T.OBJECT, properties=props, required=required or [], description=desc)


def _arr(item: Schema, desc: str = "") -> Schema:
    return Schema(type=T.ARRAY, items=item, description=desc)


def get_copilot_tool_declarations(allowed_tools: Optional[Iterable[str]] = None) -> genai.protos.Tool:
    """Trả về genai.protos.Tool chứa toàn bộ 30 công cụ (hoặc tập con lọc theo Balanced Intent Router)."""
    question_item_schema = _obj(
        {
            "question": _s("Nội dung câu hỏi trắc nghiệm (dùng LaTeX $...$ nếu có công thức)"),
            "options": _arr(
                _obj(
                    {
                        "id": _s("Mã phương án A, B, C hoặc D"),
                        "label": _s("Nhãn A, B, C hoặc D"),
                        "text": _s("Nội dung phương án"),
                    },
                    required=["id", "text"],
                ),
                "Danh sách 4 phương án A, B, C, D",
            ),
            "correctAnswerId": _s("Đáp án đúng: A, B, C hoặc D"),
            "explanation": _s("Lời giải thích chi tiết học thuật"),
            "bloomLevel": _s("Mức độ Bloom: Nhận biết, Thông hiểu, Vận dụng, hoặc Vận dụng cao"),
        },
        required=["question", "options", "correctAnswerId"],
    )

    decls = [
        FuncDecl(
            name="list_documents",
            description="Liệt kê danh sách giáo trình cá nhân của người dùng và các giáo trình dùng chung (shared) trong hệ thống.",
            parameters=_obj(
                {
                    "include_shared": _b("Có bao gồm giáo trình dùng chung toàn hệ thống không (mặc định true)"),
                    "keyword": _s("Từ khóa lọc theo tên tài liệu (tùy chọn)"),
                }
            ),
        ),
        FuncDecl(
            name="get_document_chapters",
            description="Lấy mục lục các chương (tên chương, trang bắt đầu/kết thúc) của một giáo trình cụ thể.",
            parameters=_obj(
                {"document_id": _s("ID của giáo trình cần xem mục lục")},
                required=["document_id"],
            ),
        ),
        FuncDecl(
            name="get_document_status",
            description="Kiểm tra trạng thái xử lý OCR/trích xuất, số trang, tiến độ (%) của một giáo trình.",
            parameters=_obj(
                {"document_id": _s("ID của giáo trình")},
                required=["document_id"],
            ),
        ),
        FuncDecl(
            name="read_document_pages",
            description="Đọc trực tiếp nội dung văn bản của giáo trình theo khoảng trang (page_start..page_end) hoặc theo tên chương.",
            parameters=_obj(
                {
                    "document_id": _s("ID của giáo trình"),
                    "page_start": _i("Trang bắt đầu (mặc định 1)"),
                    "page_end": _i("Trang kết thúc (tối đa cách page_start 6 trang)"),
                    "chapter_query": _s("Tên hoặc số chương cần lọc (tùy chọn)"),
                },
                required=["document_id"],
            ),
        ),
        FuncDecl(
            name="search_textbook_rag",
            description="Tìm kiếm ngữ nghĩa (RAG) các đoạn văn bản, công thức, định nghĩa chính xác từ giáo trình để trả lời có trích dẫn trang.",
            parameters=_obj(
                {
                    "query": _s("Câu truy vấn hoặc từ khóa học thuật cần tìm"),
                    "document_id": _s("ID giáo trình cụ thể (nếu bỏ trống sẽ tìm trên toàn kho)"),
                    "top_k": _i("Số lượng đoạn trích tối đa (mặc định 8, tối đa 12)"),
                },
                required=["query"],
            ),
        ),
        FuncDecl(
            name="search_question_bank",
            description="Tìm kiếm câu hỏi trắc nghiệm đã lưu trong Ngân hàng câu hỏi theo từ khóa, mức độ Bloom, hoặc tên giáo trình.",
            parameters=_obj(
                {
                    "keyword": _s("Từ khóa tìm kiếm trong nội dung câu hỏi"),
                    "bloom_level": _s("Lọc theo mức độ Bloom: Nhận biết, Thông hiểu, Vận dụng, Vận dụng cao"),
                    "document_id": _s("Lọc theo ID giáo trình (tùy chọn)"),
                    "limit": _i("Số câu hỏi tối đa trả về (mặc định 10, tối đa 50)"),
                }
            ),
        ),
        FuncDecl(
            name="list_saved_exams",
            description="Liệt kê các bộ đề thi đã đóng gói & lưu trong Ngân hàng Đề thi.",
            parameters=_obj({"limit": _i("Số lượng đề thi tối đa (mặc định 10)")}),
        ),
        FuncDecl(
            name="generate_questions_from_doc",
            description="Sinh câu hỏi trắc nghiệm AI trực tiếp từ một giáo trình hoặc chương cụ thể theo số lượng và mức độ Bloom.",
            parameters=_obj(
                {
                    "document_id": _s("ID giáo trình nguồn"),
                    "topic_or_chapter": _s("Chủ đề hoặc tên chương muốn tập trung"),
                    "count": _i("Số câu hỏi cần sinh (1 đến 10 câu cho phản hồi nhanh trong chat)"),
                    "difficulty": _s("Độ khó ưu tiên: Nhận biết, Thông hiểu, Vận dụng, Vận dụng cao, hoặc Hỗn hợp"),
                },
                required=["document_id"],
            ),
        ),
        FuncDecl(
            name="propose_exam_blueprint",
            description=(
                "CHỈ dùng khi người dùng muốn xem thẻ gợi ý/đề xuất ma trận tham khảo trong chat (chưa chạy Bàn tay ảo). "
                "Nếu người dùng muốn tạo đề hoặc chạy quy trình 4 bước thật trên giao diện, BẮT BUỘC dùng `execute_virtual_hands`."
            ),
            parameters=_obj(
                {
                    "documentId": _s("ID giáo trình"),
                    "documentName": _s("Tên giáo trình"),
                    "chapter": _s("Chương hoặc phạm vi kiến thức (mặc định 'Toàn bộ giáo trình')"),
                    "questionCount": _i("Tổng số câu hỏi (ví dụ 10, 20, 40)"),
                    "know": _i("Phần trăm Nhận biết (0-100)"),
                    "understand": _i("Phần trăm Thông hiểu (0-100)"),
                    "apply": _i("Phần trăm Vận dụng (0-100)"),
                    "analyze": _i("Phần trăm Vận dụng cao (0-100)"),
                },
                required=["documentName", "questionCount"],
            ),
        ),
        FuncDecl(
            name="prepare_exam_import",
            description="Chuẩn bị Thẻ Nạp Đề Thi (import_exam) chứa danh sách câu hỏi hoàn chỉnh để người dùng xem trước và bấm nạp vào Bước 3 (Duyệt) hoặc Bước 4 (Ngân hàng/In đề). Mặc định autoExecute=false trừ khi người dùng ra lệnh rõ ràng nạp ngay.",
            parameters=_obj(
                {
                    "title": _s("Tiêu đề bộ đề thi"),
                    "targetScreen": _s("'bank' (Bước 4) hoặc 'review' (Bước 3)"),
                    "autoExecute": _b("CHỈ đặt true khi người dùng ra lệnh rõ ràng thực thi nạp ngay lập tức."),
                    "questions": _arr(question_item_schema, "Danh sách các câu hỏi trắc nghiệm"),
                },
                required=["title", "questions"],
            ),
        ),
        FuncDecl(
            name="patch_question",
            description="Đề xuất chỉnh sửa câu hỏi đang xem tại Bước 3/4 (patch_question). Mặc định trả về thẻ xác nhận cho người dùng duyệt trước khi áp dụng.",
            parameters=_obj(
                {
                    "questionId": _s("ID câu hỏi đang xem xét"),
                    "diffSummary": _s("Tóm tắt ngắn gọn các điểm đã chỉnh sửa"),
                    "question": _s("Nội dung câu hỏi mới (nếu sửa)"),
                    "options": _arr(
                        _obj({"id": _s("A/B/C/D"), "label": _s("A/B/C/D"), "text": _s("Nội dung")}),
                        "Danh sách phương án mới (nếu sửa)",
                    ),
                    "correctAnswerId": _s("Đáp án đúng mới (nếu sửa)"),
                    "explanation": _s("Lời giải thích mới (nếu sửa)"),
                    "bloomLevel": _s("Mức độ Bloom mới (nếu sửa)"),
                    "autoExecute": _b("CHỈ đặt true nếu người dùng yêu cầu áp dụng sửa ngay không cần hỏi lại."),
                },
                required=["questionId", "diffSummary"],
            ),
        ),
        FuncDecl(
            name="export_questions_docx",
            description=(
                "Điều khiển công cụ khảo thí chính quy của hệ thống để xuất bản bộ câu hỏi ra file Word (.docx), PDF (.pdf) hoặc gói khảo thí (.zip/bundle). "
                "Đặt useWorkspace=true nếu muốn xuất toàn bộ bộ câu hỏi thật đang mở trên Bước 3/4 của giảng viên (KHÔNG tự bịa 1-2 câu hỏi mẫu)."
            ),
            parameters=_obj(
                {
                    "title": _s("Tiêu đề đề thi"),
                    "questions": _arr(question_item_schema, "Danh sách câu hỏi cần xuất (tùy chọn nếu đặt useWorkspace=true hoặc truyền examId)"),
                    "format": _s("Định dạng xuất: 'docx' (Word - mặc định), 'pdf', hoặc 'bundle'/'zip'"),
                    "useWorkspace": _b("Đặt true để tự động lấy toàn bộ bộ câu hỏi thật đang mở ở Bước 3/4 của giảng viên"),
                    "examId": _s("ID đề thi đã lưu trong Ngân hàng đề nếu muốn xuất trực tiếp đề đó (tùy chọn)"),
                    "subject": _s("Tên môn học / học phần in trên đề (tùy chọn)"),
                    "duration": _i("Thời gian làm bài tính bằng phút (tùy chọn, mặc định 60)"),
                    "exam_code": _s("Mã đề thi (tùy chọn, mặc định '101')"),
                    "include_explanation": _b("Có kèm lời giải chi tiết hay không"),
                },
                required=["title"],
            ),
        ),
        FuncDecl(
            name="prepare_support_ticket",
            description="Soạn Thẻ Phiếu Hỗ Trợ Kỹ Thuật (support_ticket). QUAN TRỌNG: Mặc định autoSubmit=false để người dùng kiểm tra/bổ sung mã giao dịch hoặc ảnh trước khi bấm gửi. Chỉ đặt autoSubmit=true khi người dùng đã cung cấp đủ thông tin cụ thể và yêu cầu gửi ngay.",
            parameters=_obj(
                {
                    "title": _s("Tiêu đề tóm tắt sự cố"),
                    "category": _s("Phân loại: 'payment' (thanh toán/nạp gói), 'system_bug' (lỗi hệ thống), hoặc 'academic' (chuyên môn)"),
                    "description": _s("Mô tả chi tiết sự cố để Admin đối soát"),
                    "autoSubmit": _b("Mặc định false. CHỈ true khi người dùng đã nêu đủ chi tiết và ra lệnh gửi ngay."),
                },
                required=["title", "category", "description"],
            ),
        ),
        FuncDecl(
            name="get_my_support_tickets",
            description="Tra cứu danh sách và trạng thái các phiếu hỗ trợ (Support Tickets) của người dùng hiện tại.",
            parameters=_obj({"limit": _i("Số lượng ticket tối đa (mặc định 5)")}),
        ),
        FuncDecl(
            name="get_user_plan_and_quota",
            description="Kiểm tra gói cước hiện tại (Free/Pro), ngày hết hạn và hạn mức sử dụng (số tài liệu, câu hỏi, đề thi) của người dùng.",
            parameters=_obj({}),
        ),
        FuncDecl(
            name="get_qgroup_and_forum_summary",
            description="Lấy tóm tắt các bài viết diễn đàn hoặc hoạt động học thuật gần đây trong hệ thống.",
            parameters=_obj({"limit": _i("Số lượng mục tối đa (mặc định 5)")}),
        ),
        FuncDecl(
            name="lookup_qgroup_contacts",
            description=(
                "TRA CỨU DANH BẠ Q-GROUP (Read Tool): Tìm bạn bè 1-1 và nhóm chuyên môn thật trong tài khoản người dùng theo tên hoặc email. "
                "BẮT BUỘC gọi công cụ này TRƯỚC KHI unfriend, call_huddle, send_qgroup_message, send_qgroup_exam, leave_group hoặc share_post nếu chưa biết chắc chắn targetId/email duy nhất, "
                "đặc biệt để phát hiện trường hợp trùng tên (ví dụ 2 người tên Hiệu) và hỏi lại người dùng."
            ),
            parameters=_obj({
                "query": _s("Từ khóa tên hoặc email bạn bè/nhóm cần tìm (để trống để liệt kê danh bạ gần đây)"),
            }),
        ),
        FuncDecl(
            name="search_system_lecturers",
            description=(
                "TRA CỨU GIẢNG VIÊN TOÀN HỆ THỐNG (Read Tool): Tìm tài khoản giảng viên có thật trong hệ thống theo họ tên, học vị, khoa/bộ môn hoặc email "
                "(kể cả người CHƯA kết bạn Q-Group). Chỉ trả về thông tin công khai (tên, email, khoa, trạng thái kết bạn) để hỗ trợ tìm kiếm hoặc gửi lời mời kết bạn."
            ),
            parameters=_obj({
                "query": _s("Tên giảng viên, từ khóa khoa/bộ môn hoặc email cần tìm"),
                "limit": _i("Số lượng kết quả tối đa (mặc định 10, tối đa 15)"),
            }, required=["query"]),
        ),
        FuncDecl(
            name="list_friend_requests",
            description=(
                "TRA CỨU LỜI MỜI KẾT BẠN & VÀO NHÓM (Read Tool): Đọc danh sách lời mời kết bạn (friend_requests.json) và lời mời vào nhóm Q-Group (qgroup_invitations.json) "
                "đang chờ (incoming / outgoing) cho tài khoản hiện tại. BẮT BUỘC gọi công cụ này trước khi respond_friend_request nếu chưa có requestId."
            ),
            parameters=_obj({
                "direction": _s("Chiều lời mời: 'incoming' (nhận được), 'outgoing' (đã gửi), hoặc 'all' (tất cả, mặc định 'all')"),
                "include_processed": _b("Có bao gồm lời mời đã chấp nhận/từ chối không (mặc định false, chỉ lấy lời mời đang chờ 'pending')"),
            }),
        ),
        FuncDecl(
            name="get_qgroup_messages",
            description=(
                "ĐỌC TIN NHẮN PHÒNG CHAT Q-GROUP (Read Tool): Đọc các tin nhắn gần nhất trong 1 phòng chat 1-1 hoặc nhóm Q-Group (từ qgroups.json) theo targetId hoặc targetName. "
                "Nếu bỏ trống cả targetId và targetName sẽ trả về tóm tắt các phòng chat hoạt động gần nhất."
            ),
            parameters=_obj({
                "targetId": _s("ID hoặc mã code của phòng chat / bạn bè Q-Group (ưu tiên nếu đã biết)"),
                "targetName": _s("Tên bạn bè hoặc tên nhóm cần đọc tin nhắn (nếu chưa có targetId)"),
                "limit": _i("Số tin nhắn gần nhất muốn đọc (mặc định 15, tối đa 40)"),
            }),
        ),
        FuncDecl(
            name="list_forum_posts",
            description=(
                "TRA CỨU BÀI VIẾT DIỄN ĐÀN (Read Tool): Đọc danh sách bài viết thật trên Diễn đàn Học thuật (gồm postId, title, authorName, contentPreview). "
                "Gọi công cụ này TRƯỚC KHI edit_post, delete_post, like_comment_post hoặc share_post để lấy chính xác postId và nội dung cũ."
            ),
            parameters=_obj({
                "query": _s("Từ khóa tiêu đề, tác giả hoặc nội dung cần tìm (để trống để lấy mới nhất)"),
                "limit": _i("Số lượng bài viết tối đa (mặc định 8)"),
            }),
        ),
        FuncDecl(
            name="inspect_saved_exam",
            description=(
                "XEM CHI TIẾT ĐỀ THI ĐÃ LƯU (Read Tool): Truy vấn thông tin chi tiết đề thi, các mã đề, đáp án, giải thích và câu hỏi liên kết trong Ngân hàng Đề (exam.db) theo examId hoặc title."
            ),
            parameters=_obj({
                "examId": _s("ID của đề thi đã lưu (ví dụ 'exam-...')"),
                "title": _s("Tiêu đề hoặc tên môn học của đề thi (nếu chưa có examId)"),
                "limit": _i("Số lượng câu hỏi/đáp án chi tiết tối đa trả về (mặc định 20, tối đa 50)"),
            }),
        ),
        FuncDecl(
            name="lookup_ui_addresses",
            description=(
                "TRA CỨU ĐỊA CHỈ NÚT & Ô NHẬP TOÀN HỆ THỐNG (Tầng 2 Kính lúp): "
                "Tìm chính xác mã ID (`data-testid`), màn hình (`screen`), zone và nút mở (`openTriggerId`) từ `quantaUIAddressMap.json`. "
                "Gọi công cụ này khi nút/ô nhập nằm ở màn hình khác chưa được nạp sẵn ở `TẦNG 2 — ĐỊA CHỈ UI CHI TIẾT`."
            ),
            parameters=_obj({
                "query": _s("Từ khóa chức năng tiếng Việt hoặc tiếng Anh (vd: 'tên trường in trên đề', 'xuất pdf', 'bảo mật')"),
                "screen": _s("Lọc theo mã màn hình (tùy chọn): 'dashboard', 'upload', 'generate', 'review', 'bank', 'qgroup', 'forum', 'support', '*'"),
                "limit": _i("Số lượng phần tử tối đa trả về (mặc định 30, tối đa 50)"),
            }),
        ),
        FuncDecl(
            name="search_chat_history",
            description=(
                "TRA CỨU TRÍ NHỚ LỊCH SỬ TRÒ CHUYỆN (Long-term Chat Recall): "
                "Tìm lại các tin nhắn, bài viết, câu hỏi, tên nhóm hoặc sự kiện từ những phiên trò chuyện cũ vượt quá cửa sổ 12 tin gần nhất."
            ),
            parameters=_obj({
                "query": _s("Từ khóa nội dung cần tìm lại (để trống để xem các tin cũ gần nhất)"),
                "limit": _i("Số lượng tin nhắn khớp tối đa trả về (mặc định 8, tối đa 20)"),
            }),
        ),
        FuncDecl(
            name="save_user_memory",
            description=(
                "GHI NHỚ DÀI HẠN CHO GIẢNG VIÊN (Long-term Academic Memory Writer): "
                "Chủ động gọi công cụ này ngay khi giảng viên chia sẻ thói quen ra đề, môn giảng dạy, quy ước cá nhân, "
                "hoặc bảo 'nhớ giúp anh/thầy...'. Hỗ trợ cả tiếng Việt và tiếng Anh."
            ),
            parameters=_obj({
                "note": _s("Quy ước / ghi chú dài hạn ngắn gọn, rõ nghĩa để Quanta ghi nhớ cho các phiên sau"),
                "subject": _s("Tên môn học / chuyên ngành giảng viên đang dạy (tùy chọn)"),
                "pedagogical_style": _s("Phong cách sư phạm / trình bày ưu tiên (tùy chọn)"),
                "preferred_difficulty": _s("Mức độ khó mặc định ưu tiên (tùy chọn: 'Dễ', 'Trung bình', 'Khó'...)"),
            }),
        ),
        FuncDecl(
            name="forget_user_memory",
            description=(
                "XÓA / QUÊN GHI NHỚ CŨ (Long-term Memory Pruner): "
                "Gọi công cụ này khi giảng viên yêu cầu quên, bỏ hoặc thay đổi một quy ước/ghi chú dài hạn đã lưu trước đó."
            ),
            parameters=_obj({
                "query": _s("Từ khóa của ghi chú hoặc môn học cần xóa khỏi trí nhớ"),
                "reset_style": _b("Đặt true nếu giảng viên muốn xóa phong cách sư phạm / Bloom mặc định"),
            }),
        ),
        FuncDecl(
            name="search_system_knowledge",
            description=(
                "TRA CỨU TRI THỨC TOÀN HỆ THỐNG (Closed-World System Knowledge RAG): "
                "Tra cứu bộ Zone Passports (danh sách đầy đủ 100% nút/ô/tab thực sự đã cài đặt trên từng màn hình/modal) "
                "và tài liệu chính thức của QuizGen AI (User Manual, Admin Guide, PRD Gói cước, SOP CSKH/VietQR, Chính sách Bảo mật/Hoàn tiền). "
                "BẮT BUỘC dùng khi cần xác minh một tính năng/nút có tồn tại trên giao diện hay không, hoặc hướng dẫn sử dụng/chính sách."
            ),
            parameters=_obj(
                {
                    "query": _s("Từ khóa hoặc câu hỏi về tính năng, nút bấm, màn hình, quy trình hay chính sách QuizGen AI"),
                    "screen": _s("Tùy chọn: tên màn hình mục tiêu ('dashboard', 'upload', 'generate', 'review', 'bank', 'qgroup', 'forum', 'support', 'billing', 'admin')"),
                    "doc_type": _s("Tùy chọn: lọc 'zone_passport' (kiểm tra nút/chức năng thật trong modal/zone) hoặc 'product_doc' (tài liệu hướng dẫn/chính sách)"),
                    "top_k": _i("Số lượng kết quả trả về (mặc định 4, tối đa 10)"),
                },
                required=["query"],
            ),
        ),
        FuncDecl(
            name="search_web",
            description=(
                "TRA CỨU INTERNET / THÔNG TIN BÊN NGOÀI (External Web Search): "
                "Tìm kiếm tin tức thời sự, quy chế/thông tư mới của Bộ Giáo dục, sự kiện ngoài đời thực hoặc kiến thức mở ngoài giáo trình. "
                "KHÔNG dùng tool này cho dữ liệu nội bộ QuizGen AI."
            ),
            parameters=_obj(
                {
                    "query": _s("Từ khóa hoặc câu hỏi cần tìm kiếm trên Internet"),
                    "max_results": _i("Số lượng kết quả tối đa (mặc định 5)"),
                },
                required=["query"],
            ),
        ),
        FuncDecl(
            name="get_platform_metrics",
            description=(
                "QUẢN GIA SỐ LIỆU HỆ THỐNG (System Data Steward): "
                "Truy vấn số liệu thực tế về kho tài liệu, số lượng giảng viên/tài khoản, số đề thi của QuizGen AI. "
                "Dùng khi người dùng hỏi các câu hỏi thống kê số liệu ('hệ thống có bao nhiêu sách', 'bao nhiêu giảng viên', 'tổng số đề', 'thống kê hệ thống'). "
                "Không đụng chuột lên màn hình, trả về số liệu thật từ cơ sở dữ liệu."
            ),
            parameters=_obj(
                {
                    "metric_type": _s("Loại số liệu cần lấy: 'documents' (đếm giáo trình & phân đoạn), 'users' (đếm giảng viên/tài khoản), 'exams' (đếm đề thi), 'system_overview' (tổng quan)"),
                },
                required=["metric_type"],
            ),
        ),
        FuncDecl(
            name="execute_virtual_hands",
            description=(
                "KÍCH HOẠT BÀN TAY ẢO ĐIỀU KHIỂN GIAO DIỆN (Quanta Virtual Hands). "
                "Điều khiển trực tiếp giao diện ứng dụng web QuizGen AI cho Giảng viên: "
                "sinh đề Bước 2 (exam_generation), thao tác duyệt câu hỏi ở màn Review (review_workspace_action), "
                "mở xem/xuất/xóa/lọc đề trong Ngân hàng đề (manage_question_bank), "
                "mở xem trước hoặc xóa giáo trình trong Thư viện (open_document_preview, delete_document), "
                "nhắn tin tới bạn bè/nhóm Q-Group (send_qgroup_message), xuất và gửi kèm tệp đề thi đã lưu vào Q-Group (send_qgroup_exam), gửi hoặc chấp nhận/từ chối lời mời kết bạn (send_friend_request, respond_friend_request), "
                "tạo nhóm học thuật Q-Group mới (create_qgroup), hủy kết bạn (unfriend), rời khỏi nhóm (leave_group), "
                "gọi Huddle Q-Group (call_huddle), bật ghi âm tin nhắn thoại Q-Group (record_voice), đăng bài diễn đàn (post_forum), chỉnh sửa bài diễn đàn (edit_post), "
                "xóa bài viết diễn đàn (delete_post), thả tim & bình luận bài viết (like_comment_post), "
                "chia sẻ bài viết vào Q-Group (share_post), mở hồ sơ đổi ảnh đại diện (open_profile), "
                "mở bảng giá gói cước (open_pricing), mở lịch sử thanh toán (open_billing), "
                "chuyển tab/tìm FAQ ở Trung tâm Hỗ trợ (open_support_tab), "
                "điều hướng chuyển màn hình thật (navigate), bấm nút (click), nhập liệu (type), "
                "đặt giá trị dropdown/slider/checkbox (set_value), chọn thẻ dữ liệu theo ID (select_item), hoặc chờ màn hình/zone xuất hiện (wait_for). "
                "Có thể gọi NHIỀU LẦN liên tiếp để thực hiện chuỗi hành động đa bước hoặc gửi tin tới nhiều nhóm!"
            ),
            parameters=_obj(
                {
                    "targetScreen": _s("Mã màn hình cần thao tác: 'qgroup', 'forum', 'upload', 'generate', 'review', 'bank', 'support', 'dashboard'"),
                    "intentSummary": _s("Tóm tắt hành động hiển thị cho người dùng (vd: 'Nhắn tin cho Hiệu Hồ', 'Chấp nhận lời mời kết bạn', 'Duyệt câu hỏi ở Review')"),
                    "actionType": _s(
                        "Loại hành vi: 'exam_generation', 'review_workspace_action', 'manage_question_bank', "
                        "'open_document_preview', 'delete_document', 'send_qgroup_message', 'send_qgroup_exam', 'broadcast_qgroup_message', "
                        "'send_friend_request', 'respond_friend_request', "
                        "'create_qgroup', 'unfriend', 'leave_group', 'call_huddle', 'record_voice', 'post_forum', 'edit_post', 'delete_post', "
                        "'like_comment_post', 'delete_forum_comment', 'share_post', 'open_profile', 'open_pricing', 'open_billing', 'open_support_tab', 'toggle_particles', "
                        "'navigate', 'click', 'type', 'set_value', 'select_item', 'wait_for'"
                    ),
                    "targetName": _s("Mã ID trong ĐỊA CHỈ UI / tên nút / tên bạn bè / tên nhóm / tên giáo trình / tiêu đề bài viết"),
                    "payload": _obj({
                        "enabled": _b("Trạng thái bật (true) hoặc tắt (false) dùng cho toggle_particles (hiệu ứng nền)"),
                        "value": _s("Giá trị cần gán cho `set_value` (vd: '30', 'PRO_YEAR', tên lựa chọn dropdown, hoặc 'true'/'false' cho checkbox)"),
                        "checked": _b("Trạng thái tick/bỏ tick cho checkbox khi dùng `set_value`"),
                        "itemId": _s("ID dữ liệu bản thể (data-doc-id / data-exam-id / data-group-id / data-post-id / data-question-id) cho `select_item`"),
                        "waitScreen": _s("Mã màn hình cần đợi xuất hiện cho `wait_for` (vd: 'review' sau khi bấm Sinh đề)"),
                        "waitZone": _s("Mã zone cần đợi mở cho `wait_for` (vd: 'textbook.inspect_modal')"),
                        "selector": _s("CSS selector cụ thể cần đợi xuất hiện cho `wait_for` (tùy chọn)"),
                        "timeoutMs": _i("Thời gian chờ tối đa (ms) cho `wait_for`. Mặc định 0 (chạy thông minh không giới hạn thời gian miễn hệ thống/mạng vẫn đang xử lý, và tự thức dậy ngay nếu có lỗi hoặc bị treo)"),
                        "text": _s("Nội dung văn bản cần điền"),
                        "message": _s("Nội dung tin nhắn Q-Group (cho send_qgroup_message / broadcast_qgroup_message) hoặc lời nhắn làm quen (cho send_friend_request)"),
                        "scope": _s("Phạm vi phát sóng cho broadcast_qgroup_message: 'all' (tất cả bạn bè & nhóm), 'all_friends' (toàn bộ bạn bè), hoặc 'all_groups' (toàn bộ nhóm Q-Group)"),
                        "targetId": _s("ID phòng Q-Group hoặc ID đối tượng (lấy từ danh sách thực tế nếu có)"),
                        "targetEmail": _s("Email đối tác Q-Group hoặc người nhận lời mời kết bạn"),
                        "targetName": _s("Tên người dùng / bạn bè / nhóm nhận tin (cho unfriend, call_huddle, send_qgroup_message, send_friend_request)"),
                        "requestId": _s("ID lời mời kết bạn (lấy từ list_friend_requests cho respond_friend_request)"),
                        "senderEmail": _s("Email người gửi lời mời kết bạn (cho respond_friend_request)"),
                        "senderName": _s("Tên người gửi lời mời kết bạn (cho respond_friend_request)"),
                        "decision": _s("Quyết định xử lý lời mời kết bạn cho respond_friend_request: 'accept' hoặc 'reject'"),
                        "groupName": _s("Tên nhóm Q-Group (cho leave_group hoặc create_qgroup)"),
                        "department": _s("Khoa / Bộ môn của nhóm Q-Group mới (cho create_qgroup)"),
                        "description": _s("Mô tả nhóm Q-Group mới (cho create_qgroup)"),
                        "joinPolicy": _s("Chính sách tham gia nhóm Q-Group cho create_qgroup: 'open' hoặc 'approval'"),
                        "memberEmails": _arr(_s("Email thành viên mời vào nhóm"), "Danh sách email thành viên mời ban đầu (cho create_qgroup)"),
                        "documentId": _s("ID giáo trình trong thư viện (lấy từ list_documents cho open_document_preview, delete_document)"),
                        "documentName": _s("Tên giáo trình trong thư viện (cho open_document_preview, delete_document)"),
                        "pageNumber": _i("Số trang muốn mở tới khi xem trước giáo trình (cho open_document_preview)"),
                        "bankAction": _s("Thao tác trong Ngân hàng đề cho manage_question_bank: 'view', 'export', 'delete', 'filter', hoặc 'reshuffle'"),
                        "examId": _s("ID đề thi đã lưu (lấy từ list_saved_exams/inspect_saved_exam cho manage_question_bank)"),
                        "examTitle": _s("Tiêu đề đề thi mục tiêu (cho manage_question_bank)"),
                        "format": _s("Định dạng xuất khi bankAction='export': 'docx', 'pdf', hoặc 'bundle'"),
                        "keyword": _s("Từ khóa lọc câu hỏi/đề thi khi bankAction='filter'"),
                        "reviewAction": _s("Thao tác duyệt câu hỏi ở Bước 3 cho review_workspace_action: 'approve', 'reject', 'approve_all', 'select_question', hoặc 'proceed_to_bank'"),
                        "questionId": _s("ID câu hỏi đang thao tác ở màn Review (cho review_workspace_action)"),
                        "questionIndex": _i("Số thứ tự câu hỏi 1-based ở màn Review (cho review_workspace_action)"),
                        "postId": _s("ID bài viết diễn đàn (nếu edit_post, delete_post, like_comment_post, share_post)"),
                        "title": _s("Tiêu đề bài viết diễn đàn"),
                        "postTitle": _s("Tiêu đề bài viết diễn đàn mục tiêu"),
                        "content": _s("Nội dung bài viết hoặc phần nội dung nối thêm (nếu post_forum hoặc edit_post)"),
                        "mode": _s("Chế độ sửa bài cho edit_post: 'append' (nối thêm vào cuối bài cũ) hoặc 'replace' (thay toàn bộ)"),
                        "commentText": _s("Nội dung bình luận bài viết (nếu like_comment_post)"),
                        "commentId": _s("ID bình luận cần xóa trên Diễn đàn (lấy từ list_forum_posts, nếu delete_forum_comment)"),
                        "recipientId": _s("ID nhóm/người nhận chia sẻ (nếu share_post)"),
                        "recipientEmail": _s("Email người nhận chia sẻ (nếu share_post)"),
                        "recipientName": _s("Tên người nhận hoặc nhóm nhận chia sẻ (nếu share_post)"),
                        "note": _s("Lời nhắn kèm khi chia sẻ bài viết (share_post) hoặc ghi chú duyệt/từ chối (review_workspace_action)"),
                        "tab": _s("Tên tab muốn mở (vd: 'faq', 'my_tickets', 'create_ticket' cho open_support_tab)"),
                        "planCode": _s("Mã gói muốn nâng cấp (nếu open_pricing: 'PRO_MONTH', 'PRO_YEAR', 'ENTERPRISE')"),
                        "bookName": _s("Tên giáo trình (nếu exam_generation)"),
                        "questionCount": _i("Số lượng câu hỏi (nếu exam_generation)"),
                        "chapterTitle": _s("Tên chương / phạm vi (nếu exam_generation)"),
                        "bloomRatio": _s("Chuỗi hoặc JSON tỉ lệ Bloom (nếu exam_generation)"),
                        "pedagogicalPrompt": _s("Chỉ dẫn sư phạm tùy chỉnh (nếu exam_generation)"),
                    }),
                },
                required=["targetScreen", "intentSummary", "actionType"],
            ),
        ),
    ]
    if allowed_tools is not None:
        allow_set = {str(x).strip() for x in allowed_tools if str(x).strip()}
        if allow_set:
            filtered = [fd for fd in decls if fd.name in allow_set]
            if filtered:
                decls = filtered
    return genai.protos.Tool(function_declarations=decls)
