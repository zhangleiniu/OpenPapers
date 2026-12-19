# NeurIPS (Conference on Neural Information Processing Systems)

## Source

| Years     | Source |
|-----------|--------|
| 1987–2024 | `https://papers.nips.cc/paper_files/paper/[year]` (archival) |
| 2025      | `papercopilot/paperlists` GitHub JSON, plus 64 Creative AI Track papers from papers.nips.cc |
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

## Known issues

- **1987–1999 abstracts**: sourced from scanned/OCR'd proceedings, so some
  contain OCR artifacts (e.g. stray `(cid:173)` soft-hyphen markers) that a
  fresh 2000+ HTML-sourced abstract would not have.
- **2022+ URL format change**: Paper URLs gained a track suffix (e.g. `{hash}-Abstract-Conference.html` → `{hash}-Paper-Conference.pdf`). Pre-2022 URLs have no suffix (`{hash}-Abstract.html` → `{hash}-Paper.pdf`). Both formats are handled.
- **2012, `9e7ba617ad9e69b39bd0c29335b79629`**: the official proceedings PDF
  returns 404. The paper is retained using the authors' MIT-hosted copy,
  recorded with `pdf_source: author`.
- **2012, `12780ea688a71dabc284b064add459a4`**: the official proceedings has
  metadata but no abstract and its PDF returns 404. The conference book confirms
  the paper and supplies the stored abstract (`abstract_source: conference_book`);
  a formerly indexed CiteSeerX copy is no longer retrievable. The metadata is
  retained with `pdf_downloaded: false` pending a stable full-text copy.
- **2025**: Collected from the papercopilot JSON, which has no `pdf` field;
  the PDF URL is derived from the `site` field by replacing `/forum?` with
  `/pdf?`. `publication_status` was back-filled on 2026-12-10 by source:
  5,811 OpenReview records `provisional`, 64 papers.nips.cc records
  `archival`. Upgrading the provisional records needs a
  `python main.py neurips 2025` run once the proceedings list the year.
- **2026 source and scope**: papercopilot's 2026 list changed `site` to
  `neurips.cc/virtual/...` and lists only 6,437 papers, versus 9,003 accepted
  on OpenReview (Conference 7,896; Evaluations & Datasets 970; Position 137,
  as of 2026-12-10). The OpenReview groups are therefore the 2026
  provisional source, and all three accepted tracks are included: the
  proceedings have always included the Datasets & Benchmarks track (2024:
  4,493 = main + D&B), which Evaluations & Datasets succeeds, and Position
  papers are an accepted NeurIPS track.
- **2026, `SgCKaaYRfX` removed** ("Grounding Driving VLA via Inverse
  Kinematics"): collected on 2026-12-10, but as of 2026-12-19 the note
  returns 403 to the authenticated OpenReview API, and the official
  neurips.cc schedule does not list it (site search still shows a poster
  entry whose page is "not found"; the authors' homepages omit it, and its
  code repository was closed on 2026-12-09 over a found issue), so it is
  treated as withdrawn and
  was dropped from the corpus with its PDF (maintainer decision,
  2026-12-19; 9,003 → 9,002). A rescrape cannot re-add it because the API
  no longer returns it. On the same date OpenReview listed 9,002 accepted
  papers (Conference 7,895; Evaluations & Datasets 970; Position 137), all
  in the corpus. `AcrP0wGLpF` ("RINO") is accepted on OpenReview but absent
  from the schedule; it is retained.
- **2025 partial proceedings and Creative AI Track**: as of 2026-11-03,
  papers.nips.cc lists only 64 NeurIPS 2025 papers, all from the Creative AI
  Track (`{hash}-Abstract-Creative_AI_Track.html`), so the resumed scraper now
  uses that listing instead of papercopilot. Those 64 papers are included
  (maintainer decision, 2026-11-03) alongside the 5,811 papercopilot
  main-track records, with hash IDs. When papers.nips.cc adds the main track,
  its records match the existing OpenReview-ID records by title and first
  author and are merged into them rather than duplicated.
- **2025, `1K28gV5MeF`**: the stored PDF is truncated (no trailing `%%EOF`,
  likely an interrupted download). OpenReview answers anonymous PDF requests
  with a "Verifying your browser" challenge; the papercopilot path requested
  PDFs anonymously, so the file stayed flagged as invalid. Authenticated
  OpenReview requests (2026-12-10) return the PDF, so a re-download through
  the authenticated session can repair it.
