import re
from urllib.parse import urljoin
from bs4 import Tag
from typing import Optional


def normalize_url(href: str, base_url: str) -> str:
    if not href:
        return base_url
    return urljoin(base_url, href.strip())


def clean_text(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    cleaned = re.sub(r"\s+", " ", text).strip()
    return cleaned or None


def clean_price(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    match = re.search(r"[\$\€\£\¥\₹]?\s*[\d,]+\.?\d*", text)
    return match.group(0).replace(" ", "") if match else clean_text(text)


def extract_attribute(tag: Optional[Tag], attr: str) -> Optional[str]:
    if tag is None:
        return None
    val = tag.get(attr)
    if val:
        return val.strip() if isinstance(val, str) else str(val[0]).strip()
    # Fallback chain for image-like attributes
    if attr in ("src", "data-old-hires", "data-src"):
        for fallback in ("data-old-hires", "data-src", "data-lazy-src", "src", "content"):
            val = tag.get(fallback)
            if val:
                return val.strip() if isinstance(val, str) else str(val[0]).strip()
    return None
