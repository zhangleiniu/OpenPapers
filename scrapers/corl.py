"""CoRL (Conference on Robot Learning) scraper implementation.

All CoRL proceedings (2017+) are published on proceedings.mlr.press, with
the same structure as the UAI/ICML volumes:

  Volume page: https://proceedings.mlr.press/v270/
    <div class="paper"> ... <p class="links"><a href="...html">abs</a> ...

  Abstract page: https://proceedings.mlr.press/v270/{slug}.html
    <h1>Title</h1>, <span class="authors">, <div id="abstract">,
    "Download PDF" link, and PMLR's own BibTeX in <code id="bibtex">.

Each paper requires exactly one HTTP request in parse_paper.
"""

import re
import logging
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from typing import List, Dict, Optional

from .base import BaseScraper
from .openreview import OpenReviewClient, SITE_BASE
from utils import parse_bibtex_fields

logger = logging.getLogger(__name__)

_VOLUME_HREF_RE = re.compile(r'^v(\d+)/?$')


class CoRLScraper(BaseScraper):
    """CoRL conference scraper (PMLR)."""

    NAME = "CoRL"
    BASE_URL = "https://proceedings.mlr.press/"
    REQUEST_DELAY = 0.15
    TIMEOUT = 45

    def __init__(self):
        super().__init__('corl')
        self._openreview = OpenReviewClient(self.session)
        self._openreview_papers: Dict[str, Dict] = {}
        # Verified against the PMLR index (2026-10); later years are
        # discovered from the index page.
        self._volume_cache: Dict[int, str] = {
            2017: 'v78',
            2018: 'v87',
            2019: 'v100',
            2020: 'v155',
            2021: 'v164',
            2022: 'v205',
            2023: 'v229',
            2024: 'v270',
            2025: 'v305',
        }

        # CoRL 2026 accepted papers were released on the official conference
        # site before the archival PMLR volume.  The conference's accepted
        # notes are exposed by this invitation and already contain the
        # camera-ready PDF paths.
        self._openreview_config = {
            2026: {
                'invitation': 'robot-learning.org/CoRL/2026/Conference/-/Submission',
                'venue_id': 'robot-learning.org/CoRL/2026/Conference',
                # One accepted note currently has no PDF attachment.  Its
                # author-hosted arXiv preprint is the permitted fallback.
                'pdf_fallbacks': {
                    'S3FVTypVnZ': 'https://arxiv.org/pdf/2611.10061.pdf',
                },
            }
        }

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def get_paper_urls(self, year: int) -> List[str]:
        if year in self._openreview_config:
            config = self._openreview_config[year]
            notes = self._openreview.get_notes(
                config['invitation'], config['venue_id'])
            for note in notes:
                paper = self._openreview.note_to_paper(note)
                fallback = config['pdf_fallbacks'].get(paper['id'])
                if fallback and not paper.get('pdf_url'):
                    paper['pdf_url'] = fallback
                    paper['pdf_source'] = 'arxiv'
                self._openreview_papers[paper['id']] = paper
            urls = [paper['openreview_url'] for paper in self._openreview_papers.values()]
            logger.info("Found %d accepted CoRL %d papers on OpenReview", len(urls), year)
            return urls

        volume = self._get_volume_for_year(year)
        if not volume:
            return []

        volume_url = f"{self.base_url}{volume}/"
        logger.info(f"Fetching CoRL {year} volume page: {volume_url}")
        response = self.session.get(volume_url)
        if not response:
            logger.error(f"Failed to fetch volume page: {volume_url}")
            return []

        paper_urls = self._extract_paper_links(response.content)
        logger.info(f"Found {len(paper_urls)} papers for CoRL {year} ({volume})")
        return paper_urls

    def parse_paper(self, abs_url: str) -> Optional[Dict]:
        if 'openreview.net/forum?id=' in abs_url:
            paper_id = abs_url.split('id=', 1)[1].split('&', 1)[0]
            paper = self._openreview_papers.get(paper_id)
            if paper is None:
                logger.warning("No cached OpenReview note for: %s", abs_url)
                return None
            return paper.copy()

        response = self.session.get(abs_url)
        if not response:
            logger.warning(f"No response for: {abs_url}")
            return None

        soup = BeautifulSoup(response.content, 'html.parser')
        h1 = soup.find('h1')
        title = h1.get_text(strip=True) if h1 else ""
        if not title:
            logger.warning(f"No title found: {abs_url}")
            return None

        paper_id = self._extract_paper_id(abs_url)
        paper = {
            'id':       paper_id,
            'title':    title,
            'authors':  self._extract_authors(soup),
            'abstract': self._extract_abstract(soup),
            'pdf_url':  self._extract_pdf_url(soup),
            'metadata_source': 'pmlr',
            'source_id': paper_id,
            'source_ids': {'pmlr': paper_id},
            'publication_status': 'archival',
        }
        extra = self._extract_bibtex_extra(soup)
        if extra:
            paper['bibtex_extra'] = extra

        logger.debug(f"Parsed: {title!r} ({len(paper['authors'])} authors)")
        return paper

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _get_volume_for_year(self, year: int) -> Optional[str]:
        """Return the PMLR volume (e.g. 'v270') for a CoRL year."""
        if year in self._volume_cache:
            return self._volume_cache[year]

        logger.info(f"Finding CoRL volume for year {year}...")
        response = self.session.get(self.base_url)
        if not response:
            logger.error("Failed to fetch MLR Press main page")
            return None

        soup = BeautifulSoup(response.content, 'html.parser')
        pattern = re.compile(rf'\bCoRL\s+{year}\b', re.IGNORECASE)
        for li in soup.find_all('li'):
            if not pattern.search(li.get_text(' ')):
                continue
            link = li.find('a', href=True)
            if not link:
                continue
            href = link['href'].strip('/')
            if _VOLUME_HREF_RE.match(href):
                self._volume_cache[year] = href
                logger.info(f"Found CoRL {year} -> {href}")
                return href

        logger.warning(f"No CoRL volume found for year {year}")
        return None

    def _extract_paper_links(self, html: bytes) -> List[str]:
        soup = BeautifulSoup(html, 'html.parser')
        seen = set()
        urls = []
        for paper_div in soup.find_all('div', class_='paper'):
            links_p = paper_div.find('p', class_='links')
            if not links_p:
                continue
            abs_link = links_p.find('a', string='abs')
            if not abs_link or not abs_link.get('href'):
                continue
            full_url = urljoin(self.base_url, abs_link['href'])
            if full_url not in seen:
                seen.add(full_url)
                urls.append(full_url)
        return urls

    def _extract_authors(self, soup: BeautifulSoup) -> List[str]:
        authors_span = soup.find('span', class_='authors')
        if not authors_span:
            return []
        raw = authors_span.get_text(separator=' ', strip=True).replace('\xa0', ' ')
        return [a.strip() for a in raw.split(',') if a.strip()]

    def _extract_abstract(self, soup: BeautifulSoup) -> str:
        div = soup.find('div', id='abstract') or soup.find('div', class_='abstract')
        return div.get_text(strip=True) if div else ""

    def _extract_paper_id(self, abs_url: str) -> str:
        m = re.search(r'/v\d+/([^/]+)\.html$', abs_url)
        return m.group(1) if m else abs_url.split('/')[-1].replace('.html', '')

    def _extract_pdf_url(self, soup: BeautifulSoup) -> str:
        for a in soup.find_all('a', href=True):
            text = a.get_text(strip=True)
            href = a['href']
            if ('Download PDF' in text or text.lower() == 'pdf') and href.endswith('.pdf'):
                return urljoin(self.base_url, href)
        return ""

    def _extract_bibtex_extra(self, soup: BeautifulSoup) -> Dict[str, str]:
        """Pull PMLR's own citation block (same page, no extra request)."""
        code = soup.find('code', id='bibtex')
        if not code:
            return {}
        fields = parse_bibtex_fields(code.get_text())
        extra = {}
        for field in ('booktitle', 'editor', 'volume', 'series', 'month', 'pages'):
            if fields.get(field):
                extra[field] = fields[field]
        if fields.get('publisher'):
            extra['organization'] = fields['publisher']
        return extra

    def pdf_request_headers(self, paper: Dict) -> Dict[str, str]:
        """Use the authenticated OpenReview session for accepted-paper PDFs."""
        if (paper.get('metadata_source') == 'openreview' and
                paper.get('pdf_url', '').startswith(SITE_BASE)):
            return self._openreview.headers
        return {}
