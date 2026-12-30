#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QuizGen AI Distributed OCR / GPU Worker (`quizgen_worker.py`).

Chạy trên bất kỳ máy trạm Windows / Linux / Mac nào (ưu tiên NVIDIA CUDA nếu có, fallback CPU đa nhân).
Tính năng:
- Tự đăng ký phần cứng (GPU/VRAM/CPU) & gửi Heartbeat mỗi 4s.
- Tự nhận cờ ABORT ngay khi người dùng bấm Hủy / Xóa giáo trình trên Web.
- Atomic Claim từ hàng đợi nhiều máy song song (không trùng lặp giữa các máy).
- Xử lý trọn gói `bundle.zip`:
  + PaddleOCR (hỗ trợ cả v2 & v3, tự xoay trang nghiêng/ngược, đa ngôn ngữ `vi/en/zh/ja/ko/ru/de/fr`).
  + RapidLaTeXOCR / Pix2Tex (nếu cài) cho MathType `.wmf/.emf` (render trực tiếp trên Windows) & công thức.
  + Phân loại ảnh nhúng: Ảnh nhiều chữ -> OCR thế chỗ; Hình vẽ/Biểu đồ/Mạch điện -> Giữ ảnh gốc + nhãn từ khóa.
"""

from __future__ import annotations

import os

# Tắt bước ping model hoster chậm chạp của PaddleX/PaddleOCR trước khi import
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
os.environ.setdefault("DISABLE_MODEL_SOURCE_CHECK", "True")

import argparse
import hashlib
import inspect
import io
import json
import logging
import platform
import re
import secrets
import shutil
import site
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _register_nvidia_dll_dirs() -> None:
    """Đăng ký thư mục DLL CUDA/cuDNN trong `.venv/Lib/site-packages/nvidia/*/bin` trên Windows cho ONNX Runtime GPU."""
    if os.name != "nt":
        return
    try:
        candidates = list(site.getsitepackages() or [])
    except Exception:
        candidates = []
    for sp in candidates:
        nv_root = Path(sp) / "nvidia"
        if not nv_root.exists():
            continue
        for bin_dir in nv_root.glob("*/bin"):
            b_str = str(bin_dir)
            if b_str not in os.environ.get("PATH", ""):
                os.environ["PATH"] = b_str + os.pathsep + os.environ.get("PATH", "")
            if hasattr(os, "add_dll_directory"):
                try:
                    os.add_dll_directory(b_str)
                except OSError:
                    pass


_register_nvidia_dll_dirs()


def _query_nvidia_smi() -> Optional[Dict[str, Any]]:
    """Truy vấn tên GPU, driver, VRAM (MB) và Compute Capability qua `nvidia-smi`."""
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,driver_version,memory.total,compute_cap",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            first = proc.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in first.split(",")]
            vram_val = 0
            if len(parts) > 2:
                m_vr = re.search(r"(\d+)", parts[2])
                if m_vr:
                    vram_val = int(m_vr.group(1))
            compute_cap: Optional[Tuple[int, int]] = None
            if len(parts) > 3:
                m_cc = re.match(r"^(\d+)\.(\d+)$", parts[3])
                if m_cc:
                    compute_cap = (int(m_cc.group(1)), int(m_cc.group(2)))
            return {
                "name": parts[0],
                "driver": parts[1] if len(parts) > 1 else "",
                "vram_mb": vram_val,
                "compute_cap": compute_cap,
            }
    except Exception:
        pass
    return None


def _detect_nvidia_gpu() -> Optional[Tuple[str, str, int]]:
    """Kiểm tra nhanh máy trạm có card NVIDIA + driver CUDA + VRAM (MB) qua `nvidia-smi` không."""
    info = _query_nvidia_smi()
    if not info:
        return None
    return (str(info["name"]), str(info["driver"]), int(info["vram_mb"]))


def _bootstrap_dependencies() -> None:
    """Tự động cài đặt thư viện thiếu từ requirements_worker.txt nếu chạy trực tiếp mà máy chưa có."""
    mods = ["httpx", "PIL", "paddleocr", "onnxruntime"]
    if sys.version_info < (3, 13):
        mods.append("rapid_latex_ocr")
    missing = False
    for mod in mods:
        try:
            __import__(mod)
        except ImportError:
            missing = True
            break
    if not missing:
        return
    req_file = Path(__file__).resolve().parent / "requirements_worker.txt"
    if req_file.exists():
        print("[Bootstrap] Phát hiện thiếu thư viện OCR/LaTeX -> đang tự động cài đặt...")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-cache-dir", "-r", str(req_file)],
            check=False,
        )


def _run_pip_with_stall_guard(
    cmd: List[str],
    watch_dirs: Sequence[Path],
    stall_timeout_sec: int = 45,
    max_total_sec: int = 480,
) -> Tuple[int, bool]:
    """Chạy `pip` có giám sát dung lượng tải về: tự hủy trong ~45s nếu CDN bị treo, nhưng cho phép tải hết nếu băng thông vẫn đang chạy."""
    proc = subprocess.Popen(cmd)
    start_ts = time.monotonic()
    last_growth_ts = start_ts
    last_bytes = -1

    def _measure_bytes() -> int:
        total = 0
        for wd in watch_dirs:
            try:
                if not wd.exists():
                    continue
                for p in wd.rglob("*"):
                    if p.is_file():
                        try:
                            total += p.stat().st_size
                        except OSError:
                            pass
            except Exception:
                pass
        return total

    while True:
        rc = proc.poll()
        if rc is not None:
            return int(rc), False
        now = time.monotonic()
        cur_bytes = _measure_bytes()
        if cur_bytes > last_bytes:
            last_bytes = cur_bytes
            last_growth_ts = now
        if (now - last_growth_ts) >= stall_timeout_sec or (now - start_ts) >= max_total_sec:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            return -1, True
        time.sleep(5)


def _probe_gpu_packages_subprocess() -> Dict[str, Any]:
    """
    Kiểm tra trạng thái Paddle/ONNX/cuDNN trong tiến trình con sạch trước khi parent import DLL,
    tránh giữ nguyên `sys.modules['paddle']` bản CPU cũ sau khi vừa nâng cấp `paddlepaddle-gpu`.
    """
    probe_code = (
        "import importlib.metadata, json\n"
        "out = {'paddle_cpu_ok': False, 'paddle_cuda': False, 'paddle_tensor_ok': False, "
        "'paddle_cuda_ver': '', 'cudnn_ver': '', 'ort_ok': False}\n"
        "try:\n"
        "    out['cudnn_ver'] = str(importlib.metadata.version('nvidia-cudnn-cu12'))\n"
        "except Exception:\n"
        "    pass\n"
        "try:\n"
        "    import paddle\n"
        "    out['paddle_cpu_ok'] = True\n"
        "    out['paddle_cuda_ver'] = str(getattr(getattr(paddle, 'version', None), 'cuda', lambda: '')() or '')\n"
        "    if paddle.device.is_compiled_with_cuda():\n"
        "        out['paddle_cuda'] = True\n"
        "        paddle.set_device('gpu:0')\n"
        "        s = float((paddle.ones([2, 2]) + paddle.ones([2, 2])).sum().item())\n"
        "        out['paddle_tensor_ok'] = abs(s - 8.0) < 1e-3\n"
        "except Exception:\n"
        "    pass\n"
        "try:\n"
        "    import onnxruntime as ort\n"
        "    out['ort_ok'] = 'CUDAExecutionProvider' in (ort.get_available_providers() or [])\n"
        "except Exception:\n"
        "    pass\n"
        "print(json.dumps(out))\n"
    )
    default_out: Dict[str, Any] = {
        "paddle_cpu_ok": False,
        "paddle_cuda": False,
        "paddle_tensor_ok": False,
        "paddle_cuda_ver": "",
        "cudnn_ver": "",
        "ort_ok": False,
    }
    try:
        proc = subprocess.run(
            [sys.executable, "-c", probe_code],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        for line in reversed((proc.stdout or "").splitlines()):
            line_s = line.strip()
            if line_s.startswith("{") and line_s.endswith("}"):
                parsed = json.loads(line_s)
                if isinstance(parsed, dict):
                    default_out.update(parsed)
                    return default_out
    except Exception:
        pass
    return default_out


def _parse_ver_tuple(ver_str: str) -> Tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", ver_str or "")]
    return tuple(nums[:4])


def _ensure_gpu_packages(force_retry: bool = False) -> bool:
    """
    Khi máy có GPU NVIDIA: kiểm tra Compute Capability + nâng cấp `onnxruntime-gpu` & `paddlepaddle-gpu`
    trong tiến trình con sạch trước khi nạp DLL vào RAM, đồng thời vá `nvidia-cudnn-cu12>=9.9.0` nếu lệch chuẩn.
    """
    gpu_meta = _query_nvidia_smi()
    if not gpu_meta:
        print("[Hardware] Không phát hiện card NVIDIA CUDA -> chạy chế độ CPU đa nhân.")
        return False

    gpu_name = str(gpu_meta["name"])
    drv = str(gpu_meta["driver"])
    comp_cap = gpu_meta.get("compute_cap")
    cap_txt = f" | Compute {comp_cap[0]}.{comp_cap[1]}" if comp_cap else ""
    print(f"[Hardware] Phát hiện GPU NVIDIA: {gpu_name} (Driver {drv or 'N/A'}{cap_txt})")

    probe = _probe_gpu_packages_subprocess()
    paddle_cpu_ok = bool(probe["paddle_cpu_ok"])
    paddle_cuda_built = bool(probe["paddle_cuda"])
    paddle_ok = bool(probe["paddle_tensor_ok"])
    ort_ok = bool(probe["ort_ok"])

    kit_dir = Path(__file__).resolve().parent
    marker = kit_dir / ".gpu_bootstrap_attempted"

    if comp_cap is not None and comp_cap < (7, 0) and not paddle_ok:
        print(
            f"[Hardware] GPU {gpu_name} thuộc kiến trúc cũ (SM {comp_cap[0]}.{comp_cap[1]} < 7.0 Volta); "
            "bản PaddlePaddle 3.x chính thức chỉ biên dịch nhân CUDA cho RTX/Volta (>= 7.0) -> "
            "bỏ qua cài 1.3 GB CUDA và tự động chạy CPU ổn định (enable_mkldnn=False)."
        )
        if paddle_cpu_ok:
            try:
                marker.write_text(
                    f"checked={int(time.time())} pascal_sm={comp_cap[0]}.{comp_cap[1]} paddle_ok=False\n",
                    encoding="utf-8",
                )
            except Exception:
                pass
        return False

    if paddle_ok and ort_ok:
        return True

    if marker.exists() and not force_retry and paddle_cpu_ok and not paddle_cuda_built:
        print("[GPU Setup] Trước đó đã thử cài CUDA nhưng giữ CPU dự phòng (dùng `--setup-gpu` để thử lại).")
        return False

    # 1. Nâng cấp onnxruntime-gpu từ PyPI (phục vụ RapidLaTeXOCR; gỡ bản CPU trước để tránh xung đột DLL)
    if not ort_ok:
        print("[GPU Setup] Đang cài `onnxruntime-gpu` cho RapidLaTeXOCR...")
        subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", "onnxruntime"], check=False)
        res_ort = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-cache-dir", "--upgrade", "--default-timeout=25", "onnxruntime-gpu"],
            check=False,
        )
        if res_ort.returncode != 0:
            subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir", "onnxruntime>=1.17.0"], check=False)

    # 2. Tải & cài wheel `paddlepaddle-gpu>=3.0.0` (nếu chưa có bản GPU), luôn giữ tạm trên chính ổ chứa Worker
    tmp_root = Path(os.environ.get("TEMP") or kit_dir)
    if not paddle_cuda_built:
        installed_gpu_wheel = False
        for cuda_tag in ("cu126", "cu118"):
            idx_url = f"https://www.paddlepaddle.org.cn/packages/stable/{cuda_tag}/"
            print(f"[GPU Setup] Đang kiểm tra & tải `paddlepaddle-gpu>=3.0.0` ({cuda_tag})...")
            with tempfile.TemporaryDirectory(prefix="qgw_whl_", dir=str(kit_dir)) as tmp_whl:
                dl_rc, dl_stalled = _run_pip_with_stall_guard(
                    [
                        sys.executable, "-m", "pip", "download", "--no-cache-dir",
                        "--dest", tmp_whl,
                        "--default-timeout=25", "--retries=1",
                        "--no-deps", "paddlepaddle-gpu>=3.0.0", "-i", idx_url,
                    ],
                    watch_dirs=[Path(tmp_whl), tmp_root],
                    stall_timeout_sec=45,
                    max_total_sec=900,
                )
                if dl_stalled:
                    print(f"[GPU Setup] Tải `paddlepaddle-gpu` ({cuda_tag}) bị treo/chậm bất thường -> chuyển dự phòng ổn định.")
                    break
                whl_files = sorted(Path(tmp_whl).glob("*.whl"))
                if dl_rc == 0 and whl_files:
                    subprocess.run([sys.executable, "-m", "pip", "uninstall", "-y", "paddlepaddle"], check=False)
                    paddle_cpu_ok = False
                    inst_rc, inst_stalled = _run_pip_with_stall_guard(
                        [
                            sys.executable, "-m", "pip", "install", "--no-cache-dir",
                            "--default-timeout=25", "--retries=1",
                            "--find-links", tmp_whl, str(whl_files[0]),
                            "--extra-index-url", idx_url,
                        ],
                        watch_dirs=[kit_dir / ".venv", tmp_root],
                        stall_timeout_sec=60,
                        max_total_sec=1800,
                    )
                    if inst_stalled:
                        print(f"[GPU Setup] Cài đặt phụ thuộc CUDA ({cuda_tag}) bị treo hoặc quá thời gian -> khôi phục CPU.")
                        break
                    if inst_rc == 0:
                        installed_gpu_wheel = True
                        break
        if installed_gpu_wheel:
            probe = _probe_gpu_packages_subprocess()
            paddle_cpu_ok = bool(probe["paddle_cpu_ok"])
            paddle_cuda_built = bool(probe["paddle_cuda"])
            paddle_ok = bool(probe["paddle_tensor_ok"])

    # 3. Vá lệch phiên bản cuDNN trên cu126 (mirror cu126 kèm 9.5.1.17 trong khi Paddle 3.3.1 build với cuDNN 9.9)
    if paddle_cuda_built and str(probe.get("paddle_cuda_ver") or "").startswith("12"):
        cudnn_ver = _parse_ver_tuple(str(probe.get("cudnn_ver") or ""))
        if cudnn_ver and cudnn_ver < (9, 9, 0):
            print(f"[GPU Setup] Nâng cấp `nvidia-cudnn-cu12` ({probe.get('cudnn_ver')} -> >=9.9.0) cho tương thích Paddle CUDA 12.6...")
            cdn_rc, _ = _run_pip_with_stall_guard(
                [
                    sys.executable, "-m", "pip", "install", "--no-cache-dir", "--no-deps", "--upgrade",
                    "--default-timeout=25", "--retries=1", "nvidia-cudnn-cu12>=9.9.0,<9.11.0",
                ],
                watch_dirs=[kit_dir / ".venv", tmp_root],
                stall_timeout_sec=60,
                max_total_sec=1200,
            )
            if cdn_rc == 0:
                probe = _probe_gpu_packages_subprocess()
                paddle_ok = bool(probe["paddle_tensor_ok"])

    if not paddle_ok:
        if not paddle_cpu_ok and not paddle_cuda_built:
            print("[GPU Setup] Cài CUDA chưa thành công -> đang khôi phục `paddlepaddle` CPU dự phòng...")
            reinst = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--no-cache-dir", "paddlepaddle>=2.6.0"],
                check=False,
            )
            paddle_cpu_ok = reinst.returncode == 0
        if paddle_cuda_built:
            print(f"[GPU Setup] GPU {gpu_name} không vượt qua kiểm thử nhân CUDA -> tự động dùng CPU đa nhân an toàn!")
        else:
            print("[GPU Setup] Không tải/cài được CUDA cho PaddlePaddle -> tự động giữ CPU chạy ổn định!")

    if paddle_ok or paddle_cpu_ok:
        try:
            marker.write_text(
                f"checked={int(time.time())} paddle_ok={paddle_ok} ort_ok={bool(probe['ort_ok'])}\n",
                encoding="utf-8",
            )
        except Exception:
            pass
    return paddle_ok


_bootstrap_dependencies()

import httpx
from PIL import Image, ImageOps

logger = logging.getLogger("quizgen-worker")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stderr)
    _handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"))
    logger.addHandler(_handler)

_CAPTION_RE = re.compile(
    r"(?:Hình|Sơ đồ|Biểu đồ|Đồ thị|Figure|Fig\.?|Diagram|Chart)\s+[0-9A-Za-z\.\-]+",
    re.IGNORECASE,
)

_LANG_MAP = {
    "auto": "vi",
    "vi": "vi",
    "en": "en",
    "zh": "ch",
    "ja": "japan",
    "ko": "korean",
    "ru": "ru",
    "de": "german",
    "fr": "fr",
}


def _detect_selected_gpu_index() -> Optional[str]:
    """Lấy chỉ số GPU đang chọn (CUDA_VISIBLE_DEVICES hoặc torch.cuda.current_device) để phân biệt nhiều GPU trên 1 máy."""
    cvd = os.environ.get("CUDA_VISIBLE_DEVICES", "").strip()
    if cvd and cvd.lower() not in ("none", "-1", "void"):
        first = cvd.split(",")[0].strip()
        clean = re.sub(r"[^a-zA-Z0-9]", "", first)[:8]
        if clean:
            return clean
    try:
        import torch

        if torch.cuda.is_available():
            return str(int(torch.cuda.current_device()))
    except Exception:
        pass
    return None


def _get_or_create_machine_node_suffix() -> str:
    """Sinh và lưu cố định mã định danh máy trạm trong `.worker_instance_id` để không tạo trùng card khi bật/tắt Worker."""
    kit_dir = Path(__file__).resolve().parent
    id_file = kit_dir / ".worker_instance_id"
    try:
        if id_file.exists():
            saved = re.sub(r"[^a-z0-9]", "", id_file.read_text(encoding="utf-8").strip().lower())[:12]
            if len(saved) >= 6:
                return saved
    except Exception:
        pass
    fresh = secrets.token_hex(4)
    try:
        id_file.write_text(f"{fresh}\n", encoding="utf-8")
    except Exception:
        return f"p{os.getpid()}-{secrets.token_hex(2)}"
    return fresh


_PADDLE_CUDA_RUNTIME_CHECKED: Optional[Tuple[bool, str]] = None


def _get_paddle_cuda_runtime_status() -> Tuple[bool, str]:
    """
    Xác minh nhân CUDA của Paddle thực sự tính toán đúng (`ones + ones == 8.0`).
    `paddle.device.is_compiled_with_cuda()` và `paddle.utils.run_check()` có thể báo True giả
    trên Pascal SM 6.1 (GTX 1050 Ti) dù nhân custom trả toàn số 0.
    """
    global _PADDLE_CUDA_RUNTIME_CHECKED
    if _PADDLE_CUDA_RUNTIME_CHECKED is not None:
        return _PADDLE_CUDA_RUNTIME_CHECKED
    try:
        import paddle

        if not paddle.device.is_compiled_with_cuda():
            _PADDLE_CUDA_RUNTIME_CHECKED = (False, "")
            return _PADDLE_CUDA_RUNTIME_CHECKED
        cap = None
        try:
            cap = paddle.device.cuda.get_device_capability()
        except Exception:
            pass
        paddle.set_device("gpu:0")
        chk = float((paddle.ones([2, 2]) + paddle.ones([2, 2])).sum().item())
        if abs(chk - 8.0) >= 1e-3:
            cap_str = f"SM {cap[0]}.{cap[1]}" if cap else "GPU"
            _PADDLE_CUDA_RUNTIME_CHECKED = (False, f"nhân CUDA {cap_str} trả kết quả sai ({chk})")
            return _PADDLE_CUDA_RUNTIME_CHECKED
        _PADDLE_CUDA_RUNTIME_CHECKED = (True, "")
        return _PADDLE_CUDA_RUNTIME_CHECKED
    except Exception as exc:
        _PADDLE_CUDA_RUNTIME_CHECKED = (False, str(exc)[:80])
        return _PADDLE_CUDA_RUNTIME_CHECKED


def detect_hardware_profile(prefer_gpu: bool = True, worker_token: Optional[str] = None) -> Dict[str, Any]:
    """Nhận diện phần cứng máy trạm (CUDA GPU hoặc CPU đa nhân) và sinh worker_id ổn định trên mỗi thư mục cài đặt."""
    hostname = socket.gethostname() or platform.node() or "worker-node"
    cpu_cores = max(1, int(os.cpu_count() or 1))
    device_type = "cpu"
    gpu_name = None
    vram_mb = 0
    paddle_cuda_reason = ""

    if prefer_gpu:
        paddle_cuda, paddle_cuda_reason = _get_paddle_cuda_runtime_status()
        nv_info = _detect_nvidia_gpu()
        if nv_info:
            gpu_name = nv_info[0]
            vram_mb = int(nv_info[2] or 0)
        try:
            import torch

            if torch.cuda.is_available():
                gpu_name = str(torch.cuda.get_device_name(0))
                props = torch.cuda.get_device_properties(0)
                vram_mb = int(getattr(props, "total_memory", 0) // (1024 * 1024))
        except Exception:
            pass

        if paddle_cuda:
            device_type = "cuda"
            base_gpu = gpu_name or "NVIDIA CUDA GPU"
            gpu_name = base_gpu if paddle_cuda else f"{base_gpu} (LaTeX GPU / OCR CPU)"
        elif gpu_name:
            device_type = "cpu"
            suffix = f": {paddle_cuda_reason}" if paddle_cuda_reason else ""
            gpu_name = f"{gpu_name} (CPU fallback{suffix})"

    safe_host = re.sub(r"[^a-z0-9\-]", "-", hostname.lower()).strip("-")[:36] or "worker-node"
    gpu_idx = _detect_selected_gpu_index() if device_type == "cuda" else None
    gpu_part = f"g{gpu_idx}-" if gpu_idx is not None else ""
    suffix_parts = [_get_or_create_machine_node_suffix()]
    if worker_token:
        suffix_parts.append(hashlib.sha256(worker_token.encode("utf-8")).hexdigest()[:4])
    worker_id = f"{safe_host}-{device_type}-{gpu_part}{'-'.join(suffix_parts)}"[:78]

    return {
        "worker_id": worker_id,
        "hostname": hostname,
        "device_type": device_type,
        "gpu_name": gpu_name,
        "vram_mb": vram_mb,
        "cpu_cores": cpu_cores,
    }


def _verify_paddle_ocr_sanity(ocr_engine: Any) -> bool:
    """Chạy kiểm thử nhanh trên 1 ảnh mẫu `'QuizGen 2026'` trước khi tin cậy chế độ GPU OCR."""
    if ocr_engine is None:
        return False
    try:
        from PIL import ImageDraw, ImageFont

        im = Image.new("RGB", (360, 96), (255, 255, 255))
        draw = ImageDraw.Draw(im)
        font = None
        for font_name in (
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "arial.ttf",
        ):
            try:
                font = ImageFont.truetype(font_name, 34)
                break
            except Exception:
                continue
        if font is not None:
            draw.text((24, 28), "QuizGen 2026", fill=(0, 0, 0), font=font)
        else:
            # Nếu không có TrueType font, vẽ chữ mặc định rồi phóng đại x3 để nhận diện rõ
            small = Image.new("RGB", (120, 32), (255, 255, 255))
            sd = ImageDraw.Draw(small)
            sd.text((6, 8), "QuizGen 2026", fill=(0, 0, 0))
            im = small.resize((360, 96))
            small.close()

        buf = io.BytesIO()
        im.save(buf, format="PNG")
        im.close()
        lines = _run_paddle_on_image_bytes(ocr_engine, buf.getvalue())
        joined = re.sub(r"[^a-z0-9]", "", "".join(str(x.get("text") or "") for x in lines).lower())
        ok = ("quizgen" in joined) or ("2026" in joined)
        if not ok:
            logger.warning("[OCR] Sanity self-test failed (got=%r)", [x.get("text") for x in lines][:4])
        return ok
    except Exception as exc:
        logger.debug("[OCR] Sanity check skipped: %s", exc)
        return True


class VietOcrOnnxRecognizer:
    """
    Bộ nhận diện chữ tiếng Việt chuẩn đủ 229 ký tự Việt/Anh (VGG-Transformer Apache-2.0 thuần ONNX).
    Khắc phục triệt để lỗi mất ~60 ký tự dấu ghép (`ề, ệ, ễ, ế, ố, ộ, ở, ớ, ứ, ả`) của PaddleOCR PP-OCRv5/v6
    mà không cần cài PyTorch ~2.5 GB.
    """

    _HF_BASE = "https://huggingface.co/dzngo/vietocr-models/resolve/main/vietocr"

    def __init__(self, prefer_gpu: bool = False) -> None:
        self.prefer_gpu = prefer_gpu
        self._enc = None
        self._dec = None
        self._vocab: List[str] = []
        self._ready = False
        self._init_lock = threading.Lock()

    def ensure_loaded(self) -> bool:
        if self._ready:
            return True
        with self._init_lock:
            if self._ready:
                return True
            try:
                import onnxruntime as ort

                if self.prefer_gpu and hasattr(ort, "preload_dlls"):
                    try:
                        ort.preload_dlls(cuda=True, cudnn=True)
                    except Exception:
                        pass

                kit_dir = Path(__file__).resolve().parent
                cache_root = Path(os.environ.get("HF_HOME") or (kit_dir / ".cache")) / "vietocr_onnx"
                cache_root.mkdir(parents=True, exist_ok=True)
                for fn in ("encoder_fp16.onnx", "decoder_fp16.onnx", "vocab.txt"):
                    target = cache_root / fn
                    if not target.exists() or target.stat().st_size == 0:
                        logger.info("[VietOCR] Đang tải model ONNX tiếng Việt (%s)...", fn)
                        tmp_dl = target.with_suffix(target.suffix + ".tmp")
                        with urllib.request.urlopen(f"{self._HF_BASE}/{fn}", timeout=90) as resp:
                            tmp_dl.write_bytes(resp.read())
                        tmp_dl.replace(target)

                self._vocab = (cache_root / "vocab.txt").read_text(encoding="utf-8").splitlines()
                avail = ort.get_available_providers() or []
                providers = (
                    ["CUDAExecutionProvider", "CPUExecutionProvider"]
                    if (self.prefer_gpu and "CUDAExecutionProvider" in avail)
                    else ["CPUExecutionProvider"]
                )
                self._enc = ort.InferenceSession(str(cache_root / "encoder_fp16.onnx"), providers=providers)
                self._dec = ort.InferenceSession(str(cache_root / "decoder_fp16.onnx"), providers=providers)
                self._ready = True
                logger.info("[VietOCR] Sẵn sàng nhận diện dấu tiếng Việt chuẩn (providers=%s)", self._enc.get_providers())
                return True
            except Exception as exc:
                logger.warning("[VietOCR] Chưa nạp được VietOCR ONNX (%s) — dùng OCR dự phòng.", exc)
                self._ready = False
                return False

    def _infer_single_crop(self, pil_crop: Image.Image) -> str:
        import numpy as np

        w = max(32, min(512, int(round(32 * pil_crop.width / max(1, pil_crop.height)))))
        resized = pil_crop.convert("RGB").resize((w, 32), Image.Resampling.BICUBIC)
        try:
            x = (np.asarray(resized, np.float32) / 255.0).transpose(2, 0, 1)[None]
        finally:
            resized.close()
        enc_in_name = self._enc.get_inputs()[0].name
        dec_in_tok = self._dec.get_inputs()[0].name
        dec_in_mem = self._dec.get_inputs()[1].name
        memory = self._enc.run(None, {enc_in_name: x})[0]
        ids = [1]
        for _ in range(160):
            tok_arr = np.array([ids], np.int64).T
            logits = self._dec.run(None, {dec_in_tok: tok_arr, dec_in_mem: memory})[0]
            nxt = int(logits[0].argmax())
            if nxt == 2:
                break
            ids.append(nxt)
        return "".join(self._vocab[i] for i in ids[1:] if 0 <= i < len(self._vocab)).strip()

    def recognize_crop(self, pil_crop: Image.Image) -> str:
        if not self.ensure_loaded() or pil_crop.width < 6 or pil_crop.height < 6:
            return ""
        raw_w = int(round(32 * pil_crop.width / max(1, pil_crop.height)))
        if raw_w <= 600:
            return self._infer_single_crop(pil_crop)
        # Dòng siêu dài (>600px ở 32px height) vượt khung vị trí encoder 512px -> tách đôi có chồng biên nhẹ
        mid = pil_crop.width // 2
        left = pil_crop.crop((0, 0, min(pil_crop.width, mid + 10), pil_crop.height))
        right = pil_crop.crop((max(0, mid - 10), 0, pil_crop.width, pil_crop.height))
        try:
            t1 = self._infer_single_crop(left)
            t2 = self._infer_single_crop(right)
            return f"{t1} {t2}".strip()
        finally:
            left.close()
            right.close()


class OcrEngineManager:
    """Khởi tạo & cache lazy bộ PaddleOCR theo ngôn ngữ + VietOCR ONNX + RapidLaTeXOCR."""

    def __init__(self, use_gpu: bool = False, enable_latex: bool = True) -> None:
        self.use_gpu = use_gpu
        self.enable_latex = enable_latex
        self._force_paddle_cpu = False
        self._gpu_sanity_verified: Optional[bool] = None
        self._ocr_cache: Dict[str, Any] = {}
        self._vietocr: Optional[VietOcrOnnxRecognizer] = None
        self._vietocr_checked = False
        self._latex_engine: Any = None
        self._latex_checked = False
        self._layout_engine: Any = None
        self._layout_checked = False
        self._lock = threading.Lock()

    def get_vietocr(self) -> Optional[VietOcrOnnxRecognizer]:
        with self._lock:
            if self._vietocr_checked:
                return self._vietocr
            self._vietocr_checked = True
            rec = VietOcrOnnxRecognizer(prefer_gpu=self.use_gpu)
            if rec.ensure_loaded():
                self._vietocr = rec
            else:
                self._vietocr = None
            return self._vietocr

    def _can_use_paddle_gpu(self) -> bool:
        if not self.use_gpu or self._force_paddle_cpu:
            return False
        ok, _ = _get_paddle_cuda_runtime_status()
        return ok

    def get_layout_detector(self) -> Optional[Any]:
        """Nạp model LayoutDetection (`PP-DocLayout_plus-L`) để cắt vùng Figure, công thức & tiêu đề chương."""
        with self._lock:
            if self._layout_checked:
                return self._layout_engine
            self._layout_checked = True
            try:
                from paddleocr import LayoutDetection

                layout_sig = inspect.signature(LayoutDetection.__init__).parameters
                layout_kwargs: Dict[str, Any] = {}
                paddle_cuda = self._can_use_paddle_gpu()
                layout_kwargs["device"] = "gpu:0" if paddle_cuda else "cpu"
                # Paddle 3.3.x + oneDNN (MKLDNN) trên CPU gặp lỗi PIR ConvertPirAttribute2RuntimeAttribute -> tắt MKLDNN khi chạy CPU
                if not paddle_cuda and (
                    "enable_mkldnn" in layout_sig
                    or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in layout_sig.values())
                ):
                    layout_kwargs["enable_mkldnn"] = False
                logger.info("[Layout] Loading PP-DocLayout_plus-L (device=%s)...", layout_kwargs.get("device", "auto"))
                self._layout_engine = LayoutDetection(**layout_kwargs)
                return self._layout_engine
            except Exception as exc:
                logger.info("[Layout] LayoutDetection chưa khả dụng (%s) — chạy bằng OCR thuần.", exc)
                self._layout_engine = None
                return None

    def _build_paddle_ocr_instance(self, p_lang: str, paddle_cuda: bool) -> Any:
        from paddleocr import PaddleOCR

        sig = inspect.signature(PaddleOCR.__init__).parameters
        kwargs: Dict[str, Any] = {"lang": p_lang}
        if "use_doc_orientation_classify" in sig:
            kwargs["use_doc_orientation_classify"] = True
        if "use_textline_orientation" in sig:
            kwargs["use_textline_orientation"] = False
        if "use_doc_unwarping" in sig:
            kwargs["use_doc_unwarping"] = False
        if "use_angle_cls" in sig:
            kwargs["use_angle_cls"] = True
        try:
            import paddle

            if paddle_cuda:
                paddle.set_device("gpu:0")
        except Exception:
            pass
        if "use_gpu" in sig:
            kwargs["use_gpu"] = paddle_cuda
        elif "kwargs" in sig or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.values()):
            kwargs["device"] = "gpu:0" if paddle_cuda else "cpu"
        # Paddle 3.3.x CPU + oneDNN gây lỗi PIR ConvertPirAttribute2RuntimeAttribute -> tắt MKLDNN khi chạy CPU
        if not paddle_cuda and (
            "enable_mkldnn" in sig
            or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.values())
        ):
            kwargs["enable_mkldnn"] = False
        if "show_log" in sig:
            kwargs["show_log"] = False
        logger.info("[OCR] Loading PaddleOCR model (lang=%s, paddle_gpu=%s)...", p_lang, paddle_cuda)
        return PaddleOCR(**kwargs)

    def get_paddle_ocr(self, scan_language: str = "vi") -> Optional[Any]:
        p_lang = _LANG_MAP.get((scan_language or "vi").strip().lower(), "vi")
        with self._lock:
            if p_lang in self._ocr_cache:
                return self._ocr_cache[p_lang]
            try:
                paddle_cuda = self._can_use_paddle_gpu()
                engine = self._build_paddle_ocr_instance(p_lang, paddle_cuda=paddle_cuda)
                if paddle_cuda and self._gpu_sanity_verified is None:
                    if _verify_paddle_ocr_sanity(engine):
                        self._gpu_sanity_verified = True
                    else:
                        logger.warning(
                            "[OCR] Kiểm thử ảnh mẫu GPU thất bại -> tự động chuyển toàn bộ PaddleOCR & LayoutDetection sang CPU an toàn!"
                        )
                        self._gpu_sanity_verified = False
                        self._force_paddle_cpu = True
                        self._ocr_cache.clear()
                        self._layout_engine = None
                        self._layout_checked = False
                        engine = self._build_paddle_ocr_instance(p_lang, paddle_cuda=False)
                self._ocr_cache[p_lang] = engine
                return engine
            except Exception as exc:
                logger.error("[OCR] Cannot initialize PaddleOCR (%s): %s", p_lang, exc)
                return None

    def get_latex_ocr(self) -> Optional[Any]:
        if not self.enable_latex:
            return None
        with self._lock:
            if self._latex_checked:
                return self._latex_engine
            self._latex_checked = True
            try:
                from rapid_latex_ocr import LaTeXOCR

                logger.info("[LaTeX] Loading RapidLaTeXOCR...")
                self._latex_engine = LaTeXOCR()
                return self._latex_engine
            except Exception:
                pass
            try:
                from pix2tex.cli import LatexOCR

                logger.info("[LaTeX] Loading Pix2Tex LatexOCR...")
                self._latex_engine = LatexOCR()
                return self._latex_engine
            except Exception:
                logger.info("[LaTeX] RapidLaTeXOCR/Pix2Tex chưa cài — công thức ảnh sẽ giữ ảnh gốc an toàn.")
                self._latex_engine = None
                return None


def _prepare_bgr_for_inference(img_bytes: bytes, max_side: int = 1600):
    """Chuyển bytes ảnh sang numpy BGR C-contiguous và thu nhỏ an toàn nếu cạnh quá lớn, trả về `(arr, sx, sy)`."""
    import numpy as np

    with Image.open(io.BytesIO(img_bytes)) as pil_im:
        rgb = pil_im.convert("RGB")
        try:
            orig_w, orig_h = max(1, rgb.width), max(1, rgb.height)
            if max(orig_w, orig_h) > max_side:
                rgb.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            cur_w, cur_h = max(1, rgb.width), max(1, rgb.height)
            sx = orig_w / float(cur_w)
            sy = orig_h / float(cur_h)
            arr = np.ascontiguousarray(np.array(rgb)[:, :, ::-1])
            return arr, sx, sy
        finally:
            rgb.close()


def _run_paddle_on_image_bytes(ocr_engine: Any, img_bytes: bytes) -> List[Dict[str, Any]]:
    """
    Chạy PaddleOCR trên bytes ảnh và chuẩn hóa kết quả (hỗ trợ cả PaddleOCR v2 và v3 `predict()`).
    Trả về list `{"text": str, "box": [x0, y0, x1, y1], "score": float}` đã sắp theo thứ tự đọc.
    """
    if ocr_engine is None or not img_bytes:
        return []

    lines_out: List[Dict[str, Any]] = []
    if hasattr(ocr_engine, "predict"):
        res = None
        sx = sy = 1.0
        for cap_side in (1600, 1280):
            try:
                arr, sx, sy = _prepare_bgr_for_inference(img_bytes, max_side=cap_side)
                res = list(ocr_engine.predict(arr) or [])
                break
            except Exception as pred_err:
                logger.warning("[OCR] Predict failed at max_side=%s (%s): %s", cap_side, type(pred_err).__name__, pred_err)
                res = None
        if not res:
            return []
        for item in res:
            rec_texts = []
            rec_scores = []
            dt_polys = []
            if isinstance(item, dict):
                rec_texts = item.get("rec_texts")
                if rec_texts is None:
                    rec_texts = []
                rec_scores = item.get("rec_scores")
                if rec_scores is None:
                    rec_scores = []
                dt_polys = item.get("dt_polys")
                if dt_polys is None or len(dt_polys) == 0:
                    dt_polys = item.get("rec_boxes")
                if dt_polys is None:
                    dt_polys = []
            else:
                rec_texts = getattr(item, "rec_texts", None)
                if rec_texts is None and hasattr(item, "get"):
                    rec_texts = item.get("rec_texts")
                if rec_texts is None:
                    rec_texts = []
                rec_scores = getattr(item, "rec_scores", None)
                if rec_scores is None and hasattr(item, "get"):
                    rec_scores = item.get("rec_scores")
                if rec_scores is None:
                    rec_scores = []
                dt_polys = getattr(item, "dt_polys", None)
                if (dt_polys is None or len(dt_polys) == 0) and hasattr(item, "get"):
                    dt_polys = item.get("dt_polys")
                if dt_polys is None:
                    dt_polys = []
            for idx, txt in enumerate(rec_texts):
                t_clean = str(txt or "").strip()
                if not t_clean:
                    continue
                sc = float(rec_scores[idx]) if idx < len(rec_scores) else 0.9
                box = [0.0, float(idx * 20) * sy, 100.0 * sx, float(idx * 20 + 18) * sy]
                if idx < len(dt_polys):
                    poly = dt_polys[idx]
                    try:
                        xs = [float(p[0]) for p in poly] if hasattr(poly[0], "__len__") else [float(poly[0]), float(poly[2])]
                        ys = [float(p[1]) for p in poly] if hasattr(poly[0], "__len__") else [float(poly[1]), float(poly[3])]
                        box = [min(xs) * sx, min(ys) * sy, max(xs) * sx, max(ys) * sy]
                    except Exception:
                        pass
                lines_out.append({"text": t_clean, "box": box, "score": sc})
    elif hasattr(ocr_engine, "ocr"):
        arr, sx, sy = _prepare_bgr_for_inference(img_bytes, max_side=1600)
        res = ocr_engine.ocr(arr, cls=True)
        for page_res in (res or []):
            if not page_res:
                continue
            for det in page_res:
                try:
                    poly, (txt, sc) = det[0], det[1]
                    t_clean = str(txt or "").strip()
                    if not t_clean:
                        continue
                    xs = [float(p[0]) * sx for p in poly]
                    ys = [float(p[1]) * sy for p in poly]
                    lines_out.append({
                        "text": t_clean,
                        "box": [min(xs), min(ys), max(xs), max(ys)],
                        "score": float(sc or 0.9),
                    })
                except Exception:
                    continue

    # Sắp xếp dòng theo tọa độ dọc y0 rồi hoành độ x0
    lines_out.sort(key=lambda it: (round(it["box"][1] / 12.0), it["box"][0]))
    return lines_out


def _finalize_formula_pil_to_png(im: Image.Image) -> bytes:
    im_rgb = im.convert("RGB")
    im_scaled = None
    im_expanded = None
    try:
        if im_rgb.width < 140 or im_rgb.height < 48:
            scale = max(2, min(4, 160 // max(1, im_rgb.height)))
            im_scaled = im_rgb.resize((im_rgb.width * scale, im_rgb.height * scale))
            src_im = im_scaled
        else:
            src_im = im_rgb
        im_expanded = ImageOps.expand(src_im, border=14, fill=(255, 255, 255))
        buf = io.BytesIO()
        im_expanded.save(buf, format="PNG")
        return buf.getvalue()
    finally:
        for obj in (im_expanded, im_scaled, im_rgb):
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass


def _render_wmf_to_png_bytes(blob: bytes, ext: str = "wmf") -> Optional[bytes]:
    """Render file MathType `.wmf`/`.emf`: dùng PIL trên Windows, hoặc LibreOffice headless trên Linux/Mac."""
    if not blob:
        return None
    try:
        with Image.open(io.BytesIO(blob)) as im:
            if hasattr(im, "load"):
                try:
                    im.load(dpi=220)
                except TypeError:
                    im.load()
            return _finalize_formula_pil_to_png(im)
    except Exception:
        pass

    soffice_bin = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice_bin:
        return None

    clean_ext = (ext or "wmf").strip().lower().lstrip(".")
    if clean_ext not in ("wmf", "emf"):
        clean_ext = "emf" if (len(blob) >= 44 and blob[:4] == b"\x01\x00\x00\x00" and blob[40:44] == b" EMF") else "wmf"

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            in_path = Path(tmpdir) / f"formula.{clean_ext}"
            out_png = Path(tmpdir) / "formula.png"
            in_path.write_bytes(blob)
            subprocess.run(
                [
                    soffice_bin,
                    "--headless",
                    "--norestore",
                    "--convert-to",
                    "png",
                    "--outdir",
                    tmpdir,
                    str(in_path),
                ],
                capture_output=True,
                timeout=20,
                check=False,
            )
            if out_png.exists() and out_png.stat().st_size > 0:
                with Image.open(out_png) as im:
                    return _finalize_formula_pil_to_png(im)
    except Exception as exc:
        logger.debug("[WMF/EMF] LibreOffice fallback skipped: %s", exc)
    return None


def _run_layout_detection(layout_eng: Any, img_bytes: bytes) -> List[Dict[str, Any]]:
    """Chạy `LayoutDetection` trả về list `{"label": str, "box": [x0,y0,x1,y1], "score": float}`."""
    if layout_eng is None or not img_bytes:
        return []

    out: List[Dict[str, Any]] = []
    try:
        arr, sx, sy = _prepare_bgr_for_inference(img_bytes, max_side=1600)
        res = layout_eng.predict(arr)
        for item in (res or []):
            boxes = item.get("boxes") if hasattr(item, "get") else getattr(item, "boxes", None)
            for b in (boxes or []):
                coord = b.get("coordinate") or []
                if len(coord) != 4:
                    continue
                out.append({
                    "label": str(b.get("label") or "").strip().lower(),
                    "score": float(b.get("score") or 0.0),
                    "box": [float(coord[0]) * sx, float(coord[1]) * sy, float(coord[2]) * sx, float(coord[3]) * sy],
                })
    except Exception as exc:
        logger.debug("[Layout] Inference warning: %s", exc)
    return out


def _box_center_inside(inner: Sequence[float], outer: Sequence[float], pad: float = 4.0) -> bool:
    cx = (float(inner[0]) + float(inner[2])) / 2.0
    cy = (float(inner[1]) + float(inner[3])) / 2.0
    return (float(outer[0]) - pad) <= cx <= (float(outer[2]) + pad) and (float(outer[1]) - pad) <= cy <= (float(outer[3]) + pad)


def _clean_figure_labels(raw_labels: str) -> str:
    """Loại bỏ ký tự nhiễu/ký hiệu đơn lẻ và khử trùng lặp nhãn OCR trên hình minh họa."""
    if not raw_labels:
        return ""
    seen: set = set()
    out: List[str] = []
    for part in str(raw_labels).split(","):
        tok = re.sub(r"[\ufffd\ue000-\uefff\uf100-\uf8df\u25a0\u25a1\u25ac\u25ad\u25ae\u25af○●▶◀▲▼►◄→←↔↑↓]", "", part).strip()
        if not tok or len(tok) <= 1 or re.fullmatch(r"[\u4e00-\u9fff\W_]+", tok):
            continue
        low = tok.lower()
        if low in seen:
            continue
        seen.add(low)
        out.append(tok)
    return ", ".join(out[:12])[:220]


def _should_refine_line_with_vietocr(paddle_text: str) -> bool:
    """Chỉ giữ kết quả Paddle trực tiếp khi dòng là công thức/ký hiệu Hy Lạp/toán học thuần túy."""
    txt = str(paddle_text or "").strip()
    if len(txt) < 2:
        return False
    if re.search(r"[∆∇∑∏∫√≤≥≈≠±×÷→←↔↑↓]", txt):
        return False
    alpha_chars = sum(1 for ch in txt if ch.isalpha())
    digit_op_chars = sum(1 for ch in txt if ch.isdigit() or ch in "=<>+-*/^()[]{}")
    if alpha_chars < 3 and digit_op_chars >= 2:
        return False
    return True


def _refine_vietnamese_lines(
    det_lines: List[Dict[str, Any]],
    img_bytes: bytes,
    viet_rec: Optional[VietOcrOnnxRecognizer],
    scan_lang: str,
    skip_boxes: Optional[Sequence[Sequence[float]]] = None,
) -> List[Dict[str, Any]]:
    """
    Kết hợp tọa độ dòng `dt_polys` từ Paddle với nhận diện dấu tiếng Việt chuẩn của `VietOcrOnnxRecognizer`
    trên các dòng văn bản thuộc ngôn ngữ `vi`/`auto`.
    """
    norm_lang = (scan_lang or "vi").strip().lower()
    if viet_rec is None or norm_lang not in ("vi", "auto") or not det_lines or not img_bytes:
        return det_lines
    try:
        with Image.open(io.BytesIO(img_bytes)) as raw_im:
            rgb_im = raw_im.convert("RGB")
            try:
                for it in det_lines:
                    bx = it.get("box") or [0, 0, 0, 0]
                    if skip_boxes and any(_box_center_inside(bx, sb, pad=2) for sb in skip_boxes):
                        continue
                    p_txt = str(it.get("text") or "").strip()
                    if not _should_refine_line_with_vietocr(p_txt):
                        continue
                    x0 = max(0, int(float(bx[0]) - 3))
                    y0 = max(0, int(float(bx[1]) - 3))
                    x1 = min(rgb_im.width, int(float(bx[2]) + 3))
                    y1 = min(rgb_im.height, int(float(bx[3]) + 3))
                    if (x1 - x0) < 12 or (y1 - y0) < 8:
                        continue
                    crop = rgb_im.crop((x0, y0, x1, y1))
                    try:
                        v_txt = viet_rec.recognize_crop(crop)
                    finally:
                        crop.close()
                    if v_txt and len(v_txt) >= max(2, int(len(p_txt) * 0.55)):
                        it["text"] = v_txt
            finally:
                rgb_im.close()
    except Exception as exc:
        logger.debug("[VietOCR] Line refinement skipped: %s", exc)
    return det_lines


def _validate_latex_formula(raw_latex: str) -> Optional[str]:
    """
    Hợp đồng kiểm định & chuẩn hóa cấu trúc LaTeX tương thích KaTeX: từ chối đầu ra ảo giác (`\boldmath` lặp,
    ngoặc lệch, token lặp vô hạn hoặc ký tự vỡ/CJK) và sửa các lỗi cú pháp nhẹ (`\\frac`, `\partialC`).
    """
    inner = str(raw_latex or "").strip()
    if inner.startswith("$$") and inner.endswith("$$") and len(inner) >= 4:
        inner = inner[2:-2].strip()
    elif inner.startswith("$") and inner.endswith("$") and len(inner) >= 2:
        inner = inner[1:-1].strip()
    if len(inner) < 2 or len(inner) > 360:
        return None
    if inner.endswith("\\"):
        return None
    if re.search(r"[\u4e00-\u9fff\ufffd\ue000-\uefff\uf100-\uf8df\u25a0\u25a1\u25ac\u25ad\u25ae\u25af]", inner):
        return None
    # Chặn đầu ra ảo giác lặp \boldmath / \scriptsize / \bf đặc trưng của RapidLaTeXOCR trên ảnh quá dài
    if len(re.findall(r"\\boldmath\b", inner)) >= 2 or len(re.findall(r"\\scriptsize\b", inner)) >= 2:
        return None
    if inner.count("~") >= 4 or re.search(r"\\mathrm\{\\boldmath", inner):
        return None
    inner = re.sub(
        r"(?<!\\)\\\\(?=(?:frac|dfrac|tfrac|sqrt|sum|int|lim|prod|left|right|mathrm|mathbf)\b)",
        r"\\",
        inner,
    )
    inner = re.sub(
        r"\\(partial|nabla|Delta|Sigma|Omega|Gamma|Theta|Lambda|Phi|Psi|alpha|beta|gamma|delta|epsilon|lambda|mu|pi|rho|sigma|tau|phi|omega|times|cdot|div|pm|leq|geq|neq|approx|to|rightarrow|leftrightarrow)([A-Za-z])",
        r"\\\1 \2",
        inner,
    )
    inner = re.sub(r"\\boldmath\s*\{", r"\\mathbf{", inner)
    inner = re.sub(r"\\boldmath\b", "", inner)
    inner = re.sub(r"\\bm\s*\{", r"\\boldsymbol{", inner)
    inner = re.sub(r"\{\s*\\bf\b([^}]*)\}", r"\\mathbf{\1}", inner)
    if re.search(r"\\(?:frac|dfrac|tfrac)\s*\{\s*\}\s*\{\s*\}", inner):
        return None
    depth = 0
    for ch in inner:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return None
    if depth != 0:
        return None
    if re.search(r"(.{3,24}?)\s*(?:\1\s*){3,}", inner):
        return None
    if len(re.findall(r"[A-Za-z0-9]", inner)) < 2:
        return None
    return f"${inner}$"


def _passes_ocr_quality_contract(new_text: str, existing_hint: str) -> bool:
    """Bảo vệ văn bản gốc khỏi bị ghi đè nếu đầu ra OCR xuất hiện ký tự vỡ/mất dấu hàng loạt."""
    hint = str(existing_hint or "").strip()
    cand = str(new_text or "").strip()
    if len(cand) < 12:
        return False
    if len(hint) < 45:
        return True
    corrupt_new = len(re.findall(r"[\ufffd\ue000-\uefff\uf100-\uf8df\u25a0\u25a1\u25ac\u25ad\u25ae\u25af]", cand))
    corrupt_old = len(re.findall(r"[\ufffd\ue000-\uefff\uf100-\uf8df\u25a0\u25a1\u25ac\u25ad\u25ae\u25af]", hint))
    if corrupt_new >= 2 and corrupt_new > corrupt_old:
        return False
    if len(cand) < max(20, len(hint) // 2):
        return False
    return True


def _run_latex_on_png_bytes(latex_engine: Any, png_bytes: bytes) -> Optional[str]:
    if latex_engine is None or not png_bytes:
        return None
    try:
        # RapidLaTeXOCR nhận bytes hoặc PIL Image; Pix2Tex nhận PIL Image
        try:
            res = latex_engine(png_bytes)
        except TypeError:
            with Image.open(io.BytesIO(png_bytes)) as im:
                im_rgb = im.convert("RGB")
                try:
                    res = latex_engine(im_rgb)
                finally:
                    im_rgb.close()
        if isinstance(res, tuple):
            res = res[0]
        return _validate_latex_formula(str(res or ""))
    except Exception:
        return None


def process_bundle_zip(
    bundle_bytes: bytes,
    engines: OcrEngineManager,
    abort_event: threading.Event,
    progress_cb: Any,
) -> bytes:
    """Giải nén `bundle.zip`, xử lý tuần tự từng slot theo manifest, trả về `result_bundle.zip`."""
    slot_results: Dict[str, Dict[str, Any]] = {}
    figures_to_write: Dict[str, bytes] = {}

    with zipfile.ZipFile(io.BytesIO(bundle_bytes)) as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        scan_lang = str(manifest.get("scanLanguage") or "auto")
        slots: List[Dict[str, Any]] = manifest.get("slots") or []
        total = max(1, len(slots))

        if abort_event.is_set():
            raise InterruptedError("Worker aborted job before loading OCR engine.")
        progress_cb(6, "loading_ocr_model")
        ocr_eng = engines.get_paddle_ocr(scan_lang)
        has_full_replace = any(
            str(s.get("kind") or "") == "pdf_page" and str(s.get("mode") or "full_page_replace") == "full_page_replace"
            for s in slots
        )
        if ocr_eng is None and has_full_replace:
            raise RuntimeError("OCR engine unavailable for full_page_replace slots")
        viet_rec = engines.get_vietocr() if (scan_lang or "vi").strip().lower() in ("vi", "auto") else None
        if abort_event.is_set():
            raise InterruptedError("Worker aborted job during OCR engine warmup.")
        progress_cb(8, "loading_latex_model")
        latex_eng = engines.get_latex_ocr()
        progress_cb(9, "loading_layout_model")
        layout_eng = engines.get_layout_detector()

        for idx, slot in enumerate(slots):
            if abort_event.is_set():
                raise InterruptedError("Worker aborted job on user cancellation signal.")

            sid = str(slot["slotId"])
            kind = str(slot.get("kind") or "")
            rel_file = str(slot.get("file") or "")
            cap_hint = str(slot.get("caption") or "").strip()
            existing_hint = str(slot.get("existingTextHint") or "").strip()
            blob = zf.read(rel_file)

            pct = min(92, 10 + int(((idx + 1) / total) * 80))
            progress_cb(pct, f"slot_{idx + 1}_{total}")
            if idx == 0 or (idx + 1) % 5 == 0 or (idx + 1) == total:
                logger.info("[Slot %d/%d] (%d%%) %s", idx + 1, total, pct, kind)

            if kind == "mathtype_wmf":
                ext_hint = str(slot.get("ext") or "wmf")
                png_b = _render_wmf_to_png_bytes(blob, ext=ext_hint)
                latex_out = _run_latex_on_png_bytes(latex_eng, png_b) if png_b else None
                if latex_out:
                    slot_results[sid] = {"resultType": "latex", "text": latex_out}
                elif png_b:
                    fig_rel = f"figures/{sid}_eq.png"
                    figures_to_write[fig_rel] = png_b
                    slot_results[sid] = {
                        "resultType": "figure",
                        "text": "",
                        "figures": [{
                            "file": fig_rel,
                            "caption": cap_hint or f"Công thức MathType #{idx + 1}",
                            "labels": "",
                            "description": "Công thức toán học từ Word MathType",
                        }],
                    }
                else:
                    slot_results[sid] = {"resultType": "text", "text": "[Công thức MathType]"}

            elif kind == "embedded_image":
                det_lines = _run_paddle_on_image_bytes(ocr_eng, blob)
                img_layout = _run_layout_detection(layout_eng, blob)
                has_layout_figure = any(
                    lb.get("score", 0.0) >= 0.45 and lb.get("label") in ("image", "figure", "chart")
                    for lb in img_layout
                )
                has_caption = bool(cap_hint and _CAPTION_RE.search(cap_hint))
                joined_raw = "\n".join(it["text"] for it in det_lines if it.get("score", 0) >= 0.55).strip()
                is_dense_text = (not has_caption) and (not has_layout_figure) and len(det_lines) >= 8 and len(joined_raw) >= 180

                if is_dense_text and viet_rec is not None:
                    det_lines = _refine_vietnamese_lines(det_lines, blob, viet_rec, scan_lang)
                joined_ocr = "\n".join(it["text"] for it in det_lines if it.get("score", 0) >= 0.55).strip()

                try:
                    with Image.open(io.BytesIO(blob)) as im:
                        w_im, h_im = im.size
                        out_buf = io.BytesIO()
                        im_rgb = im.convert("RGB")
                        try:
                            im_rgb.save(out_buf, format="PNG")
                        finally:
                            im_rgb.close()
                        png_fig = out_buf.getvalue()
                except Exception:
                    if joined_ocr:
                        slot_results[sid] = {"resultType": "text", "text": joined_ocr}
                    else:
                        slot_results[sid] = {"resultType": "text", "text": ""}
                    continue

                looks_like_math_strip = (
                    (not has_caption)
                    and (not has_layout_figure)
                    and not is_dense_text
                    and 20 <= h_im <= 190
                    and 40 <= w_im <= 1200
                    and len(det_lines) <= 4
                    and bool(re.search(r"[=+\-*/^\\√∫∑]|^$", joined_ocr) or len(joined_ocr) < 30)
                )
                latex_inline = _run_latex_on_png_bytes(latex_eng, png_fig) if looks_like_math_strip else None

                if latex_inline:
                    slot_results[sid] = {"resultType": "latex", "text": latex_inline}
                elif is_dense_text:
                    slot_results[sid] = {"resultType": "text", "text": joined_ocr}
                else:
                    # Hình vẽ / Biểu đồ / Sơ đồ khối -> Giữ ảnh PNG gốc + kèm nhãn sạch cho Vector
                    fig_rel = f"figures/{sid}_fig1.png"
                    figures_to_write[fig_rel] = png_fig
                    short_labels = _clean_figure_labels(", ".join(it["text"] for it in det_lines[:15]))
                    slot_results[sid] = {
                        "resultType": "figure",
                        "text": "",
                        "figures": [{
                            "file": fig_rel,
                            "width": w_im,
                            "height": h_im,
                            "caption": cap_hint or f"Hình minh họa #{idx + 1}",
                            "labels": short_labels,
                            "description": "",
                        }],
                    }

            elif kind == "pdf_page":
                det_lines = _run_paddle_on_image_bytes(ocr_eng, blob)
                layout_boxes = _run_layout_detection(layout_eng, blob)
                mode = str(slot.get("mode") or "full_page_replace")
                page_pil = None
                try:
                    try:
                        with Image.open(io.BytesIO(blob)) as raw_page:
                            page_pil = raw_page.convert("RGB")
                    except Exception:
                        page_pil = None

                    # Tách riêng vùng Hình vẽ (Figure / image / chart), Ảnh kiểm duyệt tràn/phụ, Tiêu đề & Công thức
                    figure_boxes: List[Dict[str, Any]] = []
                    audit_only_boxes: List[Dict[str, Any]] = []
                    title_boxes: List[List[float]] = []
                    formula_boxes: List[List[float]] = []
                    figure_title_lines: List[Dict[str, Any]] = []

                    if page_pil is not None and layout_boxes:
                        page_area = max(1.0, float(page_pil.width * page_pil.height))
                        for lb in layout_boxes:
                            if lb.get("score", 0.0) < 0.45:
                                continue
                            lbl = lb["label"]
                            bx = lb["box"]
                            bw, bh = bx[2] - bx[0], bx[3] - bx[1]
                            if lbl in ("image", "figure", "chart") and bw >= 70 and bh >= 70:
                                if ((bw * bh) / page_area) < 0.88:
                                    figure_boxes.append(lb)
                                else:
                                    # Ảnh >= 88% trang vẫn phải đưa vào diện kiểm duyệt NSFW
                                    audit_only_boxes.append(lb)
                            elif lbl in ("doc_title", "paragraph_title"):
                                title_boxes.append(bx)
                            elif lbl in ("formula", "equation"):
                                formula_boxes.append(bx)
                            elif lbl == "figure_title":
                                figure_title_lines.append({"box": bx, "label": lbl})

                    def _save_crop_to_map(target_key: str, bx_coords: Sequence[float], fmt: str = "PNG") -> Tuple[int, int]:
                        if page_pil is None:
                            return 0, 0
                        crop_rect = (
                            max(0, int(bx_coords[0] - 4)),
                            max(0, int(bx_coords[1] - 4)),
                            min(page_pil.width, int(bx_coords[2] + 4)),
                            min(page_pil.height, int(bx_coords[3] + 4)),
                        )
                        f_crop = page_pil.crop(crop_rect)
                        try:
                            f_w, f_h = f_crop.width, f_crop.height
                            f_buf = io.BytesIO()
                            f_crop.save(f_buf, format=fmt)
                            figures_to_write[target_key] = f_buf.getvalue()
                            return f_w, f_h
                        finally:
                            f_crop.close()

                    # Crop gọn từng Hình vẽ nằm trên trang + gom từ khóa sạch
                    cropped_figs: List[Dict[str, Any]] = []
                    if page_pil is not None and figure_boxes:
                        figure_boxes.sort(key=lambda b: (b["box"][1], b["box"][0]))
                        for f_i, fb in enumerate(figure_boxes[:4]):
                            bx = fb["box"]
                            fig_rel = f"figures/{sid}_fig{f_i + 1}.png"
                            f_w, f_h = _save_crop_to_map(fig_rel, bx, fmt="PNG")

                            inner_labels = [
                                it["text"]
                                for it in det_lines
                                if _box_center_inside(it.get("box") or [0, 0, 0, 0], bx)
                            ]
                            cap_found = ""
                            for ln in det_lines:
                                t_ln = ln["text"]
                                if _CAPTION_RE.search(t_ln):
                                    ly0 = float((ln.get("box") or [0, 0, 0, 0])[1])
                                    if abs(ly0 - bx[3]) <= 120 or abs(bx[1] - ly0) <= 120 or any(_box_center_inside(ln.get("box") or [0, 0, 0, 0], ft["box"], pad=20) for ft in figure_title_lines):
                                        cap_found = t_ln[:140]
                                        break
                            cropped_figs.append({
                                "file": fig_rel,
                                "width": f_w,
                                "height": f_h,
                                "caption": cap_found or f"Hình minh họa trang {slot.get('pageNumber', '')} (#{f_i + 1})",
                                "labels": _clean_figure_labels(", ".join(inner_labels[:15])),
                                "description": "",
                            })
                        for ov_i, fb_ov in enumerate(figure_boxes[4:10]):
                            _save_crop_to_map(f"audit/{sid}_ov{ov_i + 1}.jpg", fb_ov["box"], fmt="JPEG")

                    for a_i, ab in enumerate(audit_only_boxes[:4]):
                        _save_crop_to_map(f"audit/{sid}_lg{a_i + 1}.jpg", ab["box"], fmt="JPEG")

                    # Tách kiểm duyệt NSFW độc lập khỏi Layout: luôn đính kèm bản nén trang scan/trang có ảnh lớn để server hậu kiểm
                    if page_pil is not None and (mode == "full_page_replace" or not cropped_figs or audit_only_boxes):
                        audit_im = page_pil.copy()
                        try:
                            if max(audit_im.width, audit_im.height) > 960:
                                audit_im.thumbnail((960, 960), Image.Resampling.LANCZOS)
                            abuf = io.BytesIO()
                            audit_im.save(abuf, format="JPEG", quality=80)
                            figures_to_write[f"audit/{sid}_page.jpg"] = abuf.getvalue()
                        finally:
                            audit_im.close()

                    def _crop_math_box(bx_coords: Sequence[float]) -> Optional[str]:
                        if page_pil is None or latex_eng is None:
                            return None
                        f_rect = (
                            max(0, int(bx_coords[0] - 6)),
                            max(0, int(bx_coords[1] - 6)),
                            min(page_pil.width, int(bx_coords[2] + 6)),
                            min(page_pil.height, int(bx_coords[3] + 6)),
                        )
                        c_buf = io.BytesIO()
                        cropped_m = page_pil.crop(f_rect)
                        expanded_m = None
                        try:
                            expanded_m = ImageOps.expand(cropped_m, border=10, fill=(255, 255, 255))
                            expanded_m.save(c_buf, format="PNG")
                        finally:
                            for obj in (expanded_m, cropped_m):
                                if obj is not None:
                                    try:
                                        obj.close()
                                    except Exception:
                                        pass
                        return _run_latex_on_png_bytes(latex_eng, c_buf.getvalue())

                    if mode == "figure_and_formula_augment":
                        # Chế độ bổ sung trên trang chữ sạch: giữ prose gốc, bổ sung figure + công thức LaTeX được khoanh vùng
                        aug_formulas: List[str] = []
                        if latex_eng is not None and page_pil is not None and formula_boxes:
                            for fbx in formula_boxes[:8]:
                                ltx = _crop_math_box(fbx)
                                if ltx:
                                    aug_formulas.append(ltx)
                        slot_results[sid] = {
                            "resultType": "figure" if cropped_figs else ("latex" if aug_formulas else "text"),
                            "text": "\n".join(aug_formulas).strip(),
                            "figures": cropped_figs,
                        }
                    else:
                        fig_box_coords = [fb["box"] for fb in figure_boxes]
                        if viet_rec is not None:
                            det_lines = _refine_vietnamese_lines(
                                det_lines,
                                blob,
                                viet_rec,
                                scan_lang,
                                skip_boxes=fig_box_coords + formula_boxes,
                            )

                        repaired_lines: List[str] = []
                        math_converted = 0
                        handled_formula_idx: set = set()

                        for it in det_lines:
                            t_txt = it["text"]
                            sc = float(it.get("score", 0.9))
                            bx = it.get("box") or [0, 0, 0, 0]
                            # Bỏ text rời bên trong vùng Figure đã được crop giữ ảnh gốc
                            if fig_box_coords and any(_box_center_inside(bx, fb, pad=2) for fb in fig_box_coords):
                                continue
                            # Chỉ chuyển sang LaTeX cho hộp công thức thật sự được LayoutDetection khoanh vùng
                            matched_f_idx = next(
                                (fi for fi, fbx in enumerate(formula_boxes) if _box_center_inside(bx, fbx, pad=6)),
                                None,
                            )
                            if matched_f_idx is not None and latex_eng is not None and page_pil is not None:
                                if matched_f_idx not in handled_formula_idx:
                                    handled_formula_idx.add(matched_f_idx)
                                    ltx = _crop_math_box(formula_boxes[matched_f_idx])
                                    if ltx:
                                        repaired_lines.append(ltx)
                                        math_converted += 1
                                        continue
                                else:
                                    continue

                            if sc >= 0.45:
                                is_heading = bool(title_boxes and any(_box_center_inside(bx, tb, pad=6) for tb in title_boxes))
                                if is_heading and not t_txt.startswith("#"):
                                    repaired_lines.append(f"## {t_txt}")
                                else:
                                    repaired_lines.append(t_txt)

                        # Bổ sung các formula_box đứng riêng mà OCR chữ bỏ sót hoàn toàn
                        for fi, fbx in enumerate(formula_boxes):
                            if fi not in handled_formula_idx and math_converted < 14:
                                ltx = _crop_math_box(fbx)
                                if ltx:
                                    repaired_lines.append(ltx)
                                    math_converted += 1

                        joined_ocr = "\n".join(repaired_lines).strip()
                        # Không bao giờ trả về existing_hint[:400] (gây cắt cụt toàn bộ trang); để rỗng "" để server khôi phục fallbackText đầy đủ
                        final_txt = joined_ocr if _passes_ocr_quality_contract(joined_ocr, existing_hint) else ""
                        slot_results[sid] = {
                            "resultType": "text",
                            "text": final_txt,
                            "figures": cropped_figs,
                        }
                finally:
                    if page_pil is not None:
                        try:
                            page_pil.close()
                        except Exception:
                            pass

    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        zout.writestr(
            "results.json",
            json.dumps({"slots": slot_results}, ensure_ascii=False, indent=2),
        )
        for rel_p, b_data in figures_to_write.items():
            zout.writestr(rel_p, b_data)
    return out_buf.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description="QuizGen AI Distributed OCR/GPU Worker")
    parser.add_argument("--config", default="worker_config.json", help="Đường dẫn file worker_config.json")
    parser.add_argument("--once", action="store_true", help="Chạy tối đa 1 job rồi thoát (dùng để test)")
    parser.add_argument("--require-gpu", action="store_true", help="Chặn không chạy nếu máy không có CUDA GPU sẵn sàng")
    parser.add_argument("--setup-gpu", action="store_true", help="Thử tải/cài lại thư viện CUDA GPU cho Paddle & ONNX")
    parser.add_argument("--skip-gpu-setup", action="store_true", help="Bỏ qua bước tự kiểm tra/cài gói GPU")
    args = parser.parse_args()

    cfg_path = Path(args.config)
    if not cfg_path.exists():
        logger.error("Không tìm thấy file cấu hình %s", cfg_path)
        sys.exit(1)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    server_url = str(cfg.get("server_url") or "").rstrip("/")
    worker_token = str(cfg.get("worker_token") or "").strip()
    poll_sec = float(cfg.get("poll_interval_seconds") or 5.0)
    hb_sec = float(cfg.get("heartbeat_interval_seconds") or 4.0)
    prefer_gpu = bool(cfg.get("prefer_gpu", True))
    require_gpu = bool(args.require_gpu or cfg.get("require_gpu", False))
    enable_latex = bool(cfg.get("enable_latex_ocr", True))

    if prefer_gpu and not args.skip_gpu_setup:
        gpu_ready = _ensure_gpu_packages(force_retry=bool(args.setup_gpu))
        if require_gpu and not gpu_ready:
            logger.error("Chế độ `--require-gpu` đang bật nhưng máy chưa sẵn sàng CUDA cho PaddleOCR/GPU -> Dừng Worker!")
            sys.exit(2)
    elif require_gpu and not _detect_nvidia_gpu():
        logger.error("Chế độ `--require-gpu` đang bật nhưng không phát hiện card NVIDIA -> Dừng Worker!")
        sys.exit(2)

    if not server_url or not worker_token:
        logger.error("worker_config.json thiếu `server_url` hoặc `worker_token`.")
        sys.exit(1)

    hw = detect_hardware_profile(prefer_gpu=prefer_gpu, worker_token=worker_token)
    engines = OcrEngineManager(use_gpu=(hw["device_type"] == "cuda"), enable_latex=enable_latex)
    headers = {"X-Worker-Token": worker_token}

    logger.info(
        "QuizGen Worker started | id=%s | device=%s (%s) | server=%s",
        hw["worker_id"],
        hw["device_type"],
        hw.get("gpu_name") or f"{hw['cpu_cores']} CPU",
        server_url,
    )

    state_lock = threading.Lock()
    active_state: Dict[str, Any] = {
        "job_id": None,
        "lease_token": None,
        "progress": 0,
        "stage": "idle",
        "submitting": False,
        "abort_event": threading.Event(),
    }
    stop_all = threading.Event()

    def _heartbeat_loop() -> None:
        with httpx.Client(timeout=15.0) as hb_client:
            while not stop_all.is_set():
                try:
                    with state_lock:
                        jid = active_state["job_id"]
                        ltok = active_state["lease_token"]
                        prog = active_state["progress"]
                        stg = active_state["stage"]
                        submitting = bool(active_state.get("submitting"))
                        ab_ev = active_state["abort_event"]
                    resp = hb_client.post(
                        f"{server_url}/worker/heartbeat",
                        headers=headers,
                        json={
                            **hw,
                            "current_job_id": jid,
                            "lease_token": ltok,
                            "progress": prog,
                            "stage": stg,
                        },
                    )
                    if resp.status_code == 401:
                        logger.error("Worker token bị từ chối hoặc đã bị thu hồi! Dừng Worker.")
                        ab_ev.set()
                        stop_all.set()
                        return
                    if resp.status_code == 200:
                        data = resp.json()
                        if data.get("abortCurrentJob") and not submitting and not ab_ev.is_set():
                            logger.warning("Nhận lệnh ABORT từ Server (%s) -> Dừng job hiện tại!", data.get("abortReason"))
                            ab_ev.set()
                            with state_lock:
                                if active_state.get("job_id") == jid:
                                    active_state["job_id"] = None
                                    active_state["lease_token"] = None
                except Exception as exc:
                    logger.debug("[Heartbeat] Warning: %s", exc)
                stop_all.wait(hb_sec)

    hb_thread = threading.Thread(target=_heartbeat_loop, daemon=True)
    hb_thread.start()

    # Tự động tải trước toàn bộ model OCR, VietOCR ONNX, Layout & LaTeX ngay khi khởi chạy
    if not args.once:
        logger.info("[Prewarm] Đang kiểm tra & tải sẵn model PaddleOCR + VietOCR ONNX + PP-DocLayout + RapidLaTeXOCR...")
        engines.get_paddle_ocr("vi")
        engines.get_vietocr()
        engines.get_layout_detector()
        engines.get_latex_ocr()
        logger.info("[Prewarm] Đã sẵn sàng xử lý trên %s!", hw["device_type"].upper())

    try:
        with httpx.Client(timeout=420.0) as client:
            while not stop_all.is_set():
                try:
                    claim_resp = client.post(
                        f"{server_url}/worker/claim",
                        headers=headers,
                        json=hw,
                    )
                    if claim_resp.status_code == 401:
                        logger.error("Worker Token không hợp lệ hoặc đã bị thu hồi.")
                        break
                    claim_data = claim_resp.json() if claim_resp.status_code == 200 else {}
                    job = claim_data.get("job")
                    if not job:
                        if args.once:
                            logger.info("Hàng đợi trống (--once). Thoát.")
                            break
                        time.sleep(poll_sec)
                        continue

                    jid = job["jobId"]
                    ltok = job["leaseToken"]
                    doc_name = job.get("documentName") or job["documentId"]
                    logger.info("[Claimed] %s (%s) | slots=%s", doc_name, jid, job.get("totalSlots"))

                    abort_ev = threading.Event()
                    with state_lock:
                        active_state["job_id"] = jid
                        active_state["lease_token"] = ltok
                        active_state["progress"] = 5
                        active_state["stage"] = "downloading_bundle"
                        active_state["abort_event"] = abort_ev

                    try:
                        dl_url = f"{server_url}{job['bundleDownloadPath']}?worker_id={hw['worker_id']}&lease_token={ltok}"
                        b_resp = client.get(dl_url, headers=headers)
                        if b_resp.status_code != 200:
                            raise RuntimeError(f"Tải bundle lỗi HTTP {b_resp.status_code}")

                        def _on_prog(pct: int, stg: str) -> None:
                            with state_lock:
                                active_state["progress"] = pct
                                active_state["stage"] = stg

                        res_zip = process_bundle_zip(b_resp.content, engines, abort_ev, _on_prog)
                        if abort_ev.is_set():
                            continue

                        with state_lock:
                            active_state["submitting"] = True
                            active_state["progress"] = 96
                            active_state["stage"] = "uploading_results"

                        sub_resp = None
                        last_sub_err: Optional[Exception] = None
                        for attempt_idx, delay_s in enumerate((0.0, 2.0, 5.0), start=1):
                            if delay_s > 0:
                                time.sleep(delay_s)
                            try:
                                sub_resp = client.post(
                                    f"{server_url}/worker/jobs/{jid}/submit",
                                    headers=headers,
                                    data={"worker_id": hw["worker_id"], "lease_token": ltok},
                                    files={"result_zip": ("result_bundle.zip", res_zip, "application/zip")},
                                    timeout=420.0,
                                )
                                if sub_resp.status_code in (200, 202, 409) or sub_resp.status_code < 500:
                                    break
                                logger.warning("[Submit] Lần %d HTTP %s: %s", attempt_idx, sub_resp.status_code, sub_resp.text[:240])
                            except httpx.RequestError as req_err:
                                last_sub_err = req_err
                                logger.warning("[Submit] Lần %d lỗi mạng: %s", attempt_idx, req_err)
                        if sub_resp is None:
                            raise RuntimeError(f"Submit bundle network error after retries: {last_sub_err}")
                        if sub_resp.status_code in (200, 202):
                            logger.info("[Done] Đã nộp kết quả nâng cấp %s (HTTP %s) -> %s", doc_name, sub_resp.status_code, sub_resp.json())
                        elif sub_resp.status_code == 409:
                            logger.info("[Submit] Job %s đã stale/hủy (HTTP 409), bỏ qua.", jid)
                        else:
                            raise RuntimeError(f"Submit bundle rejected HTTP {sub_resp.status_code}: {sub_resp.text[:240]}")
                    except InterruptedError:
                        logger.info("[Aborted] Đã dừng job %s theo lệnh hủy từ Web.", jid)
                    except Exception as job_err:
                        err_msg = f"{type(job_err).__name__}: {job_err}".strip()
                        logger.error("[Job Error] %s: %s", jid, err_msg)
                        try:
                            client.post(
                                f"{server_url}/worker/jobs/{jid}/fail",
                                headers=headers,
                                json={
                                    "worker_id": hw["worker_id"],
                                    "lease_token": ltok,
                                    "error_message": err_msg[:400],
                                },
                            )
                        except Exception:
                            pass
                    finally:
                        with state_lock:
                            active_state["job_id"] = None
                            active_state["lease_token"] = None
                            active_state["submitting"] = False
                            active_state["progress"] = 0
                            active_state["stage"] = "idle"

                    if args.once:
                        break
                except KeyboardInterrupt:
                    break
                except Exception as loop_err:
                    logger.warning("[Worker Loop] %s", loop_err)
                    if args.once:
                        break
                    time.sleep(poll_sec)
    finally:
        stop_all.set()
        hb_thread.join(timeout=2.0)


if __name__ == "__main__":
    main()
