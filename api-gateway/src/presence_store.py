"""Redis-backed online/offline presence store with clean in-memory TTL fallback."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
import threading
import time
from typing import Any, Callable, Dict, Iterable, Optional, Set

logger = logging.getLogger("api-gateway.presence")

PRESENCE_TTL_SECONDS = 90
LAST_SEEN_TTL_SECONDS = 7 * 24 * 3600


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class PresenceStore:
    """Tracks user online status with Redis TTL and safe in-memory fallback."""

    def __init__(
        self,
        redis_getter: Optional[Callable[[], Any]] = None,
        ttl_seconds: int = PRESENCE_TTL_SECONDS,
        last_seen_ttl_seconds: int = LAST_SEEN_TTL_SECONDS,
    ) -> None:
        self._redis_getter = redis_getter
        self._ttl = max(10, int(ttl_seconds))
        self._last_seen_ttl = max(self._ttl, int(last_seen_ttl_seconds))
        self._lock = threading.Lock()
        self._mem_online_until: Dict[str, float] = {}
        self._mem_last_seen: Dict[str, str] = {}

    @staticmethod
    def _clean(email: str) -> str:
        return str(email or "").strip().lower()

    @staticmethod
    def _online_key(email: str) -> str:
        return f"presence:{email}"

    @staticmethod
    def _last_seen_key(email: str) -> str:
        return f"presence:last_seen:{email}"

    def _get_redis(self) -> Any:
        if self._redis_getter is None:
            return None
        try:
            return self._redis_getter()
        except Exception as exc:
            logger.debug("Presence Redis getter failed: %s", exc)
            return None

    def set_online(self, email: str) -> Dict[str, Any]:
        clean = self._clean(email)
        if not clean:
            return {"isOnline": False, "lastActiveAt": None}
        now_iso = _utc_iso_now()
        now_mono = time.time()
        with self._lock:
            self._mem_online_until[clean] = now_mono + self._ttl
            self._mem_last_seen[clean] = now_iso
        r = self._get_redis()
        if r is not None:
            try:
                r.set(self._online_key(clean), now_iso, ex=self._ttl)
                r.set(self._last_seen_key(clean), now_iso, ex=self._last_seen_ttl)
            except Exception as exc:
                logger.debug("Presence Redis set_online fallback: %s", exc)
        return {"isOnline": True, "lastActiveAt": now_iso}

    def set_offline(self, email: str) -> Dict[str, Any]:
        clean = self._clean(email)
        if not clean:
            return {"isOnline": False, "lastActiveAt": None}
        now_iso = _utc_iso_now()
        with self._lock:
            self._mem_online_until.pop(clean, None)
            self._mem_last_seen[clean] = now_iso
        r = self._get_redis()
        if r is not None:
            try:
                r.delete(self._online_key(clean))
                r.set(self._last_seen_key(clean), now_iso, ex=self._last_seen_ttl)
            except Exception as exc:
                logger.debug("Presence Redis set_offline fallback: %s", exc)
        return {"isOnline": False, "lastActiveAt": now_iso}

    def get_status(self, email: str) -> Dict[str, Any]:
        clean = self._clean(email)
        if not clean:
            return {"isOnline": False, "lastActiveAt": None}
        r = self._get_redis()
        if r is not None:
            try:
                online_val = r.get(self._online_key(clean))
                last_seen = r.get(self._last_seen_key(clean))
                if isinstance(online_val, bytes):
                    online_val = online_val.decode("utf-8", errors="ignore")
                if isinstance(last_seen, bytes):
                    last_seen = last_seen.decode("utf-8", errors="ignore")
                if online_val:
                    return {"isOnline": True, "lastActiveAt": last_seen or online_val}
                if last_seen:
                    return {"isOnline": False, "lastActiveAt": last_seen}
            except Exception as exc:
                logger.debug("Presence Redis get_status fallback: %s", exc)

        now_mono = time.time()
        with self._lock:
            exp = self._mem_online_until.get(clean, 0.0)
            if exp > now_mono:
                return {"isOnline": True, "lastActiveAt": self._mem_last_seen.get(clean)}
            if clean in self._mem_online_until:
                self._mem_online_until.pop(clean, None)
            return {"isOnline": False, "lastActiveAt": self._mem_last_seen.get(clean)}

    def get_friends_presence(
        self,
        caller_email: str,
        active_friend_emails: Iterable[str],
        requested_emails: Optional[Iterable[str]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Return real online/lastActiveAt ONLY for active friends.
        Strangers and unfriended users ALWAYS return {isOnline: False, lastActiveAt: None, hidden: True}.
        """
        clean_caller = self._clean(caller_email)
        allowed: Set[str] = {
            self._clean(e) for e in active_friend_emails if self._clean(e) and self._clean(e) != clean_caller
        }
        if requested_emails is not None:
            targets = [self._clean(e) for e in requested_emails if self._clean(e)]
        else:
            targets = sorted(allowed)

        result: Dict[str, Dict[str, Any]] = {}
        for em in targets:
            if em == clean_caller:
                continue
            if em not in allowed:
                result[em] = {"isOnline": False, "lastActiveAt": None, "hidden": True}
            else:
                st = self.get_status(em)
                result[em] = {
                    "isOnline": bool(st.get("isOnline")),
                    "lastActiveAt": st.get("lastActiveAt"),
                    "hidden": False,
                }
        return result

    async def set_online_async(self, email: str) -> Dict[str, Any]:
        return await asyncio.to_thread(self.set_online, email)

    async def set_offline_async(self, email: str) -> Dict[str, Any]:
        return await asyncio.to_thread(self.set_offline, email)

    async def get_friends_presence_async(
        self,
        caller_email: str,
        active_friend_emails: Iterable[str],
        requested_emails: Optional[Iterable[str]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        return await asyncio.to_thread(
            self.get_friends_presence,
            caller_email,
            list(active_friend_emails),
            list(requested_emails) if requested_emails is not None else None,
        )


def extract_active_friend_emails(groups: Iterable[Dict[str, Any]], caller_email: str) -> Set[str]:
    """Extract active (non-unfriended) 1-1 DM friend emails from Q-Group records."""
    clean_caller = str(caller_email or "").strip().lower()
    friends: Set[str] = set()
    for g in groups or []:
        if not isinstance(g, dict):
            continue
        gid = str(g.get("id") or "").strip().lower()
        is_direct = bool(g.get("isDirect") or g.get("type") == "direct" or gid.startswith("dm-"))
        if not is_direct or bool(g.get("isUnfriended")):
            continue
        for candidate in [
            g.get("ownerEmail"),
            g.get("directPartnerEmail"),
            *(g.get("members") or []),
        ]:
            em = str(candidate or "").strip().lower()
            if em and em != "system" and em != clean_caller and "@" in em:
                friends.add(em)
    return friends
