from typing import Any, Optional

from pydantic import BaseModel, Field, HttpUrl


class ScrapeRequest(BaseModel):
    url: HttpUrl
    max_products: int = Field(default=50, ge=1, le=200)
    max_pages: Optional[int] = Field(default=None, ge=1, le=50)
    fast_listing: bool = True
    use_browser: bool = False


class ScrapeResponse(BaseModel):
    success: bool
    total_products: int
    site: Optional[str] = None
    saved_json_path: Optional[str] = None
    products: list[dict[str, Any]]
    message: str
