"""NeurIPS scraper implementation.

Three strategies, tried in order:

  papers.nips.cc   The official proceedings site (archival records).
  OpenReview       When the proceedings site has no listing for a year (it
                   publishes months after the conference), accepted papers
                   of every NeurIPS OpenReview track for that year are read
                   from the authenticated API v2 (provisional records; PDFs
                   need the authenticated session because anonymous OpenReview
                   requests get a browser challenge).
  papercopilot     Legacy fallback: the papercopilot GitHub JSON, used only
                   when OpenReview yields nothing (how NeurIPS 2025 was
                   collected). Records are provisional.

A later proceedings run reconciles provisional records by title and first
author (BaseScraper._merge_record): the stable OpenReview ID is kept and the
PDF is replaced with the proceedings version.

Current HTML structure of papers.nips.cc (verified against live page, 2025):

  Listing page: https://papers.nips.cc/paper_files/paper/{year}
    <a href="/paper_files/paper/{year}/hash/{hash}-Abstract[-Track].html">Title</a>
    A year page can instead link sub-listings of the same year, e.g. 2025's
    page lists the Creative AI Track and links the main conference at
    /paper_files/paper/2025/vol38-main-conference; their papers are read too.

  Paper page: https://papers.nips.cc/.../hash/{hash}-Abstract[-Track].html
    <h1 class="paper-title">Paper Title</h1>
    <p class="paper-authors">Author1, Author2</p>
    <section class="paper-section">
        <h2 class="section-label">Abstract</h2>
        <p class="paper-abstract"></p>          ← empty anchor element
        <p>Actual abstract text here...</p>     ← real text is here
    </section>
    <a href="/paper_files/paper/{year}/file/{hash}-Paper[-Track].pdf">Paper</a>

  URL patterns:
    2022+ (with track):  {hash}-Abstract-Conference.html  → {hash}-Paper-Conference.pdf
    pre-2022 (no track): {hash}-Abstract.html             → {hash}-Paper.pdf

The 2021 Datasets and Benchmarks Track has its own site with an older page
layout (<h4>Title</h4> ... <h4>Authors</h4><p> ... <h4>Abstract</h4><p>);
papers.nips.cc does not list it. From 2022 the track is on papers.nips.cc.
"""

import json
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from typing import List, Dict, Optional
import logging

from .base import BaseScraper
from .openreview import OpenReviewClient
from config import CACHE_DIR
from utils import parse_bibtex_fields

logger = logging.getLogger(__name__)

# Matches abstract-page hrefs on the listing page.
# e.g. /paper_files/paper/2023/hash/{hex}-Abstract-Conference.html
_ABSTRACT_LINK_RE = re.compile(
    r'/paper_files/paper/\d+/hash/[a-f0-9]+-Abstract(?:-[\w]+(?:_[\w]+)*)?.html$'
)

_DATASETS_2021_URL = "https://datasets-benchmarks-proceedings.neurips.cc/paper/2021"

# -- papercopilot fallback -----------------------------------------------------
_PAPERCOPILOT_URL_TMPL = (
    "https://raw.githubusercontent.com/papercopilot/paperlists/main/nips/nips{year}.json"
)
_PAPERCOPILOT_URL_ALT_TMPL = (
    "https://github.com/papercopilot/paperlists/raw/refs/heads/main/nips/nips{year}.json"
)
_PAPERCOPILOT_ACCEPTED = {"oral", "spotlight", "poster", "accept"}
_PAPERCOPILOT_EXCLUDED_TRACKS = {"tiny", "workshop", "demo"}

_CACHE_PATH = CACHE_DIR / "neurips_papers.json"

# OpenReview venue groups that publish accepted NeurIPS papers. Groups that do
# not exist for a year simply return no notes. "Datasets_and_Benchmarks_Track"
# was renamed "Evaluations_and_Datasets_Track" in 2026.
_OPENREVIEW_GROUPS = (
    "Conference",
    "Datasets_and_Benchmarks_Track",
    "Evaluations_and_Datasets_Track",
    "Position_Paper_Track",
)


class NeurIPSScraper(BaseScraper):
    """NeurIPS conference scraper.

    Scrapes https://papers.nips.cc/ for all years from 2000 onwards.
    Handles both the pre-2022 (no track suffix) and 2022+ (track suffix) URL formats.

    When papers.nips.cc does not yet have a year (returns 404), falls back to
    the papercopilot GitHub JSON — same approach as the ICLR 2026+ strategy.
    """

    NAME = "NeurIPS"
    BASE_URL = "https://papers.nips.cc/"
    REQUEST_DELAY = 0.1
    PDF_DOWNLOAD_WORKERS = 4

    def __init__(self):
        super().__init__('neurips')
        # In-memory cache for papercopilot papers: paper_id → paper dict
        self._paper_cache: Dict[str, Dict] = {}
        # Tracks whether we're in papercopilot mode for a given year
        self._papercopilot_year: Optional[int] = None
        self._openreview = OpenReviewClient(self.session)
        self._openreview_papers: Dict[str, Dict] = {}

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def get_paper_urls(self, year: int) -> List[str]:
        """Return all paper URLs for a given NeurIPS year.

        Tries papers.nips.cc first; if it has no listing, OpenReview, then
        the papercopilot JSON.
        """
        # Try the official proceedings site first
        listing_url = f"{self.base_url}paper_files/paper/{year}"
        logger.info(f"Fetching NeurIPS {year} listing: {listing_url}")

        response = self.session.get(listing_url)
        if response:
            paper_urls = self._extract_paper_links(response.content, year)
            for sub_url in self._extract_sub_listings(response.content, year):
                logger.info(f"Fetching NeurIPS {year} sub-listing: {sub_url}")
                sub_response = self.session.get(sub_url)
                if not sub_response:
                    logger.warning(f"Failed to fetch sub-listing: {sub_url}")
                    continue
                for url in self._extract_paper_links(sub_response.content, year):
                    if url not in paper_urls:
                        paper_urls.append(url)
            if paper_urls:
                if year == 2021:
                    paper_urls += self._get_datasets_2021_urls()
                logger.info(f"Found {len(paper_urls)} papers for NeurIPS {year}")
                return paper_urls

        openreview_urls = self._get_openreview_urls(year)
        if openreview_urls:
            return openreview_urls

        # Fallback: papercopilot JSON
        logger.info(f"No NeurIPS {year} papers on OpenReview, trying papercopilot...")
        papers = self._get_papercopilot_papers(year)
        if not papers:
            logger.error(f"No papers found for NeurIPS {year} from any source")
            return []

        self._papercopilot_year = year
        for p in papers:
            self._paper_cache[p["id"]] = p

        urls = [p["openreview_url"] for p in papers]
        logger.info(f"Found {len(urls)} papers for NeurIPS {year} (via papercopilot)")
        return urls

    def parse_paper(self, url: str) -> Optional[Dict]:
        """Parse metadata for a single NeurIPS paper.

        If in papercopilot mode, returns from the in-memory cache (no HTTP).
        Otherwise scrapes the papers.nips.cc page.
        """
        if "openreview.net" in url:
            openreview_paper = self._openreview_papers.get(
                self._extract_openreview_id(url) or "")
            if openreview_paper is not None:
                return openreview_paper

        # Papercopilot fast path: all metadata already in memory
        if self._papercopilot_year is not None and "openreview.net" in url:
            paper_id = self._extract_openreview_id(url)
            if paper_id and paper_id in self._paper_cache:
                return self._paper_cache[paper_id]

        # Normal path: scrape papers.nips.cc
        response = self.session.get(url)
        if not response:
            logger.warning(f"No response for: {url}")
            return None

        soup = BeautifulSoup(response.content, 'html.parser')
        if url.startswith(urljoin(_DATASETS_2021_URL, "/")):
            return self._parse_datasets_2021_paper(soup, url)

        title = self._extract_title(soup)
        if not title:
            logger.warning(f"No title found: {url}")
            return None

        authors   = self._extract_authors(soup)
        abstract  = self._extract_abstract(soup)
        paper_id  = self._extract_paper_id(url)
        pdf_url   = self._extract_pdf_url(soup, url)

        paper = {
            'id':       paper_id,
            'title':    title,
            'authors':  authors,
            'abstract': abstract,
            'pdf_url':  pdf_url,
            'metadata_source': 'nips_proceedings',
            'source_id': paper_id,
            'source_ids': {'nips_proceedings': paper_id},
            'publication_status': 'archival',
        }
        extra = self._fetch_bibtex_extra(paper_id, url)
        if extra:
            paper['bibtex_extra'] = extra

        logger.debug(f"Parsed: {title!r} ({len(authors)} authors)")
        return paper

    def pdf_request_headers(self, paper: Dict) -> Dict[str, str]:
        """Authenticate OpenReview PDF requests (anonymous ones are challenged)."""
        if "openreview.net" in (paper.get("pdf_url") or ""):
            return self._openreview.headers
        return {}

    def _get_openreview_urls(self, year: int) -> List[str]:
        """Return forum URLs of accepted papers in every NeurIPS OpenReview track."""
        papers: List[Dict] = []
        for group in _OPENREVIEW_GROUPS:
            venue_id = f"NeurIPS.cc/{year}/{group}"
            notes = self._openreview.get_notes(f"{venue_id}/-/Submission", venue_id)
            papers.extend(self._openreview.note_to_paper(note) for note in notes)
            if notes:
                logger.info("NeurIPS %s %s: %d accepted papers on OpenReview",
                            year, group, len(notes))
        self._openreview_papers = {paper["id"]: paper for paper in papers}
        return [paper["openreview_url"] for paper in papers]

    # ------------------------------------------------------------------
    # 2021 Datasets and Benchmarks Track (separate proceedings site)
    # ------------------------------------------------------------------

    def _get_datasets_2021_urls(self) -> List[str]:
        """Return the track's paper URLs; raise rather than omit the track."""
        response = self.session.get(_DATASETS_2021_URL)
        urls = (self._extract_paper_links(
            response.content, 2021, _DATASETS_2021_URL) if response else [])
        if not urls:
            raise RuntimeError(f"No papers read from {_DATASETS_2021_URL}")
        return urls

    def _parse_datasets_2021_paper(self, soup: BeautifulSoup,
                                   url: str) -> Optional[Dict]:
        headings = {h4.get_text(strip=True): h4 for h4 in soup.find_all('h4')}
        if not {'Authors', 'Abstract'} <= headings.keys():
            logger.warning(f"Unexpected page layout: {url}")
            return None

        def text_after(heading: str) -> str:
            return headings[heading].find_next_sibling('p').get_text(' ', strip=True)

        def link(selector: str) -> str:
            a_tag = soup.select_one(selector)
            return urljoin(url, a_tag['href']) if a_tag else ""

        # The hash encodes a submission number that restarts in each round and
        # in the main conference, so it is unique only together with the round.
        paper_id = "{}-{}".format(*re.search(
            r'/hash/([a-f0-9]+)-Abstract-(round\d)\.html$', url).groups())
        paper = {
            'id':       paper_id,
            'title':    soup.find('h4').get_text(' ', strip=True),
            'authors':  [a.strip() for a in text_after('Authors').split(',')
                         if a.strip()],
            'abstract': text_after('Abstract'),
            'pdf_url':  link('a[href*="/file/"][href*="-Paper"][href$=".pdf"]'),
            'metadata_source': 'nips_datasets_proceedings',
            'source_id': paper_id,
            'source_ids': {'nips_datasets_proceedings': paper_id},
            'publication_status': 'archival',
        }
        openreview_url = link('a[href*="openreview.net/forum"]')
        if openreview_url:
            paper['openreview_url'] = openreview_url
        bibtex = self.session.get(link('a[href$="/bibtex"]'), quiet_404=True)
        fields = parse_bibtex_fields(bibtex.text) if bibtex else {}
        extra = {key: fields[key] for key in ('booktitle', 'editor', 'volume')
                 if fields.get(key)}
        if extra:
            paper['bibtex_extra'] = extra
        return paper

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _fetch_bibtex_extra(self, paper_id: str, abstract_url: str) -> Dict[str, str]:
        """Fetch papers.nips.cc's own Bibtex.bib file for the doi/editor/
        pages/publisher fields our generic template doesn't have. Same
        filename pattern regardless of year or track suffix. One extra
        request per paper."""
        year_match = re.search(r'/paper_files/paper/(\d+)/', abstract_url)
        if not year_match:
            return {}
        bib_url = (f"{self.base_url}paper_files/paper/{year_match.group(1)}"
                   f"/file/{paper_id}-Bibtex.bib")
        response = self.session.get(bib_url, quiet_404=True)
        if not response:
            return {}
        fields = parse_bibtex_fields(response.text)
        extra = {}
        if fields.get('editor'):
            extra['editor'] = fields['editor']
        if fields.get('volume'):
            extra['volume'] = fields['volume']
        if fields.get('pages'):
            extra['pages'] = fields['pages']
        if fields.get('doi'):
            extra['doi'] = fields['doi']
        if fields.get('publisher'):
            extra['organization'] = fields['publisher']
        return extra

    def _extract_paper_links(self, html: bytes, year: int,
                             base_url: Optional[str] = None) -> List[str]:
        """Extract abstract-page URLs from the NeurIPS listing page."""
        soup = BeautifulSoup(html, 'html.parser')
        seen = set()
        urls = []

        for a in soup.find_all('a', href=True):
            href = a['href']
            if not _ABSTRACT_LINK_RE.search(href):
                continue
            full_url = urljoin(base_url or self.base_url, href)
            if full_url not in seen:
                seen.add(full_url)
                urls.append(full_url)

        return urls

    def _extract_sub_listings(self, html: bytes, year: int) -> List[str]:
        """Return links from a year page to further listings of that year."""
        soup = BeautifulSoup(html, 'html.parser')
        pattern = re.compile(rf'^/paper_files/paper/{year}/vol[\w-]+/?$')
        urls = []
        for a in soup.find_all('a', href=True):
            url = urljoin(self.base_url, a['href'])
            if pattern.match(a['href']) and url not in urls:
                urls.append(url)
        return urls

    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract paper title from <h1 class="paper-title">."""
        title_elem = soup.find('h1', class_='paper-title')
        if title_elem:
            return title_elem.get_text(strip=True)
        return ""

    def _extract_authors(self, soup: BeautifulSoup) -> List[str]:
        """Extract authors from <p class="paper-authors">Author1, Author2</p>."""
        authors_p = soup.find('p', class_='paper-authors')
        if not authors_p:
            return []
        raw = authors_p.get_text(strip=True)
        return [a.strip() for a in raw.split(',') if a.strip()]

    def _extract_abstract(self, soup: BeautifulSoup) -> str:
        """Extract abstract from the paper-section.

        Structure:
            <section class="paper-section">
                <h2 class="section-label">Abstract</h2>
                <p class="paper-abstract"></p>   <- empty anchor element
                <p>Real abstract text...</p>     <- target
            </section>

        We find the empty anchor <p class="paper-abstract"> then take its
        next sibling <p>, which reliably contains the abstract text.
        """
        section = soup.find('section', class_='paper-section')
        if not section:
            return ""

        # Confirm this is the Abstract section (in case there are multiple sections)
        label = section.find('h2', class_='section-label')
        if not label or label.get_text(strip=True).lower() != 'abstract':
            return ""

        # The anchor <p> is empty; the real text is in the next sibling <p>
        anchor_p = section.find('p', class_='paper-abstract')
        if anchor_p:
            sibling = anchor_p.find_next_sibling('p')
            if sibling:
                return sibling.get_text(strip=True)

        # Fallback: first <p> with meaningful text in the section
        for p in section.find_all('p'):
            text = p.get_text(strip=True)
            if len(text) > 20:
                return text

        return ""

    def _extract_paper_id(self, url: str) -> str:
        """Extract the hex hash from a NeurIPS abstract URL."""
        match = re.search(r'/hash/([a-f0-9]+)', url)
        if match:
            return match.group(1)
        return url.split('/')[-1].replace('.html', '').replace('-Abstract', '')

    def _extract_pdf_url(self, soup: BeautifulSoup, page_url: str) -> str:
        """Extract PDF URL — prefer the direct link on the page.

        The paper page always has:
            <a href="/paper_files/paper/{year}/file/{hash}-Paper[-Track].pdf">Paper</a>

        Falls back to URL construction only if no direct link is found.
        Returns "" (not an exception) if nothing can be determined.
        """
        # Primary: find the "Paper" download link directly on the page
        for a in soup.find_all('a', href=True):
            href = a['href']
            if '/file/' in href and href.endswith('.pdf') and '-Paper' in href:
                return urljoin(self.base_url, href)

        # Fallback: construct from the abstract URL pattern
        return self._construct_pdf_url(page_url)

    def _construct_pdf_url(self, abstract_url: str) -> str:
        """Derive PDF URL from abstract-page URL as a fallback.

        Returns "" on unexpected input (no exception).
        """
        if '/hash/' not in abstract_url:
            logger.warning(f"Cannot construct PDF URL — unexpected format: {abstract_url}")
            return ""

        file_url = abstract_url.replace('/hash/', '/file/')

        # With track suffix (2022+): -Abstract-Track.html -> -Paper-Track.pdf
        match = re.search(r'-Abstract-([\w]+(?:_[\w]+)*)\.html$', file_url)
        if match:
            track = match.group(1)
            return re.sub(r'-Abstract-[\w]+(?:_[\w]+)*\.html$', f'-Paper-{track}.pdf', file_url)

        # Without track suffix (pre-2022): -Abstract.html -> -Paper.pdf
        if file_url.endswith('-Abstract.html'):
            return file_url.replace('-Abstract.html', '-Paper.pdf')

        logger.warning(f"Cannot construct PDF URL — unrecognised suffix: {abstract_url}")
        return ""

    # ------------------------------------------------------------------
    # Papercopilot fallback (NeurIPS 2025+)
    # ------------------------------------------------------------------

    def _get_papercopilot_papers(self, year: int) -> List[Dict]:
        """Load accepted papers from papercopilot, with disk cache."""
        cache = self._load_cache()
        if str(year) in cache:
            papers = cache[str(year)]
            logger.info(f"NeurIPS {year}: loaded {len(papers)} papers from cache")
            return papers

        raw_entries = self._fetch_papercopilot_json(year)
        if not raw_entries:
            return []

        logger.info(f"papercopilot: {len(raw_entries)} total entries for NeurIPS {year}")

        papers = []
        skipped = 0
        for entry in raw_entries:
            if not self._is_papercopilot_accepted(entry):
                continue
            paper = self._papercopilot_entry_to_paper(entry)
            if paper:
                papers.append(paper)
            else:
                skipped += 1

        logger.info(
            f"papercopilot: {len(papers)} accepted main-track papers "
            f"({skipped} skipped — no valid site URL)"
        )

        if papers:
            cache[str(year)] = papers
            self._save_cache(cache)

        return papers

    def _fetch_papercopilot_json(self, year: int) -> List[Dict]:
        """Download the papercopilot JSON from GitHub."""
        urls = [
            _PAPERCOPILOT_URL_TMPL.format(year=year),
            _PAPERCOPILOT_URL_ALT_TMPL.format(year=year),
        ]
        for url in urls:
            logger.info(f"Downloading papercopilot JSON: {url}")
            resp = self.session.get(url)
            if resp is None:
                continue
            try:
                data = resp.json()
                if isinstance(data, list):
                    logger.info(f"Downloaded {len(data)} entries from papercopilot")
                    return data
            except Exception as e:
                logger.warning(f"Failed to parse papercopilot JSON from {url}: {e}")
                continue

        logger.error(f"Could not download papercopilot JSON for NeurIPS {year}")
        return []

    @staticmethod
    def _is_papercopilot_accepted(entry: Dict) -> bool:
        """Check if a papercopilot entry is an accepted main-track paper."""
        status = str(entry.get("status", "")).lower()
        if not any(kw in status for kw in _PAPERCOPILOT_ACCEPTED):
            return False
        track = str(entry.get("track", "")).lower()
        if track and any(excl in track for excl in _PAPERCOPILOT_EXCLUDED_TRACKS):
            return False
        return True

    @staticmethod
    def _map_papercopilot_status(raw_status: str) -> str:
        """Normalise papercopilot status to Oral/Spotlight/Poster."""
        low = raw_status.lower().replace(" ", "")
        if "oral" in low or "conditionaloral" in low:
            return "Oral"
        if "spotlight" in low:
            return "Spotlight"
        if "poster" in low or "conditionalposter" in low:
            return "Poster"
        return "Poster"

    def _papercopilot_entry_to_paper(self, entry: Dict) -> Optional[Dict]:
        """Convert one papercopilot entry to our internal paper dict."""
        site_url = entry.get("site", "") or entry.get("url", "")
        if not site_url or "openreview.net" not in site_url:
            return None

        paper_id = self._extract_openreview_id(site_url)
        if not paper_id:
            return None

        # forum?id=X → pdf?id=X
        pdf_url = site_url.replace("/forum?", "/pdf?")

        # Authors: papercopilot uses "author" (singular), may be list or string
        authors_raw = entry.get("author", entry.get("authors", []))
        if isinstance(authors_raw, str):
            parts = re.split(r"[;,]", authors_raw)
            authors = [a.strip() for a in parts if a.strip()]
        elif isinstance(authors_raw, list):
            authors = [a.strip() for a in authors_raw if isinstance(a, str) and a.strip()]
        else:
            authors = []

        return {
            "id":             paper_id,
            "title":          entry.get("title", ""),
            "authors":        authors,
            "abstract":       entry.get("abstract", ""),
            "keywords":       entry.get("keywords", []) if isinstance(entry.get("keywords"), list) else [],
            "pdf_url":        pdf_url,
            "openreview_url": site_url,
            "pdf_downloaded": False,
            "status":         self._map_papercopilot_status(entry.get("status", "")),
            "publication_status": "provisional",
        }

    @staticmethod
    def _extract_openreview_id(url: str) -> Optional[str]:
        """Extract paper ID from an OpenReview URL."""
        m = re.search(r"[?&]id=([^&]+)", url)
        return m.group(1) if m else None

    # ------------------------------------------------------------------
    # Disk cache (shared across papercopilot runs)
    # ------------------------------------------------------------------

    def _load_cache(self) -> dict:
        if _CACHE_PATH.exists():
            with open(_CACHE_PATH) as f:
                return json.load(f)
        return {}

    def _save_cache(self, cache: dict) -> None:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(_CACHE_PATH, "w") as f:
            json.dump(cache, f, indent=2, ensure_ascii=False)
        logger.info(f"Saved cache → {_CACHE_PATH}")