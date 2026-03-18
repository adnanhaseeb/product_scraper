import json
from datetime import datetime, timezone
from pathlib import Path

from scraper.core.models import Product


class JsonExporter:
    def export(self, products: list[Product], filepath: Path) -> Path:
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        payload = {
            "metadata": {
                "exported_at": datetime.now(timezone.utc).isoformat(),
                "total_products": len(products),
                "site": products[0].site_name if products else None,
                "source_url": products[0].url if products else None,
            },
            "products": [p.to_dict() for p in products],
        }

        with filepath.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

        return filepath
