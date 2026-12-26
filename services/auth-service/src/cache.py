"""
QuizGen AI - Central Redis Cache & Broker Client
Implements Specification Section 5 of DATABASE_SPECIFICATION.md:
1. JWT Blacklist:    jwt:revoked:{token_hash}                (TTL: 24h)
2. Tiến trình Upload: task:upload:progress:{document_id}       (Hash, TTL: 2h)
3. Cache RAG Chunks: rag:cache:{document_id}:{chapter_hash}  (List/JSON, TTL: 6h)
4. AI Rate Limiter:  ratelimit:ai:generate:{user_id}         (Counter, TTL: 1m)

Graceful Fallback:
If Redis is unreachable or redis-py is not installed, seamlessly falls back to
an in-memory thread-safe cache with TTL expiration.
"""

import os
import json
import time
import hashlib
import logging
import threading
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
        self._mem_lock = threading.Lock()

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

    def set_user_session_barrier(
        self,
        user_id: str,
        revoked_before: int,
        keep_sid: str = "",
        ttl: int = 86400,
    ) -> bool:
        key = f"auth:session_barrier:{user_id}"
        payload = json.dumps({"revoked_before": int(revoked_before), "keep_sid": str(keep_sid or "")})
        try:
            if self.is_connected and self.client:
                self.client.set(key, payload, ex=ttl)
                return True
        except Exception as e:
            logger.warning(f"[CACHE] Redis set barrier error: {e}")
        self._mem_set(key, payload, ttl=ttl)
        return True

    def get_user_session_barrier(self, user_id: str) -> Optional[Dict[str, Any]]:
        key = f"auth:session_barrier:{user_id}"
        try:
            if self.is_connected and self.client:
                raw = self.client.get(key)
                if raw:
                    return json.loads(raw)
        except Exception as e:
            logger.warning(f"[CACHE] Redis get barrier error: {e}")
        mem_val = self._mem_get(key)
        if isinstance(mem_val, str):
            try:
                return json.loads(mem_val)
            except Exception:
                return None
        return None

    # -------------------------------------------------------------
    # 2. Upload Progress (task:upload:progress:{document_id}) - TTL 2h
    # -------------------------------------------------------------
    def set_upload_progress(
        self,
        document_id: str,
        progress: int,
        status: str = "extracting",
        stage: str = "",
        total_pages: int = 0,
        ttl: int = 7200
    ) -> bool:
        key = f"task:upload:progress:{document_id}"
        data = {
            "document_id": document_id,
            "progress": str(progress),
            "status": status,
            "stage": stage,
            "total_pages": str(total_pages),
            "updated_at": str(time.time())
        }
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
                "updated_at": float(mem_data.get("updated_at", 0))
            }
        return None

    # -------------------------------------------------------------
    # 3. RAG Chunks Cache (rag:cache:{document_id}:{chapter_hash}) - TTL 6h
    # -------------------------------------------------------------
    def cache_rag_chunks(
        self,
        document_id: str,
        chapter: str,
        chunks: List[dict],
        ttl: int = 21600
    ) -> bool:
        chapter_hash = hashlib.md5(chapter.strip().lower().encode("utf-8"), usedforsecurity=False).hexdigest()[:12]
        key = f"rag:cache:{document_id}:{chapter_hash}"
        try:
            json_val = json.dumps(chunks, ensure_ascii=False)
            if self.is_connected and self.client:
                self.client.set(key, json_val, ex=ttl)
                return True
        except Exception as e:
            logger.warning(f"[CACHE] Redis set rag chunk error: {e}")
        self._mem_set(key, chunks, ttl=ttl)
        return True

    def get_cached_rag_chunks(self, document_id: str, chapter: str) -> Optional[List[dict]]:
        chapter_hash = hashlib.md5(chapter.strip().lower().encode("utf-8"), usedforsecurity=False).hexdigest()[:12]
        key = f"rag:cache:{document_id}:{chapter_hash}"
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
    # 4. Rate Limiter (ratelimit:ai:generate:{user_id}) - TTL 1m
    # -------------------------------------------------------------
    def check_ai_rate_limit(
        self,
        user_id: str,
        limit: int = 5,
        window_seconds: int = 60
    ) -> Tuple[bool, int]:
        """
        Kiểm tra số lượt gọi sinh đề AI.
        Trả về (allowed, remaining_calls)
        """
        key = f"ratelimit:ai:generate:{user_id}"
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

# Singleton instance
    def reset_ai_rate_limit(self, user_id: str) -> bool:
        key = f"ratelimit:ai:generate:{user_id}"
        try:
            if self.is_connected and self.client:
                self.client.delete(key)
        except Exception as e:
            logger.warning(f"[CACHE] Redis reset error: {e}")
        with self._mem_lock:
            self._memory_store.pop(key, None)
        return True

    # -------------------------------------------------------------
    # 5. Server-side Login Lockout (5 fails -> 60s lock, anti-F5)
    # -------------------------------------------------------------
    def get_login_lock_ttl(self, normalized_email: str) -> int:
        key = f"login_lock:{(normalized_email or '').strip().lower()}"
        try:
            if self.is_connected and self.client:
                ttl = int(self.client.ttl(key))
                return max(0, ttl)
        except Exception as e:
            logger.warning(f"[CACHE] Redis login_lock ttl error: {e}")
        with self._mem_lock:
            entry = self._memory_store.get(key)
            if not entry:
                return 0
            _, exp = entry
            if exp <= 0:
                return 0
            rem = int(round(exp - time.time()))
            if rem <= 0:
                self._memory_store.pop(key, None)
                return 0
            return rem

    def record_login_failure(
        self,
        normalized_email: str,
        max_attempts: int = 5,
        fail_ttl: int = 600,
        lock_ttl: int = 60,
    ) -> Tuple[int, int]:
        email = (normalized_email or "").strip().lower()
        fail_key = f"login_fail:{email}"
        lock_key = f"login_lock:{email}"
        try:
            if self.is_connected and self.client:
                count = int(self.client.incr(fail_key))
                if count == 1:
                    self.client.expire(fail_key, fail_ttl)
                if count >= max_attempts:
                    self.client.set(lock_key, "1", ex=lock_ttl)
                    return count, lock_ttl
                return count, 0
        except Exception as e:
            logger.warning(f"[CACHE] Redis login failure record error: {e}")
        with self._mem_lock:
            count = self._mem_incr(fail_key, ttl=fail_ttl)
            if count >= max_attempts:
                self._mem_set(lock_key, "1", ttl=lock_ttl)
                return count, lock_ttl
            return count, 0

    def clear_login_failures(self, normalized_email: str) -> None:
        email = (normalized_email or "").strip().lower()
        fail_key = f"login_fail:{email}"
        lock_key = f"login_lock:{email}"
        try:
            if self.is_connected and self.client:
                self.client.delete(fail_key, lock_key)
        except Exception as e:
            logger.warning(f"[CACHE] Redis login failure clear error: {e}")
        with self._mem_lock:
            self._memory_store.pop(fail_key, None)
            self._memory_store.pop(lock_key, None)

cache = RedisCacheClient()
