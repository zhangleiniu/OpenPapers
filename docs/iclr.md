# ICLR (International Conference on Learning Representations)

## Source

| Years     | Source |
|-----------|--------|
| 2013      | `api.openreview.net` (decision field in content) |
| 2014–2016 | `iclr.cc` static archive pages + `arxiv.org` for abstracts and PDFs |
| 2017–2018, 2020–2023 | `api.openreview.net` (various strategies per year) |
| 2019      | `iclr.cc/Downloads` JSON + OpenReview virtualsite pages |
| 2024–2026 | `api2.openreview.net` (v2 API, `content.venueid`) |

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Strategy routing

Different years require different approaches to obtain the accepted paper list.
The scraper selects a strategy automatically:

| Year(s) | Strategy | Notes |
|---------|----------|-------|
| 2013 | `decision_content` | Filters by decision field prefix in note content |
| 2014 | `archive` (Google Sites) | Dedicated parser for iclr.cc/archive/2014 page; PDFs from arXiv |
| 2015–2016 | `archive` (DokuWiki) | iclr.cc archive HTML; workshop papers excluded; abstracts fetched from arXiv |
| 2017 | `venue` | `venue` field in submission note |
| 2018 | `bulk_decision` | Separate decision notes, joined to submissions |
| 2019 | `downloads` | iclr.cc/Downloads JSON (~1 500 requests vs ~5 000 for per-paper API) |
| 2020 | `per_paper_decision` | One API request per submission to fetch decision |
| 2021 | `mixed` | `venue` field when populated, per-paper decision otherwise |
| 2022–2023 | `venue` | `venue` field in submission note |
| 2024–2026 | `venueid` | OpenReview v2 API, filter by `content.venueid` directly |

## Cache

All strategies share a single cache file at `data/cache/iclr_papers.json`,
keyed by year string. Once a year is cached, no API or web requests are made
on subsequent runs.

## Data fields

| Field | Notes |
|-------|-------|
| `id` | OpenReview forum ID (2013, 2017+) or arXiv ID (2014–2016) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | ✓ (fetched from arXiv for 2014–2016) |
| `keywords` | ✓ (2017+, empty list for 2014–2016) |
| `pdf_url` | arXiv PDF (2014–2016), OpenReview PDF (2017+) |
| `openreview_url` | OpenReview forum URL (2013, 2017+) |
| `track` | Track name (2015–2016 only, e.g. "Main Conference - Oral Presentations") |
| `status` | Oral / Spotlight / Poster (when available from venue field) |

`bibtex` is the plain generated entry (see
[data-schema.md](data-schema.md#bibtex-generation)) — unlike ACL/PMLR/CVF/
JMLR/IJCAI/NeurIPS/AAAI/ECCV, OpenReview doesn't paginate ICLR into a
publisher-style record with pages/editor/DOI, so there's no richer source
`bibtex_extra` to fetch here.

## Scraper notes

- **Authentication**: set `OPENREVIEW_USERNAME` and `OPENREVIEW_PASSWORD` for
  reliable access to older OpenReview data.
- **2014**: the archive is a Google Sites page, unlike the 2015–2016 DokuWiki
  pages, and has its own parser.
- **2015–2016 abstracts**: fetched from arXiv on the first parse; later runs
  use the disk cache.
- **2019**: the `downloads` strategy POSTs to `iclr.cc/Downloads` with a CSRF
  token. If a change to iclr.cc breaks the token extraction, add 2019 to
  `_YEAR_CONFIG` with 2020's config to fall back to `per_paper_decision`.
- **2020**: `per_paper_decision` is slow (~5,000 API requests); there is no
  faster alternative.
- **2023 venue labels**: ICLR 2023 used "notable top 5%" / "notable top 25%"
  instead of Oral / Spotlight. The venue filter accepts "notable" and maps
  them to `status` Oral / Spotlight.
