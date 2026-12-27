# NAACL (Annual Conference of the North American Chapter of the Association for Computational Linguistics)

## Source

All years: `https://aclanthology.org/events/naacl-[year]/`

## Dataset coverage

See the generated [coverage and quality report](../statistics.md) for the
actual current year range — it is the source of truth, not this file. NAACL
is not held every year.

NAACL's first edition was 2000 (as the combined "ANLP-NAACL 2000"); the
`events/naacl-[year]/` scheme works uniformly back to it, confirmed by direct
fetch. Per the ACL Anthology's own venue index, NAACL was historically held
in 2000, 2001, 2003, 2004, 2006, 2007, 2009, 2010, 2012, and then the
2013+ pattern already reflected in this dataset — i.e. no edition in 2002,
2005, 2008, 2011, matching the same held/skipped pattern seen from 2013
onward.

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
cached in `data/cache/naacl_tracks.json`; to correct one, edit the cache and rerun.
A volume added to the page after its year was cached is judged on the next run.

An undecided volume or a failed Gemini call stops the run and caches nothing.
Settle an undecided one by adding a rule and recording it in
[scope](scope.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | ACL Anthology paper ID (e.g. `2024.naacl-long.1`) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | Source page; older years backfilled from the PDF by GROBID (`abstract_source: grobid`) |
| `pdf_url` | ✓ |
| `bibtex_extra` | editor/address/pages/doi/organization parsed from the Anthology's own BibTeX export block on the same page (no extra request) — see [data-schema.md](data-schema.md#bibtex-generation) |

## Scraper notes

- **Track classification and old years**: same as
  [ACL](acl.md#scraper-notes).

## Data notes

- **Editions**: NAACL is not held every year; the generated report lists the
  actual years, so do not infer missing editions from a range.
- **GROBID abstracts (years through 2012)**: backfilled from the PDFs on
  2026-11-05 (`abstract_source: grobid`), by the procedure and with the text
  artifacts described in [ACL's data notes](acl.md#data-notes). The remaining
  empty abstracts are mostly papers without one and image-only or garbled
  PDFs.
