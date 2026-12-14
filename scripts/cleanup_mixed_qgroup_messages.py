"""Inspect and safely clean leaked/mixed messages in Q-Groups & 1-1 DMs.

Usage:
  python scripts/cleanup_mixed_qgroup_messages.py --dry-run
  python scripts/cleanup_mixed_qgroup_messages.py --apply
  python scripts/cleanup_mixed_qgroup_messages.py --file path/to/qgroups.json --dry-run
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


REPO_ROOT = Path(__file__).resolve().parents[1]
DOC_SERVICE_ROOT = REPO_ROOT / "services" / "document-service"


def _load_doc_service_modules():
    """Import document-service helpers cleanly even if another service's `src` is in sys.modules."""
    import importlib

    doc_src_str = str((DOC_SERVICE_ROOT / "src").resolve())
    loaded_src = sys.modules.get("src")
    loaded_file = str(getattr(loaded_src, "__file__", "") or "")
    loaded_paths = [str(p) for p in (getattr(loaded_src, "__path__", None) or [])]
    same_package = doc_src_str in loaded_file or any(doc_src_str in p for p in loaded_paths)

    saved_src = None
    if not same_package:
        saved_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(saved_src.keys()):
            sys.modules.pop(k, None)

    for p in (str(REPO_ROOT), str(DOC_SERVICE_ROOT)):
        if p not in sys.path:
            sys.path.insert(0, p)

    try:
        cleanup_mod = importlib.import_module("src.qgroup_cleanup_helper")
        storage_mod = importlib.import_module("src.storage_helpers")
        db_compat_mod = importlib.import_module("shared.db_compat")
        return (
            cleanup_mod.cleanup_qgroups_collection,
            storage_mod.enforce_group_kind_invariants,
            storage_mod.deduplicate_qgroups,
            db_compat_mod.is_postgres_active,
            db_compat_mod.read_social_store,
            db_compat_mod.write_social_store,
        )
    finally:
        if saved_src is not None:
            for k in [k for k in sys.modules if k == "src" or k.startswith("src.")]:
                sys.modules.pop(k, None)
            sys.modules.update(saved_src)


def _ensure_imports():
    return _load_doc_service_modules()


def run_cleanup(
    *,
    apply_changes: bool = False,
    json_file: Optional[Path] = None,
    backup_dir: Optional[Path] = None,
) -> Tuple[int, List[Dict[str, Any]], Optional[Path]]:
    (
        cleanup_qgroups_collection,
        enforce_group_kind_invariants,
        deduplicate_qgroups,
        is_postgres_active,
        read_social_store,
        write_social_store,
    ) = _ensure_imports()

    default_json = DOC_SERVICE_ROOT / "data" / "qgroups.json"
    source_mode = "file" if json_file else ("postgres" if is_postgres_active() else "file")

    if json_file is not None:
        raw_groups = json.loads(json_file.read_text(encoding="utf-8"))
    elif source_mode == "postgres":
        raw_groups = read_social_store(str(default_json), default_items=[])
    else:
        if not default_json.exists():
            return 0, [], None
        raw_groups = json.loads(default_json.read_text(encoding="utf-8"))

    if not isinstance(raw_groups, list):
        raise ValueError("Dữ liệu qgroups không hợp lệ (không phải list).")

    working = copy.deepcopy(raw_groups)
    _, audit = cleanup_qgroups_collection(working)
    cleaned = deduplicate_qgroups(working)

    backup_path: Optional[Path] = None
    if apply_changes and audit:
        ts = time.strftime("%Y%m%d_%H%M%S")
        target_backup_dir = backup_dir or (json_file.parent if json_file else default_json.parent)
        target_backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = target_backup_dir / f"qgroups_pre_cleanup_{ts}.json"
        backup_path.write_text(json.dumps(raw_groups, ensure_ascii=False, indent=2), encoding="utf-8")

        if json_file is not None:
            json_file.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")
        elif source_mode == "postgres":
            write_social_store(str(default_json), cleaned)
        else:
            default_json.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")

    return len(cleaned), audit, backup_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra và dọn sạch tin nhắn Q-Group/DM bị trộn.")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--dry-run", action="store_true", help="Chỉ báo cáo, không ghi DB/file (mặc định).")
    mode_group.add_argument("--apply", action="store_true", help="Tạo bản backup rồi lưu kết quả đã dọn sạch.")
    parser.add_argument("--file", type=Path, default=None, help="Đường dẫn file qgroups.json tùy chọn để chạy offline.")
    args = parser.parse_args(argv)

    total_rooms, audit, backup_path = run_cleanup(
        apply_changes=bool(args.apply),
        json_file=args.file,
    )
    mode_label = "APPLY" if args.apply else "DRY-RUN"
    print(f"[{mode_label}] Tổng số phòng sau chuẩn hóa: {total_rooms} | Số tin trộn phát hiện: {len(audit)}")
    for idx, entry in enumerate(audit, start=1):
        print(
            f"  {idx}. [{entry['reason']}] phòng='{entry['groupName']}' ({entry['groupId']}) | "
            f"msg={entry['messageId']} | sender={entry['senderEmail']} | {entry['preview']}"
        )
    if backup_path is not None:
        print(f"[BACKUP] Đã lưu bản sao trước khi dọn tại: {backup_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
