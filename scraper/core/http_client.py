import random
import time
from urllib.parse import urlparse, urljoin
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_5_1) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (X11; Linux x86_64; rv:124.0) Gecko/20100101 Firefox/124.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

REFERRERS = [
    "https://www.google.com/search",
    "https://www.bing.com/search",
    "https://duckduckgo.com/",
]


class RateLimiter:
    """Per-domain rate limiter to avoid hammering the same server."""

    def __init__(self) -> None:
        self._last: dict[str, float] = {}

    def wait(self, url: str, min_delay: float, max_delay: float) -> None:
        domain = urlparse(url).netloc
        elapsed = time.monotonic() - self._last.get(domain, 0.0)
        required = random.uniform(min_delay, max_delay)
        if elapsed < required:
            time.sleep(required - elapsed)
        self._last[domain] = time.monotonic()


class HTTPClient:
    def __init__(self, rate_limit_config: Optional[dict] = None, timeout: int = 30) -> None:
        cfg = rate_limit_config or {}
        self._min_delay = float(cfg.get("min_delay", 1.0))
        self._max_delay = float(cfg.get("max_delay", 3.0))
        self._timeout = timeout
        self._limiter = RateLimiter()
        self._session = self._build_session()
        self._last_url = None

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        retry = Retry(
            total=5,
            backoff_factor=1.5,
            status_forcelist={403, 429, 500, 502, 503, 504},
            allowed_methods={"GET"},
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def _get_headers(self, url: str) -> dict:
        """Build headers that look like a real browser."""
        headers = {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Cache-Control": "max-age=0",
        }

        # Add realistic referer (from search or previous page on same domain)
        if self._last_url:
            headers["Referer"] = self._last_url
        else:
            domain = urlparse(url).netloc
            if random.random() > 0.5:
                headers["Referer"] = random.choice(REFERRERS)
            else:
                headers["Referer"] = f"https://{domain}/"

        return headers

    def get(self, url: str, extra_headers: Optional[dict] = None) -> requests.Response:
        self._limiter.wait(url, self._min_delay, self._max_delay)
        headers = self._get_headers(url)
        if extra_headers:
            headers.update(extra_headers)

        response = self._session.get(url, headers=headers, timeout=self._timeout)
        self._last_url = url  # Track for referer
        response.raise_for_status()
        return response

    def close(self) -> None:
        self._session.close()

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        self.close()
