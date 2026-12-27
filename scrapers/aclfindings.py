"""Findings of the Association for Computational Linguistics (2020 on).

Findings is a publication of its own, with one volume per conference of the
ACL family (ACL, EMNLP, NAACL, EACL, AACL/IJCNLP):

  Venue page: https://aclanthology.org/venues/findings/
    links every volume of every year, e.g. /volumes/2024.findings-acl/.

  Volume page and paper pages: same layout as the conference volumes. Entry
    ``.0`` is the front matter.

Volumes are selected by Anthology ID, not by title: 2025.findings-ijcnlp is
listed under the title of the main conference. Every paper is collected, so no
track filtering (and no Gemini call) is needed.
"""

import logging
import re
from typing import List

from bs4 import BeautifulSoup

from .acl_anthology import ACLAnthologyScraper

logger = logging.getLogger(__name__)

_VOLUME_HREF_RE = re.compile(r'^/volumes/((\d{4})\.findings-[a-z0-9]+)/?$')


class ACLFindingsScraper(ACLAnthologyScraper):
    NAME = "ACL Findings"

    def __init__(self):
        super().__init__('aclfindings')

    def get_paper_urls(self, year: int) -> List[str]:
        """Return the paper URLs of all Findings volumes of the year.

        Raises RuntimeError if a listed page cannot be read or has no papers,
        so that a missing volume never looks like a complete year.
        """
        volumes = []
        for a in self._soup("/venues/findings/").find_all('a', href=True):
            match = _VOLUME_HREF_RE.match(a['href'])
            if match and int(match.group(2)) == year:
                if match.group(1) not in volumes:
                    volumes.append(match.group(1))
        if not volumes:
            logger.error(f"No Findings volume listed for {year}")
            return []

        paper_urls = []
        for volume in volumes:
            urls = self._volume_paper_urls(volume)
            logger.info(f"{volume}: {len(urls)} papers")
            paper_urls.extend(urls)
        logger.info(f"Found {len(paper_urls)} papers for Findings {year}")
        return paper_urls

    def _volume_paper_urls(self, volume: str) -> List[str]:
        paper_re = re.compile(rf'^/({re.escape(volume)}\.(\d+))/?$')
        urls = []
        for strong in self._soup(f"/volumes/{volume}/").find_all('strong'):
            a = strong.find('a', href=True, class_='align-middle')
            match = paper_re.match(a['href']) if a else None
            if match and int(match.group(2)) != 0:
                url = f"{self.base_url}/{match.group(1)}/"
                if url not in urls:
                    urls.append(url)
        if not urls:
            raise RuntimeError(f"No papers found in Findings volume {volume}")
        return urls

    def _soup(self, path: str) -> BeautifulSoup:
        response = self.session.get(self.base_url + path)
        if not response:
            raise RuntimeError(f"Failed to fetch {self.base_url}{path}")
        return BeautifulSoup(response.content, 'html.parser')
