# CoRL (Conference on Robot Learning)

## Source

All years: `https://proceedings.mlr.press/` (PMLR), same page structure as
[UAI](./uai.md) 2019+.

Known volume mappings (newer years are discovered from the PMLR index page
by matching "CoRL [year]"):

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

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | PMLR paper slug |
| `title`, `authors`, `abstract`, `pdf_url` | ✓ |
| `bibtex_extra` | booktitle/editor/volume/series/month/pages/organization from PMLR's citation block (no extra request) |

All records are `publication_status: archival`, `metadata_source: pmlr`.

## Known issues

- The PMLR volume page for CoRL 2023 (v229) lists `gieselmann23a` and
  `rana23a` twice; the scraper de-duplicates links, so the year has 199
  papers, not the 201 entries on the page.
