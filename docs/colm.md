# COLM (Conference on Language Modeling)

## Sources

COLM (2024+) publishes its proceedings on OpenReview, so OpenReview is the
**archival** source.

| Priority | Source | Status | Has abstract | Has PDF |
|----------|--------|--------|--------------|---------|
| 1 | OpenReview API v2, venue `colmweb.org/COLM/[year]/Conference` | archival | ✓ | ✓ |
| 2 (2024–2025) | `https://colmweb.org/[year]/AcceptedPapers.html` | provisional | — | OpenReview URL (needs login) |
| 2 (2026+) | `https://colm.cc/virtual/[year]/papers.html` → poster pages | provisional | ✓ | — |

OpenReview answers anonymous clients with a challenge (HTTP 403), so set
`OPENREVIEW_USERNAME` / `OPENREVIEW_PASSWORD`. PDFs are downloaded with the
same bearer token. Without credentials the scraper falls back to the official
COLM pages; rerun with credentials to upgrade the records to archival (the
accepted-list records carry the OpenReview ID in `source_ids`, so they merge
in place; virtual-site records merge by title + first author).

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | OpenReview forum ID (fallback 2026+: `[year]-poster-[n]`) |
| `title`, `authors` | ✓ |
| `abstract` | OpenReview / virtual site; empty from the 2024–2025 accepted list |
| `pdf_url` | `https://openreview.net/pdf...` |
