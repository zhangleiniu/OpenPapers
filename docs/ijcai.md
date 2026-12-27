# IJCAI (International Joint Conference on Artificial Intelligence)

## Source

Archival source: `https://www.ijcai.org/proceedings/[year]/`

For 2026, before that proceedings page exists, the scraper uses the official
conference accepted-paper page filtered to Main Track. It provides title,
authors, abstract, keywords, and the conference paper number, but no PDF URL;
the resulting records are provisional. Their IDs are
`{year}-accepted-{n}` because accepted-list numbers differ from proceedings
numbers; the earlier `{year}-{n}` form collided with archival IDs once the
archival merge kept them. IJCAI 2026's canonical records were renumbered to
the proceedings `{year}-{n}` form on 2026-10-19 (the accepted-list number is
kept in `source_ids.ijcai_accepted_list`).

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Track filtering

Collected: the main track, special tracks and the survey track. The survey
track and the special tracks of 2018, 2019, 2020 and 2022 were added on
2026-12-26, except for 2023, which is [held back](scope.md). Left out: demos, doctoral consortium,
invited and early-career overviews, and the short versions of journal and
sister-conference papers.

Each track is decided by `scrapers/track_policy.py` under the
[inclusion rule](scope.md): recorded decisions are fixed rules, and Gemini (via
Vertex AI) judges only names no rule covers. The decision and its reason are
cached in `data/cache/ijcai_tracks.json`; to correct one, edit the cache and rerun.
A track added to the page after its year was cached is judged on the next run.

An undecided track or a failed Gemini call stops the run and caches nothing.
Settle an undecided one by adding a rule and recording it in
[scope](scope.md).

The 2026 accepted-paper fallback does not use Gemini: the official page exposes
an explicit `main-track` filter and count.

## Data fields

| Field | Notes |
|-------|-------|
| `id` | Derived from URL: `{year}-{paper_number}` (e.g. `2024-42`) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | ✓ |
| `pdf_url` | ✓ |
| `bibtex_extra` | booktitle/editor/pages/doi/note fetched from the official "BibTeX" download link on the paper page (one extra request) — see [data-schema.md](data-schema.md#bibtex-generation) |

## Scraper notes

- **Crawl delay**: `ijcai.org` is the only archival host and its robots file
  sets `Crawl-delay: 10`, which the scraper honors, so a full year with PDFs
  (`python main.py ijcai <year> --require-complete`) takes a few hours.
