# CVPR (IEEE/CVF Conference on Computer Vision and Pattern Recognition)

## Source

All years: `https://openaccess.thecvf.com/CVPR[year]`

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## URL structure

| Years | URL format |
|-------|-----------|
| 2021–present | `https://openaccess.thecvf.com/CVPR{year}?day=all` |
| 2020 | Split across `?day=2020-06-16`, `2020-06-17`, `2020-06-18` |
| 2019 | Split across `?day=2019-06-18`, `2019-06-19`, `2019-06-20` |
| 2018 | Split across `?day=2018-06-19`, `2018-06-20`, `2018-06-21` |
| 2013–2017 | `https://openaccess.thecvf.com/CVPR{year}?day=all` |

## Data fields

| Field | Notes |
|-------|-------|
| `id` | Filename stem from paper URL (e.g. `Smith_Some_Title_CVPR_2023_paper`) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | ✓ |
| `pdf_url` | Derived from paper page URL by replacing `/html/` → `/papers/` and `.html` → `.pdf` |
| `bibtex_extra` | month/pages parsed from CVF's own citation block on the same page (no extra request) — see [data-schema.md](data-schema.md#bibtex-generation) |
