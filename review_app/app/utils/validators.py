from __future__ import annotations

import re
from urllib.parse import urlparse


_MAPS_HINT_RE = re.compile(r"(?:/maps|/place|/search|/local|/review|/writeareview|/biz/)", re.IGNORECASE)


def validate_business_name(name: str) -> str:
    if name is None:
        raise ValueError("Business name is required.")
    cleaned = " ".join(name.split()).strip()
    if len(cleaned) < 2:
        raise ValueError("Business name is too short.")
    if len(cleaned) > 120:
        raise ValueError("Business name is too long.")
    return cleaned


def is_valid_google_business_url(url: str) -> bool:
    if not url:
        return True
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    if not (
        host.endswith("google.com")
        or host.endswith("google.co.in")
        or host.endswith("google.co.uk")
        or host.endswith("google.ca")
        or host.endswith("goo.gl")
        or host.endswith("maps.app.goo.gl")
    ):
        return False
    path = parsed.path or ""
    if host.endswith("goo.gl") or host.endswith("maps.app.goo.gl"):
        return True
    return bool(_MAPS_HINT_RE.search(path) or "maps" in (parsed.netloc + path))


def validate_rating(rating: int) -> int:
    if rating not in {1, 2, 3, 4, 5}:
        raise ValueError("Please select a star rating.")
    return rating


def validate_language(lang: str) -> str:
    if lang not in {"en", "hi", "hinglish"}:
        raise ValueError("Invalid language selection.")
    return lang
