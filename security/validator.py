# security/input_validator.py
import re
import ipaddress
import urllib.parse
from typing import Optional

# URL formatini tekshirish (TLD uzunligi biroz kengaytirildi)
URL_REGEX = re.compile(
    r'^https?://'  # http:// yoki https://
    r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+(?:[A-Z]{2,}|xn--[A-Z0-9]+)|'  # domain
    r'localhost|'  # localhost
    r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # IPv4
    r'(?::\d+)?'  # optional port
    r'(?:/?|[/?]\S+)$',
    re.IGNORECASE
)

# SSRF himoyasi uchun private tarmoqlar
PRIVATE_NETWORKS = [
    ipaddress.ip_network('127.0.0.0/8'),
    ipaddress.ip_network('10.0.0.0/8'),
    ipaddress.ip_network('172.16.0.0/12'),
    ipaddress.ip_network('192.168.0.0/16'),
    ipaddress.ip_network('169.254.0.0/16'),   # Link-local
    ipaddress.ip_network('0.0.0.0/8'),
    ipaddress.ip_network('::1/128'),
    ipaddress.ip_network('fe80::/10'),
    ipaddress.ip_network('fc00::/7'),
]


class InputValidator:
    """
    Inputlarni tozalash va SSRF kabi hujumlardan himoya qilish.
    """

    @staticmethod
    def sanitize_string(value: str) -> str:
        """
        Stringni tozalaydi: control characterlar va oddiy HTML teglarni olib tashlaydi.
        """
        if not value or not isinstance(value, str):
            return ""
        # Control characterlarni olib tashlash (tab, \n, \r qoldiriladi)
        cleaned = "".join(ch for ch in value if ord(ch) >= 32 or ch in "\r\n\t")
        # Oddiy HTML/script teglarini olib tashlash
        cleaned = re.sub(r'<[^>]*>', '', cleaned)
        return cleaned.strip()

    @staticmethod
    def is_valid_url(url: str) -> bool:
        """URL formatini tekshiradi."""
        if not url or not isinstance(url, str) or len(url) > 2048:
            return False
        return bool(URL_REGEX.match(url.strip()))

    @staticmethod
    def is_safe_for_crawler(url: str) -> bool:
        """
        URL ni crawler uchun xavfsiz deb hisoblaydi (SSRF + .onion bloklash).
        """
        if not InputValidator.is_valid_url(url):
            return False

        try:
            parsed = urllib.parse.urlparse(url.strip())
            hostname = parsed.hostname
            if not hostname:
                return False

            hostname_lower = hostname.lower()

            # Tor / Darknet
            if hostname_lower.endswith('.onion') or '.onion.' in hostname_lower:
                return False

            # IP manzil bo‘lsa — private tarmoqqa tushadimi?
            try:
                ip = ipaddress.ip_address(hostname)
                for network in PRIVATE_NETWORKS:
                    if ip in network:
                        return False
            except ValueError:
                # Domain nomi — localhost va o‘xshashlarini bloklash
                if hostname_lower in {'localhost', '127.0.0.1', '0.0.0.0', '::1'}:
                    return False

            return True
        except Exception:
            return False

    @staticmethod
    def validate_search_query(query: Optional[str], max_length: int = 150) -> Optional[str]:
        """
        Qidiruv so‘rovini tozalaydi va tekshiradi.
        Returns:
            Tozalangan so‘rov yoki None (bo‘sh / yaroqsiz bo‘lsa).
        """
        if not query or not isinstance(query, str):
            return None

        sanitized = InputValidator.sanitize_string(query)
        if not sanitized:
            return None

        # Juda uzun bo‘lmasin
        sanitized = sanitized[:max_length]

        # Juda ko‘p maxsus belgilar bo‘lsa rad etish (ixtiyoriy himoya)
        special = sum(1 for c in sanitized if not (c.isalnum() or c in " -_.,'\"?!%"))
        if special > len(sanitized) * 0.45:
            return None

        return sanitized

    @staticmethod
    def validate_email(email: str) -> bool:
        """Email formatini tekshiradi."""
        if not email or not isinstance(email, str):
            return False
        email_regex = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
        return bool(email_regex.match(email.strip()))

    @staticmethod
    def validate_username(username: str) -> bool:
        """Username: 3–50 belgi, faqat harf, raqam, pastki chiziq."""
        if not username or not isinstance(username, str):
            return False
        return bool(re.match(r'^[a-zA-Z0-9_]{3,50}$', username))

    @staticmethod
    def validate_password_strength(password: str) -> bool:
        """
        Parol kuchi:
        - kamida 6 belgi
        - kamida bitta harf va bitta raqam
        """
        if not password or not isinstance(password, str) or len(password) < 6:
            return False
        has_letter = any(c.isalpha() for c in password)
        has_digit = any(c.isdigit() for c in password)
        return has_letter and has_digit