# TACL (Transactions of the Association for Computational Linguistics)

## Source

| Step | URL |
|------|-----|
| Year → volume | `https://aclanthology.org/events/tacl-[year]/` |
| Volume | `https://aclanthology.org/volumes/[year].tacl-1/` (2020+), `.../volumes/Q[yy]-1/` (2013–2019) |
| Paper | `https://aclanthology.org/[id]/` (parsed exactly like ACL papers) |

TACL is a journal: every paper in the yearly volume is included, so there is
no track filtering and no Gemini/Vertex AI dependency. Front matter is
excluded by ID (`*.0`, `Q13-1000`) — unlike conference volumes, TACL volumes
from 2020 on have no front-matter entry, so the first entry is a real paper.
ACL Anthology erratum records can be archival papers without an abstract; the
validator treats that specific document type as an allowed metadata exception.

## Dataset coverage

See the generated [coverage and quality report](../statistics.md)
(2013–present on the Anthology). The year is the Anthology volume year.

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | Anthology ID (e.g. `2024.tacl-1.1`, `Q13-1001`) |
| `title`, `authors`, `abstract`, `pdf_url` | ✓ |
| `bibtex` | `@article` with `journal` |
| `bibtex_extra` | volume/pages/doi/organization (publisher) from the Anthology's BibTeX block |
