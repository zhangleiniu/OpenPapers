"""ECAI (European Conference on Artificial Intelligence) scraper.

Source: the official proceedings, published open access by IOS Press in the
Frontiers in Artificial Intelligence and Applications (FAIA) series
(verified 2026-10):

  Volume listing: https://ebooks.iospress.nl/volume/{slug}?page=N
    25 entries per page, in proceedings order:
    <div class="bookseriesvolumearticlelistitem">
      <div class="value title"><a href="/volumearticle/75714">Title</a></div>
      <div class="value authors">Author One, Author Two</div>
      <div class="value pages">2 - 9</div>
      <form action="/Download/Pdf"><input name="id" value="75714"/></form>
    Section dividers are entries with no authors, e.g. "Main Track Papers",
    "Demo Track", "Prestigious Applications of Intelligent Systems".

  Article page: https://ebooks.iospress.nl/volumearticle/{id}
    citation_* meta tags (DOI, pages) and <div class="abstract">.

  PDF: POST https://ebooks.iospress.nl/Download/Pdf with form field id={id}.

Track filtering: entries in sections whose divider names a non-main track
(front matter, keynotes "Frontiers in AI", journal track, demos, PAIS,
short papers/posters, indexes) are excluded, as are entries under 5 pages.
ECAI 2018 and 2022 were held jointly with IJCAI and are covered by the IJCAI
scraper.
"""

import logging
import re
from typing import Dict, List, Optional

from bs4 import BeautifulSoup

from .base import BaseScraper
from config import PAPERS_DIR
from utils import get_paper_filename

logger = logging.getLogger(__name__)

_SITE = "https://ebooks.iospress.nl"
_PDF_ENDPOINT = f"{_SITE}/Download/Pdf"
_SESSION_COOKIE = "ASP.NET_SessionId"
_COOKIE_DOMAIN = "ebooks.iospress.nl"
_MAX_LISTING_PAGES = 100

# IOS Press volume slugs, from the FAIA book-series listing.
_VOLUMES = {
    2006: "ecai-2006",
    2008: "ecai-2008",
    2010: "ecai-2010",
    2012: "ecai-2012",
    2014: "ecai-2014",
    2016: ("ecai-2016-22nd-european-conference-on-artificial-intelligence-"
           "29-augustndash2-september-2016-the-hague-the-netherlands-ndash-"
           "including-prestigious-applications-of-artificial-intelligence-pais-2016"),
    2020: "ecai-2020-24th-european-conference-on-artificial-intelligence",
    2023: ("ecai-2023-26th-european-conference-on-artificial-intelligence-"
           "including-12th-conference-on-prestigious-applications-of-"
           "intelligent-systems-pais-2023"),
    2024: ("ecai-2024-27th-european-conference-on-artificial-intelligence-"
           "1924-october-2024-santiago-de-compostela-spain-including-pais-2024"),
    2025: ("ecai-2025-28th-european-conference-on-artificial-intelligence-"
           "bologna-including-14th-conference-on-prestigious-applications-of-"
           "intelligent-systems-pais-2025"),
}

_EXCLUDED_SECTION_RE = re.compile(
    r'front\s+matter|author\s+index|subject\s+index|'
    r'frontiers\s+(in|of)\s+(ai|artificial\s+intelligence)|'
    r'keynote|invited|journal\s+track|demo|prestigious\s+applications|\bpais\b|'
    r'short\s+paper|poster|extended\s+abstract|doctoral|workshop|tutorial',
    re.IGNORECASE,
)
_MIN_PAGES = 5
_PAGES_RE = re.compile(r'^\s*(\d+)\s*-\s*(\d+)\s*$')


class ECAIScraper(BaseScraper):
    """ECAI scraper using IOS Press's open-access FAIA volumes."""

    NAME = "ECAI"
    BASE_URL = _SITE + "/"
    REQUEST_DELAY = 1.0
    TIMEOUT = 60

    def __init__(self):
        super().__init__('ecai')
        self._listing: Dict[str, Dict] = {}

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def get_paper_urls(self, year: int) -> List[str]:
        slug = _VOLUMES.get(year)
        if not slug:
            logger.error(f"No ECAI volume configured for {year}. Known: {sorted(_VOLUMES)}")
            return []

        volume_url = f"{_SITE}/volume/{slug}"
        entries = []
        last_page = 1
        page = 1
        while page <= min(last_page, _MAX_LISTING_PAGES):
            response = self.session.get(volume_url, params={"page": page})
            if not response:
                logger.error(f"Failed to fetch {volume_url} page {page}")
                return []
            if page == 1:
                # Pages past the end return HTTP 500, so read the page count.
                last_page = max(
                    [int(n) for n in re.findall(rb'[?&]page=(\d+)', response.content)] or [1])
            entries.extend(self._parse_listing(response.content))
            page += 1
        logger.info(f"ECAI {year}: {len(entries)} listing entries")

        papers = self._select_main_track(entries)
        self._listing = {paper['url']: paper for paper in papers}
        logger.info(f"Found {len(papers)} main-track papers for ECAI {year}")
        return [paper['url'] for paper in papers]

    def parse_paper(self, url: str) -> Optional[Dict]:
        """Combine the listing entry with the article page (abstract, DOI)."""
        listed = self._listing.get(url)
        if not listed:
            return None
        response = self.session.get(url)
        if not response:
            return None
        return self._parse_article(response.content, listed)

    def download_pdf(self, paper: Dict, year: int,
                     overwrite: bool = False) -> bool:
        """IOS Press serves PDFs from a form POST, not a GET URL.

        The POST answers 503 unless the session carries the ASP.NET session
        cookie the article page sets. parse_paper normally sets it, but a
        resumed scrape retries missing PDFs before parsing anything, so open
        the article page here when the cookie is missing.
        """
        article_id = paper.get('article_id')
        if not article_id:
            return super().download_pdf(paper, year, overwrite=overwrite)
        if not self.session.session.cookies.get(
                _SESSION_COOKIE, domain=_COOKIE_DOMAIN):
            self.session.get(
                paper.get('url') or f"{_SITE}/volumearticle/{article_id}")
        filename = get_paper_filename(paper)
        pdf_path = PAPERS_DIR / self.conference / str(year) / filename
        success = self.session.download_file(
            _PDF_ENDPOINT, pdf_path, overwrite=overwrite,
            method="POST", data={"id": article_id})
        if success:
            paper['pdf_path'] = f"papers/{self.conference}/{year}/{filename}"
        paper['pdf_downloaded'] = success
        return success

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_listing(html: bytes) -> List[Dict]:
        soup = BeautifulSoup(html, 'html.parser')
        entries = []
        for item in soup.select('div.bookseriesvolumearticlelistitem'):
            title_node = item.select_one('.value.title')
            if not title_node:
                continue
            link = title_node.find('a', href=True)
            authors_node = item.select_one('.value.authors')
            pages_node = item.select_one('.value.pages')
            id_input = item.select_one('form input[name=id]')
            entries.append({
                'title': re.sub(r'\s+', ' ', title_node.get_text(' ', strip=True)),
                'href': link['href'] if link else "",
                'authors': [
                    a.strip() for a in
                    (authors_node.get_text(' ', strip=True).split(',') if authors_node else [])
                    if a.strip()
                ],
                'pages': pages_node.get_text(' ', strip=True) if pages_node else "",
                'article_id': id_input.get('value', '') if id_input else "",
            })
        return entries

    @staticmethod
    def _select_main_track(entries: List[Dict]) -> List[Dict]:
        """Track sections via authorless divider entries and keep main ones."""
        papers = []
        section = ""
        for entry in entries:
            if not entry['authors']:
                section = entry['title']
                continue
            if not section or _EXCLUDED_SECTION_RE.search(section):
                continue
            match = _PAGES_RE.match(entry['pages'])
            if match:
                count = int(match.group(2)) - int(match.group(1)) + 1
                if count < _MIN_PAGES:
                    continue
            if not entry['article_id'] or not entry['href']:
                continue
            papers.append({
                'title': entry['title'],
                'authors': entry['authors'],
                'pages': entry['pages'],
                'article_id': entry['article_id'],
                'track': section,
                'url': f"{_SITE}{entry['href']}",
            })
        return papers

    @staticmethod
    def _parse_article(html: bytes, listed: Dict) -> Dict:
        soup = BeautifulSoup(html, 'html.parser')

        def meta(name):
            tag = soup.find('meta', attrs={'name': name})
            return (tag.get('content') or '').strip() if tag else ""

        abstract = ""
        node = soup.find(class_='abstract')
        if node:
            abstract = re.sub(r'^\s*Abstract\s*', '', node.get_text(' ', strip=True))

        doi = meta('citation_doi')
        paper_id = doi.split('/', 1)[1] if '/' in doi else f"article-{listed['article_id']}"

        extra = {'series': "Frontiers in Artificial Intelligence and Applications"}
        first, last = meta('citation_firstpage'), meta('citation_lastpage')
        if first and last:
            extra['pages'] = f"{first}--{last}"
        if doi:
            extra['doi'] = doi
        for label in soup.find_all(class_='metadata_label'):
            if label.get_text(strip=True) == 'Ebook':
                value = label.find_next_sibling()
                volume = re.search(r'Volume\s+(\d+)', value.get_text(' ') if value else "")
                if volume:
                    extra['volume'] = volume.group(1)

        return {
            'id': paper_id,
            'title': listed['title'],
            'authors': listed['authors'],
            'abstract': abstract,
            'pdf_url': f"{_PDF_ENDPOINT}?id={listed['article_id']}",
            'article_id': listed['article_id'],
            'track': listed['track'],
            'doi': doi,
            'metadata_source': 'iospress',
            'source_id': paper_id,
            'source_ids': {'iospress': listed['article_id']},
            'publication_status': 'archival',
            'bibtex_extra': extra,
        }
