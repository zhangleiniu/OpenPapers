"""IJCAI scraper implementation.

HTML structure of ijcai.org (verified):

  Proceedings page: https://www.ijcai.org/proceedings/{year}/
    <section class="section">
      <h2 class="volume-section">Track Name</h2>
      <section class="subsection">            (main track only: subject areas)
        <h3 class="volume-subsection">Machine Learning</h3>
        <ul class="paper-list"><li class="paper_wrapper paper-row">
          <a class="title" href="/proceedings/{year}/{id}">Paper Title</a>
        </li></ul>
      </section>
    </section>
  Until 2026-12 the heading was <div class="section_title"><h3> inside a <div
  class="section">; both forms are read.

  Paper page: https://www.ijcai.org/proceedings/{year}/{id}
    <h1 class="article__title">Paper Title</h1>
    <p class="article__authors">
      <span title="Affiliation"><a href="...">Author One</a></span>, ...
    </p>
    <a class="action" href="/proceedings/{year}/0001.pdf">
    <a class="action" href="/proceedings/{year}/bibtex/{id}">
    <section class="article__abstract">     (a <div> until 2026-12)
      <h2>Abstract</h2>
      <p>Abstract text...</p>
    </section>
    The page also embeds the paper's full text, so its other <h1>/<h2> tags
    are section headings, not the title or authors.

Track filtering:
  Every track is judged by scrapers/track_policy.py (fixed rules first, then
  Gemini for names no rule covers). Decisions are cached in
  data/cache/ijcai_tracks.json; to correct one, edit the cache and rerun.
  An undecided track or a failed classification stops the run and caches
  nothing.
"""

import re
import json
import logging
from bs4 import BeautifulSoup
from typing import List, Dict, Optional
from urllib.parse import urljoin

from .base import BaseScraper
from .track_policy import TrackClassifier
from config import CACHE_DIR
from utils import create_gemini_model, parse_bibtex_fields

logger = logging.getLogger(__name__)

_LABELED_PATH = CACHE_DIR / "ijcai_tracks.json"

_ACCEPTED_LISTS = {
    2026: "https://2026.ijcai.org/accepted-papers/?ijtrack=main-track",
}

_TRACK_HEADINGS = "h2.volume-section, div.section_title h3"


class IJCAIScraper(BaseScraper):
    """IJCAI conference scraper."""

    NAME = "IJCAI"
    BASE_URL = "https://www.ijcai.org/"
    # www.ijcai.org/robots.txt sets Crawl-delay: 10.
    REQUEST_DELAY = 10
    TIMEOUT = 45

    def __init__(self):
        super().__init__('ijcai')
        # Gemini is reached only on first use: decided years never need it.
        self.classifier = TrackClassifier(
            'ijcai', lambda prompt: create_gemini_model(prompt))
        self._accepted_papers: Dict[str, Dict] = {}

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def get_paper_urls(self, year: int) -> List[str]:
        """Return paper URLs for a given IJCAI year.

        On first run for a given year, decides which tracks to collect and
        caches the result in data/cache/ijcai_tracks.json.
        """
        logger.info(f"Getting IJCAI {year} paper URLs...")

        all_tracks = self.get_track_names(year)
        if not all_tracks:
            return self._get_accepted_list_urls(year)

        relevant_tracks = self._get_relevant_tracks(year, all_tracks)
        if not relevant_tracks:
            return []

        logger.info(f"Relevant tracks for {year}: {relevant_tracks}")

        url = f"{self.base_url}/proceedings/{year}/"
        response = self.session.get(url)
        if not response:
            logger.error(f"Failed to fetch {url}")
            return []

        soup = BeautifulSoup(response.content, 'html.parser')
        paper_urls = []

        for heading in soup.select(_TRACK_HEADINGS):
            if heading.get_text(strip=True).lower() not in relevant_tracks:
                continue
            section = heading.find_parent(class_='section')
            for a_tag in section.select('.paper_wrapper a.title[href]'):
                paper_urls.append(urljoin(self.base_url, a_tag['href']))

        logger.info(f"Found {len(paper_urls)} papers for IJCAI {year}")
        return paper_urls

    def parse_paper(self, url: str) -> Optional[Dict]:
        """Parse a single IJCAI paper from its proceedings page."""
        try:
            if "accepted-papers" in url:
                paper_id = self._extract_accepted_id(url)
                return self._accepted_papers.get(paper_id)

            response = self.session.get(url)
            if not response:
                return None

            soup = BeautifulSoup(response.content, 'html.parser')

            title = self._extract_title(soup)
            if not title:
                logger.warning(f"No title found: {url}")
                return None

            authors  = self._extract_authors(soup)
            abstract = self._extract_abstract(soup)
            paper_id = self._extract_paper_id(url)
            pdf_url  = self._extract_pdf_url(soup, url)

            paper = {
                'id':       paper_id,
                'title':    title,
                'authors':  authors,
                'abstract': abstract,
                'pdf_url':  pdf_url,
                'metadata_source': 'ijcai_proceedings',
                'source_id': paper_id,
                'source_ids': {'ijcai_proceedings': paper_id},
                'publication_status': 'archival',
            }
            extra = self._fetch_bibtex_extra(soup, url)
            if extra:
                paper['bibtex_extra'] = extra

            logger.debug(f"Parsed: {title!r} ({len(authors)} authors)")
            return paper

        except Exception as e:
            logger.error(f"Failed to parse {url}: {e}")
            return None

    def _get_accepted_list_urls(self, year: int) -> List[str]:
        """Use the official early accepted-paper page before proceedings exist."""
        page_url = _ACCEPTED_LISTS.get(year)
        if not page_url:
            logger.error(f"No tracks or accepted-paper fallback found for IJCAI {year}")
            return []
        logger.info("IJCAI %s proceedings unavailable; trying %s", year, page_url)
        response = self.session.get(page_url)
        if not response:
            return []
        papers = self._parse_accepted_list(response.content, year, page_url)
        self._accepted_papers = {paper["id"]: paper for paper in papers}
        logger.info("Found %d IJCAI %s Main Track papers", len(papers), year)
        return [paper["url"] for paper in papers]

    @staticmethod
    def _parse_accepted_list(html: bytes, year: int,
                             page_url: str) -> List[Dict]:
        """Parse one official, already-filtered accepted-paper listing."""
        soup = BeautifulSoup(html, 'html.parser')
        papers = []
        for item in soup.select("li.ij-paper"):
            pid_node = item.select_one(".ij-pid")
            title_node = item.select_one(".ij-ptitle")
            if not pid_node or not title_node:
                continue
            source_id = pid_node.get_text(strip=True).lstrip("#")
            # Accepted-list numbers differ from proceedings numbers, so keep
            # them out of the archival "{year}-{n}" ID space: the archival
            # merge keeps a provisional ID and would otherwise collide.
            paper_id = f"{year}-accepted-{source_id}"
            authors = [
                node.get_text(" ", strip=True)
                for node in item.select(".ij-author")
                if node.get_text(strip=True)
            ]
            abstract_node = item.select_one(".ij-abstract")
            keywords = [
                node.get("title", node.get_text(" ", strip=True))
                for node in item.select(".ij-kw")
            ]
            url = f"{page_url}#paper-{source_id}"
            papers.append({
                "id": paper_id,
                "title": title_node.get_text(" ", strip=True),
                "authors": authors,
                "abstract": (abstract_node.get_text(" ", strip=True)
                             if abstract_node else ""),
                "keywords": keywords,
                "track": "Main Track",
                "pdf_url": "",
                "metadata_source": "official_accepted_list",
                "source_id": source_id,
                "source_ids": {"ijcai_accepted_list": source_id},
                "publication_status": "provisional",
                "accepted_list_url": page_url,
                "url": url,
            })
        return papers

    @staticmethod
    def _extract_accepted_id(url: str) -> str:
        match = re.search(r"#paper-(\d+)$", url)
        if not match:
            return ""
        year_match = re.search(r"https://(\d{4})\.ijcai\.org", url)
        return (f"{year_match.group(1)}-accepted-{match.group(1)}"
                if year_match else "")

    # ------------------------------------------------------------------
    # Track helpers
    # ------------------------------------------------------------------

    def get_track_names(self, year: int) -> list:
        """Return all track names from the IJCAI proceedings page for a given year."""
        url = f"{self.base_url}/proceedings/{year}/"
        response = self.session.get(url)
        if not response:
            logger.error(f"Failed to fetch {url}")
            return []
        soup = BeautifulSoup(response.content, 'html.parser')
        return list(dict.fromkeys(
            heading.get_text(strip=True).lower()
            for heading in soup.select(_TRACK_HEADINGS)))

    # ------------------------------------------------------------------
    # Track labeling
    # ------------------------------------------------------------------

    def _get_relevant_tracks(self, year: int, all_track_names: list) -> list:
        """Return the tracks to collect, deciding those not yet in the cache.

        Raises RuntimeError, and caches nothing, when a track is undecided or
        the classification fails.
        """
        year_str = str(year)
        labeled = self._load_labeled()
        tracks = labeled.get(year_str, {}).get("tracks", [])
        cached = {t["name"] for t in tracks}
        # The page can list more than it did when the year was cached.
        new = [name for name in all_track_names if name not in cached]
        if new:
            entries = self.classifier.decide(f"IJCAI {year}", new)
            labeled[year_str] = {"tracks": tracks + [
                {**e, "is_full_regular": e["decision"] == "include"}
                for e in entries]}
            self._save_labeled(labeled)

        return [t["name"] for t in labeled[year_str]["tracks"]
                if t.get("is_full_regular")]

    def _load_labeled(self) -> dict:
        if _LABELED_PATH.exists():
            with open(_LABELED_PATH) as f:
                return json.load(f)
        return {}

    def _save_labeled(self, labeled: dict) -> None:
        _LABELED_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(_LABELED_PATH, "w") as f:
            json.dump(labeled, f, indent=2)
        logger.info(f"Updated labeled tracks in {_LABELED_PATH}")

    # ------------------------------------------------------------------
    # Private extraction helpers
    # ------------------------------------------------------------------

    def _extract_title(self, soup: BeautifulSoup) -> str:
        h1 = soup.find('h1', class_='article__title')
        return h1.get_text(' ', strip=True) if h1 else ""

    def _extract_authors(self, soup: BeautifulSoup) -> List[str]:
        container = soup.find('p', class_='article__authors')
        if not container:
            return []
        # One element per author: <span title="Affiliation"><a>Name</a></span>,
        # or a bare <a> when no affiliation is recorded. Commas are separators.
        entries = container.find_all(['span', 'a'], recursive=False)
        names = [entry.get_text(' ', strip=True) for entry in entries]
        return [name for name in names if name]

    def _extract_abstract(self, soup: BeautifulSoup) -> str:
        block = soup.find(class_='article__abstract')
        if not block:
            return ""
        paragraphs = [p.get_text(' ', strip=True) for p in block.find_all('p')
                      if 'eyebrow' not in (p.get('class') or [])]
        return re.sub(r'\s+', ' ', ' '.join(paragraphs)).strip()

    def _extract_paper_id(self, url: str) -> str:
        match = re.search(r'/proceedings/(\d{4})/(\d+)', url)
        return f"{match.group(1)}-{match.group(2)}" if match else ""

    def _extract_pdf_url(self, soup: BeautifulSoup, page_url: str) -> str:
        a_tag = soup.select_one('a.action[href$=".pdf"]')
        return urljoin(page_url, a_tag['href']) if a_tag else ""

    def _fetch_bibtex_extra(self, soup: BeautifulSoup, page_url: str) -> Dict[str, str]:
        """Fetch ijcai.org's own BibTeX export (linked as the "BibTeX"
        download button) for editor/pages/doi/note fields our generic
        template doesn't have. One extra request per paper."""
        bib_link = soup.select_one('a.action[href*="/bibtex/"]')
        if not bib_link:
            return {}
        bib_url = urljoin(page_url, bib_link['href'])
        response = self.session.get(bib_url, quiet_404=True)
        if not response:
            return {}
        fields = parse_bibtex_fields(response.text)
        extra = {}
        if fields.get('booktitle'):
            extra['booktitle'] = fields['booktitle']
        if fields.get('editor'):
            extra['editor'] = fields['editor']
        if fields.get('pages'):
            extra['pages'] = fields['pages']
        if fields.get('doi'):
            extra['doi'] = fields['doi']
        if fields.get('note'):
            extra['note'] = fields['note']
        return extra
