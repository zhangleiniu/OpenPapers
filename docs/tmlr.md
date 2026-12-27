# TMLR (Transactions on Machine Learning Research)

## Source

OpenReview API v2, invitation `TMLR/-/Submission`. TMLR publishes on
OpenReview, so these records are `publication_status: "archival"`.
`OPENREVIEW_USERNAME`/`OPENREVIEW_PASSWORD` must be set: OpenReview challenges
anonymous API and PDF requests.

The invitation returns every public submission. Only `venueid` = `TMLR`
(accepted) is collected, not `TMLR/Under_Review`, `TMLR/Rejected`,
`TMLR/Withdrawn_Submission`, `TMLR/Decision_Pending` or
`TMLR/Retracted_Acceptance`.

TMLR has no volumes. The year is the UTC year of the publication date
(`pdate`), which matched the year in TMLR's own BibTeX for all 5,368 papers
listed on 2026-12-26. The first papers are from 2022.

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Inclusion

Every accepted paper, including surveys and reproducibility studies. Papers
also presented at NeurIPS, ICLR or ICML through a journal track, and MLRC
papers accepted by TMLR, are recorded here once, under TMLR.

## Data fields

| Field | Notes |
|-------|-------|
| `id` | OpenReview forum ID |
| `title`, `authors`, `abstract`, `pdf_url`, `openreview_url` | ✓ |
| `certifications` | TMLR certifications, when awarded (e.g. `J2C Certification`, `Survey Certification`) |
| `bibtex` | `@article` with `journal` |

## Scraper notes

- **One listing for all years**: each run reads the full submission list
  (about 9,200 notes on 2026-12-26) and keeps the requested year.
- **Same title, different papers**: `H1hLNjwrGy` and `Xu1sEPhjqH` (both 2024)
  are separate reproducibility studies of one paper by different authors.
