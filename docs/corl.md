# CoRL (Conference on Robot Learning)

## Source

All years: `https://proceedings.mlr.press/` (PMLR), same page structure as
[UAI](./uai.md) 2019+.

Known volume mappings (newer years are discovered from the PMLR index page
by matching "CoRL [year]"). CoRL 2026 is routed to the authenticated
OpenReview accepted-submission invitation until its PMLR volume is released.
The accepted OpenReview snapshot contains 687 main-conference papers and
camera-ready PDF paths; records are marked `publication_status: provisional`.

| Year | Volume |
|------|--------|
| 2017 | v78 |
| 2018 | v87 |
| 2019 | v100 |
| 2020 | v155 |
| 2021 | v164 |
| 2022 | v205 |
| 2023 | v229 |
| 2024 | v270 |
| 2025 | v305 |

The 2026 OpenReview route uses invitation
`robot-learning.org/CoRL/2026/Conference/-/Submission` and filters
`venueid=robot-learning.org/CoRL/2026/Conference`, which excludes workshops
and late-breaking results.

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | PMLR paper slug |
| `title`, `authors`, `abstract`, `pdf_url` | ✓ |
| `bibtex_extra` | booktitle/editor/volume/series/month/pages/organization from PMLR's citation block (no extra request) |

PMLR records are `publication_status: archival`, `metadata_source: pmlr`.
The 2026 first collection is `publication_status: provisional`,
`metadata_source: openreview` until the archival PMLR volume is available.

## Known issues

- The PMLR volume page for CoRL 2023 (v229) lists `gieselmann23a` and
  `rana23a` twice; the scraper de-duplicates links, so the year has 199
  papers, not the 201 entries on the page.
