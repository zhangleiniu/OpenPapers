
# EMNLP (Conference on Empirical Methods in Natural Language Processing)

## Source

All years: `https://aclanthology.org/events/emnlp-[year]/`

## Dataset coverage

See the generated [coverage and quality report](../statistics.md) for the
actual current year range — it is the source of truth, not this file.

The `events/emnlp-[year]/` scheme works uniformly back to 1996, EMNLP's first
edition, confirmed by direct fetch.

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Track filtering

ACL Anthology event pages list many volumes per year — main proceedings,
workshops, tutorials, findings, system demonstrations, and co-located events.
Only the named conference's own proceedings are scraped: main (or
long/short) papers plus the industry track. Findings volumes belong to a
venue of their own (accepted 2026-12-26, not yet collected) and never count as
this venue, whatever the cache says. System demonstrations and tutorials are
left out; student research workshops, workshops and co-located conferences are
separate publications, still an [open question](scope.md).

Each volume is decided by `scrapers/track_policy.py` under the
[inclusion rule](scope.md): recorded decisions are fixed rules, and Gemini (via
Vertex AI) judges only names no rule covers. The decision and its reason are
cached in `data/cache/emnlp_tracks.json`; to correct one, edit the cache and rerun.
A volume added to the page after its year was cached is judged on the next run.

An undecided volume or a failed Gemini call stops the run and caches nothing.
Settle an undecided one by adding a rule and recording it in
[scope](scope.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | ACL Anthology paper ID (e.g. `2024.emnlp-main.1`) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | Source page; older years backfilled from the PDF by GROBID (`abstract_source: grobid`) |
| `pdf_url` | ✓ |
| `bibtex_extra` | editor/address/pages/doi/organization parsed from the Anthology's own BibTeX export block on the same page (no extra request) — see [data-schema.md](data-schema.md#bibtex-generation) |

## Scraper notes

- **Track classification and old years**: same as
  [ACL](acl.md#scraper-notes).

## Data notes

- **Track policy cleanup (2026-11-02)**: Findings records were removed from
  2020–2022 and 2025, and industry papers were added to 2022–2025.
- **GROBID abstracts (years through 2016)**: backfilled from the PDFs on
  2026-11-05 (`abstract_source: grobid`), by the procedure and with the text
  artifacts described in [ACL's data notes](acl.md#data-notes). The remaining
  empty abstracts are mostly papers without one and image-only or garbled
  PDFs.
