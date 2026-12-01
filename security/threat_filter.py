# security/threat_filter.py
import re
from typing import Optional
from fastapi import Request

# SQL Injection
SQLI_PATTERN = re.compile(
    r"(union\s+all\s+select|union\s+select|select\s+.*\s+from|"
    r"insert\s+into|drop\s+table|delete\s+from|update\s+.*\s+set|"
    r"or\s+['\"].*['\"]\s*=|/\*|\*/|--\s|;\s*--)",
    re.IGNORECASE
)

# XSS
XSS_PATTERN = re.compile(
    r"(<script.*?>|javascript\s*:|vbscript\s*:|"
    r"onload\s*=|onerror\s*=|onclick\s*=|onmouseover\s*=|"
    r"alert\s*\(|eval\s*\(|document\.cookie|window\.location|"
    r"expression\s*\()",
    re.IGNORECASE
)

# Path Traversal / Local File Inclusion
PATH_TRAVERSAL_PATTERN = re.compile(
    r"(\.\./|\.\.\\|%2e%2e%2f|%2e%2e/|"
    r"/etc/passwd|/etc/shadow|/etc/hosts|"
    r"win\.ini|boot\.ini|web\.config)",
    re.IGNORECASE
)

# Command Injection
COMMAND_INJECTION_PATTERN = re.compile(
    r"(;\s*(rm|cat|ls|dir|ping|wget|curl|sh|bash|cmd|powershell|nc|netcat)\b|"
    r"\|\s*(rm|cat|ls|dir|ping|wget|curl|sh|bash|cmd|powershell)\b|"
    r"&&\s*(rm|cat|ls|dir|ping|wget|curl|sh|bash|cmd|powershell)\b|"
    r"`[^`]+`|\$\([^)]+\))",
    re.IGNORECASE
)

# Null-byte va boshqa xavfli belgilar
NULL_BYTE_PATTERN = re.compile(r"(%00|\x00)")


class ThreatFilter:
    """
    So‘rov parametrlari, path va headerlarni SQL Injection, XSS,
    Path Traversal, Command Injection kabi hujumlarga tekshiradi.
    """

    @staticmethod
    def is_safe(value: str) -> bool:
        """
        Stringda aniq tahdid bormi-yo‘qligini tekshiradi.
        Bo‘sh qiymat xavfsiz deb hisoblanadi.
        """
        if not value:
            return True

        value_str = str(value)

        if NULL_BYTE_PATTERN.search(value_str):
            return False
        if SQLI_PATTERN.search(value_str):
            return False
        if XSS_PATTERN.search(value_str):
            return False
        if PATH_TRAVERSAL_PATTERN.search(value_str):
            return False
        if COMMAND_INJECTION_PATTERN.search(value_str):
            return False

        return True

    @classmethod
    async def analyze_request(cls, request: Request) -> Optional[str]:
        """
        Request path, query parametrlari va ba’zi headerlarni tahlil qiladi.
        Tahdid topilsa uning turi qaytariladi, aks holda None.
        """
        # 1. URL Path
        path = request.url.path
        if not cls.is_safe(path):
            return "Path Traversal / Malicious URL Path"

        # 2. Query parametrlari
        for key, value in request.query_params.items():
            if not cls.is_safe(key):
                return f"Malicious query key: {key}"
            if not cls.is_safe(value):
                return f"Malicious query parameter: {key}"

        # 3. Referer header
        referer = request.headers.get("referer", "")
        if referer and not cls.is_safe(referer):
            return "Malicious referer header"

        # 4. User-Agent (faqat aniq xavfli patternlar, juda qattiq bo‘lmasin)
        user_agent = request.headers.get("user-agent", "")
        if user_agent:
            # User-Agent da SQL/Command injection kam uchraydi, lekin null-byte va path traversal tekshiramiz
            if NULL_BYTE_PATTERN.search(user_agent) or PATH_TRAVERSAL_PATTERN.search(user_agent):
                return "Malicious user-agent header"
            # Juda uzun UA shubhali
            if len(user_agent) > 512:
                return "Suspicious user-agent length"

        return None