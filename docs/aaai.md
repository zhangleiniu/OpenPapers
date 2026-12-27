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
Gemini skips an issue only when its title shows that nothing in it can be an
AAAI paper (IAAI or EAAI only, student or demonstration issues); issues it is
unsure about are kept for level 2. The archive page is checked for freshness on
every run, and only new issues are labelled.

**Level 2 — Section filtering** (`data/cache/aaai_tracks.json`):
Each section is decided by `scrapers/track_policy.py` under the
[inclusion rule](scope.md): recorded decisions are fixed rules, and Gemini
judges only names no rule covers. Decisions are cached per issue URL with their
reason. An undecided section or a failed call stops the run and caches nothing
for that issue.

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
| `bibtex_extra` | volume/number/pages/doi from the article page's `citation_*` meta tags. They match the OJS BibTeX export, which the site limits to a few requests. The paper renders as our uniform `@inproceedings` — see [data-schema.md](data-schema.md#bibtex-generation) |

## Scraper notes

- **LLM classification**: Gemini classifies issues and sections, so results
  can vary between runs. If a paper count differs from an earlier download,
  compare the classification caches.
- **Unreadable issues stop the run**: `ojs.aaai.org` can time out on large
  issue pages (260+ papers). If an archive page or a relevant issue cannot be
  read or labelled, the scraper raises an error naming it and caches nothing
  for it; rerun to continue.
- **Section names are matched with whitespace collapsed**: some names contain
  double spaces (`AAAI Technical Track on  Machine Learning II`), which the
  LLM may not echo back.
- **Bot challenge and rate limits**: the site serves an Anubis challenge page,
  with HTTP 200, to browser-like User-Agents, so this scraper sends a plain
  client User-Agent and treats a challenge page as a failed request. Bursts
  of requests lead to 429 and then to a temporary 403 block, so requests start
  at least 3 seconds apart (two requests per paper).
- **Missing-issue check**: `validate_year.py` and
  `generate_statistics.py --check` fail when an issue number is absent, or when
  the caches list a main-conference issue the corpus lacks. Issues without
  main-conference papers are recognized from `aaai_tracks.json`; add one that
  was never labelled to `EXCLUDED_ISSUES` in `postprocessing/aaai_issues.py`.
