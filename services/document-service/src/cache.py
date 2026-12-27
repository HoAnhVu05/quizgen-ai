"""
QuizGen AI - Central Redis Cache & Broker Client
Implements Specification Section 5 of DATABASE_SPECIFICATION.md:
1. JWT Blacklist:    jwt:revoked:{token_hash}                (TTL: 24h)
2. Tiến trình Upload: task:upload:progress:{document_id}       (Hash, TTL: 2h)
3. Cache RAG Chunks: rag:cache:{document_id}:{target_hash}   (List/JSON, TTL: 6h)
4. AI Rate Limiter:  ratelimit:{action}:{user_id}            (Counter, TTL: 1m)
5. Cache Purge:      Xóa sạch toàn bộ cache khi xóa giáo trình

Graceful Fallback:
If Redis is unreachable or redis-py is not installed, seamlessly falls back to
an in-memory thread-safe cache with TTL expiration.
"""

import os
import json
import time
import hashlib
import logging
from typing import Optional, Dict, Any, List, Tuple

logger = logging.getLogger("quizgen.cache")

class RedisCacheClient:
    def __init__(self):
        self.host = os.getenv("REDIS_HOST", "localhost")
        self.port = int(os.getenv("REDIS_PORT", "6379"))
        self.password = os.getenv("REDIS_PASSWORD", None)
        self.redis_url = os.getenv("REDIS_URL", f"redis://{self.host}:{self.port}/0")
        
        self.client = None
        self.is_connected = False
        self._memory_store: Dict[str, Tuple[Any, float]] = {}

        self._init_client()

    def _init_client(self):
        try:
            import redis
            self.client = redis.from_url(
                self.redis_url,
                password=self.password,
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=2.0
            )
            self.client.ping()
            self.is_connected = True
            logger.info(f"[CACHE] Connected to Redis at {self.host}:{self.port}")
        except Exception as e:
            self.client = None
            self.is_connected = False
            logger.info(f"[CACHE] Redis offline or not installed ({e}). Operating in in-memory fallback mode.")

    # -------------------------------------------------------------
    # Memory fallback primitives
    # -------------------------------------------------------------
    def _mem_set(self, key: str, value: Any, ttl: int = 0):
        expiry = time.time() + ttl if ttl > 0 else 0
        self._memory_store[key] = (value, expiry)

    def _mem_get(self, key: str) -> Optional[Any]:
        if key not in self._memory_store:
            return None
        val, exp = self._memory_store[key]
        if exp > 0 and time.time() > exp:
            del self._memory_store[key]
            return None
        return val

    def _mem_exists(self, key: str) -> bool:
        return self._mem_get(key) is not None

    def _mem_incr(self, key: str, ttl: int = 60) -> int:
        val = self._mem_get(key)
        if val is None:
            new_val = 1
            expiry = time.time() + ttl if ttl > 0 else 0
            self._memory_store[key] = (new_val, expiry)
            return new_val
        else:
            current = int(val)
            new_val = current + 1
            expiry = self._memory_store[key][1]
            self._memory_store[key] = (new_val, expiry)
            return new_val

    # -------------------------------------------------------------
    # 1. JWT Blacklist (jwt:revoked:{token_hash}) - TTL 24h
    # -------------------------------------------------------------
    def revoke_token(self, token_hash: str, ttl: int = 86400) -> bool:
        key = f"jwt:revoked:{token_hash}"
        try:
            if self.is_connected and self.client:
                self.client.set(key, "1", ex=ttl)
                return True
        except Exception as e:
            logger.warning(f"[CACHE] Redis set error: {e}")
        self._mem_set(key, "1", ttl=ttl)
        return True

    def is_token_revoked(self, token_hash: str) -> bool:
        key = f"jwt:revoked:{token_hash}"
        try:
            if self.is_connected and self.client:
                return bool(self.client.exists(key))
        except Exception as e:
            logger.warning(f"[CACHE] Redis exists error: {e}")
        return self._mem_exists(key)

    # -------------------------------------------------------------
    # 2. Upload Progress (task:upload:progress:{document_id}) - TTL 2h
    # -------------------------------------------------------------
    _ACTIVE_PROGRESS_STATUSES = ("uploading", "screening", "extracting", "embedding")

    def set_upload_progress(
        self,
        document_id: str,
        progress: int,
        status: str = "extracting",
        stage: str = "",
        total_pages: int = 0,
        chapters_count: int = 0,
        ttl: int = 7200,
        run_id: Optional[str] = None,
        **kwargs
    ) -> bool:
        if run_id:
            active_run = self.get_active_run_id(document_id)
            if active_run and active_run != run_id:
                return False
        eff_progress = int(progress)
        eff_status = str(status or "extracting")
        if eff_status.lower() in self._ACTIVE_PROGRESS_STATUSES:
            existing = self.get_upload_progress(document_id)
            if existing and str(existing.get("status") or "").lower() in self._ACTIVE_PROGRESS_STATUSES:
                ex_run = str(existing.get("run_id") or "")
                same_run = (not run_id and not ex_run) or (run_id and ex_run == str(run_id)) or (not ex_run)
                if same_run:
                    eff_progress = max(int(existing.get("progress") or 0), eff_progress)
        key = f"task:upload:progress:{document_id}"
        data = {
            "document_id": document_id,
            "progress": str(eff_progress),
            "status": eff_status,
            "stage": stage,
            "total_pages": str(total_pages),
            "chapters_count": str(chapters_count),
            "updated_at": str(time.time())
        }
        if run_id:
            data["run_id"] = str(run_id)
        status_detail = kwargs.get("status_detail") or kwargs.get("statusDetail")
        if status_detail is not None:
            data["status_detail"] = str(status_detail)[:300]
        try:
            if self.is_connected and self.client:
                self.client.hset(key, mapping=data)
                self.client.expire(key, ttl)
                return True
        except Exception as e:
            logger.warning(f"[CACHE] Redis hset error: {e}")
        self._mem_set(key, data, ttl=ttl)
        return True

    def get_upload_progress(self, document_id: str) -> Optional[Dict[str, Any]]:
        key = f"task:upload:progress:{document_id}"
        try:
            if self.is_connected and self.client:
                res = self.client.hgetall(key)
                if res:
                    return {
                        "document_id": res.get("document_id", document_id),
                        "progress": int(res.get("progress", 0)),
                        "status": res.get("status", "unknown"),
                        "stage": res.get("stage", ""),
                        "total_pages": int(res.get("total_pages", 0)),
                        "chapters_count": int(res.get("chapters_count", 0)),
                        "run_id": res.get("run_id", ""),
                        "status_detail": res.get("status_detail", ""),
                        "updated_at": float(res.get("updated_at", 0))
                    }
        except Exception as e:
            logger.warning(f"[CACHE] Redis hgetall error: {e}")
        
        mem_data = self._mem_get(key)
        if isinstance(mem_data, dict):
            return {
                "document_id": mem_data.get("document_id", document_id),
                "progress": int(mem_data.get("progress", 0)),
                "status": mem_data.get("status", "unknown"),
                "stage": mem_data.get("stage", ""),
                "total_pages": int(mem_data.get("total_pages", 0)),
                "chapters_count": int(mem_data.get("chapters_count", 0)),
                "run_id": mem_data.get("run_id", ""),
                "status_detail": mem_data.get("status_detail", ""),
                "updated_at": float(mem_data.get("updated_at", 0))
            }
        return None

    # -------------------------------------------------------------
    # 3. RAG Chunks Cache (rag:cache:{document_id}:{target_hash}) - TTL 6h
    # -------------------------------------------------------------
    def cache_rag_chunks(
        self,
        document_id: str,
        target: str,
        chunks: List[dict],
        ttl: int = 21600
    ) -> bool:
        target_hash = hashlib.md5(target.strip().lower().encode("utf-8"), usedforsecurity=False).hexdigest()[:12]
        key = f"rag:cache:{document_id}:{target_hash}"
        try:
            json_val = json.dumps(chunks, ensure_ascii=False)
            if self.is_connected and self.client:
                self.client.set(key, json_val, ex=ttl)
                return True
        except Exception as e:
            logger.warning(f"[CACHE] Redis set rag chunk error: {e}")
        self._mem_set(key, chunks, ttl=ttl)
        return True

    def get_cached_rag_chunks(self, document_id: str, target: str) -> Optional[List[dict]]:
        target_hash = hashlib.md5(target.strip().lower().encode("utf-8"), usedforsecurity=False).hexdigest()[:12]
        key = f"rag:cache:{document_id}:{target_hash}"
        try:
            if self.is_connected and self.client:
                cached = self.client.get(key)
                if cached:
                    return json.loads(cached)
        except Exception as e:
            logger.warning(f"[CACHE] Redis get rag chunk error: {e}")
        
        mem_data = self._mem_get(key)
        if isinstance(mem_data, list):
            return mem_data
        return None

    # -------------------------------------------------------------
    # 4. Cache Cleanup: Làm sạch cache khi xóa tài liệu
    # -------------------------------------------------------------
    def clear_document_cache(self, document_id: str) -> int:
        """
        Làm sạch toàn bộ cache liên quan đến tài liệu (ChromaDB & Redis):
        - rag:cache:{document_id}:*
        - rag:query:{document_id}:*
        - task:upload:progress:{document_id}
        """
        cleared_count = 0
        patterns = [
            f"rag:cache:{document_id}:*",
            f"rag:query:{document_id}:*",
            f"task:upload:progress:{document_id}"
        ]
        try:
            if self.is_connected and self.client:
                for pat in patterns:
                    keys = list(self.client.scan_iter(match=pat, count=100))
                    if keys:
                        deleted = self.client.delete(*keys)
                        cleared_count += deleted if isinstance(deleted, int) else len(keys)
                progress_key = f"task:upload:progress:{document_id}"
                if self.client.exists(progress_key):
                    if self.client.delete(progress_key):
                        cleared_count += 1
        except Exception as e:
            logger.warning(f"[CACHE] Redis clear_document_cache error: {e}")

        # Xóa trong in-memory store
        to_del = [
            k for k in list(self._memory_store.keys())
            if k.startswith(f"rag:cache:{document_id}:")
            or k.startswith(f"rag:query:{document_id}:")
            or k == f"task:upload:progress:{document_id}"
        ]
        for k in to_del:
            self._memory_store.pop(k, None)
            cleared_count += 1

        return cleared_count

    # -------------------------------------------------------------
    # 5. Rate Limiter (ratelimit:{action}:{user_id}) - TTL 1m
    # -------------------------------------------------------------
    def check_rate_limit(
        self,
        user_id: str,
        limit: int = 60,
        window_seconds: int = 60,
        action: str = "document:upload"
    ) -> Tuple[bool, int]:
        """
        Kiểm tra giới hạn tần suất gọi API theo user_id.
        Trả về (allowed, remaining_calls)
        """
        key = f"ratelimit:{action}:{user_id}"
        try:
            if self.is_connected and self.client:
                count = self.client.incr(key)
                if count == 1:
                    self.client.expire(key, window_seconds)
                allowed = count <= limit
                remaining = max(0, limit - count)
                return allowed, remaining
        except Exception as e:
            logger.warning(f"[CACHE] Redis rate limit error: {e}")
        
        count = self._mem_incr(key, ttl=window_seconds)
        allowed = count <= limit
        remaining = max(0, limit - count)
        return allowed, remaining

    def check_ai_rate_limit(
        self,
        user_id: str,
        limit: int = 10,
        window_seconds: int = 60
    ) -> Tuple[bool, int]:
        """Kiểm tra giới hạn tần suất cho các thao tác AI / gửi email theo user_id."""
        return self.check_rate_limit(
            user_id=user_id,
            limit=limit,
            window_seconds=window_seconds,
            action="ai:generate",
        )

    def reset_ai_rate_limit(self, user_id: str) -> bool:
        key = f"ratelimit:ai:generate:{user_id}"
        try:
            if self.is_connected and self.client:
                self.client.delete(key)
        except Exception as e:
            logger.warning(f"[CACHE] Redis reset error: {e}")
        if key in self._memory_store:
            del self._memory_store[key]
        return True

    def set_json_state(self, key: str, payload: Dict[str, Any], ttl: int = 7200) -> bool:
        try:
            if self.is_connected and self.client:
                self.client.set(key, json.dumps(payload, ensure_ascii=False), ex=ttl)
                return True
        except Exception as e:
            logger.warning(f"[CACHE] Redis set_json_state error: {e}")
        self._mem_set(key, payload, ttl=ttl)
        return True

    def get_json_state(self, key: str) -> Optional[Dict[str, Any]]:
        try:
            if self.is_connected and self.client:
                raw = self.client.get(key)
                if raw:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        return parsed
        except Exception as e:
            logger.warning(f"[CACHE] Redis get_json_state error: {e}")
        mem_val = self._mem_get(key)
        if isinstance(mem_val, dict):
            return dict(mem_val)
        return None

    # -------------------------------------------------------------
    # 6. Per-Document Live Cancellation Flag (task:cancel:{document_id})
    # -------------------------------------------------------------
    def set_cancel_flag(self, document_id: str, ttl: int = 3600) -> bool:
        key = f"task:cancel:{document_id}"
        try:
            if self.is_connected and self.client:
                self.client.set(key, "1", ex=ttl)
        except Exception as e:
            logger.warning(f"[CACHE] Redis set_cancel_flag error: {e}")
        self._mem_set(key, "1", ttl=ttl)
        return True

    def is_cancel_requested(self, document_id: str) -> bool:
        key = f"task:cancel:{document_id}"
        try:
            if self.is_connected and self.client:
                exists_res = self.client.exists(key)
                if isinstance(exists_res, (int, bool)) and exists_res:
                    return True
        except Exception as e:
            logger.warning(f"[CACHE] Redis is_cancel_requested error: {e}")
        return self._mem_exists(key)

    def clear_cancel_flag(self, document_id: str) -> bool:
        key = f"task:cancel:{document_id}"
        try:
            if self.is_connected and self.client:
                self.client.delete(key)
        except Exception as e:
            logger.warning(f"[CACHE] Redis clear_cancel_flag error: {e}")
        if key in self._memory_store:
            del self._memory_store[key]
        return True

    def set_active_run_id(self, document_id: str, run_id: str, ttl: int = 14400) -> bool:
        key = f"task:run:{document_id}"
        try:
            if self.is_connected and self.client:
                self.client.set(key, str(run_id), ex=ttl)
        except Exception as e:
            logger.warning(f"[CACHE] Redis set_active_run_id error: {e}")
        self._mem_set(key, str(run_id), ttl=ttl)
        return True

    def get_active_run_id(self, document_id: str) -> Optional[str]:
        key = f"task:run:{document_id}"
        try:
            if self.is_connected and self.client:
                val = self.client.get(key)
                if isinstance(val, bytes):
                    val = val.decode("utf-8", errors="ignore")
                if isinstance(val, str) and val:
                    return val
        except Exception as e:
            logger.warning(f"[CACHE] Redis get_active_run_id error: {e}")
        mem_val = self._mem_get(key)
        return str(mem_val) if isinstance(mem_val, str) and mem_val else None

    def is_run_stale_or_cancelled(self, document_id: str, run_id: Optional[str] = None) -> bool:
        if self.is_cancel_requested(document_id):
            return True
        if run_id:
            active = self.get_active_run_id(document_id)
            if active and active != run_id:
                return True
        return False

# Singleton instance
cache = RedisCacheClient()
