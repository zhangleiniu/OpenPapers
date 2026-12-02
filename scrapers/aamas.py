"""AAMAS (International Conference on Autonomous Agents and Multiagent
Systems) scraper implementation.

Source: the official IFAAMAS proceedings (open access), one contents page
per year (verified 2013-2026):

  https://www.ifaamas.org/Proceedings/aamas{year}/forms/contents.htm

  Sections start with a named anchor inside a heading paragraph:
    <p><strong><a name="FP"></a>Full Research Papers</strong></p>
  (older years use one section per session, e.g. "Session: B1 - Game
  Theory I", and put extended abstracts in "Poster Session ... Extended
  Abstracts" sections.)

  Each paper is one paragraph:
    <p><a href="../pdfs/p407.pdf">Title</a>&nbsp;<font>(Page 407)</font>
       <font><br>Author One <i>(Affiliation)</i><br>Author Two <i>(...)</i></font></p>
  Front-matter PDFs (welcome, committees) carry no "(Page N)" marker.

Track filtering is rule-based: sections whose heading names a non-main
track (keynotes, extended abstracts, demos, doctoral consortium, Blue Sky,
JAAMAS/AAAI journal tracks, ...) are excluded. No Gemini call is needed.

The contents page has no abstracts and there is no per-paper HTML page, so
``abstract`` is empty. Fill it from the downloaded PDFs with
``python main.py aamas YEAR --enrich-missing`` once GROBID output exists.
"""

import logging
import re
from typing import Dict, List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .base import BaseScraper

logger = logging.getLogger(__name__)

_CONTENTS_URL = "https://www.ifaamas.org/Proceedings/aamas{year}/forms/contents.htm"
_PAGE_RE = re.compile(r'\(\s*Page\s+(\d+)\s*\)', re.IGNORECASE)
_EXCLUDED_SECTION_RE = re.compile(
    r'keynote|invited|extended\s+abstract|poster|demo|doctoral|dissertation|'
    r'blue\s+sky|jaamas|aaai\s+track|journal\s+track|tutorial|workshop|'
    r'competition|panel',
    re.IGNORECASE,
)


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class AAMASScraper(BaseScraper):
    """AAMAS scraper using the official ifaamas.org proceedings."""

    NAME = "AAMAS"
    BASE_URL = "https://www.ifaamas.org/"
    REQUEST_DELAY = 1.0
    TIMEOUT = 60

    def __init__(self):
        super().__init__('aamas')
        self._papers: Dict[str, Dict] = {}

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def get_paper_urls(self, year: int) -> List[str]:
        contents_url = _CONTENTS_URL.format(year=year)
        logger.info(f"Fetching AAMAS {year} contents: {contents_url}")
        response = self.session.get(contents_url)
        if not response:
            logger.error(f"Failed to fetch {contents_url}")
            return []

        papers = self._parse_contents(response.content, year, contents_url)
        self._papers = {paper['url']: paper for paper in papers}
        logger.info(f"Found {len(papers)} main-track papers for AAMAS {year}")
        return [paper['url'] for paper in papers]

    def parse_paper(self, url: str) -> Optional[Dict]:
        return self._papers.get(url)

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------

    @classmethod
    def _parse_contents(cls, html: bytes, year: int,
                        contents_url: str) -> List[Dict]:
        """Return main-track papers from one contents page, in page order."""
        soup = BeautifulSoup(html, 'html.parser')
        entries = []
        seen_pdfs = set()
        section = ""
        for a in soup.find_all('a'):
            href = a.get('href')
            if not href:
                if a.get('name') or a.get('id'):
                    heading = a.find_parent('p')
                    text = heading.get_text(' ', strip=True) if heading else ""
                    if text:
                        section = re.sub(r'\s+', ' ', text)
                continue
            if not href.lower().endswith('.pdf'):
                continue
            paragraph = a.find_parent('p')
            if paragraph is None:
                continue
            page_match = _PAGE_RE.search(paragraph.get_text(' '))
            if not page_match:
                continue  # front matter
            pdf_url = urljoin(contents_url, href)
            if pdf_url in seen_pdfs:
                continue
            seen_pdfs.add(pdf_url)
            entries.append({
                'section': section,
                'start_page': int(page_match.group(1)),
                'title': re.sub(r'\s+', ' ', a.get_text(' ', strip=True)),
                'authors': cls._extract_authors(paragraph, a),
                'pdf_url': pdf_url,
            })

        # Proceedings are paginated sequentially, so a paper ends one page
        # before the next entry (of any track) starts.
        starts = sorted({entry['start_page'] for entry in entries})
        next_start = dict(zip(starts, starts[1:]))

        papers = []
        for entry in entries:
            if _EXCLUDED_SECTION_RE.search(entry['section']):
                continue
            if not entry['title']:
                continue
            stem = entry['pdf_url'].rsplit('/', 1)[-1][:-4]
            start = entry['start_page']
            pages = str(start)
            if start in next_start and next_start[start] - 1 > start:
                pages = f"{start}--{next_start[start] - 1}"
            papers.append({
                'id': stem,
                'title': entry['title'],
                'authors': entry['authors'],
                'abstract': "",
                'pdf_url': entry['pdf_url'],
                'track': entry['section'],
                'url': f"{contents_url}#{stem}",
                'metadata_source': 'ifaamas',
                'source_id': stem,
                'source_ids': {'ifaamas': stem},
                'publication_status': 'archival',
                'bibtex_extra': {
                    'booktitle': (
                        f"Proceedings of the {_ordinal(year - 2001)} International "
                        f"Conference on Autonomous Agents and Multiagent Systems "
                        f"(AAMAS {year})"),
                    'pages': pages,
                    'address': "Richland, SC",
                },
            })
        return papers

    @staticmethod
    def _extract_authors(paragraph, title_link) -> List[str]:
        """Author names follow the title, one per line, affiliations in <i>."""
        fragment = BeautifulSoup(str(paragraph), 'html.parser')
        for tag in fragment.find_all('i'):
            tag.decompose()
        for tag in fragment.find_all('a', href=True):
            if tag['href'] == title_link['href']:
                tag.decompose()
        # Authors are separated by <br>; source line wraps are not separators,
        # so mark each <br> with U+2028 (LINE SEPARATOR) and split on that.
        for br in fragment.find_all('br'):
            br.replace_with('\u2028')
        text = _PAGE_RE.sub('', fragment.get_text(' ').replace('\xa0', ' '))
        authors = []
        for line in text.split('\u2028'):
            for name in line.split(','):
                name = re.sub(r'\s+', ' ', name).strip(' ;')
                if name:
                    authors.append(name)
        return authors
