import sys
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import click
from rich.console import Console
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.table import Table

from scraper.config.loader import ConfigLoader
from scraper.engine import Scraper
from scraper.exporters.csv_exporter import CsvExporter
from scraper.exporters.json_exporter import JsonExporter
from scraper.utils.logger import set_log_level

console = Console()

DEFAULT_MODE = "auto"
DEFAULT_FORMAT = "json"
DEFAULT_OUTPUT_DIR = "output"
DEFAULT_MAX_PAGES: Optional[int] = None
DEFAULT_MAX_PRODUCTS = 50
DEFAULT_USE_BROWSER = False
DEFAULT_FAST_LISTING = True


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _print_preview(products, max_rows: int = 5) -> None:
    table = Table(
        title=f"Preview — {len(products)} product(s) scraped",
        show_lines=True,
        header_style="bold cyan",
    )
    table.add_column("#", style="dim", width=3)
    table.add_column("Name", max_width=38, overflow="fold")
    table.add_column("Price", style="green", width=12)
    table.add_column("Brand", width=14)
    table.add_column("Rating", width=8)
    table.add_column("Available", width=12)

    for i, p in enumerate(products[:max_rows], 1):
        table.add_row(
            str(i),
            p.name or "[dim]—[/dim]",
            p.price or "[dim]—[/dim]",
            p.brand or "[dim]—[/dim]",
            p.rating or "[dim]—[/dim]",
            p.availability or "[dim]—[/dim]",
        )
    if len(products) > max_rows:
        table.add_row("…", f"[dim]+{len(products) - max_rows} more[/dim]", "", "", "", "")

    console.print(table)


def _print_http_error(exc: Exception) -> None:
    msg = str(exc)
    hint = ""
    if "403" in msg or "401" in msg:
        hint = "\n[dim]Hint: The site is blocking automated requests. Retry in a few minutes.[/dim]"
    elif "404" in msg:
        hint = "\n[dim]Hint: Page not found or blocked by the site.[/dim]"
    elif "429" in msg:
        hint = "\n[dim]Hint: Rate limited. Wait a few minutes before trying again.[/dim]"
    elif "503" in msg:
        hint = "\n[dim]Hint: Temporary server block/overload. Retry in a few minutes.[/dim]"
    elif "timeout" in msg.lower():
        hint = "\n[dim]Hint: Request timed out. Try again or check the URL is accessible.[/dim]"
    console.print(f"[red]Scraping failed:[/red] {exc}{hint}")


def _prompt_url() -> str:
    while True:
        user_input = console.input("[bold cyan]URL:[/bold cyan] ").strip()
        if not user_input:
            console.print("[yellow]Please enter a URL.[/yellow]")
            continue

        parsed = urlparse(user_input)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            return user_input

        console.print("[yellow]Invalid URL. Please enter a full URL like https://example.com[/yellow]")


def _print_status(success: bool, scraped_count: int, exported_files: Optional[list[str]] = None) -> None:
    status_text = "[bold green]SUCCESS[/bold green]" if success else "[bold red]FAILED[/bold red]"
    files = exported_files or []
    files_text = "\n".join(f"  [dim]-[/dim] {p}" for p in files)
    details = f"[dim]Products scraped:[/dim] {scraped_count}"
    if files_text:
        details += f"\n[dim]Exported files:[/dim]\n{files_text}"

    console.print(
        Panel(
            f"[bold]Run Status:[/bold] {status_text}\n{details}",
            border_style="green" if success else "red",
        )
    )


@click.group()
@click.version_option(version="1.0.0", prog_name="product-scraper")
@click.option("--verbose", "-v", is_flag=True, help="Enable debug logging.")
def app(verbose: bool) -> None:
    """Product Scraper — extract product data from any e-commerce website."""
    if verbose:
        set_log_level("DEBUG")


# ---------------------------------------------------------------------------
# scrape command
# ---------------------------------------------------------------------------

@app.command()
def scrape(
    filename: Optional[str] = None,
) -> None:
    """Scrape product data from URL and export to file."""

    _run_scrape_flow(filename)


def _run_scrape_flow(filename: Optional[str] = None) -> None:
    """Run the interactive scrape flow (URL prompt, fixed defaults)."""

    url = _prompt_url()
    mode = DEFAULT_MODE
    fmt = DEFAULT_FORMAT
    output_dir = DEFAULT_OUTPUT_DIR
    max_pages = DEFAULT_MAX_PAGES
    max_products = DEFAULT_MAX_PRODUCTS
    use_browser = DEFAULT_USE_BROWSER
    fast_listing = DEFAULT_FAST_LISTING

    parsed = urlparse(url)
    target = parsed.netloc or "unknown"

    # Keep default output clean by suppressing scraper logs unless verbose mode is used.
    logging.getLogger("scraper").setLevel(logging.ERROR)
    logging.getLogger("scraper.engine").setLevel(logging.ERROR)

    products = []
    scraper = Scraper(use_browser=use_browser)

    try:
        if mode == "listing":
            for product in scraper.scrape_listing(url, max_pages, max_products=max_products, fast_mode=fast_listing):
                products.append(product)
                index = len(products)
                name = product.name or "(no name)"
                console.print(f"{index} : {name} : SCRAPED")

        elif mode == "product":
            p = scraper.scrape_product(url)
            if p.is_valid():
                products.append(p)
                name = p.name or "(no name)"
                console.print(f"1 : {name} : SCRAPED")

        else:  # auto — fetches the page ONCE, decides listing vs product internally
            for product in scraper.scrape_auto_stream(
                url,
                max_pages=max_pages,
                max_products=max_products,
                fast_mode=fast_listing,
            ):
                products.append(product)
                i = len(products)
                name = product.name or "(no name)"
                console.print(f"{i} : {name} : SCRAPED")

    except Exception as exc:
        _print_http_error(exc)
        sys.exit(1)

    if not products:
        console.print("No products scraped.")
        sys.exit(0)

    # ---- export ----
    base = filename or _timestamp()
    out_dir = Path(output_dir)
    written: list[str] = []

    if fmt in ("json", "both"):
        path = JsonExporter().export(products, out_dir / f"{base}.json")
        written.append(str(path))

    if fmt in ("csv", "both"):
        path = CsvExporter().export(products, out_dir / f"{base}.csv")
        written.append(str(path))


# ---------------------------------------------------------------------------
# list-sites command
# ---------------------------------------------------------------------------

@app.command("list-sites")
def list_sites() -> None:
    """List all available site configuration files."""
    import json as _json

    loader = ConfigLoader()
    table = Table(title="Available Site Configs", header_style="bold cyan", show_lines=True)
    table.add_column("Name", style="bold")
    table.add_column("Domains")
    table.add_column("Min Delay")
    table.add_column("Max Pages")

    for name in loader.list_available():
        try:
            cfg = loader.load(name)
            domains = ", ".join(cfg.get("domains", [])) or "[dim](fallback for any site)[/dim]"
            min_d = str(cfg.get("rate_limit", {}).get("min_delay", "—")) + "s"
            max_p = str(cfg.get("listing", {}).get("pagination", {}).get("max_pages", "—"))
            table.add_row(name, domains, min_d, max_p)
        except Exception as exc:
            table.add_row(name, f"[red]Error: {exc}[/red]", "", "")

    console.print(table)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        _run_scrape_flow()
    else:
        app()
