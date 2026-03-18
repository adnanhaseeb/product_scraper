import json
from pathlib import Path
from urllib.parse import urlparse
from typing import Optional

SITES_DIR = Path(__file__).resolve().parent.parent.parent / "sites"


class ConfigLoader:
    def __init__(self, sites_dir: Optional[Path] = None) -> None:
        self._dir = sites_dir or SITES_DIR

    def load(self, site_name: str) -> dict:
        path = self._dir / f"{site_name}.json"
        if not path.exists():
            raise FileNotFoundError(f"No config for site '{site_name}' at {path}")
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def detect_site(self, url: str) -> str:
        hostname = urlparse(url).hostname or ""
        for cfg_file in sorted(self._dir.glob("*.json")):
            if cfg_file.stem == "generic":
                continue
            try:
                cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
                for domain in cfg.get("domains", []):
                    if domain in hostname:
                        return cfg_file.stem
            except Exception:
                continue
        return "generic"

    def load_for_url(self, url: str) -> tuple[str, dict]:
        site = self.detect_site(url)
        return site, self.load(site)

    def list_available(self) -> list[str]:
        return [p.stem for p in sorted(self._dir.glob("*.json"))]
