# ECCV (European Conference on Computer Vision)

## Source

All years: `https://www.ecva.net/papers.php`

For 2026, before ECVA publishes that year, the scraper falls back to the
official virtual site's accepted-poster list
(`https://eccv.ecva.net/virtual/2026/papers.html`) and each poster page. It
provides title, authors, abstract, and the final camera-ready PDF hosted on
`media.eventhosts.cc`. Springer has published the complete 2,834-paper ECCV
2026 proceedings (LNCS volumes 17001--17078), matching the official virtual
site's 2,834 records, so these records are archival. The PDF file is
named by submission number, which ECVA also uses, so virtual-site IDs
(`7443_ECCV_2026_paper`) match ECVA's IDs and ECVA's metadata is merged into
them on a later resumed run once ECVA adds 2026. The site's `/static` JSON paper feed is
disallowed by robots.txt and is not used.

Note: ECCV is held in even years only.

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

All available years are listed on a single page at
`https://www.ecva.net/papers.php`.

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | Filename stem from paper URL (e.g. `1234_ECCV_2024_paper`) |
| `title` | ✓ |
| `authors` | Trailing `*` (e.g. corresponding author markers) are stripped |
| `abstract` | ✓ |
| `pdf_url` | Resolved from relative `<a href>` on paper page via `urljoin` |
| `bibtex_extra` | booktitle/pages/doi/isbn/organization fetched via CrossRef DOI content negotiation (`Accept: application/x-bibtex` on `https://doi.org/<DOI>`), since the ecva.net mirror we scrape has no BibTeX of its own but does link the Springer DOI (one extra request, best-effort) — see [data-schema.md](data-schema.md#bibtex-generation) |

## Scraper notes

- **2026 source**: Springer's proceedings are subscription-gated and ECVA's
  mirror has not added 2026 yet, so 2026 metadata and camera-ready PDFs come
  from the official virtual site above.
- **DOI links**: the DOI comes from the paper page's "DOI" link. Two 2022
  volumes (LNCS 13694 and 13697) write it with a space before the chapter
  suffix (`.../978-3-031-19830-4 _1`); whitespace is removed before matching,
  so the chapter DOI, not the volume DOI, is kept. Some 2024 pages link
  another paper's DOI; `_DOI_OVERRIDES` in `scrapers/eccv.py` holds the
  corrections, verified on CrossRef by title and authors (`4746`, `12638`).
- **PDF overrides**: `_PDF_URL_OVERRIDES` in `scrapers/eccv.py` replaces
  source PDFs that are truncated with a verified camera-ready copy.

## Data notes

- **DOIs**: ECCV 2018, 2020 and 2026 records carry no DOI. In 2024, `8774`
  has none because its page links a DOI that does not resolve.
