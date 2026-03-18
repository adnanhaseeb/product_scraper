from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Optional


@dataclass
class Product:
    name:         Optional[str] = None
    price:        Optional[str] = None
    image:        Optional[str] = None
    description:  Optional[str] = None
    rating:       Optional[str] = None
    rating_count: Optional[str] = None
    bought_in_past_month: Optional[str] = None
    delivery:     Optional[str] = None
    ships_to:     Optional[str] = None
    availability: Optional[str] = None
    brand:        Optional[str] = None
    asin:         Optional[str] = None
    sku:          Optional[str] = None
    url:          Optional[str] = None
    site_name:    Optional[str] = None
    scraped_at:   str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict:
        return asdict(self)

    def is_valid(self) -> bool:
        return bool(self.name or self.sku)
