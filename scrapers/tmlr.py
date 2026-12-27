"""TMLR (Transactions on Machine Learning Research) scraper implementation.

TMLR publishes on OpenReview, so OpenReview is the archival source:

  venue id   TMLR
  invitation TMLR/-/Submission

The invitation returns every public submission. ``venueid`` tells accepted
papers ("TMLR") from the rest ("TMLR/Under_Review", "TMLR/Rejected",
"TMLR/Withdrawn_Submission", "TMLR/Retracted_Acceptance", ...).

TMLR has no volumes. A paper's year is the UTC year of its publication date
(``pdate``), which is also the year in TMLR's own BibTeX.

OpenReview challenges anonymous clients, so this needs OPENREVIEW_USERNAME /
OPENREVIEW_PASSWORD; PDFs are fetched with the same bearer token.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional

from .base import BaseScraper
from .openreview import OpenReviewClient, unwrap

logger = logging.getLogger(__name__)

_VENUE_ID = "TMLR"
_INVITATION = "TMLR/-/Submission"


class TMLRScraper(BaseScraper):
    """TMLR scraper (OpenReview)."""

    NAME = "TMLR"
    BASE_URL = "https://openreview.net/"
    REQUEST_DELAY = 0.5
    TIMEOUT = 45

    def __init__(self):
        super().__init__('tmlr')
        self._openreview = OpenReviewClient(self.session)
        self._papers: Dict[str, Dict] = {}

    def get_paper_urls(self, year: int) -> List[str]:
        """Return forum URLs of the papers TMLR published in ``year``."""
        notes = self._openreview.get_notes(_INVITATION, _VENUE_ID)
        papers: Dict[str, Dict] = {}
        for note in notes:
            published = self._publication_year(note)
            if published is None:
                logger.warning("TMLR paper without a publication date: %s",
                               note.get("id"))
            elif published == year:
                paper = self._note_to_paper(note)
                papers[paper['url']] = paper
        self._papers = papers
        logger.info("Found %d TMLR %s papers", len(papers), year)
        return list(papers)

    def parse_paper(self, url: str) -> Optional[Dict]:
        return self._papers.get(url)

    def pdf_request_headers(self, paper: Dict) -> Dict[str, str]:
        if 'openreview.net' in paper.get('pdf_url', ''):
            return self._openreview.headers
        return {}

    @staticmethod
    def _publication_year(note: Dict) -> Optional[int]:
        pdate = note.get("pdate")
        if not pdate:
            return None
        return datetime.fromtimestamp(pdate / 1000, timezone.utc).year

    def _note_to_paper(self, note: Dict) -> Dict:
        paper = self._openreview.note_to_paper(note)
        paper['publication_status'] = 'archival'
        paper['url'] = paper['openreview_url']
        certifications = unwrap(note.get("content", {}).get("certifications"))
        if certifications:
            paper['certifications'] = certifications
        return paper
