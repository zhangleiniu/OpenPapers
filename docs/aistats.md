# AISTATS (International Conference on Artificial Intelligence and Statistics)

## Source

Archival source: `https://proceedings.mlr.press/`

For 2026, PMLR published the proceedings as volume `v300` on August 30, 2026.
The mapping is pinned because the volume was available before it appeared on
the PMLR main index. If a future volume has not yet been published, the scraper
can fall back to an explicitly configured official OpenReview invitation.

Known volume mappings (others discovered dynamically from the MLR Press main page):
- 2026: `v300`
- 2025: `v258`
- 1995: `r0`, 1997: `r1`, 1999: `r2`, 2001: `r3`, 2003: `r4`, 2005: `r5`
  (MLR Press "Reissue Series" — pre-dates AISTATS' regular `v`-numbered PMLR
  volumes; same page template, fixed volume IDs since dynamic discovery only
  matches `v<digits>` hrefs).

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | Paper slug (e.g. `smith25a`) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | ✓ |
| `pdf_url` | ✓ |
| `bibtex_extra` | editor/volume/series/month/pages/organization parsed from PMLR's own citation block on the same page (no extra request) — see [data-schema.md](data-schema.md#bibtex-generation) |
