from typing import Generator, Optional
from bs4 import BeautifulSoup

from scraper.config.loader import ConfigLoader
from scraper.core.browser_client import BrowserClient
from scraper.core.http_client import HttpClient
from scraper.core.models import Product
from scraper.core.parser import ProductParser
from scraper.utils.logger import get_logger

logger = get_logger(__name__)


class Scraper:
    """
    Main orchestrator. Auto-detects site config from URL, then scrapes
    either a single product page or a full listing with pagination.
    
    Uses two-stage fetching strategy:
    1. HTTP-first: requests + BeautifulSoup (fast, no JS rendering)
    2. Fallback: Browser rendering (Playwright) for JS-heavy pages
    """

    def __init__(self, sites_dir: Optional[str] = None) -> None:
        self._loader = ConfigLoader(sites_dir)
        self._sites_dir = sites_dir
        self._http_client = HttpClient(timeout=20)

    def _get_soup(self, url: str, config: dict) -> BeautifulSoup:
        """
        Get BeautifulSoup from URL using two-stage strategy:
        1. Try HTTP request first (fast)
        2. Fall back to browser if HTTP fails or parse quality is insufficient
        """
        return self._get_soup_with_fallback(url, config)

    def _get_soup_http(self, url: str, headers: dict | None = None) -> BeautifulSoup:
        """Fetch using HTTP (requests + BeautifulSoup)."""
        try:
            logger.info(f"HTTP request: {url}")
            soup = self._http_client.get_page(url, headers=headers)
            logger.info(f"HTTP success: {url}")
            return soup
        except Exception as exc:
            logger.warning(f"HTTP failed for {url}: {exc}")
            raise

    def _get_soup_browser(self, url: str, config: dict) -> BeautifulSoup:
        """Fallback: fetch using browser (Playwright)."""
        logger.info(f"Browser fallback for: {url}")
        browser = BrowserClient(headless=True, wait_time=10)
        listing_selector = config.get("listing", {}).get("product_links", [])
        wait_sel = listing_selector[0] if listing_selector else None
        try:
            soup = browser.get_page(url, wait_selector=wait_sel)
            logger.info(f"Browser success: {url}")
            return soup
        finally:
            browser.close()

    def _get_soup_with_fallback(self, url: str, config: dict) -> BeautifulSoup:
        """Try HTTP first, fall back to browser if needed."""
        try:
            soup = self._get_soup_http(url, headers=config.get("headers"))
            return soup
        except Exception as http_exc:
            logger.warning(f"HTTP request failed, falling back to browser: {http_exc}")
            return self._get_soup_browser(url, config)

    @staticmethod
    def _product_has_minimum_data(product: Product) -> bool:
        """Check if product has essential data (name + at least price or image)."""
        return bool(product.name and (product.price or product.image))

    @staticmethod
    def _listing_has_minimum_data(products: list[Product]) -> bool:
        """Check if at least one product in listing has minimum data."""
        return any(Scraper._product_has_minimum_data(p) for p in products)

    @staticmethod
    def _needs_detail_enrichment(product: Product) -> bool:
        return any(
            not value
            for value in (
                product.price,
                product.availability,
                product.brand,
                product.rating,
                product.description,
            )
        )

    @staticmethod
    def _merge_missing_fields(target: Product, source: Product) -> None:
        if not target.price and source.price:
            target.price = source.price
        if not target.availability and source.availability:
            target.availability = source.availability
        if not target.brand and source.brand:
            target.brand = source.brand
        if not target.rating and source.rating:
            target.rating = source.rating
        if not target.description and source.description:
            target.description = source.description
        if not target.image and source.image:
            target.image = source.image

    def scrape_product(self, url: str) -> Product:
        """Scrape a single product detail page."""
        site_name, config = self._loader.load_for_url(url)
        logger.info(f"Site detected: [bold]{site_name}[/bold] | Scraping product (browser)")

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

        logger.info(f"Site detected: [bold]{site_name}[/bold] | Scraping listing (browser)")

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
                        if product.url and self._needs_detail_enrichment(product):
                            try:
                                detail_soup = self._get_soup(product.url, config)
                                detail_product = parser.parse_product(detail_soup, product.url)
                                self._merge_missing_fields(product, detail_product)
                            except Exception as exc:
                                logger.warning(f"Detail enrichment failed for {product.url}: {exc}")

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

        soup = self._get_soup(url, config)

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

        soup = self._get_soup(url, config)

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

