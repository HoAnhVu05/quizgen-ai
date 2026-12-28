"""Lightweight real-time host/VM resource telemetry & core infrastructure probes."""

from __future__ import annotations

import ctypes
import logging
import os
import platform
import shutil
import socket
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple
from urllib.parse import urlparse

logger = logging.getLogger("admin-service.vm_metrics")

_LOCK = threading.Lock()
_PREV_CPU_SAMPLE: Optional[Tuple[int, int]] = None
_HISTORY: Deque[Dict[str, Any]] = deque(maxlen=45)
_LAST_HISTORY_AT: float = 0.0


def _read_linux_cpu_times() -> Optional[Tuple[int, int]]:
    try:
        with open("/proc/stat", "r", encoding="utf-8") as fh:
            first = fh.readline().strip()
        if not first.startswith("cpu "):
            return None
        parts = [int(x) for x in first.split()[1:]]
        if len(parts) < 4:
            return None
        idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
        total = sum(parts)
        return total, idle
    except Exception:
        return None


def _compute_cpu_percent() -> float:
    global _PREV_CPU_SAMPLE
    sample = _read_linux_cpu_times()
    if sample is not None:
        with _LOCK:
            prev = _PREV_CPU_SAMPLE
            _PREV_CPU_SAMPLE = sample
        if prev is None:
            time.sleep(0.12)
            sample2 = _read_linux_cpu_times()
            if sample2 is not None:
                with _LOCK:
                    _PREV_CPU_SAMPLE = sample2
                prev = sample
                sample = sample2
        if prev is not None:
            total_diff = sample[0] - prev[0]
            idle_diff = sample[1] - prev[1]
            if total_diff > 0:
                busy = max(0.0, total_diff - idle_diff)
                return round(min(100.0, (busy / total_diff) * 100.0), 1)

    try:
        if hasattr(os, "getloadavg"):
            load1 = os.getloadavg()[0]
            cpus = max(1, os.cpu_count() or 1)
            return round(min(100.0, (load1 / cpus) * 100.0), 1)
    except Exception:
        pass
    return 0.0


def _read_memory_stats() -> Dict[str, Any]:
    try:
        if os.path.exists("/proc/meminfo"):
            mem_map: Dict[str, int] = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as fh:
                for line in fh:
                    if ":" not in line:
                        continue
                    k, v = line.split(":", 1)
                    nums = v.strip().split()
                    if nums and nums[0].isdigit():
                        mem_map[k] = int(nums[0]) * 1024
            total_b = mem_map.get("MemTotal", 0)
            avail_b = mem_map.get("MemAvailable")
            if avail_b is None:
                avail_b = mem_map.get("MemFree", 0) + mem_map.get("Buffers", 0) + mem_map.get("Cached", 0)
            used_b = max(0, total_b - (avail_b or 0))
            swap_total = mem_map.get("SwapTotal", 0)
            swap_free = mem_map.get("SwapFree", 0)
            swap_used = max(0, swap_total - swap_free)
            if total_b > 0:
                return {
                    "totalMb": round(total_b / (1024 * 1024), 1),
                    "usedMb": round(used_b / (1024 * 1024), 1),
                    "availableMb": round((avail_b or 0) / (1024 * 1024), 1),
                    "percent": round((used_b / total_b) * 100.0, 1),
                    "swapTotalMb": round(swap_total / (1024 * 1024), 1),
                    "swapUsedMb": round(swap_used / (1024 * 1024), 1),
                }
    except Exception:
        pass

    if os.name == "nt":
        try:
            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemStatus()
            stat.dwLength = ctypes.sizeof(_MemStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                total_mb = stat.ullTotalPhys / (1024 * 1024)
                avail_mb = stat.ullAvailPhys / (1024 * 1024)
                used_mb = max(0.0, total_mb - avail_mb)
                return {
                    "totalMb": round(total_mb, 1),
                    "usedMb": round(used_mb, 1),
                    "availableMb": round(avail_mb, 1),
                    "percent": round((used_mb / total_mb) * 100.0, 1) if total_mb > 0 else 0.0,
                    "swapTotalMb": 0.0,
                    "swapUsedMb": 0.0,
                }
        except Exception:
            pass

    return {
        "totalMb": 0.0,
        "usedMb": 0.0,
        "availableMb": 0.0,
        "percent": 0.0,
        "swapTotalMb": 0.0,
        "swapUsedMb": 0.0,
    }


def _read_disk_stats() -> Dict[str, Any]:
    target = "/app/data" if os.path.exists("/app/data") else os.path.abspath(os.sep)
    try:
        usage = shutil.disk_usage(target)
        total_gb = usage.total / (1024**3)
        used_gb = usage.used / (1024**3)
        free_gb = usage.free / (1024**3)
        return {
            "mountPath": target,
            "totalGb": round(total_gb, 2),
            "usedGb": round(used_gb, 2),
            "freeGb": round(free_gb, 2),
            "percent": round((usage.used / usage.total) * 100.0, 1) if usage.total > 0 else 0.0,
        }
    except Exception:
        return {"mountPath": target, "totalGb": 0.0, "usedGb": 0.0, "freeGb": 0.0, "percent": 0.0}


def _read_uptime_seconds() -> int:
    try:
        if os.path.exists("/proc/uptime"):
            with open("/proc/uptime", "r", encoding="utf-8") as fh:
                raw = fh.readline().strip().split()
            if raw:
                return int(float(raw[0]))
    except Exception:
        pass
    return 0


def format_uptime_vi(seconds: int) -> str:
    if seconds <= 0:
        return "N/A"
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    mins, _ = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h {mins}m"
    if hours > 0:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def _probe_postgres_infra() -> Dict[str, Any]:
    start = time.perf_counter()
    try:
        from .shared import get_auth_connection
        with get_auth_connection() as conn:
            conn.execute("SELECT 1").fetchone()
        return {"ok": True, "latencyMs": round((time.perf_counter() - start) * 1000, 1)}
    except Exception as err:
        logger.debug("Postgres coreInfra probe failed: %s", type(err).__name__)
        return {"ok": False, "latencyMs": 0}


def _probe_redis_infra() -> Dict[str, Any]:
    redis_url = (os.getenv("REDIS_URL") or "").strip()
    redis_host_env = (os.getenv("REDIS_HOST") or "").strip()
    if not redis_url and not redis_host_env:
        return {"ok": False, "latencyMs": 0}
    host = redis_host_env or "127.0.0.1"
    port = 6379
    password = None
    if redis_url:
        parsed = urlparse(redis_url)
        host = parsed.hostname or host
        port = int(parsed.port or 6379)
        password = parsed.password
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=1.5) as sock:
            sock.settimeout(1.5)
            if password:
                pw_bytes = password.encode("utf-8")
                sock.sendall(b"*2\r\n$4\r\nAUTH\r\n$" + str(len(pw_bytes)).encode("ascii") + b"\r\n" + pw_bytes + b"\r\n")
                sock.recv(128)
            sock.sendall(b"*1\r\n$4\r\nPING\r\n")
            resp = sock.recv(128)
        ok = b"PONG" in resp.upper()
        return {"ok": ok, "latencyMs": round((time.perf_counter() - start) * 1000, 1) if ok else 0}
    except Exception as err:
        logger.debug("Redis coreInfra probe failed: %s", type(err).__name__)
        return {"ok": False, "latencyMs": 0}


def _check_r2_storage_infra() -> Dict[str, Any]:
    account_id = (os.getenv("R2_ACCOUNT_ID") or "").strip()
    access_key = (os.getenv("R2_ACCESS_KEY_ID") or "").strip()
    secret_key = (os.getenv("R2_SECRET_ACCESS_KEY") or "").strip()
    bucket = (os.getenv("R2_BUCKET_NAME") or "").strip()
    configured = bool(account_id and access_key and secret_key and bucket)
    return {
        "configured": configured,
        "bucketName": bucket if configured else "",
    }


def _is_valid_backup_file(path: Path) -> bool:
    name_lower = path.name.lower()
    return path.is_file() and name_lower.endswith((".dump", ".sql.gz"))


def _check_latest_backup_infra() -> Dict[str, Any]:
    backup_dir = Path((os.getenv("BACKUP_DIR") or "/opt/quizgen-backups").strip())
    empty = {"exists": False, "fileName": "", "updatedAt": "", "sizeMb": 0}
    if not backup_dir.is_dir():
        return empty
    try:
        candidates: List[Tuple[float, Path, os.stat_result]] = []
        for entry in backup_dir.iterdir():
            if not _is_valid_backup_file(entry):
                continue
            try:
                st = entry.stat()
            except OSError as err:
                logger.debug("Backup entry stat skipped (%s): %s", entry.name, type(err).__name__)
                continue
            if st.st_size > 0:
                candidates.append((st.st_mtime, entry, st))
        if not candidates:
            return empty
        _, newest, st = max(candidates, key=lambda item: item[0])
        updated_iso = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat()
        return {
            "exists": True,
            "fileName": newest.name,
            "updatedAt": updated_iso,
            "sizeMb": round(st.st_size / (1024 * 1024), 2),
        }
    except Exception as err:
        logger.debug("Backup dir check skipped: %s", type(err).__name__)
        return empty


def collect_core_infra_status() -> Dict[str, Any]:
    """Return real status of PostgreSQL, Redis, Cloudflare R2 (no secrets), and DB backups."""
    return {
        "postgres": _probe_postgres_infra(),
        "redis": _probe_redis_infra(),
        "r2Storage": _check_r2_storage_infra(),
        "latestBackup": _check_latest_backup_infra(),
    }


def collect_vm_metrics_snapshot() -> Dict[str, Any]:
    """Thu thập chỉ số phần cứng VM hiện tại + lịch sử gần nhất + trạng thái hạ tầng lõi."""
    global _LAST_HISTORY_AT

    cpu_pct = _compute_cpu_percent()
    mem = _read_memory_stats()
    disk = _read_disk_stats()
    uptime_sec = _read_uptime_seconds()
    load_avg: List[float] = []
    try:
        if hasattr(os, "getloadavg"):
            load_avg = [round(x, 2) for x in os.getloadavg()]
    except Exception:
        load_avg = []

    now_ts = time.time()
    time_label = datetime.now(timezone.utc).astimezone().strftime("%H:%M:%S")
    point = {
        "ts": round(now_ts, 2),
        "timeLabel": time_label,
        "cpuPercent": cpu_pct,
        "memoryPercent": mem["percent"],
        "diskPercent": disk["percent"],
    }

    with _LOCK:
        if not _HISTORY or (now_ts - _LAST_HISTORY_AT >= 1.8):
            _HISTORY.append(point)
            _LAST_HISTORY_AT = now_ts
        history_list = list(_HISTORY)

    return {
        "status": "success",
        "hostname": platform.node() or "quizgen-vm",
        "platform": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
        "cpuCores": os.cpu_count() or 1,
        "cpuPercent": cpu_pct,
        "loadAvg": load_avg,
        "memory": mem,
        "disk": disk,
        "uptimeSeconds": uptime_sec,
        "uptimeFormatted": format_uptime_vi(uptime_sec),
        "history": history_list,
        "coreInfra": collect_core_infra_status(),
        "collectedAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
    }
