# NeurIPS (Conference on Neural Information Processing Systems)

## Source

| Years     | Source |
|-----------|--------|
| 1987–2025 | `https://papers.nips.cc/paper_files/paper/[year]` (archival) |
| 2026+     | OpenReview API v2, every accepted NeurIPS track (provisional), until papers.nips.cc publishes the year |

The scraper tries, in order: papers.nips.cc (records tagged
`publication_status: "archival"`); the authenticated OpenReview API v2 for
the groups `NeurIPS.cc/<year>/Conference`, `Datasets_and_Benchmarks_Track`,
`Evaluations_and_Datasets_Track` (the 2026 name of D&B), and
`Position_Paper_Track` (records tagged `"provisional"`; a group that does not
exist for a year returns nothing); and only then papercopilot. OpenReview
answers anonymous API and PDF requests with a browser challenge, so
`OPENREVIEW_USERNAME`/`OPENREVIEW_PASSWORD` must be set; PDF requests to
openreview.net carry the session token. When papers.nips.cc later publishes a
year, re-running the scraper over the provisional records matches them by
title and first author, keeps the OpenReview IDs, merges the proceedings
metadata, and replaces each PDF with the proceedings version.

1987 is the first NIPS/NeurIPS edition, and the earliest possible year: the
site returns 404 for `paper_files/paper/1986`. No separate legacy scraper was
needed — papers.nips.cc now serves 1987–1999 through the same URL scheme as
later years (unlike an earlier flat/hash-less scheme documented on some
mirrors, which appears to have been superseded by a site redesign). Most
pre-2000 papers do include an `abstract` (fetched with the rest of the
metadata in one request), though not all — some records have `abstract: ""`.

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | Hex hash from URL (papers.nips.cc) or OpenReview forum ID (OpenReview/papercopilot years) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | ✓ |
| `pdf_url` | ✓ |
| `bibtex_extra` | editor/volume/pages/doi/organization fetched from `{hash}-Bibtex.bib` (same filename pattern for every year/track, one extra request) — see [data-schema.md](data-schema.md#bibtex-generation) |
| `openreview_url` | OpenReview forum URL (OpenReview/papercopilot years only) |
| `publication_status` | `provisional` (OpenReview/papercopilot) or `archival` (papers.nips.cc); absent on 1987–2024 records (scraped before 2026-12-10, all from papers.nips.cc) |

## Scraper notes

- **URL format**: from 2022, paper URLs carry a track suffix
  (`{hash}-Abstract-Conference.html` → `{hash}-Paper-Conference.pdf`); earlier
  years have none (`{hash}-Abstract.html` → `{hash}-Paper.pdf`). Both are
  handled.
- **Sub-listings**: a year page can link further listings of the same year
  instead of listing every paper itself; the scraper follows links of the
  form `/paper_files/paper/[year]/vol…`. 2025's year page lists only the
  Creative AI Track and links the main conference as `vol38-main-conference`.
- **papercopilot**: the JSON has no `pdf` field, so the PDF URL is derived
  from `site` by replacing `/forum?` with `/pdf?`.
- **2026 source**: papercopilot's 2026 list points `site` at
  `neurips.cc/virtual/...` and has only 6,437 papers, so 2026 comes from the
  OpenReview groups instead.

## Data notes

- **1987–1999 abstracts**: taken from scanned, OCR'd proceedings, so some
  contain OCR artifacts such as stray `(cid:173)` markers.
- **2025**: archival since 2026-12-19: 5,823 main-conference papers
  (Conference 5,286, Datasets & Benchmarks 497, Position 40) and 64 Creative
  AI Track papers. 5,811 of them were first collected from papercopilot and
  keep their OpenReview IDs (`openreview_url` is kept too); the other 76 have
  hash IDs. Before the upgrade, each provisional record was given its
  proceedings hash in `source_ids.nips_proceedings`, because matching by title
  and first author alone would have missed 281 papers whose first author is
  written differently and 48 whose title changed (those 48 were reviewed by
  the maintainer).
- **2026**: every accepted OpenReview track is included: Conference,
  Evaluations & Datasets (the successor of Datasets & Benchmarks, which the
  proceedings always included; 2024's 4,493 papers are main + D&B) and
  Position. As of 2026-12-19 OpenReview lists 9,002 accepted papers
  (Conference 7,895; Evaluations & Datasets 970; Position 137), all in the
  corpus. The maintainer removed one paper as presumed withdrawn and kept
  another that was missing from the neurips.cc schedule. Both are in
  [known issues](known-issues.md#removed-merged-or-questionable-records).
