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
import threading
from collections import OrderedDict
from typing import Optional, Dict, Any, List, Tuple

logger = logging.getLogger("quizgen.cache")
_MAX_MEM_CACHE_ENTRIES = int(os.getenv("RAG_MEM_CACHE_MAX_ENTRIES", "2000"))

class RedisCacheClient:
    def __init__(self):
        self.host = os.getenv("REDIS_HOST", "localhost")
        self.port = int(os.getenv("REDIS_PORT", "6379"))
        self.password = os.getenv("REDIS_PASSWORD", None)
        self.redis_url = os.getenv("REDIS_URL", f"redis://{self.host}:{self.port}/0")
        
        self.client = None
        self.is_connected = False
        self._memory_store: "OrderedDict[str, Tuple[Any, float]]" = OrderedDict()
        self._mem_lock = threading.RLock()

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
        now = time.time()
        expiry = now + ttl if ttl > 0 else 0
        with self._mem_lock:
            if key in self._memory_store:
                self._memory_store.move_to_end(key)
            self._memory_store[key] = (value, expiry)
            if len(self._memory_store) > _MAX_MEM_CACHE_ENTRIES:
                expired_keys = [k for k, (_, exp) in list(self._memory_store.items()) if exp > 0 and now > exp]
                for ek in expired_keys:
                    self._memory_store.pop(ek, None)
                while len(self._memory_store) > _MAX_MEM_CACHE_ENTRIES:
                    self._memory_store.popitem(last=False)

    def _mem_get(self, key: str) -> Optional[Any]:
        with self._mem_lock:
            if key not in self._memory_store:
                return None
            val, exp = self._memory_store[key]
            if exp > 0 and time.time() > exp:
                del self._memory_store[key]
                return None
            self._memory_store.move_to_end(key)
            return val

    def _mem_exists(self, key: str) -> bool:
        return self._mem_get(key) is not None

    def _mem_incr(self, key: str, ttl: int = 60) -> int:
        with self._mem_lock:
            val = self._mem_get(key)
            if val is None:
                new_val = 1
                expiry = time.time() + ttl if ttl > 0 else 0
                self._memory_store[key] = (new_val, expiry)
                return new_val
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

    def set_upload_progress(
        self,
        document_id: str,
        progress: int,
        status: str = "extracting",
        stage: str = "",
        total_pages: Optional[int] = None,
        chapters_count: Optional[int] = None,
        ttl: int = 7200,
        run_id: Optional[str] = None,
        **kwargs
    ) -> bool:
        if run_id:
            active_run = self.get_active_run_id(document_id)
            if active_run and active_run != str(run_id):
                return False

        key = f"task:upload:progress:{document_id}"
        data: Dict[str, str] = {
            "document_id": document_id,
            "progress": str(progress),
            "status": status,
            "stage": stage,
            "updated_at": str(time.time()),
        }
        if total_pages is not None and int(total_pages) > 0:
            data["total_pages"] = str(int(total_pages))
        if chapters_count is not None and int(chapters_count) > 0:
            data["chapters_count"] = str(int(chapters_count))
        if run_id:
            data["run_id"] = str(run_id)

        try:
            if self.is_connected and self.client:
                self.client.hset(key, mapping=data)
                self.client.expire(key, ttl)
                return True
        except Exception as e:
            logger.warning(f"[CACHE] Redis hset error: {e}")

        with self._mem_lock:
            existing = self._mem_get(key)
            merged = dict(existing) if isinstance(existing, dict) else {}
            merged.update(data)
            self._mem_set(key, merged, ttl=ttl)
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
                "updated_at": float(mem_data.get("updated_at", 0))
            }
        return None

    # -------------------------------------------------------------
    # 3. RAG Chunks & Query Response Cache - TTL 6h
    # -------------------------------------------------------------
    @staticmethod
    def _target_hash(target: str) -> str:
        return hashlib.md5(target.strip().lower().encode("utf-8"), usedforsecurity=False).hexdigest()[:16]

    def cache_rag_chunks(
        self,
        document_id: str,
        target: str,
        chunks: List[dict],
        ttl: int = 21600
    ) -> bool:
        key = f"rag:cache:{document_id}:{self._target_hash(target)}"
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
        key = f"rag:cache:{document_id}:{self._target_hash(target)}"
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

    def cache_rag_response(
        self,
        document_id: str,
        target: str,
        payload: Dict[str, Any],
        ttl: int = 21600
    ) -> bool:
        """Lưu toàn bộ cấu trúc phản hồi /query-context (bao gồm contexts, citationCards, performance)."""
        key = f"rag:query:{document_id}:{self._target_hash(target)}"
        try:
            json_val = json.dumps(payload, ensure_ascii=False)
            if self.is_connected and self.client:
                self.client.set(key, json_val, ex=ttl)
                return True
        except Exception as e:
            logger.warning(f"[CACHE] Redis set rag query response error: {e}")
        self._mem_set(key, dict(payload), ttl=ttl)
        return True

    def get_cached_rag_response(self, document_id: str, target: str) -> Optional[Dict[str, Any]]:
        """Đọc toàn bộ cấu trúc phản hồi /query-context đã cache cho document_id."""
        key = f"rag:query:{document_id}:{self._target_hash(target)}"
        try:
            if self.is_connected and self.client:
                cached = self.client.get(key)
                if cached:
                    parsed = json.loads(cached)
                    if isinstance(parsed, dict):
                        return parsed
        except Exception as e:
            logger.warning(f"[CACHE] Redis get rag query response error: {e}")

        mem_data = self._mem_get(key)
        if isinstance(mem_data, dict):
            return dict(mem_data)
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
        ]
        try:
            if self.is_connected and self.client:
                for pat in patterns:
                    keys = list(self.client.scan_iter(match=pat, count=100))
                    if keys:
                        deleted = self.client.delete(*keys)
                        cleared_count += deleted if isinstance(deleted, int) else len(keys)
        except Exception as e:
            logger.warning(f"[CACHE] Redis clear_document_cache error: {e}")

        # Xóa trong in-memory store (không xóa task:upload:progress khi đang chạy multi-batch)
        with self._mem_lock:
            to_del = [
                k for k in list(self._memory_store.keys())
                if k.startswith(f"rag:cache:{document_id}:")
                or k.startswith(f"rag:query:{document_id}:")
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
        action: str = "rag:query"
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
        limit: int = 5,
        window_seconds: int = 60
    ) -> Tuple[bool, int]:
        """Kiểm tra số lượt gọi sinh đề AI. Trả về (allowed, remaining_calls)"""
        return self.check_rate_limit(user_id=user_id, limit=limit, window_seconds=window_seconds, action="ai:generate")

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

cache = RedisCacheClient()
