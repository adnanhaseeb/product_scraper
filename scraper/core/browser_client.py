import time
from typing import Optional
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright


class BrowserClient:
    """Playwright-based browser client for JavaScript-heavy sites."""

    def __init__(self, headless: bool = True, wait_time: int = 10) -> None:
        self._headless = headless
        self._wait_time = wait_time
        self._playwright = None
        self._browser = None
        self._context = None

    def _init_browser(self) -> None:
        if self._browser is None:
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(headless=self._headless)
            self._context = self._browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            )

    def get_page(self, url: str, wait_selector: Optional[str] = None) -> BeautifulSoup:
        """Load a page with JavaScript rendering."""
        self._init_browser()

        page = self._context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)

            # Wait for specific selector if provided
            if wait_selector:
                try:
                    page.wait_for_selector(wait_selector, timeout=10000)
                except Exception:
                    pass  # Selector didn't appear, proceed anyway

            time.sleep(1)  # Give JS time to render
            html = page.content()
            soup = BeautifulSoup(html, "lxml")
            return soup
        finally:
            page.close()

    def close(self) -> None:
        if self._context:
            self._context.close()
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()
        self._context = None
        self._browser = None
        self._playwright = None

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        self.close()
