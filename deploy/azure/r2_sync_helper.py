#!/usr/bin/env python3
"""Cloudflare R2 offsite backup helper using host boto3 (zero secrets printed)."""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

EXCLUDED_SUFFIXES = (".tmp", ".part", ".swp")
EXCLUDED_PARTS = {"chunks", "__pycache__", ".tmp"}
LARGE_FILE_THRESHOLD = 16 * 1024 * 1024


def _normalize_prefix(prefix: str) -> str:
    clean = prefix.strip().lstrip("/")
    return f"{clean}/" if clean and not clean.endswith("/") else clean


def _should_exclude(rel_posix: str) -> bool:
    parts = rel_posix.split("/")
    if any(p in EXCLUDED_PARTS for p in parts):
        return True
    return rel_posix.endswith(EXCLUDED_SUFFIXES)


def _create_r2_client():
    import boto3
    from botocore.config import Config

    account_id = os.environ.get("R2_ACCOUNT_ID", "").strip()
    access_key = os.environ.get("R2_ACCESS_KEY_ID", "").strip()
    secret_key = os.environ.get("R2_SECRET_ACCESS_KEY", "").strip()
    bucket = os.environ.get("R2_BUCKET_NAME", "").strip()
    missing = [
        name
        for name, val in (
            ("R2_ACCOUNT_ID", account_id),
            ("R2_ACCESS_KEY_ID", access_key),
            ("R2_SECRET_ACCESS_KEY", secret_key),
            ("R2_BUCKET_NAME", bucket),
        )
        if not val
    ]
    if missing:
        raise RuntimeError(f"Missing required R2 env vars: {', '.join(missing)}")
    client = boto3.client(
        "s3",
        endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="auto",
        config=Config(signature_version="s3v4", retries={"max_attempts": 3, "mode": "standard"}),
    )
    return client, bucket


def _list_remote_objects(s3, bucket: str, prefix: str) -> List[Dict]:
    items: List[Dict] = []
    token: Optional[str] = None
    while True:
        kwargs = {"Bucket": bucket, "Prefix": prefix, "MaxKeys": 1000}
        if token:
            kwargs["ContinuationToken"] = token
        resp = s3.list_objects_v2(**kwargs)
        items.extend(resp.get("Contents") or [])
        if not resp.get("IsTruncated"):
            break
        token = resp.get("NextContinuationToken")
    return items


def _scan_local_dir(data_dir: str) -> Dict[str, int]:
    root = Path(data_dir).resolve()
    files: Dict[str, int] = {}
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in EXCLUDED_PARTS]
        for fn in fns:
            full = Path(dp) / fn
            rel = full.relative_to(root).as_posix()
            if _should_exclude(rel):
                continue
            try:
                files[rel] = full.stat().st_size
            except OSError:
                continue
    return files


def _scan_container_dir(container: str, container_data_dir: str) -> Dict[str, int]:
    script = (
        "import json,os\n"
        f"root={container_data_dir!r}\n"
        "excl_s=('.tmp','.part','.swp')\n"
        "excl_d={'chunks','__pycache__','.tmp'}\n"
        "out={}\n"
        "for dp,dns,fns in os.walk(root):\n"
        "    dns[:]=[d for d in dns if d not in excl_d]\n"
        "    for fn in fns:\n"
        "        p=os.path.join(dp,fn)\n"
        "        rel=os.path.relpath(p,root).replace(os.sep,'/')\n"
        "        if rel.endswith(excl_s): continue\n"
        "        try: out[rel]=os.path.getsize(p)\n"
        "        except OSError: continue\n"
        "print(json.dumps(out))\n"
    )
    proc = subprocess.run(
        ["docker", "exec", container, "python3", "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Failed to scan container {container}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def cmd_upload_db(args: argparse.Namespace, s3=None, bucket: Optional[str] = None) -> Dict:
    file_path = Path(args.file)
    if not file_path.is_file():
        raise FileNotFoundError(f"Backup file not found: {file_path}")
    local_size = file_path.stat().st_size
    if local_size <= 0:
        raise ValueError(f"Backup file is empty: {file_path}")

    if s3 is None or bucket is None:
        s3, bucket = _create_r2_client()
    prefix = _normalize_prefix(args.prefix)
    key = f"{prefix}{file_path.name}"
    s3.upload_file(str(file_path), bucket, key)
    head = s3.head_object(Bucket=bucket, Key=key)
    remote_size = int(head.get("ContentLength") or 0)
    etag = str(head.get("ETag") or "").strip('"')
    if remote_size != local_size or not etag:
        raise RuntimeError(f"Upload verification failed for {key}: local={local_size}, remote={remote_size}")

    dumps = [o for o in _list_remote_objects(s3, bucket, prefix) if str(o.get("Key", "")).endswith(".dump")]
    dumps.sort(key=lambda o: o["LastModified"], reverse=True)
    cutoff = datetime.now(timezone.utc) - timedelta(days=args.retain_days)
    pruned = 0
    for idx, obj in enumerate(dumps):
        lm = obj["LastModified"]
        if lm.tzinfo is None:
            lm = lm.replace(tzinfo=timezone.utc)
        if idx >= args.min_keep and lm < cutoff:
            s3.delete_object(Bucket=bucket, Key=obj["Key"])
            pruned += 1
    return {
        "key": key,
        "size_bytes": local_size,
        "etag": etag,
        "pruned_count": pruned,
        "total_backups": len(dumps) - pruned,
    }


def _upload_from_dir(s3, bucket: str, prefix: str, data_dir: str, to_upload: List[str], workers: int) -> Tuple[int, int]:
    root = Path(data_dir).resolve()
    uploaded_bytes = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futs = [
            pool.submit(lambda r: (r, (root / r).stat().st_size, s3.upload_file(str(root / r), bucket, f"{prefix}{r}")), rel)
            for rel in to_upload
        ]
        for f in futs:
            _, sz, _ = f.result()
            uploaded_bytes += sz
    return len(to_upload), uploaded_bytes


def _is_vanished_tar_stderr(stderr_text: str) -> bool:
    """Return True only when every tar diagnostic is a live vanished/changed file."""
    ignored = ("no such file or directory", "file removed before we read it", "file changed as we read it")
    lines = [ln.strip() for ln in stderr_text.splitlines() if ln.strip()]
    actionable = [ln for ln in lines if "exiting with failure status due to previous errors" not in ln.lower()]
    if not actionable:
        return False
    return all(any(tok in ln.lower() for tok in ignored) for ln in actionable)


def _upload_from_container(
    s3, bucket: str, prefix: str, container: str, container_data_dir: str, to_upload: List[str], workers: int
) -> Tuple[int, int, List[str]]:
    cmd = [
        "docker", "exec", "-i", container, "tar",
        "--ignore-failed-read", "-C", container_data_dir, "--null", "-T", "-", "-cf", "-",
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    write_errors: List[Exception] = []

    def _feed_paths() -> None:
        try:
            assert proc.stdin is not None
            for rel in to_upload:
                proc.stdin.write(rel.encode("utf-8") + b"\0")
            proc.stdin.close()
        except Exception as exc:
            write_errors.append(exc)

    writer = threading.Thread(target=_feed_paths, daemon=True)
    writer.start()

    max_inflight = max(2, workers * 2)
    uploaded_keys: List[str] = []
    uploaded_bytes = 0
    pending = set()

    def _put_bytes(key: str, data: bytes) -> int:
        s3.put_object(Bucket=bucket, Key=key, Body=data)
        return len(data)

    def _put_temp_file(key: str, tmp_path: str, size: int) -> int:
        try:
            s3.upload_file(tmp_path, bucket, key)
            return size
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        assert proc.stdout is not None
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tf:
            for member in tf:
                if not member.isfile():
                    continue
                src = tf.extractfile(member)
                if src is None:
                    continue
                rel = member.name.lstrip("./").replace("\\", "/")
                key = f"{prefix}{rel}"
                uploaded_keys.append(rel)
                if member.size > LARGE_FILE_THRESHOLD:
                    with tempfile.NamedTemporaryFile(delete=False) as tmp:
                        tmp_path = tmp.name
                        while True:
                            chunk = src.read(1024 * 1024)
                            if not chunk:
                                break
                            tmp.write(chunk)
                    pending.add(pool.submit(_put_temp_file, key, tmp_path, member.size))
                else:
                    payload = src.read()
                    pending.add(pool.submit(_put_bytes, key, payload))
                if len(pending) >= max_inflight:
                    done, pending = wait(pending, return_when=FIRST_COMPLETED)
                    for fut in done:
                        uploaded_bytes += fut.result()
        for fut in pending:
            uploaded_bytes += fut.result()

    writer.join(timeout=30)
    stderr_out = (proc.stderr.read() if proc.stderr else b"").decode("utf-8", errors="replace").strip()
    rc = proc.wait()
    if write_errors:
        raise RuntimeError(f"Error streaming tar path list: {write_errors[0]}")
    if rc != 0:
        if rc in (1, 2) and _is_vanished_tar_stderr(stderr_out):
            sys.stderr.write(f"[r2-sync] WARNING: Skipped vanished/changed live file(s): {stderr_out}\n")
        else:
            raise RuntimeError(f"tar stream from {container} failed (rc={rc}): {stderr_out}")
    return len(uploaded_keys), uploaded_bytes, uploaded_keys


def cmd_sync_data(args: argparse.Namespace, s3=None, bucket: Optional[str] = None) -> Dict:
    if s3 is None or bucket is None:
        s3, bucket = _create_r2_client()
    prefix = _normalize_prefix(args.prefix)
    if args.data_dir:
        local_map = _scan_local_dir(args.data_dir)
    else:
        local_map = _scan_container_dir(args.docker_container, args.container_data_dir)

    remote_objs = _list_remote_objects(s3, bucket, prefix)
    remote_map = {
        str(o["Key"])[len(prefix) :]: int(o.get("Size") or 0)
        for o in remote_objs
        if str(o.get("Key", "")).startswith(prefix)
    }
    to_upload = sorted(rel for rel, sz in local_map.items() if remote_map.get(rel) != sz)
    skipped = len(local_map) - len(to_upload)
    if to_upload:
        if args.data_dir:
            up_files, up_bytes = _upload_from_dir(s3, bucket, prefix, args.data_dir, to_upload, args.workers)
            uploaded_rels = to_upload
        else:
            up_files, up_bytes, uploaded_rels = _upload_from_container(
                s3, bucket, prefix, args.docker_container, args.container_data_dir, to_upload, args.workers
            )
    else:
        up_files, up_bytes, uploaded_rels = 0, 0, []
    total_remote = len(set(remote_map.keys()) | set(uploaded_rels))
    return {
        "uploaded_files": up_files,
        "uploaded_bytes": up_bytes,
        "uploaded_mb": round(up_bytes / (1024 * 1024), 2),
        "skipped_files": skipped,
        "remote_total_files": total_remote,
    }


def cmd_download_latest_db(args: argparse.Namespace, s3=None, bucket: Optional[str] = None) -> Dict:
    if s3 is None or bucket is None:
        s3, bucket = _create_r2_client()
    prefix = _normalize_prefix(args.prefix)
    dumps = [o for o in _list_remote_objects(s3, bucket, prefix) if str(o.get("Key", "")).endswith(".dump")]
    if not dumps:
        raise RuntimeError(f"No .dump backups found in R2 under prefix '{prefix}'")
    dumps.sort(key=lambda o: o["LastModified"], reverse=True)
    latest = dumps[0]
    key = str(latest["Key"])
    expected_size = int(latest.get("Size") or 0)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    s3.download_file(bucket, key, str(out_path))
    actual_size = out_path.stat().st_size
    if actual_size <= 0 or actual_size != expected_size:
        raise RuntimeError(f"Downloaded dump verification failed: expected={expected_size}, actual={actual_size}")
    return {
        "key": key,
        "size_bytes": actual_size,
        "last_modified": latest["LastModified"].isoformat(),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="QuizGen AI Cloudflare R2 sync helper")
    sub = parser.add_subparsers(dest="command", required=True)

    p_db = sub.add_parser("upload-db")
    p_db.add_argument("--file", required=True)
    p_db.add_argument("--prefix", default="backups/postgres/")
    p_db.add_argument("--retain-days", type=int, default=14)
    p_db.add_argument("--min-keep", type=int, default=7)

    p_sync = sub.add_parser("sync-data")
    p_sync.add_argument("--prefix", default="backups/doc-data/")
    p_sync.add_argument("--workers", type=int, default=8)
    src = p_sync.add_mutually_exclusive_group(required=True)
    src.add_argument("--data-dir")
    src.add_argument("--docker-container")
    p_sync.add_argument("--container-data-dir", default="/app/data")

    p_dl = sub.add_parser("download-latest-db")
    p_dl.add_argument("--prefix", default="backups/postgres/")
    p_dl.add_argument("--output", required=True)

    args = parser.parse_args(argv)
    if args.command == "upload-db":
        res = cmd_upload_db(args)
    elif args.command == "sync-data":
        res = cmd_sync_data(args)
    else:
        res = cmd_download_latest_db(args)
    sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
