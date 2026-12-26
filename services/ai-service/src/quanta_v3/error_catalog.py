# -*- coding: utf-8 -*-
"""
Quanta v3 — Centralized Error Catalog & User-Facing Error Sanitizer (`error_catalog.py`):
- Single source of truth cho toàn bộ mã lỗi in hoa trong `quanta_v3` (`INTERNAL_ERR_CODE_VI_MAP`).
- Làm sạch lỗi HTTP_xxx / Pydantic JSON / SERVICE_UNAVAILABLE thành thông báo tiếng Việt thân thiện.
- Che giấu ngoại lệ SDK thô ở `orchestrator.py` (`format_orchestrator_exception_reply`).
"""

from __future__ import annotations

import re
from typing import Dict, Tuple

SUPPORTED_EXAM_EXPORT_FORMATS: Tuple[str, ...] = (
    "docx", "pdf", "qti", "zip", "bundle", "print", "save", "omr",
)

INTERNAL_ERR_CODE_VI_MAP: Dict[str, str] = {
    # Ambiguity & entity lookup
    "AMBIGUOUS_COMMENT": "Tìm thấy nhiều bình luận khớp yêu cầu. Thầy/Cô vui lòng nêu rõ bình luận cần thao tác ạ.",
    "AMBIGUOUS_DOCUMENT": "Tìm thấy nhiều giáo trình khớp tên. Thầy/Cô vui lòng nêu rõ tên đầy đủ của giáo trình cần thao tác ạ.",
    "AMBIGUOUS_FRIEND_REQUEST": "Đang có nhiều lời mời kết bạn trùng hoặc gần giống nhau; Thầy/Cô vui lòng nêu rõ họ tên hoặc email người cần xử lý.",
    "AMBIGUOUS_LECTURER": "Tìm thấy nhiều giảng viên trùng tên; Thầy/Cô vui lòng nêu rõ họ tên đầy đủ hoặc email giảng viên cần thao tác ạ.",
    "AMBIGUOUS_QGROUP_TARGET": "Tìm thấy nhiều nhóm/hội thoại Q-Group khớp tên; Thầy/Cô vui lòng nêu rõ tên đầy đủ của nhóm hoặc người nhận ạ.",
    "AMBIGUOUS_STUDENT_MEMBER": "Tìm thấy nhiều sinh viên trùng hoặc gần giống tên; Thầy/Cô vui lòng nêu rõ họ tên đầy đủ hoặc email sinh viên ạ.",
    "AMBIGUOUS_STUDY_GROUP": "Tìm thấy nhiều lớp học tập khớp tên; Thầy/Cô vui lòng nêu rõ tên lớp học tập cần thao tác ạ.",
    "COMMENT_NOT_FOUND": "Không tìm thấy bình luận cần thao tác trong bài viết này.",
    "DOCUMENT_NOT_FOUND": "Không tìm thấy giáo trình tương ứng trong thư viện của Thầy/Cô.",
    "ENTITY_NOT_FOUND": "Không tìm thấy đối tượng yêu cầu trong hệ thống.",
    "EXAM_NOT_FOUND": "Không tìm thấy đề thi tương ứng trong Ngân hàng Đề của Thầy/Cô.",
    "FAQ_ARTICLE_NOT_FOUND": "Không tìm thấy bài viết hướng dẫn (FAQ) tương ứng trong Trung tâm Hỗ trợ.",
    "LECTURER_NOT_FOUND": "Không tìm thấy giảng viên phù hợp trong danh bạ hệ thống.",
    "ORDER_NOT_FOUND": "Không tìm thấy đơn hàng thanh toán tương ứng.",
    "POST_NOT_FOUND": "Không tìm thấy bài viết tương ứng trên Diễn đàn Học thuật.",
    "PROFILE_NOT_FOUND": "Không tìm thấy thông tin hồ sơ tài khoản hiện tại.",
    "QGROUP_PREVIEW_NOT_FOUND": "Không tìm thấy nhóm Q-Group theo mã hoặc đường dẫn xem trước này.",
    "QGROUP_TARGET_NOT_FOUND": "Không tìm thấy người bạn hoặc nhóm Q-Group tương ứng trong danh sách hiện có của Thầy/Cô.",
    "STUDY_GROUP_PREVIEW_NOT_FOUND": "Không tìm thấy lớp học tập theo mã tham gia hoặc đường dẫn xem trước này.",
    "TICKET_NOT_FOUND": "Không tìm thấy phiếu hỗ trợ tương ứng.",
    # Permissions & auth
    "CANNOT_INVITE_STUDENT_AS_LECTURER": "Tính năng mời giảng viên chỉ áp dụng cho giảng viên; để thêm sinh viên, hãy gửi mã tham gia lớp học cho sinh viên.",
    "DOCUMENT_PERMISSION_DENIED": "Thầy/Cô không có quyền thực hiện thao tác này trên giáo trình đã chọn.",
    "FORBIDDEN_ADMIN_SCOPE": "Thao tác này chỉ dành cho quản trị viên hệ thống.",
    "FORUM_PERMISSION_DENIED": "Thầy/Cô không có quyền chỉnh sửa hoặc xóa nội dung này trên Diễn đàn Học thuật.",
    "POLICY_REFUSAL": "Yêu cầu này hiện không thuộc phạm vi hỗ trợ an toàn của Quanta ạ.",
    "QGROUP_OWNER_REQUIRED": "Chỉ chủ nhóm Q-Group mới có quyền thực hiện thao tác này.",
    "QGROUP_PERMISSION_DENIED": "Thầy/Cô chưa là thành viên của nhóm hoặc hội thoại Q-Group này.",
    "STUDY_GROUP_STAFF_REQUIRED": "Chỉ giảng viên phụ trách hoặc quản trị viên của lớp học tập mới có quyền thực hiện thao tác này.",
    "UNAUTHENTICATED": "Thầy/Cô vui lòng đăng nhập tài khoản để thực hiện thao tác này ạ.",
    "UNSAFE_ACTION": "Thao tác này chưa được phép thực thi tự động vì lý do an toàn dữ liệu.",
    # Maintenance, quota & service availability
    "AUDIT_LOGS_UNAVAILABLE": "Dịch vụ nhật ký kiểm tra câu hỏi tạm thời chưa phản hồi. Thầy/Cô vui lòng thử lại sau ạ.",
    "EXAM_ACTIVITIES_UNAVAILABLE": "Chưa thể tải hoạt động đề thi gần đây lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "DOCUMENT_RESOLVE_SIMILAR_FAILED": "Chưa thể xử lý xác nhận giáo trình trùng nội dung lúc này. Thầy/Cô vui lòng thử lại sau ít giây ạ.",
    "EXAM_ANALYTICS_UNAVAILABLE": "Chưa thể tải số liệu thống kê đề thi lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "EXAM_BLOOM_UNAVAILABLE": "Chưa thể tải phân bố mức độ Bloom lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "EXAM_DASHBOARD_UNAVAILABLE": "Chưa thể tải bảng tổng quan đề thi lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "EXAM_EXPORT_UNAVAILABLE": "Dịch vụ xuất tệp đề thi tạm thời gián đoạn. Thầy/Cô vui lòng thử lại sau ít giây ạ.",
    "EXAM_SUBJECTS_UNAVAILABLE": "Chưa thể tải danh sách môn học lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "FAQ_UNAVAILABLE": "Dịch vụ hướng dẫn (FAQ) tạm thời gián đoạn. Thầy/Cô vui lòng thử lại sau ạ.",
    "MODULE_IN_MAINTENANCE": "Tính năng này hiện đang tạm bảo trì. Thầy/Cô vui lòng thử lại sau ạ.",
    "ORIGINAL_FILE_MISSING_404": "Tệp gốc của giáo trình hiện không còn trên máy chủ lưu trữ.",
    "PAYMENT_AUTO_DETECT_PENDING": "Hệ thống chưa ghi nhận giao dịch chuyển khoản mới cho đơn hàng này. Thầy/Cô vui lòng chờ vài giây sau khi thanh toán rồi kiểm tra lại ạ.",
    "PREFERENCES_UNAVAILABLE": "Chưa thể tải cấu hình tùy chọn cá nhân lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "QUOTA_EXHAUSTED": "Tài khoản hiện đã hết hạn mức sử dụng token AI cho chu kỳ này.",
    "SERVICE_UNAVAILABLE": "Dịch vụ nền tảng tạm thời gián đoạn kết nối. Thầy/Cô vui lòng thử lại sau ít giây ạ.",
    "SUBSCRIPTION_UNAVAILABLE": "Chưa thể tải thông tin gói cước hiện tại. Thầy/Cô vui lòng thử lại sau ạ.",
    "STUDY_GROUP_LIST_FAILED": "Chưa thể tải danh sách lớp học tập lúc này. Thầy/Cô vui lòng thử lại sau ít giây ạ.",
    "SUPPORT_UNREAD_UNAVAILABLE": "Chưa thể tải số lượng phản hồi hỗ trợ chưa đọc lúc này.",
    "TICKETS_UNAVAILABLE": "Dịch vụ phiếu hỗ trợ tạm thời chưa phản hồi. Thầy/Cô vui lòng thử lại sau ạ.",
    # Explicit state & validation
    "AVATAR_PERSISTENCE_FAILED": "Chưa lưu được ảnh đại diện mới lên hồ sơ tài khoản, Thầy/Cô vui lòng thử lại.",
    "BIO_TOO_LONG": "Phần giới thiệu bản thân vượt quá giới hạn 2000 ký tự.",
    "CAPABILITY_DISCOVER_LIMIT_REACHED": "Đã đạt giới hạn tra cứu công cụ trong lượt này; vui lòng nêu rõ hơn yêu cầu của Thầy/Cô ạ.",
    "EXPLICIT_MUTE_STATE_REQUIRED": "Thầy/Cô vui lòng nêu rõ muốn tắt hay bật lại thông báo ạ.",
    "EXPLICIT_PIN_STATE_REQUIRED": "Thầy/Cô vui lòng nêu rõ muốn ghim hay bỏ ghim hội thoại ạ.",
    "EXACT_EMAIL_REQUIRED": "Để bảo vệ quyền riêng tư, Thầy/Cô vui lòng nhập chính xác địa chỉ email đầy đủ để tìm hoặc gửi lời mời kết bạn tới người chưa từng kết nối ạ.",
    "EXACT_ROOM_CODE_REQUIRED": "Để tham gia nhóm hoặc lớp học tập chưa kết nối, Thầy/Cô vui lòng nhập chính xác mã phòng ạ.",
    "NOT_FRIENDS_NO_CONVERSATION": "Thầy/Cô chưa kết bạn với người dùng này nên chưa có hộp thoại Q-Group để mở hoặc gọi Huddle. Vui lòng nhập chính xác địa chỉ email để gửi lời mời kết bạn trước ạ.",
    "UNFRIENDED_HUDDLE_REFRIEND_REQUIRED": "Thầy/Cô và đồng nghiệp này đã hủy kết bạn nên hiện chỉ nhắn tin được trong hộp thoại cũ, chỉ gọi Huddle được khi đang là bạn bè. Thầy/Cô có thể gửi lời mời kết bạn lại và chờ đối phương đồng ý để gọi Huddle ạ.",
    "UPSTREAM_TIMEOUT": "Cổng dịch vụ đối tác phản hồi quá thời gian chờ. Thầy/Cô vui lòng kiểm tra lại trạng thái trước khi thử lại ạ.",
    "NO_QUESTIONS_TO_SAVE": "Chưa có câu hỏi nào trong phiên làm việc hiện tại để lưu thành đề thi. Thầy/Cô vui lòng tạo hoặc mở bộ câu hỏi trước ạ.",
    "SAVE_EXAM_FAILED": "Chưa lưu được đề thi vào Kho Đề thi chính thức. Thầy/Cô vui lòng thử lại sau ít giây ạ.",
    "FREE_PLAN_NO_ORDER_REQUIRED": "Gói Trải Nghiệm (FREE) là gói miễn phí mặc định, không cần tạo đơn hàng thanh toán ạ.",
    "GEMINI_SERVICE_UNAVAILABLE": "Dịch vụ AI Gemini hiện đang tạm thời quá tải hoặc gián đoạn. Thầy/Cô vui lòng thử gửi lại sau ít giây giúp em ạ.",
    "INTERNAL_METADATA_LEAK": "Hệ thống đã chặn một thông tin kỹ thuật nội bộ không phù hợp để hiển thị.",
    "INVALID_AVATAR_URL": "Đường dẫn ảnh đại diện không hợp lệ; hệ thống chỉ chấp nhận ảnh đã tải lên thực tế hoặc URL hợp lệ.",
    "INVALID_BLOOM_RATIO": "Tỷ lệ phân bổ mức độ nhận thức (Biết/Hiểu/Vận dụng/Phân tích) chưa hợp lệ.",
    "INVALID_BOOL_PARAM": "Giá trị bật/tắt (true/false) chưa hợp lệ.",
    "INVALID_CODE_COUNT": "Số lượng mã đề cần trộn chưa hợp lệ (phải từ 1 đến 24).",
    "INVALID_ENTITY_ID_IS_UI_TESTID": "Mã đối tượng vừa truyền là định danh phần tử giao diện chứ không phải mã dữ liệu thực thể. Em cần tra cứu đúng mã dữ liệu thật trước khi thao tác ạ.",
    "INVALID_EXPORT_DURATION": "Thời gian làm bài xuất đề chưa hợp lệ.",
    "INVALID_FRIEND_DECISION": "Lựa chọn xử lý lời mời kết bạn chưa hợp lệ (chỉ chấp nhận đồng ý hoặc từ chối).",
    "INVALID_INVITATION_DECISION": "Lựa chọn xử lý lời mời vào nhóm chưa hợp lệ.",
    "INVALID_JOIN_DECISION": "Lựa chọn duyệt yêu cầu tham gia nhóm chưa hợp lệ.",
    "INVALID_LIMIT": "Số lượng bản ghi yêu cầu vượt quá giới hạn cho phép.",
    "INVALID_MAX_RESULTS": "Số lượng kết quả tìm kiếm yêu cầu chưa hợp lệ.",
    "INVALID_MEMBER_ACTION": "Thao tác quản lý thành viên lớp học tập chưa hợp lệ.",
    "INVALID_OFFSET": "Vị trí bắt đầu phân trang chưa hợp lệ.",
    "INVALID_PAGE_RANGE": "Khoảng trang tài liệu cần đọc chưa hợp lệ.",
    "INVALID_PHONE_NUMBER": "Số điện thoại chưa đúng định dạng (4–20 ký tự hợp lệ).",
    "INVALID_QUESTION_COUNT": "Số lượng câu hỏi yêu cầu chưa hợp lệ.",
    "INVALID_QUESTION_INDEX": "Số thứ tự câu hỏi chưa hợp lệ (phải là số nguyên dương từ 1 trở lên).",
    "INVALID_RATING": "Đánh giá CSAT phải là số sao từ 1 đến 5.",
    "INVALID_RESOLVE_ACTION": "Lựa chọn xử lý giáo trình trùng nội dung chưa hợp lệ (chỉ chấp nhận ghép vào Đời sách, lưu độc lập hoặc hủy dùng bản cũ).",
    "INVALID_REVIEW_ACTION": "Thao tác duyệt câu hỏi này chưa được hỗ trợ ở Bước 3.",
    "INVALID_TARGET_SCREEN": "Màn hình đích yêu cầu không tồn tại trên hệ thống.",
    "INVALID_TICKET_STATUS": "Trạng thái phiếu hỗ trợ yêu cầu chưa hợp lệ.",
    "INVALID_TOP_K": "Số lượng kết quả trích xuất (top_k) chưa hợp lệ.",
    "INVALID_VOUCHER": "Mã giảm giá không hợp lệ, đã hết hạn hoặc không áp dụng cho gói này.",
    "NO_ACTIVE_BOOK": "Chưa có giáo trình nào được chọn hoặc tải lên thư viện. Thầy/Cô vui lòng chọn giáo trình trước ạ.",
    "NO_PENDING_FRIEND_REQUEST": "Hiện không có lời mời kết bạn nào đang chờ xử lý tương ứng với yêu cầu này.",
    "NO_QGROUP_RECIPIENTS": "Không tìm thấy người nhận hoặc nhóm Q-Group nào để gửi tin nhắn.",
    "NO_QUESTIONS_FOR_VARIANTS": "Hiện chưa có câu hỏi nào để trộn mã đề thi.",
    "NO_QUESTIONS_IN_REVIEW": "Hiện chưa có câu hỏi nào trong phiên duyệt Bước 3 để thao tác.",
    "NO_QUESTIONS_TO_EXPORT": "Hiện chưa có đề thi đã lưu hoặc câu hỏi đã duyệt ở Bước 4 Ngân hàng Đề để xuất.",
    "PRECONDITION_FAILED": "Chưa đủ điều kiện dữ liệu để thực hiện thao tác này.",
    "QUESTION_COUNT_MISMATCH": "Tổng số lượng câu hỏi theo từng loại chưa khớp với tổng số câu hỏi yêu cầu.",
    "READ_ONLY_GUARD_BLOCKED": "Thao tác ghi dữ liệu không được phép chạy trong bước đọc thông tin.",
    "READ_FAILED": "Chưa thể đọc dữ liệu cần thiết lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "TOOL_NOT_FOUND": "Công cụ thao tác được chọn hiện chưa sẵn sàng trong hệ thống.",
    "UI_ELEMENT_NOT_VISIBLE": "Nút hoặc vùng thao tác này hiện đang ẩn trong menu hoặc hộp thoại chưa mở trên màn hình.",
    "UI_ELEMENT_OFF_SCREEN": "Nút hoặc vùng thao tác này không nằm trên màn hình hiện tại; cần chuyển tới đúng màn hình trước khi bấm.",
    "UI_VALIDATION_ERROR": "Chưa thể thực hiện thao tác giao diện vừa rồi do thiếu thông tin hoặc chưa đúng ngữ cảnh.",
    "UNKNOWN_V3_TOOL": "Chức năng được chọn hiện chưa có trong hệ thống.",
    "USE_QGROUP_TOOL_FOR_QG": "Mã nhóm Q-Group cần thao tác qua công cụ Q-Group thay vì lớp học tập sinh viên.",
    "USE_STUDY_GROUP_TOOL_FOR_SGRP": "Mã nhóm lớp học tập cần thao tác qua công cụ quản lý Lớp học tập thay vì nhóm chat Q-Group.",
    "VARIABLE_BINDING_ERROR": "Chưa nối được mã đối tượng từ bước tra cứu trước. Thầy/Cô vui lòng thử lại ạ.",
    # Missing required params
    "MISSING_ANNOUNCEMENT_TITLE": "Thầy/Cô vui lòng cung cấp tiêu đề thông báo trước khi đăng lên lớp học tập ạ.",
    "MISSING_APPEAL_REASON": "Thầy/Cô vui lòng nêu rõ lý do kháng nghị giáo trình ạ.",
    "MISSING_ARTICLE_ID": "Chưa xác định được bài viết hướng dẫn (FAQ) cần đánh giá.",
    "MISSING_ASSIGNMENT_ID": "Chưa xác định được bài giao cần thao tác.",
    "MISSING_ATTEMPT_ID": "Chưa xác định được bài làm sinh viên cần thao tác.",
    "MISSING_BOOK_TARGET": "Thầy/Cô vui lòng cho biết rõ giáo trình cần sử dụng ạ.",
    "MISSING_BOOL_PARAM": "Thầy/Cô vui lòng nêu rõ muốn bật hay tắt thiết lập này ạ.",
    "MISSING_COMMENT_CONTENT": "Thầy/Cô vui lòng nhập nội dung bình luận trước khi gửi ạ.",
    "MISSING_DOCUMENT_ID": "Chưa xác định được mã giáo trình cần thao tác.",
    "MISSING_DOCUMENT_TARGET": "Thầy/Cô vui lòng cho biết rõ tên hoặc mã giáo trình cần thao tác ạ.",
    "MISSING_EDIT_CONTENT": "Thầy/Cô vui lòng cung cấp nội dung mới cần cập nhật ạ.",
    "MISSING_EMOJI": "Thầy/Cô vui lòng chọn biểu tượng cảm xúc cần thả ạ.",
    "MISSING_EXAM_ID": "Chưa xác định được đề thi cần thao tác.",
    "MISSING_GROUP_CODE": "Thầy/Cô vui lòng nhập mã tham gia hoặc mã nhóm cần xem trước ạ.",
    "MISSING_GROUP_ID": "Chưa xác định được lớp học tập hoặc nhóm mục tiêu cần thao tác; Thầy/Cô vui lòng nêu rõ tên lớp/nhóm ạ.",
    "MISSING_GROUP_NAME": "Thầy/Cô vui lòng cho biết tên nhóm hoặc lớp học tập muốn tạo ạ.",
    "MISSING_INVITATION_ID": "Chưa xác định được lời mời vào nhóm cần xử lý.",
    "MISSING_ISSUE_DETAILS": "Thầy/Cô vui lòng mô tả chi tiết sự cố (tối thiểu 15 ký tự) để lập phiếu hỗ trợ ạ.",
    "MISSING_JOIN_CODE": "Thầy/Cô vui lòng cung cấp mã tham gia lớp học tập ạ.",
    "MISSING_MANUAL_GRADES": "Chưa có dữ liệu điểm chấm thủ công để lưu.",
    "MISSING_MEDIA_ATTACHMENT": "Em chưa tìm thấy ảnh hoặc tệp đính kèm trong hội thoại gần đây. Thầy/Cô gửi lại ảnh hoặc tệp giúp em nhé ạ.",
    "MISSING_MEMBER_EMAIL": "Thầy/Cô vui lòng cung cấp email thành viên cần thao tác ạ.",
    "MISSING_MEMBER_ID": "Chưa xác định được thành viên lớp học tập cần thao tác.",
    "MISSING_MESSAGE_CONTENT": "Thầy/Cô vui lòng nhập nội dung tin nhắn trước khi gửi ạ.",
    "MISSING_MESSAGE_ID": "Chưa xác định được tin nhắn cụ thể cần thao tác.",
    "MISSING_NEW_OWNER_EMAIL": "Thầy/Cô vui lòng cho biết email thành viên nhận quyền chủ nhóm mới ạ.",
    "MISSING_ORDER_ID": "Chưa xác định được mã đơn hàng thanh toán cần kiểm tra.",
    "MISSING_PATCH_FIELDS": "Thầy/Cô vui lòng cho biết cụ thể nội dung cần chỉnh sửa ở câu hỏi ạ.",
    "MISSING_PLAN_ID": "Thầy/Cô vui lòng chọn gói cước muốn nâng cấp ạ.",
    "MISSING_POST_CONTENT": "Thầy/Cô vui lòng nhập nội dung bài viết trước khi đăng lên Diễn đàn ạ.",
    "MISSING_POST_ID": "Chưa xác định được bài viết Diễn đàn cần thao tác.",
    "MISSING_PREFERENCES": "Chưa có tùy chọn cá nhân nào được cung cấp để lưu.",
    "MISSING_PROFILE_FIELDS": "Thầy/Cô vui lòng cho biết thông tin hồ sơ cần cập nhật ạ.",
    "MISSING_QGROUP_TARGET": "Thầy/Cô vui lòng cho biết rõ tên người bạn hoặc nhóm Q-Group cần thao tác ạ.",
    "MISSING_QUERY": "Thầy/Cô vui lòng nhập từ khóa cần tìm kiếm ạ.",
    "MISSING_QUESTION_ID": "Chưa xác định được mã hoặc số thứ tự câu hỏi cần thao tác.",
    "MISSING_QUESTION_TEXT": "Thầy/Cô vui lòng cung cấp nội dung câu hỏi mới cần thêm ạ.",
    "MISSING_RECIPIENT_EMAIL": "Thầy/Cô vui lòng cung cấp email người nhận ạ.",
    "MISSING_REPLY_MESSAGE": "Thầy/Cô vui lòng nhập nội dung phản hồi trước khi gửi ạ.",
    "MISSING_REPORT_REASON": "Thầy/Cô vui lòng nêu rõ lý do báo cáo tài liệu ạ.",
    "MISSING_REQUIRED_PARAM": "Yêu cầu còn thiếu một số thông tin bắt buộc. Thầy/Cô vui lòng nêu rõ hơn giúp em ạ.",
    "MISSING_SEARCH_QUERY": "Thầy/Cô vui lòng nhập từ khóa cần tra cứu ạ.",
    "MISSING_SHARE_TARGET": "Thầy/Cô vui lòng cho biết nơi muốn chia sẻ bài viết ạ.",
    "MISSING_TARGET_EMAIL": "Thầy/Cô vui lòng cung cấp email người nhận ạ.",
    "MISSING_TARGET_ID": "Chưa xác định được người nhận hoặc nhóm Q-Group mục tiêu trong danh sách của Thầy/Cô.",
    "MISSING_TARGET_SCREEN": "Chưa xác định được màn hình đích cần mở.",
    "MISSING_TICKET_ID": "Chưa xác định được mã phiếu hỗ trợ cần thao tác.",
    "MISSING_UPDATE_FIELDS": "Chưa có trường thông tin nào được cung cấp để cập nhật.",
    "MISSING_VOUCHER_CODE": "Thầy/Cô vui lòng nhập mã giảm giá cần kiểm tra ạ.",
    "MISSING_WAIT_TARGET": "Chưa xác định được thành phần giao diện cần chờ hoàn tất.",
    # Action failure fallbacks
    "ASSIGN_EXAM_FAILED": "Chưa thể giao đề thi cho lớp học tập lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "ATTEMPT_REVIEW_FAILED": "Chưa thể tải chi tiết bài làm sinh viên lúc này.",
    "AUTO_SUGGEST_FAILED": "Chưa thể gợi ý bài viết hướng dẫn tự động lúc này.",
    "BOOKMARK_POST_FAILED": "Chưa thể cập nhật trạng thái lưu bài viết trên Diễn đàn lúc này.",
    "CLEAR_MESSAGES_FAILED": "Chưa thể xóa lịch sử tin nhắn lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "CREATE_ORDER_FAILED": "Chưa thể khởi tạo đơn hàng thanh toán lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "CREATE_QUESTION_FAILED": "Chưa thể thêm câu hỏi mới vào Ngân hàng Đề lúc này.",
    "CREATE_STUDY_GROUP_FAILED": "Chưa thể tạo lớp học tập mới lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "CREATE_TICKET_FAILED": "Chưa thể tạo và gửi phiếu hỗ trợ tới hệ thống lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "DELETE_ASSIGNMENT_FAILED": "Chưa thể xóa bài giao lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "DELETE_COMMENT_FAILED": "Chưa thể xóa bình luận trên Diễn đàn lúc này.",
    "DELETE_EXAM_FAILED": "Chưa thể xóa đề thi khỏi Ngân hàng Đề lúc này.",
    "DELETE_QUESTION_FAILED": "Chưa thể xóa hoặc loại bỏ câu hỏi lúc này.",
    "DELETE_STUDY_GROUP_FAILED": "Chưa thể xóa lớp học tập lúc này.",
    "DELETE_STUDY_MESSAGE_FAILED": "Chưa thể xóa tin nhắn trong lớp học tập lúc này.",
    "DOCUMENT_DELETE_FAILED": "Chưa thể xóa giáo trình khỏi thư viện lúc này.",
    "DOCUMENT_HOD_APPROVE_FAILED": "Chưa thể duyệt giáo trình ở cấp Trưởng bộ môn lúc này.",
    "DOCUMENT_REPORT_FAILED": "Chưa thể gửi báo cáo vi phạm cho giáo trình lúc này.",
    "DOCUMENT_UPDATE_FAILED": "Chưa thể cập nhật thông tin giáo trình lúc này.",
    "DOC_DASHBOARD_SUMMARY_FAILED": "Chưa thể tải tổng quan thư viện giáo trình lúc này.",
    "DOC_PREFLIGHT_FAILED": "Chưa thể kiểm tra tình trạng sẵn sàng của giáo trình lúc này.",
    "DOC_PROGRESS_FAILED": "Chưa thể tải tiến độ xử lý giáo trình lúc này.",
    "DOC_VERSIONS_FAILED": "Chưa thể tải danh sách phiên bản giáo trình lúc này.",
    "EDIT_COMMENT_FAILED": "Chưa thể cập nhật bình luận trên Diễn đàn lúc này.",
    "EDIT_STUDY_MESSAGE_FAILED": "Chưa thể sửa tin nhắn trong lớp học tập lúc này.",
    "EXAM_EXPORT_FAILED": "Chưa thể xuất tệp đề thi lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "FAQ_VOTE_FAILED": "Chưa thể ghi nhận đánh giá hữu ích cho bài hướng dẫn lúc này.",
    "FRIEND_REQUEST_FAILED": "Chưa thể gửi lời mời kết bạn trên Q-Group lúc này.",
    "GENERATE_VARIANTS_FAILED": "Chưa thể trộn mã đề thi lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    "GRADE_MANUAL_FAILED": "Chưa thể lưu điểm chấm thủ công cho bài làm lúc này.",
    "JOIN_STUDY_GROUP_FAILED": "Chưa thể tham gia lớp học tập với mã này. Thầy/Cô vui lòng kiểm tra lại mã tham gia ạ.",
    "LEAVE_STUDY_GROUP_FAILED": "Chưa thể rời khỏi lớp học tập lúc này.",
    "LOCK_ATTEMPT_FAILED": "Chưa thể khóa bài làm sinh viên lúc này.",
    "MARK_READ_FAILED": "Chưa thể đánh dấu đã đọc hội thoại lúc này.",
    "MEMBER_ACTION_FAILED": "Chưa thể cập nhật trạng thái thành viên lớp học tập lúc này.",
    "PATCH_QUESTION_FAILED": "Chưa thể cập nhật nội dung câu hỏi lúc này.",
    "PIN_MESSAGE_FAILED": "Chưa thể ghim hoặc bỏ ghim tin nhắn Q-Group lúc này.",
    "PIN_STUDY_MESSAGE_FAILED": "Chưa thể ghim hoặc bỏ ghim tin nhắn lớp học tập lúc này.",
    "PREFERENCES_SYNC_FAILED": "Chưa thể đồng bộ tùy chọn cá nhân lên máy chủ. Thầy/Cô vui lòng thử lại sau ít giây ạ.",
    "PROFILE_UPDATE_FAILED": "Chưa thể lưu thay đổi hồ sơ tài khoản lúc này.",
    "REACT_STUDY_MESSAGE_FAILED": "Chưa thể thả cảm xúc cho tin nhắn lớp học tập lúc này.",
    "RECALL_MESSAGE_FAILED": "Chưa thể thu hồi tin nhắn Q-Group lúc này.",
    "REVOKE_SESSIONS_FAILED": "Chưa thể thu hồi các phiên đăng nhập khác lúc này.",
    "SHARE_EMAIL_FAILED": "Chưa thể gửi email chia sẻ giáo trình lúc này.",
    "TICKET_FEEDBACK_FAILED": "Chưa thể gửi đánh giá chất lượng hỗ trợ lúc này.",
    "TICKET_REPLY_FAILED": "Chưa thể gửi phản hồi vào phiếu hỗ trợ lúc này.",
    "TICKET_STATUS_UPDATE_FAILED": "Chưa thể cập nhật trạng thái phiếu hỗ trợ lúc này.",
    "TOGGLE_ASSIGNMENT_FAILED": "Chưa thể đóng hoặc mở lại bài giao lúc này.",
    "UPDATE_STUDY_GROUP_FAILED": "Chưa thể cập nhật thông tin lớp học tập lúc này.",
    "UPLOAD_FROM_CHAT_FAILED": "Chưa thể tải tệp từ hội thoại lên kho giáo trình lúc này. Thầy/Cô vui lòng thử lại sau ít giây ạ.",
    "UPLOAD_GUARD_STATUS_FAILED": "Chưa thể kiểm tra trạng thái giới hạn tải lên lúc này.",
    "USE_HUDDLE_UI_NOT_MESSAGE": "Thầy/Cô đang yêu cầu gọi điện hoặc Huddle chứ không phải gửi tin nhắn. Em không gửi tin nhắn thay thế; hãy mở phòng trò chuyện rồi bấm nút bắt đầu đàm thoại Huddle trên giao diện ạ.",
    "STUDY_GROUP_BROADCAST_EMPTY": "Thầy/Cô hiện chưa có lớp học tập nào để gửi thông báo hàng loạt ạ.",
    "STUDY_GROUP_BROADCAST_FAILED": "Chưa thể gửi thông báo tới các lớp học tập lúc này. Thầy/Cô vui lòng thử lại sau ạ.",
    # Unsupported variants
    "UNSUPPORTED_ACCOUNT_ACTION": "Thao tác tài khoản này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_BILLING_READ_ACTION": "Yêu cầu tra cứu gói cước hoặc hỗ trợ này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_CAPABILITY": "Yêu cầu này hiện nằm ngoài các chức năng hệ thống hỗ trợ.",
    "UNSUPPORTED_CHAT_MANAGE_ACTION": "Thao tác quản lý hội thoại Q-Group này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_DOC_ACTION": "Thao tác trên giáo trình này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_DOC_LIST_SCOPE": "Phạm vi tra cứu giáo trình này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_EXAM_LIST_SCOPE": "Phạm vi tra cứu đề thi này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_EXPORT_FORMAT": "Định dạng xuất đề thi này chưa được hỗ trợ (chỉ hỗ trợ Word, PDF, OMR, QTI, gói bundle, in ấn, lưu đề).",
    "UNSUPPORTED_FORUM_OPERATION": "Thao tác trên Diễn đàn Học thuật này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_MEMBERSHIP_OPERATION": "Thao tác thành viên nhóm Q-Group này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_PAYMENT_ACTION": "Thao tác thanh toán này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_QGROUP_FRIEND_ACTION": "Thao tác kết bạn Q-Group này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_QGROUP_GROUP_ACTION": "Thao tác quản lý nhóm Q-Group này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_STUDY_GROUP_ACTION": "Thao tác quản lý lớp học tập này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_STUDY_GROUP_SCOPE": "Phạm vi tra cứu lớp học tập này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_SUPPORT_MODE": "Chế độ thao tác phiếu hỗ trợ này hiện chưa được hỗ trợ.",
    "UNSUPPORTED_UI_ACTION": "Thao tác giao diện này hiện chưa được hỗ trợ.",
}

_VN_DIACRITIC_RE = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]", re.IGNORECASE)
_RAW_TECH_RE = re.compile(
    r"(\{|\}|\[|\]|traceback|exception|httpx|connecterror|readtimeout|internal server error|"
    r"bad request|unauthorized|forbidden|not found|unprocessable|bad gateway|service unavailable|"
    r"\b[A-Z][A-Z0-9_]{3,}\b)",
    re.IGNORECASE,
)
_HTTP_PREFIX_RE = re.compile(r"^HTTP_(\d{3})(?:\s*:\s*(.*))?$", re.DOTALL | re.IGNORECASE)
_HTTP_STATUS_VI_MAP: Dict[int, str] = {
    400: "Yêu cầu chưa hợp lệ. Thầy/Cô vui lòng kiểm tra lại thông tin và thử lại ạ.",
    401: "Phiên đăng nhập đã hết hạn hoặc chưa hợp lệ. Thầy/Cô vui lòng đăng nhập lại ạ.",
    403: "Thầy/Cô không có quyền thực hiện thao tác này.",
    404: "Không tìm thấy dữ liệu được yêu cầu trên hệ thống.",
    409: "Dữ liệu đang có xung đột trạng thái. Thầy/Cô vui lòng kiểm tra lại và thử lại ạ.",
    422: "Dữ liệu gửi lên chưa đầy đủ hoặc chưa đúng định dạng yêu cầu. Thầy/Cô vui lòng nêu rõ hơn giúp em ạ.",
    429: "Hệ thống đang tiếp nhận quá nhiều yêu cầu. Thầy/Cô vui lòng chờ ít giây rồi thử lại ạ.",
}


_INTERNAL_TOOL_NAME_RE = re.compile(
    r"`?\b(?:doc|exam|qgroup|forum|studyGroup|billing|support|account|payment|ui|web)\.[A-Za-z]+\b(?:\([^)]*\))?`?"
)


def _strip_tool_call_hints(text: str) -> str:
    cleaned = re.sub(
        r"(?:Hãy\s+)?(?:gọi|dùng)\s+`?\b(?:doc|exam|qgroup|forum|account|payment|support|billing|studyGroup|ui|web)\.[A-Za-z_]+\b(?:\([^)]*\))?`?\s*(?:hoặc)?",
        "Vui lòng kiểm tra lại hoặc",
        text,
        flags=re.IGNORECASE,
    )
    cleaned = _INTERNAL_TOOL_NAME_RE.sub("", cleaned)
    cleaned = re.sub(r"(?:\s*/\s*){2,}", " ", cleaned)
    cleaned = re.sub(r"\(\s*\)", "", cleaned)
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def sanitize_user_facing_error(err_text: str) -> str:
    """Làm sạch lỗi kỹ thuật trước khi hiển thị cho người dùng (chặn raw HTTP_xxx/JSON/SERVICE_UNAVAILABLE)."""
    msg = (err_text or "").strip()
    if not msg:
        return "Hệ thống tạm thời chưa thực hiện được thao tác này. Thầy/Cô vui lòng thử lại ạ."

    code_head = msg.split(":", 1)[0].strip().upper()
    if code_head == "SERVICE_UNAVAILABLE":
        return INTERNAL_ERR_CODE_VI_MAP["SERVICE_UNAVAILABLE"]
    if code_head == "MODULE_IN_MAINTENANCE":
        return INTERNAL_ERR_CODE_VI_MAP["MODULE_IN_MAINTENANCE"]

    http_m = _HTTP_PREFIX_RE.match(msg)
    if http_m:
        status_code = int(http_m.group(1))
        detail = (http_m.group(2) or "").strip()
        if re.search(r"^\s*\[\s*\{", detail):
            loc_fields = re.findall(r"['\"]loc['\"]\s*:\s*\[[^\]]*?['\"]([a-zA-Z0-9_]+)['\"]\s*\]", detail)
            field_hint = f" (thiếu thông tin: {', '.join(list(dict.fromkeys(loc_fields))[:4])})" if loc_fields else ""
            return f"Dữ liệu gửi lên chưa đầy đủ hoặc chưa đúng định dạng yêu cầu{field_hint}. Thầy/Cô vui lòng nêu rõ hơn giúp em ạ."
        if detail and _VN_DIACRITIC_RE.search(detail) and not re.search(r"(\{|\}|\[|\]|traceback|exception|http_\d{3})", detail, re.IGNORECASE):
            return _strip_tool_call_hints(detail)
        if status_code in _HTTP_STATUS_VI_MAP:
            return _HTTP_STATUS_VI_MAP[status_code]
        if status_code >= 500:
            return "Dịch vụ máy chủ tạm thời gặp sự cố. Thầy/Cô vui lòng thử lại sau ít giây ạ."
        return "Hệ thống tạm thời chưa thể xử lý yêu cầu này. Thầy/Cô vui lòng thử lại ạ."

    if code_head in INTERNAL_ERR_CODE_VI_MAP:
        return INTERNAL_ERR_CODE_VI_MAP[code_head]

    if _RAW_TECH_RE.search(msg) and not _VN_DIACRITIC_RE.search(msg):
        return "Hệ thống tạm thời chưa thực hiện được thao tác này. Thầy/Cô vui lòng thử lại ạ."

    cleaned = re.sub(r"\{[^{}]*\}", "", msg)
    return _strip_tool_call_hints(cleaned) or "Hệ thống tạm thời chưa thực hiện được thao tác này. Thầy/Cô vui lòng thử lại ạ."


def format_orchestrator_exception_reply(exc: Exception) -> Tuple[str, bool]:
    """Trả về `(user_facing_message, is_quota_429)` — TUYỆT ĐỐI KHÔNG chèn `str(exc)` thô vào lời thoại."""
    low = str(exc or "").lower()
    is_quota_429 = any(x in low for x in ("429", "quota", "resource_exhausted", "rate_limit_cooldown"))
    if is_quota_429:
        return (
            "Dạ hệ thống AI Gemini (Free Tier) vừa chạm giới hạn lượt gọi/phút tạm thời. "
            "Thầy/Cô vui lòng chờ khoảng 15–30 giây rồi gửi lại, hoặc bổ sung API Key dự phòng vào `GEMINI_API_KEYS` ạ.",
            True,
        )
    if isinstance(exc, TimeoutError) or any(x in low for x in ("turn_deadline_exceeded", "504", "deadline_exceeded")):
        return (
            "Dạ yêu cầu xử lý vượt quá thời gian chờ cho phép. Thầy/Cô vui lòng thử lại hoặc chia nhỏ yêu cầu giúp em ạ.",
            False,
        )
    if any(x in low for x in ("gemini_service_unavailable", "503", "502", "unavailable", "overloaded", "bad gateway")):
        return (
            "Dạ dịch vụ AI hiện đang tạm thời quá tải hoặc gián đoạn. Thầy/Cô vui lòng thử gửi lại sau ít giây giúp em ạ.",
            False,
        )
    return (
        "Dạ kết nối tới hệ thống AI đang tạm thời gián đoạn. Thầy/Cô vui lòng thử gửi lại yêu cầu sau ít giây ạ.",
        False,
    )
