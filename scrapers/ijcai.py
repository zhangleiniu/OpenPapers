"""IJCAI scraper implementation.

HTML structure of ijcai.org (verified):

  Proceedings page: https://www.ijcai.org/proceedings/{year}/
    <div class="section">
      <div class="section_title"><h3>Track Name</h3></div>
      <div class="subsection">
        <div class="paper_wrapper paper-row">
          <a class="title" href="/proceedings/{year}/{id}">Paper Title</a>
          <div class="authors">...</div>
          <div class="details">Pages 3-11</div>
        </div>
      </div>
    </div>

  Paper page: https://www.ijcai.org/proceedings/{year}/{id}
    <h1 class="article__title">Paper Title</h1>
    <p class="article__authors">
      <span title="Affiliation"><a href="...">Author One</a></span>, ...
    </p>
    <a class="action action--pdf" href="/proceedings/{year}/0001.pdf">
    <a class="action action--bib" href="/proceedings/{year}/bibtex/{id}">
    <div class="article__abstract">
      <p class="eyebrow">Abstract</p>
      <p>Abstract text...</p>
    </div>
    The page also embeds the paper's full text, so its other <h1>/<h2> tags
    are section headings, not the title or authors.

Track filtering:
  IJCAI proceedings contain many tracks (main track, workshops, special
  tracks, etc.). Only main-conference proceedings are scraped, as
  determined by Gemini (via Vertex AI) on first run, cached in
  data/cache/ijcai_tracks.json. To correct a mislabeled year, edit
  the cache file directly and rerun.

  If the API call fails, a skeleton entry with all tracks set to
  is_full_regular: false is written to the cache file, and the run is
  aborted with instructions to label manually.
"""

import re
import json
import logging
from bs4 import BeautifulSoup
from typing import List, Dict, Optional
from urllib.parse import urljoin

from .base import BaseScraper
from config import CACHE_DIR
from utils import create_gemini_model, llm_json_config, parse_bibtex_fields

logger = logging.getLogger(__name__)

_LABELED_PATH = CACHE_DIR / "ijcai_tracks.json"

_ACCEPTED_LISTS = {
    2026: "https://2026.ijcai.org/accepted-papers/?ijtrack=main-track",
}

_SYSTEM_PROMPT = """\
You are a helper that classifies academic conference proceedings tracks.
Given a conference name, year, and a list of track titles, decide which
tracks are the main conference proceedings — the primary full-paper track(s)
of the named conference itself.

Mark is_full_regular as false for: workshops, tutorials, special tracks,
demonstrations, doctoral consortium, surveys, and co-located events not
part of the main conference.

Respond with a JSON object only, no explanation, no markdown fences.
Schema:
{
  "tracks": [
    {"name": "<exact name as given>", "is_full_regular": true | false},
    ...
  ]
}
"""


class IJCAIScraper(BaseScraper):
    """IJCAI conference scraper."""

    NAME = "IJCAI"
    BASE_URL = "https://www.ijcai.org/"
    # www.ijcai.org/robots.txt sets Crawl-delay: 10.
    REQUEST_DELAY = 10
    TIMEOUT = 45

    def __init__(self):
        super().__init__('ijcai')
        self.model = None
        self._model_initialized = False
        self._accepted_papers: Dict[str, Dict] = {}

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def get_paper_urls(self, year: int) -> List[str]:
        """Return paper URLs for a given IJCAI year.

        On first run for a given year, calls the Gemini API to identify
        main-conference tracks and caches the result in data/cache/ijcai_tracks.json.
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

        for section in soup.find_all('div', class_='section'):
            h3 = section.find('h3')
            if not h3:
                continue
            track_name = h3.get_text(strip=True).lower()
            if track_name not in relevant_tracks:
                continue
            for a_tag in section.select('div.paper_wrapper a.title[href]'):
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
        track_names = set()
        for section in soup.find_all('div', class_='section_title'):
            h3 = section.find('h3')
            if h3:
                track_names.add(h3.get_text(strip=True).lower())
        return list(track_names)

    # ------------------------------------------------------------------
    # Track labeling
    # ------------------------------------------------------------------

    def _get_relevant_tracks(self, year: int, all_track_names: list) -> list:
        """Return track names identified as main-conference proceedings.

        Loads from data/cache/ijcai_tracks.json if the year is already cached.
        Otherwise calls Gemini API to label. If API fails, writes a skeleton
        for manual labeling and returns [].
        """
        year_str = str(year)
        labeled = self._load_labeled()

        if year_str not in labeled:
            logger.info(f"No labeled data for IJCAI {year}. Attempting auto-labeling...")

            year_data = self._auto_label(year, all_track_names)

            if not year_data:
                logger.warning(f"Auto-labeling could not be completed for IJCAI {year}.")
                year_data = {
                    "tracks": [{"name": name, "is_full_regular": False} for name in all_track_names]
                }
                labeled[year_str] = year_data
                self._save_labeled(labeled)
                logger.error(f"Auto-labeling failed for IJCAI {year}. Please manually edit {_LABELED_PATH} and set 'is_full_regular': true for main tracks, then rerun.")
                return []

            labeled[year_str] = year_data
            self._save_labeled(labeled)

        return [
            t["name"]
            for t in labeled[year_str]["tracks"]
            if t.get("is_full_regular")
        ]

    def _auto_label(self, year: int, track_names: list) -> Optional[dict]:
        """Call Gemini API to label tracks. Returns dict or None on failure."""
        if not self._model_initialized:
            self.model = create_gemini_model(_SYSTEM_PROMPT)
            self._model_initialized = True
        if not self.model:
            logger.error("Gemini model not initialized. Skipping API call.")
            return None

        user_message = (
            f"Conference: IJCAI\n"
            f"Year: {year}\n\n"
            f"Tracks:\n" +
            "\n".join(f"- {name}" for name in track_names)
        )

        try:
            response = self.model.generate_content(
                user_message,
                generation_config=llm_json_config()
            )
            if not response.text:
                return None

            result = json.loads(response.text.strip())
            if "tracks" not in result or not isinstance(result["tracks"], list):
                logger.error(f"Unexpected JSON structure from Gemini for IJCAI {year}")
                return None

            main = [t["name"] for t in result["tracks"] if t.get("is_full_regular")]
            logger.info(f"Auto-labeled IJCAI {year}: main tracks = {main}")
            return result

        except Exception as e:
            logger.error(f"Gemini API call or parsing failed: {e}")
            return None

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
        div = soup.find('div', class_='article__abstract')
        if not div:
            return ""
        paragraphs = [p.get_text(' ', strip=True) for p in div.find_all('p')
                      if 'eyebrow' not in (p.get('class') or [])]
        return re.sub(r'\s+', ' ', ' '.join(paragraphs)).strip()

    def _extract_paper_id(self, url: str) -> str:
        match = re.search(r'/proceedings/(\d{4})/(\d+)', url)
        return f"{match.group(1)}-{match.group(2)}" if match else ""

    def _extract_pdf_url(self, soup: BeautifulSoup, page_url: str) -> str:
        a_tag = soup.select_one('a.action--pdf[href]')
        return urljoin(page_url, a_tag['href']) if a_tag else ""

    def _fetch_bibtex_extra(self, soup: BeautifulSoup, page_url: str) -> Dict[str, str]:
        """Fetch ijcai.org's own BibTeX export (linked as the "BibTeX"
        download button) for editor/pages/doi/note fields our generic
        template doesn't have. One extra request per paper."""
        bib_link = soup.select_one('a.action--bib[href]')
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
