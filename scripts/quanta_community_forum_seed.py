# -*- coding: utf-8 -*-
"""
Đợt 7 — Seed & DB verification helpers cô lập cho shard `community_forum` (`s7`).
- Chỉ tạo / truy vấn dữ liệu gắn tag `s7` (`qg-cap-s7-*`, `__CAP_S7_*`, `__cap_s7_*`).
- KHÔNG bao giờ gọi `cleanup_all_cap_data()` hoặc chạm tài khoản người dùng thật.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

from quanta_dot5b_seed import pg_exec
from quanta_shard_utils import write_sample_png

REPO_ROOT = Path(__file__).resolve().parents[1]
PREFIX = "__CAP_S7_"
SHARE_QG_ID = "qg-cap-s7-share"
SHARE_QG_CODE = "CAPS7SH"
SHARE_QG_NAME = f"{PREFIX}SHARE_QG__"
POST_TITLE = f"{PREFIX}FORUM_POST__"
POST_TITLE_EDITED = f"{PREFIX}FORUM_POST_EDITED__"
POST_TAG = "CAPS7TAG"
EDIT_TAG = "CAPS7EDIT"
POST_LINK_URL = "https://example.com/cap-s7-forum"
POST_LINK_LABEL = f"{PREFIX}LINK_LABEL__"
POST_EDIT_LINK_URL = "https://example.com/cap-s7-forum-edited"
POST_EDIT_LINK_LABEL = f"{PREFIX}EDIT_LINK_LABEL__"
POST_IMAGE_URL = "https://example.com/cap-s7-diagram.png"
COMMENT_TEXT = f"{PREFIX}COMMENT_BODY__"
SHARE_NOTE = f"{PREFIX}SHARE_NOTE__"


def _sql_esc(s: str) -> str:
    return str(s).replace("'", "''")


def prepare_forum_media_files() -> Dict[str, Path]:
    """Tạo file đính kèm và ảnh mẫu nhỏ trong `scratch/` để kiểm thử upload thật."""
    scratch_dir = REPO_ROOT / "scratch"
    scratch_dir.mkdir(parents=True, exist_ok=True)
    comp_txt = scratch_dir / "s7_forum_composer.txt"
    comp_txt_2 = scratch_dir / "s7_forum_composer_v2.txt"
    edit_txt = scratch_dir / "s7_forum_edit.txt"
    edit_txt_2 = scratch_dir / "s7_forum_edit_v2.txt"
    comp_png = scratch_dir / "s7_forum_composer.png"
    edit_png = scratch_dir / "s7_forum_edit.png"
    comp_txt.write_text(f"{PREFIX} Nội dung tệp đính kèm tạo bài viết diễn đàn.\n", encoding="utf-8")
    comp_txt_2.write_text(f"{PREFIX} Nội dung tệp đính kèm v2 tạo bài viết diễn đàn.\n", encoding="utf-8")
    edit_txt.write_text(f"{PREFIX} Nội dung tệp đính kèm chỉnh sửa bài viết diễn đàn.\n", encoding="utf-8")
    edit_txt_2.write_text(f"{PREFIX} Nội dung tệp đính kèm v2 chỉnh sửa bài viết diễn đàn.\n", encoding="utf-8")
    write_sample_png(comp_png, 32, 32)
    write_sample_png(edit_png, 40, 28)
    return {
        "composer_file": comp_txt,
        "composer_file_2": comp_txt_2,
        "edit_file": edit_txt,
        "edit_file_2": edit_txt_2,
        "composer_image": comp_png,
        "edit_image": edit_png,
    }


def seed_s7_share_qgroup(owner_email: str, owner_name: str) -> str:
    """Seed 1 kênh QGroup cô lập của `s7` để `ForumShareModal` chia sẻ vào đúng dữ liệu test."""
    em = str(owner_email or "").strip().lower()
    nm = str(owner_name or "__CAP_S7_LEC__").strip()
    payload = json.dumps(
        {
            "id": SHARE_QG_ID,
            "code": SHARE_QG_CODE,
            "name": SHARE_QG_NAME,
            "description": "Kênh tạm kiểm thử chia sẻ diễn đàn shard s7",
            "department": "CNTT",
            "ownerEmail": em,
            "ownerName": nm,
            "joinPolicy": "open",
            "isDirect": False,
            "isStudyChannel": False,
            "members": [em],
            "memberCount": 1,
            "pinnedBy": [],
            "messages": [],
        },
        ensure_ascii=False,
    )
    sql = (
        "INSERT INTO social.qgroups (id, code, is_direct, owner_email, updated_at_ms, payload) "
        f"VALUES ('{SHARE_QG_ID}', '{SHARE_QG_CODE}', false, '{_sql_esc(em)}', 1798000000000, '{_sql_esc(payload)}'::jsonb) "
        "ON CONFLICT (id) DO UPDATE SET owner_email = EXCLUDED.owner_email, payload = EXCLUDED.payload;"
    )
    res = pg_exec(sql)
    if res.returncode != 0:
        raise RuntimeError(f"seed_s7_share_qgroup failed: {res.stderr.strip()}")
    return SHARE_QG_ID


def count_s7_posts_with_text(needle: str) -> int:
    sql = (
        "SELECT COUNT(*) FROM social.forum_posts "
        f"WHERE author_email LIKE '__cap_s7_%' AND payload::text LIKE '%{_sql_esc(needle)}%';"
    )
    res = pg_exec(sql)
    if res.returncode != 0:
        return -1
    try:
        return int((res.stdout or "0").strip())
    except ValueError:
        return -1


def count_s7_share_messages(group_id: str, needle: str) -> int:
    sql = (
        "SELECT COUNT(*) FROM social.qgroups "
        f"WHERE id = '{_sql_esc(group_id)}' AND payload::text LIKE '%{_sql_esc(needle)}%';"
    )
    res = pg_exec(sql)
    if res.returncode != 0:
        return -1
    try:
        return int((res.stdout or "0").strip())
    except ValueError:
        return -1
