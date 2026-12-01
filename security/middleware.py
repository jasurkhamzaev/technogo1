from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from fastapi import Request

from security.rate_limit import global_rate_limiter
from security.threat_filter import ThreatFilter


class AdvancedSecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # 1. TOR & onion
        user_agent = request.headers.get("user-agent", "").lower()
        if "tor browser" in user_agent or "torbrowser" in user_agent:
            return JSONResponse(
                {"status": "error", "detail": "Tor browser access is not allowed"},
                status_code=403
            )

        url_str = str(request.url).lower()
        if ".onion" in url_str:
            return JSONResponse(
                {"status": "error", "detail": "Darknet resources are not allowed"},
                status_code=403
            )

        # 2. Content-Length (Max 1MB)
        content_length = request.headers.get("content-length", "0")
        try:
            if int(content_length) > 1_000_000:
                return JSONResponse(
                    {"status": "error", "detail": "Request size limit exceeded (Max 1MB)"},
                    status_code=413
                )
        except (ValueError, TypeError):
            pass

        # 3. Threat Filter
        threat_detected = await ThreatFilter.analyze_request(request)
        if threat_detected:
            return JSONResponse(
                {"status": "error", "detail": f"Threat detected: {threat_detected}"},
                status_code=400
            )

        # 4. Rate Limiting (Exempt loopback, static, verify_site, search, suggestions)
        client_ip = request.client.host if request.client else "unknown"
        
        path = request.url.path
        is_exempt = (
            path.startswith("/static") or
            path == "/api/verify_site" or
            path == "/"
        )
        if not is_exempt:
            try:
                global_rate_limiter.check(request)
            except Exception as exc:
                if hasattr(exc, "status_code") and exc.status_code == 429:
                    return JSONResponse(
                        exc.detail if isinstance(exc.detail, dict) else {"status": "error", "detail": str(exc.detail)},
                        status_code=429,
                        headers=getattr(exc, "headers", None)
                    )
                raise exc

        # 5. Process
        response = await call_next(request)

        # 6. Security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://unpkg.com https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://unpkg.com https://cdn.jsdelivr.net; "
            "font-src 'self' https://fonts.gstatic.com data:; "
            "img-src 'self' data: https: blob:; "
            "connect-src 'self' https:; "
            "frame-ancestors 'none';"
        )

        if "server" in response.headers:
            del response.headers["server"]

        return response
