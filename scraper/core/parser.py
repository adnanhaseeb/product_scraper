import re
from typing import Optional
from bs4 import BeautifulSoup, Tag

from scraper.core.models import Product
from scraper.utils.helpers import clean_text, clean_price, extract_attribute, normalize_url


class ProductParser:
    def __init__(self, config: dict) -> None:
        self._cfg = config

    def _first_tag(self, soup: BeautifulSoup | Tag, selectors: list[str]) -> Optional[Tag]:
        for selector in selectors:
            try:
                el = soup.select_one(selector)
                if el:
                    return el
            except Exception:
                continue
        return None

    def _text(self, soup: BeautifulSoup | Tag, selectors: list[str]) -> Optional[str]:
        tag = self._first_tag(soup, selectors)
        return clean_text(tag.get_text()) if tag else None

    def _attr(self, soup: BeautifulSoup | Tag, selectors: list[str], attr: str) -> Optional[str]:
        tag = self._first_tag(soup, selectors)
        return extract_attribute(tag, attr) if tag else None

    def parse_product(self, soup: BeautifulSoup, url: str) -> Product:
        cfg = self._cfg.get("product", {})
        img_attr = cfg.get("image_attribute", "src")
        raw_sku = self._text(soup, cfg.get("sku", []))

        # Normalize ASIN/SKU from common product-page patterns.
        sku_value = raw_sku
        if raw_sku:
            m = re.search(r"([A-Z0-9]{10})", raw_sku)
            if m:
                sku_value = m.group(1)

        if not sku_value:
            m = re.search(r"/dp/([A-Z0-9]{10})", url)
            if m:
                sku_value = m.group(1)

        return Product(
            url=url,
            name=self._text(soup, cfg.get("name", [])),
            price=clean_price(self._text(soup, cfg.get("price", []))),
            image=self._attr(soup, cfg.get("image", []), img_attr),
            description=self._text(soup, cfg.get("description", [])),
            rating=self._text(soup, cfg.get("rating", [])),
            availability=self._text(soup, cfg.get("availability", [])),
            brand=self._text(soup, cfg.get("brand", [])),
            sku=sku_value,
            asin=sku_value,
        )

    def parse_listing(
        self, soup: BeautifulSoup, base_url: str
    ) -> tuple[list[str], Optional[str]]:
        """Return (product_urls, next_page_url_or_None)."""
        listing_cfg = self._cfg.get("listing", {})
        link_selectors: list[str] = listing_cfg.get("product_links", [])
        next_sel: Optional[str] = listing_cfg.get("pagination", {}).get("next_page_selector")

        urls: list[str] = []
        for sel in link_selectors:
            tags = soup.select(sel)
            for tag in tags:
                href = tag.get("href")
                if href:
                    urls.append(normalize_url(str(href), base_url))
            if urls:
                break

        next_url: Optional[str] = None
        if next_sel:
            tag = soup.select_one(next_sel)
            if tag:
                href = tag.get("href")
                if href and str(href) not in ("#", ""):
                    next_url = normalize_url(str(href), base_url)

        return urls, next_url

    def parse_listing_cards(self, soup: BeautifulSoup, base_url: str) -> list[Product]:
        """Parse product data directly from listing cards when selectors are configured."""
        listing_cfg = self._cfg.get("listing", {})
        container_selectors: list[str] = listing_cfg.get("card_container_selectors", [])
        fields_cfg: dict = listing_cfg.get("card_fields", {})

        if not container_selectors:
            return []

        cards: list[Tag] = []
        for selector in container_selectors:
            tags = soup.select(selector)
            if tags:
                cards = tags
                break

        if not cards:
            return []

        url_selectors: list[str] = fields_cfg.get("url", [])
        name_selectors: list[str] = fields_cfg.get("name", [])
        price_selectors: list[str] = fields_cfg.get("price", [])
        image_selectors: list[str] = fields_cfg.get("image", [])
        rating_selectors: list[str] = fields_cfg.get("rating", [])
        availability_selectors: list[str] = fields_cfg.get("availability", [])
        brand_selectors: list[str] = fields_cfg.get("brand", [])
        rating_count_selectors: list[str] = fields_cfg.get("rating_count", [])
        bought_selectors: list[str] = fields_cfg.get("bought_in_past_month", [])
        delivery_selectors: list[str] = fields_cfg.get("delivery", [])
        ships_to_selectors: list[str] = fields_cfg.get("ships_to", [])
        asin_selectors: list[str] = fields_cfg.get("asin", [])
        img_attr: str = fields_cfg.get("image_attribute", "src")

        products: list[Product] = []
        seen_urls: set[str] = set()

        for card in cards:
            href = self._attr(card, url_selectors, "href") if url_selectors else None
            if not href:
                fallback_link = card.select_one("a[href]")
                href = str(fallback_link.get("href")) if fallback_link else None

            normalized_url = normalize_url(href, base_url) if href else base_url

            # Extract ASIN from data-asin attribute
            asin = None
            if asin_selectors:
                # Check if selector starts with @ for attribute extraction
                if asin_selectors[0].startswith("@"):
                    attr_name = asin_selectors[0][1:]  # Remove @ prefix
                    asin = card.get(attr_name)
                    if asin:
                        asin = clean_text(str(asin))

            # Fallback ASIN extraction from URL when attribute is missing.
            if not asin and href:
                m = re.search(r"/dp/([A-Z0-9]{10})", href)
                if m:
                    asin = m.group(1)

            rating = self._text(card, rating_selectors)
            if not rating:
                rating_numeric = card.select_one("div[data-cy='reviews-block'] span.a-size-small.a-color-base")
                rating = clean_text(rating_numeric.get_text()) if rating_numeric else None

            rating_count = self._text(card, rating_count_selectors)
            if not rating_count:
                ratings_link = card.select_one("a[aria-label*='ratings']")
                rating_count = clean_text(ratings_link.get("aria-label")) if ratings_link else None

            bought_in_past_month = self._text(card, bought_selectors)
            if not bought_in_past_month:
                bought_tag = card.select_one("span:-soup-contains('bought in past month')")
                bought_in_past_month = clean_text(bought_tag.get_text()) if bought_tag else None

            delivery = self._text(card, delivery_selectors)
            if not delivery:
                delivery_tag = card.select_one("div.udm-primary-delivery-message")
                delivery = clean_text(delivery_tag.get_text()) if delivery_tag else None

            ships_to = self._text(card, ships_to_selectors)
            if not ships_to:
                ships_tag = card.select_one("span:-soup-contains('Ships to')")
                ships_to = clean_text(ships_tag.get_text()) if ships_tag else None

            product = Product(
                url=normalized_url,
                name=self._text(card, name_selectors),
                price=clean_price(self._text(card, price_selectors)),
                image=self._attr(card, image_selectors, img_attr),
                rating=rating,
                availability=self._text(card, availability_selectors),
                brand=self._text(card, brand_selectors),
                rating_count=rating_count,
                bought_in_past_month=bought_in_past_month,
                delivery=delivery,
                ships_to=ships_to,
                asin=asin,
            )

            if product.is_valid() and product.url not in seen_urls:
                products.append(product)
                seen_urls.add(product.url or "")

        return products
