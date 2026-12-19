# JMLR (Journal of Machine Learning Research)

## Source

All years: `https://jmlr.org/papers/v[year - 1999]`

Volume number is derived from year: `volume = year - 1999` (v1 = 2000, v2 = 2001, ...).

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | Paper slug from URL (e.g. `meila00a`) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | ✓ |
| `pdf_url` | ✓ |
| `bibtex_extra` | volume/number/pages fetched from the paper's own `.bib` file, linked as `[bib]` on the abstract page (one extra request) — see [data-schema.md](data-schema.md#bibtex-generation) |

## Scraper notes

- **Volumes 1–5 (2000–2004)**: the abstract is raw text after an
  `<h3>Abstract</h3>` tag instead of a `<p class="abstract">` element. Both
  forms are handled.
