"""COLM (Conference on Language Modeling) scraper implementation.

COLM (2024+) publishes its proceedings on OpenReview, so OpenReview is the
archival source, not a provisional one:

  1. OpenReview API v2 (primary, archival):
       venue id   colmweb.org/COLM/{year}/Conference
       invitation colmweb.org/COLM/{year}/Conference/-/Submission
     OpenReview now challenges anonymous clients (HTTP 403), so this needs
     OPENREVIEW_USERNAME / OPENREVIEW_PASSWORD; PDFs are fetched with the
     same bearer token.

  2. Official accepted-paper pages (fallback, provisional — no abstracts or
     no PDFs; the archival records replace them on a later API run):
     - 2024-2025: https://colmweb.org/{year}/AcceptedPapers.html
         <p><a href="https://openreview.net/forum?id=ID">Title</a><br/>
            <em>Author One, Author Two</em></p>
     - 2026+: the official virtual site (same software as ECCV's):
         https://colm.cc/virtual/{year}/papers.html lists
         /virtual/{year}/poster/{n}; each poster page has .event-title,
         .event-organizers ("A ⋅ B") and #abstractText.
"""

import logging
import re
from typing import Dict, List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import BaseScraper
from .openreview import OpenReviewClient

logger = logging.getLogger(__name__)

_ACCEPTED_LIST_URL = "https://colmweb.org/{year}/AcceptedPapers.html"
_ACCEPTED_LIST_YEARS = {2024, 2025}
_VIRTUAL_SITE = "https://colm.cc"
_FORUM_RE = re.compile(r'openreview\.net/forum\?id=([A-Za-z0-9_-]+)')
_POSTER_RE = re.compile(r'^/virtual/(\d{4})/poster/(\d+)$')


class COLMScraper(BaseScraper):
    """COLM scraper (OpenReview proceedings, official-site fallback)."""

    NAME = "COLM"
    BASE_URL = "https://openreview.net/"
    REQUEST_DELAY = 0.5
    TIMEOUT = 45

    def __init__(self):
        super().__init__('colm')
        self._openreview = OpenReviewClient(self.session)
        self._papers: Dict[str, Dict] = {}

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def get_paper_urls(self, year: int) -> List[str]:
        venue_id = f"colmweb.org/COLM/{year}/Conference"
        try:
            notes = self._openreview.get_notes(f"{venue_id}/-/Submission", venue_id)
        except RuntimeError as exc:
            logger.warning("OpenReview unavailable for COLM %s: %s", year, exc)
            notes = []

        if notes:
            papers = [self._note_to_paper(note) for note in notes]
            logger.info("Found %d COLM %s papers via OpenReview", len(papers), year)
        elif year in _ACCEPTED_LIST_YEARS:
            papers = self._get_accepted_list(year)
        else:
            papers = self._get_virtual_site(year)

        self._papers = {paper['url']: paper for paper in papers}
        return [paper['url'] for paper in papers]

    def parse_paper(self, url: str) -> Optional[Dict]:
        paper = self._papers.get(url)
        if paper and paper.get('metadata_source') == 'colm_virtual' and not paper.get('title'):
            return self._parse_virtual_poster(url)
        return paper

    def pdf_request_headers(self, paper: Dict) -> Dict[str, str]:
        if 'openreview.net' in paper.get('pdf_url', ''):
            return self._openreview.headers
        return {}

    # ------------------------------------------------------------------
    # OpenReview (archival)
    # ------------------------------------------------------------------

    def _note_to_paper(self, note: Dict) -> Dict:
        paper = self._openreview.note_to_paper(note)
        paper['publication_status'] = 'archival'
        paper['url'] = paper['openreview_url']
        return paper

    # ------------------------------------------------------------------
    # Official fallbacks (provisional)
    # ------------------------------------------------------------------

    def _get_accepted_list(self, year: int) -> List[Dict]:
        url = _ACCEPTED_LIST_URL.format(year=year)
        logger.info("Falling back to the official COLM %s list: %s", year, url)
        response = self.session.get(url)
        if not response:
            return []
        papers = self._parse_accepted_list(response.content)
        logger.info("Found %d COLM %s papers on the accepted list", len(papers), year)
        return papers

    @staticmethod
    def _parse_accepted_list(html: bytes) -> List[Dict]:
        soup = BeautifulSoup(html, 'html.parser')
        papers = []
        seen = set()
        for a in soup.find_all('a', href=True):
            match = _FORUM_RE.search(a['href'])
            if not match or match.group(1) in seen:
                continue
            paper_id = match.group(1)
            seen.add(paper_id)
            container = a.find_parent('p')
            em = container.find('em') if container else None
            authors = [
                name.strip() for name in
                (em.get_text(' ', strip=True).split(',') if em else [])
                if name.strip()
            ]
            forum_url = f"https://openreview.net/forum?id={paper_id}"
            papers.append({
                'id': paper_id,
                'title': re.sub(r'\s+', ' ', a.get_text(' ', strip=True)),
                'authors': authors,
                'abstract': "",
                'pdf_url': f"https://openreview.net/pdf?id={paper_id}",
                'openreview_url': forum_url,
                'url': forum_url,
                'metadata_source': 'official_accepted_list',
                'source_id': paper_id,
                'source_ids': {'openreview': paper_id},
                'publication_status': 'provisional',
            })
        return papers

    def _get_virtual_site(self, year: int) -> List[Dict]:
        url = f"{_VIRTUAL_SITE}/virtual/{year}/papers.html"
        logger.info("Falling back to the official COLM %s virtual site: %s", year, url)
        response = self.session.get(url)
        if not response:
            return []
        soup = BeautifulSoup(response.content, 'html.parser')
        papers = []
        seen = set()
        for a in soup.find_all('a', href=True):
            match = _POSTER_RE.match(a['href'].strip())
            if not match or int(match.group(1)) != year or a['href'] in seen:
                continue
            seen.add(a['href'])
            # Parsed lazily in parse_paper, one request per poster page.
            papers.append({'url': urljoin(_VIRTUAL_SITE, a['href']),
                           'metadata_source': 'colm_virtual'})
        logger.info("Found %d COLM %s posters on the virtual site", len(papers), year)
        return papers

    def _parse_virtual_poster(self, url: str) -> Optional[Dict]:
        response = self.session.get(url)
        if not response:
            return None
        return self._parse_virtual_poster_html(response.content, url)

    @staticmethod
    def _parse_virtual_poster_html(html: bytes, url: str) -> Optional[Dict]:
        soup = BeautifulSoup(html, 'html.parser')
        match = re.search(r'/virtual/(\d{4})/poster/(\d+)', url)
        title_tag = soup.find(class_='event-title')
        title = title_tag.get_text(' ', strip=True) if title_tag else ""
        if not match or not title:
            logger.warning(f"Incomplete COLM virtual-site poster: {url}")
            return None
        organizers = soup.find(class_='event-organizers')
        raw_authors = organizers.get_text(' ', strip=True) if organizers else ""
        abstract_div = soup.find(id='abstractText')
        paper_id = f"{match.group(1)}-poster-{match.group(2)}"
        return {
            'id': paper_id,
            'title': title,
            'authors': [a.strip() for a in raw_authors.split('⋅') if a.strip()],
            'abstract': abstract_div.get_text(' ', strip=True) if abstract_div else "",
            'pdf_url': "",
            'metadata_source': 'colm_virtual',
            'source_id': paper_id,
            'source_ids': {'colm_virtual': paper_id},
            'publication_status': 'provisional',
        }
