# UAI (Conference on Uncertainty in Artificial Intelligence)

## Sources

| Years | Source | Format |
|-------|--------|--------|
| 2015–2018 | `https://www.auai.org/uai[year]/` | Single accepted-papers page, all papers in one HTML table |
| 2019–present | `https://proceedings.mlr.press/` | One abstract page per paper |

### Legacy URLs (2015–2018)
- 2018: `https://www.auai.org/uai2018/accepted.php`
- 2017: `https://www.auai.org/uai2017/accepted.php`
- 2016: `https://www.auai.org/uai2016/proceedings.php`
- 2015: `https://www.auai.org/uai2015/acceptedPapers.shtml`

### MLR Press volumes (2019–present)
Known volume mappings (others discovered dynamically from the MLR Press main page):
- 2026: `v337`
- 2025: `v286`

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Data fields

| Field | 2015–2018 | 2019–present |
|-------|-----------|--------------|
| `id` | Numeric ID from page (e.g. `277`) | Paper slug (e.g. `kugelgen20a`) |
| `title` | ✓ | ✓ |
| `authors` | ✓ | ✓ |
| `abstract` | ✓ | ✓ |
| `pdf_url` | ✓ | ✓ |
| `url` | The paper's own PDF on `https://www.auai.org/` (auai.org has no per-paper HTML page for these years) | MLR Press abstract page |
| `year` | ✓ | ✓ |
| `bibtex_extra` | — | editor/volume/series/month/pages/organization parsed from PMLR's own citation block on the same page (no extra request) — see [data-schema.md](data-schema.md#bibtex-generation) |

## Scraper notes

- **2015–2016**: the HTML differs from 2017–2018 (different tags for the
  title, authors and PDF link).
- **2017–2018**: some rows have an award banner (`Best Student Paper`, etc.)
  in a leading `<h4>` before the title; `<h4>` elements wrapping award text
  are skipped.
