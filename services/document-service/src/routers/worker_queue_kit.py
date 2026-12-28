# -*- coding: utf-8 -*-
"""Worker kit ZIP packaging endpoint."""
from __future__ import annotations
import hashlib, io, json, logging, os, secrets, shutil, sys, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4
import httpx
from fastapi import APIRouter, Body, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
try:
    from ..abuse_guard import record_violation_and_enforce
    from ..auth import get_current_user_id, get_optional_user_info
    from ..bundle_builder import apply_worker_patch_to_slots, cleanup_worker_artifacts
    from ..cache import cache
    from ..chunker import TextChunker
    from ..database import get_db
    from ..font_engine import UniversalFontEngine
    from ..models import (BlockedDocumentHashDB, DocumentChapterDB, DocumentChunkDB, DocumentDB,
                          WorkerNodeDB, WorkerTokenDB, WorkerUpgradeJobDB)
    from ..nsfw_guard import screen_raw_image_blobs
    from ..policy_config import get_moderation_policy
    from ..pre_screener import screen_document_stratified
    from ..storage_helpers import EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    from ..text_fingerprint import build_text_fingerprint
except ImportError:
    from abuse_guard import record_violation_and_enforce
    from auth import get_current_user_id, get_optional_user_info
    from bundle_builder import apply_worker_patch_to_slots, cleanup_worker_artifacts
    from cache import cache
    from chunker import TextChunker
    from database import get_db
    from font_engine import UniversalFontEngine
    from models import (BlockedDocumentHashDB, DocumentChapterDB, DocumentChunkDB, DocumentDB,
                        WorkerNodeDB, WorkerTokenDB, WorkerUpgradeJobDB)
    from nsfw_guard import screen_raw_image_blobs
    from policy_config import get_moderation_policy
    from pre_screener import screen_document_stratified
    from storage_helpers import EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    from text_fingerprint import build_text_fingerprint
logger = logging.getLogger("document-service.worker_queue")
from .worker_queue_helpers import (
    CreateWorkerTokenRequest, LEASE_DURATION_SECONDS, NODE_OFFLINE_SECONDS, RAG_SERVICE_URL,
    StaleWorkerSubmitError, WORKER_KIT_SCRIPT_PATH, _STAGE_LABELS_VI, _build_rag_headers,
    _check_fresh_job_and_doc_validity, _delete_extracted_images, _format_worker_stage_vi,
    _get_worker_policy, _hash_token, _promote_healthy_sibling, _reclaim_expired_leases,
    _require_admin, _utc_now, _verify_worker_token, cancel_worker_jobs_for_document,
    enqueue_worker_upgrade_job,
)
router = APIRouter(tags=["Distributed OCR/GPU Worker Queue"])

@router.get("/worker/admin/download-kit/download")
@router.get("/documents/worker/admin/download-kit/download")
def download_worker_kit_zip(
    request: Request,
    token_name: str = Query(default="Máy trạm GPU Worker"),
    server_url: Optional[str] = Query(default=None),
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """
    Đóng gói trọn bộ Script + Config + File `.bat`/`.sh` kèm sẵn Worker Token mới vào `quizgen-worker-kit.zip`
    để Admin tải xuống chạy được ngay trên bất kỳ máy Windows / Linux / Mac nào.
    """
    staff = _require_admin(user_info, fallback_uid=user_id)
    if not WORKER_KIT_SCRIPT_PATH.exists():
        raise HTTPException(status_code=500, detail="Không tìm thấy mã nguồn `quizgen_worker.py` trên máy chủ.")

    raw_token = f"qgw_{secrets.token_hex(20)}"
    tok = WorkerTokenDB(
        id=f"wtok-{uuid4().hex[:10]}",
        name=(token_name or "Máy trạm Worker").strip()[:120],
        token_hash=_hash_token(raw_token),
        token_prefix=raw_token[:12] + "...",
        created_by=str(staff.get("email") or staff.get("id") or "admin"),
        is_active=1,
        created_at=_utc_now(),
    )
    db.add(tok)
    db.commit()

    resolved_base = (server_url or "").strip().rstrip("/")
    if not resolved_base:
        fwd_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
        raw_host = fwd_host or (request.headers.get("host") or "").strip()
        proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip() or request.url.scheme or "https"
        if fwd_host or (raw_host and not raw_host.startswith("document-service")):
            resolved_base = f"{proto}://{raw_host}/api/v1/documents"
        else:
            env_pub = os.getenv("PUBLIC_API_BASE_URL", "").strip().rstrip("/")
            app_pub = os.getenv("APP_PUBLIC_URL", "").strip().rstrip("/")
            if env_pub:
                resolved_base = env_pub
            elif app_pub:
                resolved_base = f"{app_pub}/api/v1/documents"
            else:
                resolved_base = "http://127.0.0.1:8000/api/v1/documents"

    cfg_payload = {
        "server_url": resolved_base,
        "worker_token": raw_token,
        "poll_interval_seconds": 5,
        "heartbeat_interval_seconds": 4,
        "prefer_gpu": True,
        "enable_latex_ocr": True,
    }
    req_txt = (
        "httpx>=0.27.0\n"
        "Pillow>=10.0.0\n"
        "numpy>=1.24.0,<2.0.0; python_version < \"3.13\"\n"
        "numpy>=2.0.0,<2.4.0; python_version >= \"3.13\"\n"
        "paddleocr>=2.7.0\n"
        "paddlepaddle>=2.6.0\n"
        "rapid-latex-ocr>=0.0.9; python_version < \"3.13\"\n"
        "onnxruntime>=1.17.0\n"
    )
    bat_txt = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "cd /d \"%~dp0\"\r\n"
        "echo === QuizGen AI Distributed OCR / LaTeX / GPU Worker ===\r\n"
        "echo [Info] Thu muc cai dat: \"%~dp0\"\r\n"
        "set \"PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True\"\r\n"
        "set \"DISABLE_MODEL_SOURCE_CHECK=True\"\r\n"
        "set \"PIP_NO_CACHE_DIR=1\"\r\n"
        "set \"PIP_PREFER_BINARY=1\"\r\n"
        "set \"PYTHONUTF8=1\"\r\n"
        "set \"PYTHONIOENCODING=utf-8\"\r\n"
        "if not exist \"%~dp0.tmp\" mkdir \"%~dp0.tmp\"\r\n"
        "if not exist \"%~dp0.cache\\paddlex\" mkdir \"%~dp0.cache\\paddlex\"\r\n"
        "if not exist \"%~dp0.cache\\huggingface\" mkdir \"%~dp0.cache\\huggingface\"\r\n"
        "if not exist \"%~dp0.cache\\torch\" mkdir \"%~dp0.cache\\torch\"\r\n"
        "set \"TEMP=%~dp0.tmp\"\r\n"
        "set \"TMP=%~dp0.tmp\"\r\n"
        "set \"PADDLE_PDX_CACHE_HOME=%~dp0.cache\\paddlex\"\r\n"
        "set \"HF_HOME=%~dp0.cache\\huggingface\"\r\n"
        "set \"TORCH_HOME=%~dp0.cache\\torch\"\r\n"
        "set \"PY_BIN=\"\r\n"
        "for %%V in (3.12 3.11 3.10 3.9 3.13) do (\r\n"
        "  if not defined PY_BIN (\r\n"
        "    py -%%V --version >nul 2>&1\r\n"
        "    if not errorlevel 1 set \"PY_BIN=py -%%V\"\r\n"
        "  )\r\n"
        ")\r\n"
        "if not defined PY_BIN (\r\n"
        "  python --version >nul 2>&1\r\n"
        "  if not errorlevel 1 set \"PY_BIN=python\"\r\n"
        ")\r\n"
        "if not defined PY_BIN goto :err_python\r\n"
        "%PY_BIN% -c \"import sys; sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,13) else 1)\" >nul 2>&1\r\n"
        "if errorlevel 1 goto :err_py_ver\r\n"
        "if not exist \"%~dp0.venv\\Scripts\\python.exe\" goto :create_venv\r\n"
        "\"%~dp0.venv\\Scripts\\python.exe\" -c \"import sys; sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,13) else 1)\" >nul 2>&1\r\n"
        "if not errorlevel 1 goto :check_deps\r\n"
        "echo [Canh bao] .venv cu dung phien ban Python chua tuong thich -> dang tao lai .venv bang %PY_BIN%...\r\n"
        "rmdir /s /q \"%~dp0.venv\" >nul 2>&1\r\n"
        ":create_venv\r\n"
        "echo [CAI DAT] Dang tao moi truong Python rieng tai \"%~dp0.venv\" ...\r\n"
        "%PY_BIN% -m venv \"%~dp0.venv\"\r\n"
        "if errorlevel 1 goto :err_venv\r\n"
        ":check_deps\r\n"
        "\"%~dp0.venv\\Scripts\\python.exe\" -c \"import sys, httpx, PIL, paddleocr, paddle, onnxruntime; (None if sys.version_info >= (3, 13) else __import__('rapid_latex_ocr'))\" >nul 2>&1\r\n"
        "if not errorlevel 1 goto :run_worker\r\n"
        "echo [CAI DAT] Dang cai thu vien OCR va LaTeX vao .venv - khong chiem o C...\r\n"
        "\"%~dp0.venv\\Scripts\\python.exe\" -m pip install --no-cache-dir --upgrade pip\r\n"
        "if errorlevel 1 goto :err_pip\r\n"
        "\"%~dp0.venv\\Scripts\\python.exe\" -m pip install --no-cache-dir --prefer-binary -r requirements_worker.txt\r\n"
        "if errorlevel 1 goto :err_pip\r\n"
        ":run_worker\r\n"
        "\"%~dp0.venv\\Scripts\\python.exe\" quizgen_worker.py --config worker_config.json %*\r\n"
        "set \"EXIT_CODE=%ERRORLEVEL%\"\r\n"
        "rmdir /s /q \"%~dp0.tmp\" >nul 2>&1\r\n"
        "if not \"%EXIT_CODE%\"==\"0\" echo [LOI] Worker dung voi ma loi %EXIT_CODE%.\r\n"
        "pause\r\n"
        "exit /b %EXIT_CODE%\r\n"
        ":err_python\r\n"
        "echo [LOI] May chua cai Python 3.9 - 3.12 hoac chua them Python vao PATH!\r\n"
        "pause\r\n"
        "exit /b 1\r\n"
        ":err_py_ver\r\n"
        "echo [LOI] Phien ban Python hien tai chua duoc PaddlePaddle ho tro (chi ho tro Python 3.9 - 3.13, khuyen dung 3.11/3.12):\r\n"
        "%PY_BIN% --version\r\n"
        "echo Hay cai Python 3.12 tu python.org (tich Add to PATH) hoac chay: winget install -e --id Python.Python.3.12\r\n"
        "pause\r\n"
        "exit /b 1\r\n"
        ":err_venv\r\n"
        "echo [LOI] Khong tao duoc moi truong ao .venv!\r\n"
        "pause\r\n"
        "exit /b 1\r\n"
        ":err_pip\r\n"
        "echo [LOI] Cai dat thu vien that bai! Kiem tra mang, o dia hoac phien ban Python (khuyen dung Python 3.9 - 3.12).\r\n"
        "rmdir /s /q \"%~dp0.tmp\" >nul 2>&1\r\n"
        "pause\r\n"
        "exit /b 1\r\n"
    )
    sh_txt = (
        "#!/usr/bin/env bash\n"
        "set -e\n"
        "cd \"$(dirname \"$0\")\"\n"
        "WORKER_DIR=\"$(pwd)\"\n"
        "export PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True\n"
        "export DISABLE_MODEL_SOURCE_CHECK=True\n"
        "export PIP_NO_CACHE_DIR=1\n"
        "export PIP_PREFER_BINARY=1\n"
        "mkdir -p \"$WORKER_DIR/.tmp\" \"$WORKER_DIR/.cache/paddlex\" \"$WORKER_DIR/.cache/huggingface\" \"$WORKER_DIR/.cache/torch\"\n"
        "export TMPDIR=\"$WORKER_DIR/.tmp\"\n"
        "export PADDLE_PDX_CACHE_HOME=\"$WORKER_DIR/.cache/paddlex\"\n"
        "export HF_HOME=\"$WORKER_DIR/.cache/huggingface\"\n"
        "export TORCH_HOME=\"$WORKER_DIR/.cache/torch\"\n"
        "PY_BIN=\"python3\"\n"
        "for cand in python3.12 python3.11 python3.10 python3.9 python3.13 python3; do\n"
        "  if command -v \"$cand\" >/dev/null 2>&1; then\n"
        "    if \"$cand\" -c 'import sys; sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,13) else 1)' 2>/dev/null; then\n"
        "      PY_BIN=\"$cand\"\n"
        "      break\n"
        "    fi\n"
        "  fi\n"
        "done\n"
        "if [ ! -x \"$WORKER_DIR/.venv/bin/python\" ]; then\n"
        "  \"$PY_BIN\" -m venv \"$WORKER_DIR/.venv\"\n"
        "fi\n"
        "\"$WORKER_DIR/.venv/bin/python\" -c \"import sys, httpx, PIL, paddleocr, paddle, onnxruntime; (None if sys.version_info >= (3, 13) else __import__('rapid_latex_ocr'))\" 2>/dev/null || {\n"
        "  \"$WORKER_DIR/.venv/bin/python\" -m pip install --no-cache-dir --upgrade pip\n"
        "  \"$WORKER_DIR/.venv/bin/python\" -m pip install --no-cache-dir --prefer-binary -r requirements_worker.txt\n"
        "}\n"
        "\"$WORKER_DIR/.venv/bin/python\" quizgen_worker.py --config worker_config.json \"$@\"\n"
    )
    readme_txt = (
        "HƯỚNG DẪN CÀI ĐẶT & ĐẶT THƯ MỤC WORKER QUIZGEN AI\n"
        "1. Vị trí nên đặt thư mục:\n"
        "   - Nên giải nén sang ổ đĩa còn nhiều dung lượng trống (VD: D:\\QuizGenWorker),\n"
        "     tránh để ở C:\\ nếu ổ C sắp đầy (bộ thư viện CUDA + model OCR cần khoảng 6–8 GB).\n"
        "2. Cách chạy (1 chạm, cô lập hoàn toàn trong thư mục đã giải nén):\n"
        "   - Windows: Double-click `start_worker.bat`.\n"
        "   - Linux/Mac: chạy `chmod +x start_worker.sh && ./start_worker.sh`.\n"
        "   - Script tự tạo `.venv`, `.tmp`, `.cache` ngay tại thư mục chứa nó và bật `PIP_NO_CACHE_DIR=1`,\n"
        "     nên nếu đặt ở ổ D: thì toàn bộ ~6–8 GB thư viện & model sẽ nằm trên ổ D:, không tốn ổ C:.\n"
        "3. Nếu muốn chuyển thư mục sang ổ đĩa khác:\n"
        "   - Chuyển TRƯỚC khi chạy lần đầu: cắt/dán bình thường, không mất gì.\n"
        "   - Chuyển SAU khi đã cài `.venv`: cắt/dán thư mục sang ổ mới, xóa thư mục `.venv` cũ rồi\n"
        "     bấm chạy lại `start_worker.bat` để dựng lại `.venv` đúng đường dẫn mới\n"
        "     (file `worker_config.json` + Token kết nối vẫn giữ nguyên, không mất).\n"
        "4. Tùy chọn thêm (truyền sau `start_worker.bat` hoặc `quizgen_worker.py`):\n"
        "   - `--setup-gpu`  : Ép thử cài/nâng cấp lại CUDA (`onnxruntime-gpu` + `paddlepaddle-gpu`).\n"
        "   - `--require-gpu`: Chặn chạy nếu máy không sẵn sàng NVIDIA CUDA.\n"
        "5. Kiểm tra kết nối & hàng đợi tại Admin Portal -> Hạ tầng & Tác vụ.\n"
    )

    z_buf = io.BytesIO()
    with zipfile.ZipFile(z_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("quizgen_worker.py", WORKER_KIT_SCRIPT_PATH.read_text(encoding="utf-8"))
        zf.writestr("worker_config.json", json.dumps(cfg_payload, ensure_ascii=False, indent=2))
        zf.writestr("requirements_worker.txt", req_txt)
        zf.writestr("start_worker.bat", bat_txt)
        zf.writestr("start_worker.sh", sh_txt)
        zf.writestr("README_WORKER.txt", readme_txt)

    return Response(
        content=z_buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="quizgen-worker-kit.zip"'},
    )
