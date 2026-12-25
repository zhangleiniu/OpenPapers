"""Find whole AAAI proceedings issues that are absent from the corpus.

AAAI publishes one volume per year, split into numbered issues. The scraper
once skipped issues it could not read, which no per-paper check can detect.
"""

import json
import re
from pathlib import Path

ISSUE = re.compile(r"Vol\.\s*(\d+)\s+No\.\s*(\d+)")

# (volume, number) of issues without main-conference papers whose sections were
# never labelled in aaai_tracks.json.
EXCLUDED_ISSUES = {
    (34, 8),  # AAAI-20 / IAAI-20 Technical Tracks: IAAI papers only
}


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def missing_issues(papers: list, year: int, cache_dir: Path | None = None) -> list:
    """Return the ``(volume, number)`` of issues missing from one AAAI year.

    A gap in the issue numbers is always reported. With ``cache_dir``, issues
    that the scraper's caches list as main-conference are expected too, which
    also covers issues after the last collected one. Issues whose labelled
    sections are all excluded (IAAI, EAAI, student abstracts) are not expected.
    """
    present = set()
    for paper in papers:
        match = ISSUE.search(paper.get("issue") or "")
        if match:
            present.add((int(match[1]), int(match[2])))

    expected = {
        (volume, number)
        for volume in {volume for volume, _ in present}
        for number in range(1, max(n for v, n in present if v == volume) + 1)
    }
    excluded = set(EXCLUDED_ISSUES)
    if cache_dir is not None:
        tracks = _load(cache_dir / "aaai_tracks.json")
        for issue in _load(cache_dir / "aaai_pages.json").get("issues", []):
            match = ISSUE.search(issue.get("series") or "")
            if not match or issue.get("inferred_year") != year:
                continue
            key = (int(match[1]), int(match[2]))
            labels = tracks.get(issue["url"], {}).get("tracks")
            if issue.get("is_main_aaai") is not True or (
                    labels and not any(t.get("is_regular_paper") for t in labels)):
                excluded.add(key)
            else:
                expected.add(key)
    return sorted(expected - present - excluded)
