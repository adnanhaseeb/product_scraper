from typing import Generator, Optional
from bs4 import BeautifulSoup

from scraper.config.loader import ConfigLoader
from scraper.core.http_client import HTTPClient
from scraper.core.browser_client import BrowserClient
from scraper.core.models import Product
from scraper.core.parser import ProductParser
from scraper.utils.logger import get_logger

logger = get_logger(__name__)


class Scraper:
    """
    Main orchestrator. Auto-detects site config from URL, then scrapes
    either a single product page or a full listing with pagination.
    Supports both HTTP and Selenium browser modes.
    """

    def __init__(self, sites_dir: Optional[str] = None, use_browser: bool = False) -> None:
        self._loader = ConfigLoader(sites_dir)
        self._sites_dir = sites_dir
        self._use_browser = use_browser

    def _get_soup(self, url: str, config: dict) -> BeautifulSoup:
        """Get BeautifulSoup from URL using HTTP or browser."""
        if self._use_browser:
            browser = BrowserClient(headless=True, wait_time=10)
            listing_selector = config.get("listing", {}).get("product_links", [])
            wait_sel = listing_selector[0] if listing_selector else None
            soup = browser.get_page(url, wait_selector=wait_sel)
            browser.close()
            return soup
        else:
            client = HTTPClient(rate_limit_config=config.get("rate_limit", {}))
            response = client.get(url, extra_headers=config.get("headers", {}))
            client.close()
            return BeautifulSoup(response.text, "lxml")

    def scrape_product(self, url: str) -> Product:
        """Scrape a single product detail page."""
        site_name, config = self._loader.load_for_url(url)
        mode = "browser" if self._use_browser else "http"
        logger.info(f"Site detected: [bold]{site_name}[/bold] | Scraping product ({mode})")

        soup = self._get_soup(url, config)
        parser = ProductParser(config)
        product = parser.parse_product(soup, url)
        product.site_name = site_name
        return product

    def scrape_listing(
        self,
        url: str,
        max_pages: Optional[int] = None,
        max_products: Optional[int] = None,
        fast_mode: bool = False,
        _first_page_soup: Optional[BeautifulSoup] = None,
    ) -> Generator[Product, None, None]:
        """
        Scrape a category/search page and follow pagination.
        Yields Product objects one at a time.

        _first_page_soup: optional pre-fetched BeautifulSoup for page 1.
        """
        site_name, config = self._loader.load_for_url(url)
        listing_cfg = config.get("listing", {})
        max_p = max_pages or listing_cfg.get("pagination", {}).get("max_pages", 10)
        parser = ProductParser(config)

        mode = "browser" if self._use_browser else "http"
        logger.info(f"Site detected: [bold]{site_name}[/bold] | Scraping listing ({mode})")

        current_url: Optional[str] = url
        page = 1
        yielded = 0

        while current_url and page <= max_p:
            logger.info(f"Fetching listing page {page}")
            # Reuse pre-fetched soup on the first iteration if provided
            try:
                if page == 1 and _first_page_soup is not None:
                    soup = _first_page_soup
                else:
                    soup = self._get_soup(current_url, config)
            except Exception as exc:
                logger.warning(
                    f"Stopping listing scrape at page {page} due to fetch error: {exc}"
                )
                break

            product_urls, next_url = parser.parse_listing(soup, current_url)

            if fast_mode:
                listing_products = parser.parse_listing_cards(soup, current_url)
                if listing_products:
                    for product in listing_products:
                        product.site_name = site_name
                        yield product
                        yielded += 1
                        if max_products is not None and yielded >= max_products:
                            return

                    current_url = next_url
                    page += 1
                    continue

            for product_url in product_urls:
                try:
                    prod_soup = self._get_soup(product_url, config)
                    product = parser.parse_product(prod_soup, product_url)
                    product.site_name = site_name
                    if product.is_valid():
                        yield product
                        yielded += 1
                        if max_products is not None and yielded >= max_products:
                            return
                except Exception as exc:
                    logger.warning(f"Skipping {product_url}: {exc}")

            current_url = next_url
            page += 1

    def scrape(
        self,
        url: str,
        mode: str = "auto",
        max_pages: Optional[int] = None,
        max_products: Optional[int] = None,
        fast_mode: bool = False,
    ) -> list[Product]:
        """
        Scrape URL in the given mode.
        mode: 'auto' | 'product' | 'listing'
        """
        if mode == "product":
            return [self.scrape_product(url)]

        if mode == "listing":
            return list(self.scrape_listing(url, max_pages, max_products=max_products, fast_mode=fast_mode))

        # auto: fetch page ONCE, decide listing vs. product from that single response.
        site_name, config = self._loader.load_for_url(url)
        parser = ProductParser(config)

        logger.info(f"Site detected: [bold]{site_name}[/bold] | Auto-detecting page type")

        try:
            soup = self._get_soup(url, config)
        except Exception as exc:
            if not self._use_browser:
                logger.info(
                    "Initial HTTP fetch failed during auto-detect. Retrying with browser rendering."
                )
                try:
                    browser_scraper = Scraper(sites_dir=self._sites_dir, use_browser=True)
                    return browser_scraper.scrape(
                        url,
                        mode="auto",
                        max_pages=max_pages,
                        max_products=max_products,
                        fast_mode=fast_mode,
                    )
                except Exception as browser_exc:
                    logger.warning(f"Browser retry after auto-detect fetch failure failed: {browser_exc}")
                    return []
            raise exc

        product_urls, _ = parser.parse_listing(soup, url)

        if product_urls:
            # It's a listing page — pass the cached soup to avoid re-fetching page 1
            return list(
                self.scrape_listing(
                    url,
                    max_pages,
                    max_products=max_products,
                    fast_mode=fast_mode,
                    _first_page_soup=soup,
                )
            )

        # It's a product page — parse directly from the soup already in hand
        product = parser.parse_product(soup, url)
        product.site_name = site_name
        if product.is_valid():
            return [product]

        # In auto mode, do one browser retry when HTTP returns no usable data.
        if not self._use_browser:
            logger.info("No valid product data in HTTP mode. Retrying with browser rendering.")
            try:
                browser_scraper = Scraper(sites_dir=self._sites_dir, use_browser=True)
                return browser_scraper.scrape(
                    url,
                    mode="auto",
                    max_pages=max_pages,
                    max_products=max_products,
                    fast_mode=fast_mode,
                )
            except Exception as exc:
                logger.warning(f"Browser retry failed: {exc}")

        return []

    def scrape_auto_stream(
        self,
        url: str,
        max_pages: Optional[int] = None,
        max_products: Optional[int] = None,
        fast_mode: bool = False,
    ) -> Generator[Product, None, None]:
        """Stream products in auto mode so callers can show live progress."""
        site_name, config = self._loader.load_for_url(url)
        parser = ProductParser(config)

        logger.info(f"Site detected: [bold]{site_name}[/bold] | Auto-detecting page type")

        try:
            soup = self._get_soup(url, config)
        except Exception as exc:
            if not self._use_browser:
                logger.info(
                    "Initial HTTP fetch failed during auto-detect. Retrying with browser rendering."
                )
                browser_scraper = Scraper(sites_dir=self._sites_dir, use_browser=True)
                yield from browser_scraper.scrape_auto_stream(
                    url,
                    max_pages=max_pages,
                    max_products=max_products,
                    fast_mode=fast_mode,
                )
                return
            raise exc

        product_urls, _ = parser.parse_listing(soup, url)

        if product_urls:
            yield from self.scrape_listing(
                url,
                max_pages=max_pages,
                max_products=max_products,
                fast_mode=fast_mode,
                _first_page_soup=soup,
            )
            return

        product = parser.parse_product(soup, url)
        product.site_name = site_name
        if product.is_valid():
            yield product
            return

        if not self._use_browser:
            logger.info("No valid product data in HTTP mode. Retrying with browser rendering.")
            browser_scraper = Scraper(sites_dir=self._sites_dir, use_browser=True)
            yield from browser_scraper.scrape_auto_stream(
                url,
                max_pages=max_pages,
                max_products=max_products,
                fast_mode=fast_mode,
            )

