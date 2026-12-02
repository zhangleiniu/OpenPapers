"""TACL (Transactions of the Association for Computational Linguistics).

TACL is a journal, published on the ACL Anthology as one volume per year:

  Event page: https://aclanthology.org/events/tacl-{year}/
    links one volume, e.g. /volumes/2024.tacl-1/ (2020+) or /volumes/Q13-1/
    (2013-2019).

  Volume page: same layout as conference volumes; each paper is a
    <strong><a class="align-middle" href="/2024.tacl-1.1/">Title</a></strong>.
    Unlike conference volumes, TACL volumes from 2020 on have no front-matter
    entry, so front matter is excluded by ID (``*.0`` or ``Q13-1000``) rather
    than by skipping the first entry.

  Paper pages are parsed by ACLAnthologyScraper. Every paper in a TACL volume
  is a journal article, so no track filtering (and no Gemini call) is needed.
"""

import logging
import re
from typing import Dict, List

from bs4 import BeautifulSoup

from .acl_anthology import ACLAnthologyScraper
from utils import parse_bibtex_fields

logger = logging.getLogger(__name__)

_PAPER_HREF_RE = re.compile(r'^/((?:\d{4}\.tacl-\d+\.\d+)|(?:Q\d{2}-\d{4}))/?$')
_FRONT_MATTER_RE = re.compile(r'(?:\.0|-\d000)$')


class TACLScraper(ACLAnthologyScraper):
    NAME = "TACL"

    def __init__(self):
        super().__init__('tacl')

    def get_paper_urls(self, year: int) -> List[str]:
        event_url = f"{self.base_url}/events/tacl-{year}/"
        response = self.session.get(event_url)
        if not response:
            logger.error(f"Failed to fetch {event_url}")
            return []
        soup = BeautifulSoup(response.content, 'html.parser')
        volumes = sorted({
            a['href'] for a in soup.find_all('a', href=True)
            if re.match(r'^/volumes/[^/]+/?$', a['href'])
        })
        if not volumes:
            logger.error(f"No TACL volume listed for {year}")
            return []

        paper_urls = []
        for volume in volumes:
            response = self.session.get(self.base_url + volume)
            if not response:
                continue
            paper_urls.extend(self._extract_paper_urls(response.content))
        logger.info(f"Found {len(paper_urls)} papers for TACL {year}")
        return paper_urls

    def _extract_paper_urls(self, html: bytes) -> List[str]:
        soup = BeautifulSoup(html, 'html.parser')
        urls = []
        for strong in soup.find_all('strong'):
            a = strong.find('a', href=True, class_='align-middle')
            if not a:
                continue
            match = _PAPER_HREF_RE.match(a['href'])
            if match and not _FRONT_MATTER_RE.search(match.group(1)):
                url = f"{self.base_url}/{match.group(1)}/"
                if url not in urls:
                    urls.append(url)
        return urls

    def _extract_bibtex_extra(self, soup: BeautifulSoup) -> Dict[str, str]:
        """The Anthology's @article export carries volume/pages/doi/publisher."""
        pre = soup.find('pre', id='citeBibtexContent')
        if not pre:
            return {}
        fields = parse_bibtex_fields(pre.get_text())
        extra = {}
        for field in ('volume', 'pages', 'doi', 'address'):
            if fields.get(field):
                extra[field] = fields[field]
        if fields.get('publisher'):
            extra['organization'] = fields['publisher']
        return extra
