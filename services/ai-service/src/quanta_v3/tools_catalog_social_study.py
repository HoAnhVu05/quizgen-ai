# -*- coding: utf-8 -*-
"""qgroup.*/forum.*/studyGroup.* atomic tool definitions."""
from __future__ import annotations
from typing import Any, Dict
from .tools_catalog_docs_exam import Schema, T, _ATTACHMENT_SCHEMA, _arr, _b, _i, _obj, _s


SOCIAL_STUDY_TOOLS: Dict[str, Dict[str, Any]] = {
    "qgroup.findContacts": {
        "name": "qgroup.findContacts",
        "readOnly": True,
        "domains": ["qgroup"],
        "description": "Tìm bạn bè, box cũ (`formerFriends`), nhóm Q-Group (`qg-*`). `lecturers` phải đúng email; `preview` đúng mã. Không dùng `sgrp-*` (`studyGroup.list`). Chỉ tìm -> chỉ gọi `qgroup.findContacts`, cấm `qgroup.friend`.",
        "schema": _obj(
            {
                "query": _s("Tên/email/từ khóa Q-Group"),
                "keyword": _s("Alias query"),
                "kind": _s("all ưu tiên; preview xem mã; messages đọc tin", enum=["all", "friends", "channels", "requests", "lecturers", "preview", "messages"]),
                "code_or_id": _s("Mã mời/ID nhóm (preview)"),
                "targetId": _s("ID nhóm/DM (messages)"),
                "groupId": _s("Alias targetId"),
                "limit": _i("Tối đa"),
            }
        ),
    },
    "qgroup.sendMessage": {
        "name": "qgroup.sendMessage",
        "readOnly": False,
        "domains": ["qgroup"],
        "description": (
            "Gửi tin/file Q-Group (`qg-*`, `dm-*`)/broadcast. Huddle: `qgroup.chatManage(start_huddle)`. "
            "Lớp SV: `studyGroup.manage` (`sgrp-*`). Chung 'nhóm X': tra `qgroup.findContacts`+`studyGroup.list`."
        ),
        "schema": _obj(
            {
                "targetId": _s("ID người/nhóm Q-Group"),
                "targetEmail": _s("Email 1-1"),
                "targetName": _s("Tên người/nhóm"),
                "message": _s("Nội dung tin"),
                "examId": _s("Chỉ truyền khi đính kèm file đề"),
                "examTitle": _s("Chỉ truyền khi đính kèm file đề"),
                "documentId": _s("ID giáo trình đính kèm"),
                "attachment": _ATTACHMENT_SCHEMA,
                "format": _s("File đề", enum=["docx", "pdf"]),
                "scope": _s("Mặc định single", enum=["single", "all", "all_friends", "all_groups"]),
            }
        ),
    },
    "qgroup.chatManage": {
        "name": "qgroup.chatManage",
        "readOnly": False,
        "domains": ["qgroup"],
        "description": (
            "Quản lý chat/tin/Huddle Q-Group (`qg-*`,`dm-*`). "
            "Gọi/video/Huddle: `action='start_huddle'`+`targetId`, không dùng `ui.openView`. "
            "Lớp SV: `studyGroup.manage` (`sgrp-*`). Chung 'nhóm X': tra `qgroup.findContacts`+`studyGroup.list`."
        ),
        "schema": _obj(
            {
                "action": _s(
                    "Thao tác hội thoại/tin",
                    enum=[
                        "mute", "pin", "clear_messages", "mark_read", "pin_message",
                        "recall_message", "delete_message", "edit_message", "react_message", "hide_chat", "start_huddle",
                    ],
                ),
                "targetId": _s("ID bạn/nhóm Q-Group"),
                "targetName": _s("Tên bạn/nhóm"),
                "targetEmail": _s("Email 1-1"),
                "muted": _b("true=tắt TB (mute)"),
                "pinned": _b("true=ghim (pin/pin_message)"),
                "hidden": _b("true=ẩn (hide_chat)"),
                "messageId": _s("ID tin nhắn"),
                "content": _s("Nội dung mới (edit_message)"),
                "emoji": _s("Emoji (react_message)"),
            },
            required=["action"],
        ),
    },
    "qgroup.group": {
        "name": "qgroup.group",
        "readOnly": False,
        "domains": ["qgroup"],
        "description": (
            "Quản lý nhóm Q-Group (`qg-*`, `dm-*`): tạo/tham gia (đúng mã `joinCode`)/mời/thêm/duyệt/rời/giải tán/sửa/kick/nhượng quyền. "
            "Không dùng `sgrp-*` (`studyGroup.manage`). Chung 'nhóm X': tra `qgroup.findContacts`+`studyGroup.list`."
        ),
        "schema": _obj(
            {
                "action": _s(
                    "Thao tác nhóm Q-Group",
                    enum=[
                        "create", "join", "invite_member", "add_member", "leave", "disband", "update",
                        "respond_join", "kick_member", "transfer_owner", "respond_invitation",
                    ],
                ),
                "groupId": _s("ID `qg-*` (không `sgrp-*`)"),
                "groupName": _s("Tên nhóm"),
                "description": _s("Mô tả"),
                "department": _s("Khoa/bộ môn"),
                "joinPolicy": _s("Chính sách vào (update)", enum=["open", "approval_required", "invite_only"]),
                "type": _s("Loại nhóm", enum=["group", "study_channel"]),
                "joinCode": _s("Mã tham gia"),
                "targetEmail": _s("Email thành viên"),
                "targetEmails": _arr(_s("Email"), desc="Thêm/mời hàng loạt"),
                "targetName": _s("Tên thành viên/nhóm"),
                "requestId": _s("ID yêu cầu (respond_join)"),
                "invitationId": _s("ID lời mời (respond_invitation)"),
                "decision": _s("Quyết định", enum=["approve", "accept", "reject"]),
            },
            required=["action"],
        ),
    },
    "qgroup.friend": {
        "name": "qgroup.friend",
        "readOnly": False,
        "domains": ["qgroup"],
        "description": "Kết bạn Q-Group: `send_request` (đúng email nếu chưa chat; tên chỉ cho `formerFriends`), `respond_request`, `cancel_request`, `unfriend`. Chỉ tìm -> `qgroup.findContacts`.",
        "schema": _obj(
            {
                "action": _s("Thao tác bạn bè", enum=["send_request", "respond_request", "cancel_request", "unfriend"]),
                "targetId": _s("ID phòng/tài khoản"),
                "targetEmail": _s("Email GV"),
                "targetEmails": _arr(_s("Email"), desc="Gửi hàng loạt"),
                "targetName": _s("Tên GV"),
                "requestId": _s("ID lời mời"),
                "decision": _s("Cho respond_request", enum=["accept", "reject"]),
                "message": _s("Lời nhắn kèm"),
            },
            required=["action"],
        ),
    },
    "forum.listPosts": {
        "name": "forum.listPosts",
        "readOnly": True,
        "domains": ["forum"],
        "description": "Tìm/liệt kê bài Diễn đàn (kèm bình luận gần đây).",
        "schema": _obj(
            {
                "query": _s("Từ khóa"),
                "limit": _i("Mặc định 10"),
            }
        ),
    },
    "forum.managePost": {
        "name": "forum.managePost",
        "readOnly": False,
        "domains": ["forum"],
        "description": "Thao tác Diễn đàn. Xóa bình luận BẮT BUỘC `operation='delete_comment'` (bind `postId` + `content` hoặc `commentId`). Soạn nháp/khoan đăng -> `draftOnly=true`.",
        "schema": _obj(
            {
                "operation": _s(
                    "Thao tác diễn đàn",
                    enum=["create", "edit", "delete", "delete_comment", "edit_comment", "like", "comment", "share", "bookmark"],
                ),
                "postId": _s("ID bài viết"),
                "commentId": _s("ID bình luận"),
                "title": _s("Tiêu đề"),
                "content": _s("Nội dung bài/bình luận"),
                "draftOnly": _b("true=chỉ soạn nháp, khoan đăng"),
                "mode": _s("Chế độ edit", enum=["append", "replace"]),
                "targetId": _s("ID đích share"),
                "targetName": _s("Tên đích share"),
                "documentId": _s("ID giáo trình đính kèm"),
                "attachment": _ATTACHMENT_SCHEMA,
            },
            required=["operation"],
        ),
    },
    "studyGroup.list": {
        "name": "studyGroup.list",
        "readOnly": True,
        "domains": ["study_groups"],
        "description": "Tra lớp SV (`sgrp-*`); `public`/`preview` cần đúng `joinCode`. Không dùng `qg-*` (`qgroup.findContacts`). Chung 'nhóm X': gọi cả 2.",
        "schema": _obj(
            {
                "scope": _s(
                    "Phạm vi tra cứu",
                    enum=["lecturer", "my", "public", "preview", "members", "announcements", "assignments", "alerts", "analytics", "messages", "live_monitor", "attempt_review"],
                ),
                "groupId": _s("ID `sgrp-*`"),
                "groupName": _s("Tên lớp"),
                "joinCode": _s("Mã mời (preview)"),
                "assignmentId": _s("ID bài giao"),
                "attemptId": _s("ID bài làm"),
                "search": _s("Từ khóa lớp/môn"),
                "archived": _b("true=đã lưu trữ"),
                "sort": _s("Sắp xếp", enum=["pinned_updated", "updated", "name"]),
                "limit": _i("Tối đa"),
            },
            required=["scope"],
        ),
    },
    "studyGroup.manage": {
        "name": "studyGroup.manage",
        "readOnly": False,
        "domains": ["study_groups"],
        "description": (
            "Lớp SV (`sgrp-*`): CRUD/ghim/duyệt SV/`invite_lecturer`(chỉ GV, KHÔNG SV)/TB/chat/bài giao/chấm (`scope='all_groups'`). "
            "Q-Group (`qg-*`): `qgroup.sendMessage`/`qgroup.chatManage`/`qgroup.group`. Chung 'nhóm X': tra `studyGroup.list`+`qgroup.findContacts`."
        ),
        "schema": _obj(
            {
                "action": _s(
                    "Thao tác",
                    enum=[
                        "create_group", "update_group", "delete_group", "join_group", "join_as_lecturer", "leave_group",
                        "invite_lecturer", "member_action", "approve_all", "post_announcement", "assign_exam",
                        "toggle_close_assignment", "delete_assignment", "send_message", "archive", "unarchive",
                        "pin", "unpin", "regenerate_code", "lock_attempt", "grade_manual", "pin_message",
                        "delete_message", "edit_message", "react_message",
                    ],
                ),
                "groupId": _s("ID sgrp-*"),
                "scope": _s("Phạm vi", enum=["single", "all_groups"]),
                "groupName": _s("Tên lớp"),
                "assignmentId": _s("ID bài"),
                "attemptId": _s("ID lượt làm"),
                "memberId": _s("ID SV"),
                "studentEmail": _s("Email SV"),
                "studentName": _s("Tên SV"),
                "messageId": _s("ID tin"),
                "name": _s("Tên mới"),
                "subject": _s("Môn"),
                "semester": _s("Học kỳ"),
                "description": _s("Mô tả"),
                "joinCode": _s("Mã lớp"),
                "joinPolicy": _s("Chính sách", enum=["auto", "approval", "closed"]),
                "isPublic": _b("Công khai"),
                "isPinned": _b("Ghim"),
                "isArchived": _b("Lưu trữ"),
                "regenerateCode": _b("Đổi mã"),
                "lecturerEmail": _s("Email GV"),
                "lecturerName": _s("Tên GV"),
                "targetEmail": _s("Email alias"),
                "memberAction": _s("Duyệt SV", enum=["approve", "reject", "remove"]),
                "toggleAction": _s("Đóng/mở", enum=["close", "reopen"]),
                "title": _s("Tiêu đề"),
                "content": _s("Nội dung"),
                "examId": _s("ID đề"),
                "examTitle": _s("Tên đề"),
                "openAt": _s("Mở ISO UTC"),
                "closeAt": _s("Đóng ISO UTC"),
                "durationMinutes": _i("Phút"),
                "maxAttempts": _i("Lượt (0=∞)"),
                "shuffleQuestions": _b("Trộn câu"),
                "shuffleOptions": _b("Trộn ĐA"),
                "resultPolicy": _s("Công bố", enum=["after_submit", "after_close", "score_only", "hidden"]),
                "essayGradingMode": _s("Chấm TL", enum=["ai", "manual"]),
                "allowAiHint": _b("AI gợi ý"),
                "mode": _s("Kiểu", enum=["practice", "exam", "mock_exam"]),
                "questionId": _s("ID câu"),
                "score": Schema(type=T.NUMBER, description="Điểm"),
                "comment": _s("Nhận xét"),
                "gradeItems": _arr(
                    _obj(
                        {
                            "questionId": _s("ID câu"),
                            "score": Schema(type=T.NUMBER, description="Điểm"),
                            "maxScore": Schema(type=T.NUMBER, description="Max"),
                            "comment": _s("Nhận xét"),
                        },
                        required=["questionId", "score"],
                    ),
                    desc="Chấm nhiều câu",
                ),
                "emoji": _s("Emoji"),
                "pinned": _b("Ghim tin"),
                "reason": _s("Lý do"),
            },
            required=["action"],
        ),
    },
}
