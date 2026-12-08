"""Lightweight real-time host/VM resource telemetry (CPU, RAM, Disk, Load, Uptime + sliding history)."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional, Tuple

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
    # Linux container /proc/meminfo (+ cgroup limit check if capped)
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
                        mem_map[k] = int(nums[0]) * 1024  # bytes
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

    # Windows fallback via kernel32 GlobalMemoryStatusEx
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


def collect_vm_metrics_snapshot() -> Dict[str, Any]:
    """Thu thập chỉ số phần cứng VM hiện tại + lịch sử 36 điểm gần nhất."""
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
        "collectedAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
    }
