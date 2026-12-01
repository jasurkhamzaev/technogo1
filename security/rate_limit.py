# security/rate_limit.py
import time
from typing import Dict, List, Tuple
from fastapi import Request, HTTPException


class RateLimiter:
    """
    IP-based Rate Limiter (sliding window).
    """
    def __init__(self, requests_limit: int = 60, window_seconds: int = 60):
        self.requests_limit = requests_limit
        self.window_seconds = window_seconds
        self.history: Dict[str, List[float]] = {}
        self._last_cleanup = time.time()
        self._cleanup_interval = 300  # har 5 daqiqada eski IP larni tozalash

    def _cleanup_old_ips(self, now: float) -> None:
        """Eski yoki bo‘sh IP yozuvlarini o‘chirish (xotira oqishini oldini olish)."""
        if now - self._last_cleanup < self._cleanup_interval:
            return

        to_delete = []
        for ip, timestamps in self.history.items():
            # Faqat oynadan tashqaridagi timestamplar qolgan bo‘lsa o‘chiramiz
            valid = [t for t in timestamps if now - t < self.window_seconds]
            if not valid:
                to_delete.append(ip)
            else:
                self.history[ip] = valid

        for ip in to_delete:
            del self.history[ip]

        self._last_cleanup = now

    def is_rate_limited(self, ip: str) -> Tuple[bool, int]:
        """
        Returns:
            (is_limited, retry_after_seconds)
        """
        now = time.time()
        self._cleanup_old_ips(now)

        if ip not in self.history:
            self.history[ip] = []

        # Oynadan tashqaridagi so‘rovlarni olib tashlash
        self.history[ip] = [t for t in self.history[ip] if now - t < self.window_seconds]

        if len(self.history[ip]) >= self.requests_limit:
            # Eng eski so‘rov qachon chiqib ketadi
            oldest = self.history[ip][0] if self.history[ip] else now
            retry_after = int(self.window_seconds - (now - oldest))
            return True, max(1, retry_after)

        # Ruxsat beriladi — hozirgi so‘rovni yozib qo‘yamiz
        self.history[ip].append(now)
        return False, 0

    def check(self, request: Request) -> None:
        """
        Rate limit tekshiradi. Limitdan oshsa HTTP 429 chiqaradi.
        """
        # Real client IP (proxy orqali kelgan bo‘lsa)
        client_ip = request.client.host if request.client else "unknown"

        is_limited, retry_after = self.is_rate_limited(client_ip)

        if is_limited:
            raise HTTPException(
                status_code=429,
                detail={
                    "status": "error",
                    "message": "Too many requests. Please try again later.",
                    "retry_after": retry_after,
                },
                headers={"Retry-After": str(retry_after)},
            )


# Global instance — daqiqasiga 60 so‘rov
global_rate_limiter = RateLimiter(requests_limit=60, window_seconds=60)
