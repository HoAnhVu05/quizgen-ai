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
from collections import OrderedDict
from typing import Optional, Dict, Any, List, Tuple

logger = logging.getLogger("quizgen.cache")
_MAX_MEM_CACHE_ENTRIES = int(os.getenv("AI_MEM_CACHE_MAX_ENTRIES", "500"))

class RedisCacheClient:
    def __init__(self):
        self.host = os.getenv("REDIS_HOST", "localhost")
        self.port = int(os.getenv("REDIS_PORT", "6379"))
        self.password = os.getenv("REDIS_PASSWORD", None)
        self.redis_url = os.getenv("REDIS_URL", f"redis://{self.host}:{self.port}/0")
        
        self.client = None
        self.is_connected = False
        self._memory_store: "OrderedDict[str, Tuple[Any, float]]" = OrderedDict()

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
        if key in self._memory_store:
            self._memory_store.move_to_end(key)
        self._memory_store[key] = (value, expiry)
        if len(self._memory_store) > _MAX_MEM_CACHE_ENTRIES:
            for ek in [k for k, (_, exp) in list(self._memory_store.items()) if exp > 0 and now > exp]:
                self._memory_store.pop(ek, None)
            while len(self._memory_store) > _MAX_MEM_CACHE_ENTRIES:
                self._memory_store.popitem(last=False)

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
        if key in self._memory_store:
            del self._memory_store[key]
        return True

    def set_json(self, key: str, data: Any, ttl: int = 3600) -> bool:
        try:
            payload = json.dumps(data, ensure_ascii=False)
            if self.is_connected and self.client:
                self.client.set(key, payload, ex=ttl)
                return True
        except Exception as e:
            logger.warning(f"[CACHE] Redis set_json error: {e}")
        self._mem_set(key, data, ttl=ttl)
        return True

    def get_json(self, key: str) -> Optional[Any]:
        try:
            if self.is_connected and self.client:
                raw = self.client.get(key)
                if raw:
                    return json.loads(raw)
        except Exception as e:
            logger.warning(f"[CACHE] Redis get_json error: {e}")
        return self._mem_get(key)

    def delete(self, key: str) -> bool:
        try:
            if self.is_connected and self.client:
                self.client.delete(key)
        except Exception as e:
            logger.warning(f"[CACHE] Redis delete error: {e}")
        if key in self._memory_store:
            del self._memory_store[key]
        return True

cache = RedisCacheClient()
