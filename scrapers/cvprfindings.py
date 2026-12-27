"""CVPR Findings (2026 on), published on CVF Open Access beside CVPR.

  Listing page: https://openaccess.thecvf.com/CVPR{year}_findings?day=all
  Paper page: https://openaccess.thecvf.com/content/CVPR{year}F/html/...html

Both have the same layout as CVPR's own pages, so CVPRScraper parses them.
"""

import logging
from typing import List
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import BaseScraper
from .cvpr import CVPRScraper

logger = logging.getLogger(__name__)


class CVPRFindingsScraper(CVPRScraper):
    NAME = "CVPR Findings"

    def __init__(self):
        BaseScraper.__init__(self, 'cvprfindings')

    def get_paper_urls(self, year: int) -> List[str]:
        """Return the paper-page URLs of the year's Findings listing.

        Raises RuntimeError if the listing cannot be read or has no papers.
        """
        listing = f"{self.base_url}CVPR{year}_findings?day=all"
        response = self.session.get(listing)
        if not response:
            raise RuntimeError(f"Failed to fetch {listing}")
        soup = BeautifulSoup(response.content, 'html.parser')
        prefix = f"/content/CVPR{year}F/html/"
        urls = []
        for dt in soup.find_all('dt'):
            a = dt.find('a', href=True)
            if a and a['href'].startswith(prefix):
                url = urljoin(self.base_url, a['href'])
                if url not in urls:
                    urls.append(url)
        if not urls:
            raise RuntimeError(f"No papers found on {listing}")
        logger.info(f"Found {len(urls)} papers for CVPR Findings {year}")
        return urls
