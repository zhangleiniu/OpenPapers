# AAAI (AAAI Conference on Artificial Intelligence)

## Source

All years: `https://ojs.aaai.org/index.php/AAAI/issue/archive/`

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Architecture

AAAI proceedings are published as multiple OJS journal issues per year
(e.g. "Technical Tracks Vol. 1–5", plus mixed issues containing IAAI/EAAI/
student content). Scraping requires two levels of LLM filtering:

**Level 1 — Issue filtering** (`data/cache/aaai_pages.json`):
Gemini identifies which issues belong to a given year's main program.
The archive page is checked for freshness on every run; only new issues
(prepended to the archive since the last run) are re-labelled, so
incremental runs are cheap.

**Level 2 — Section filtering** (`data/cache/aaai_tracks.json`):
For each relevant issue, Gemini identifies which sections contain regular
AAAI full papers, excluding IAAI, EAAI, student abstracts, demonstrations,
etc. Section labels are cached per issue URL and never recomputed.

To correct a mislabeled issue or section, edit the relevant cache file
directly and rerun — cached entries are used as-is.

## Data fields

| Field | Notes |
|-------|-------|
| `id` | OJS article ID from URL (e.g. `12345`) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | ✓ |
| `issue` | Issue title (e.g. `Vol. 38 No. 16: AAAI-24 Technical Tracks`) |
| `section` | Section/track name within the issue |
| `pdf_url` | ✓ |
| `bibtex_extra` | volume/number/pages/doi fetched from the OJS citation-style-language BibTeX export (one extra request). AAAI's OJS models proceedings as a journal and exports `@article`; we keep the fields but not the entry type, so the paper still renders as our uniform `@inproceedings` — see [data-schema.md](data-schema.md#bibtex-generation) |

## Scraper notes

- **LLM classification**: Gemini classifies issues and sections, so results
  can vary between runs. If a paper count differs from an earlier download,
  compare the classification caches.
- **504 timeouts**: `ojs.aaai.org` can time out on large issue pages (260+
  papers), and that run loses the whole section. A rerun usually recovers it.
