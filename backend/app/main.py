from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from scraper.engine import Scraper
from scraper.exporters.json_exporter import JsonExporter
from .schemas import ScrapeRequest, ScrapeResponse

app = FastAPI(title="Product Scraper API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/scrape", response_model=ScrapeResponse)
def scrape(payload: ScrapeRequest) -> ScrapeResponse:
    try:
        scraper = Scraper(use_browser=payload.use_browser)
        products = list(
            scraper.scrape_auto_stream(
                str(payload.url),
                max_pages=payload.max_pages,
                max_products=payload.max_products,
                fast_mode=payload.fast_listing,
            )
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Scraping failed: {exc}") from exc

    if not products:
        return ScrapeResponse(
            success=False,
            total_products=0,
            site=None,
            saved_json_path=None,
            products=[],
            message="No products were scraped for this URL.",
        )

    site_name = products[0].site_name
    root_dir = Path(__file__).resolve().parents[2]
    output_dir = root_dir / "output"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = JsonExporter().export(products, output_dir / f"web_{timestamp}.json")

    serialized = [p.to_dict() for p in products]

    return ScrapeResponse(
        success=True,
        total_products=len(serialized),
        site=site_name,
        saved_json_path=str(json_path),
        products=serialized,
        message="Scrape completed successfully.",
    )
