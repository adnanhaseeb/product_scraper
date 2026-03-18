import csv
from dataclasses import fields
from pathlib import Path

from scraper.core.models import Product

FIELD_ORDER = [
    "name", "price", "brand", "sku", "availability",
    "rating", "description", "image", "url", "site_name", "scraped_at",
]


class CsvExporter:
    def export(self, products: list[Product], filepath: Path) -> Path:
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        all_fields = {f.name for f in fields(Product)}
        header = FIELD_ORDER + sorted(all_fields - set(FIELD_ORDER))

        # utf-8-sig adds BOM so Excel auto-detects UTF-8 encoding
        with filepath.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
            writer.writeheader()
            for product in products:
                writer.writerow(product.to_dict())

        return filepath
