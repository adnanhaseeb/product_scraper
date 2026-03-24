import requests
from bs4 import BeautifulSoup
from scraper.utils.logger import get_logger

logger = get_logger(__name__)


class HttpClient:
    """
    HTTP-based scraper using requests + BeautifulSoup.
    Fast and simple for static pages without JavaScript rendering.
    """

    def __init__(self, timeout: int = 20):
        self.session = requests.Session()
        self.timeout = timeout

    def get_page(self, url: str, headers: dict | None = None) -> BeautifulSoup:
        """
        Fetch page content and return BeautifulSoup object.
        
        Args:
            url: URL to fetch
            headers: Optional custom headers
            
        Returns:
            BeautifulSoup parsed HTML
            
        Raises:
            requests.RequestException: If the HTTP request fails
        """
        default_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        if headers:
            default_headers.update(headers)

        response = self.session.get(url, headers=default_headers, timeout=self.timeout)
        response.raise_for_status()
        return BeautifulSoup(response.text, "html.parser")

    def close(self) -> None:
        """Clean up session resources."""
        self.session.close()
