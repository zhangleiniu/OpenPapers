# ICCV (IEEE/CVF International Conference on Computer Vision)

## Source

All years: `https://openaccess.thecvf.com/ICCV[year]/`

Note: ICCV is held in odd years only.

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## URL structure

| Years | URL format |
|-------|-----------|
| 2021–present | `https://openaccess.thecvf.com/ICCV{year}?day=all` |
| 2019 | Split across `?day=2019-10-29`, `2019-10-30`, `2019-10-31`, `2019-11-01` |
| 2013–2017 | `https://openaccess.thecvf.com/ICCV{year}?day=all` |

## Data fields

| Field | Notes |
|-------|-------|
| `id` | Filename stem from paper URL (e.g. `Smith_Some_Title_ICCV_2023_paper`) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | ✓ |
| `pdf_url` | Derived from paper page URL by replacing `/html/` → `/papers/` and `.html` → `.pdf` |
| `bibtex_extra` | month/pages parsed from CVF's own citation block on the same page (no extra request) — see [data-schema.md](data-schema.md#bibtex-generation) |

## Scraper notes

- **2017 PDF path**: the PDF directory is uppercase (`content_ICCV_2017`)
  while the HTML path is lowercase (`content_iccv_2017`); `_extract_pdf_url`
  special-cases it.
