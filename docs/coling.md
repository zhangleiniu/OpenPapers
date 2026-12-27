# COLING (International Conference on Computational Linguistics)

## Source

All years: `https://aclanthology.org/events/coling-[year]/`

## Dataset coverage

See the generated [coverage and quality report](../statistics.md). COLING has
usually been biennial. The 2025 edition followed the 2024 edition, held
jointly with LREC as LREC-COLING 2024; its main volume `2024.lrec-main` is
the official COLING 2024 proceedings and is included.

**Not scraped, because the same papers are already in the
[ACL](./acl.md) dataset:** COLING 1984 (`P84-1`, joint with ACL), COLING
1998 (COLING-ACL; `C98-1`/`C98-2` mirror `P98-1`/`P98-2`) and COLING 2006
(COLING/ACL, `P06-1`/`P06-2`). Their cache entries mark every volume
`false`, so a run finds no papers.

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Track filtering

Same policy as [ACL](./acl.md): the conference's own proceedings only —
main papers plus the industry track; never Findings, system
demonstrations, tutorials, workshops, or co-located events. COLING-specific
choices:

- Included: the poster volumes of 2008, 2010 and 2012 (`C08-2`, `C10-2`,
  `C12-2`: refereed papers in the conference's own proceedings; ACL 2006
  likewise includes the COLING/ACL poster volume) and the COLING 1969
  preprint volumes.
- Excluded: the two COLING 1969 abstract collections (`C69-62`, `C69-69`),
  its index and bulletins (`C69-77` to `C69-79`), `C82-2` ("Coling 1982 Abstracts", one- or two-page abstracts)
  and `C02-2` ("Project Notes").

The labels in `$SCRAPER_DATA_ROOT/cache/coling_tracks.json` were written by
rule from that policy on 2026-12-03, not by Gemini. A year missing from the
cache is decided as described for [ACL](./acl.md#track-filtering).

## Data fields

Identical to [ACL](./acl.md#data-fields).

## Scraper notes

- **Authorless entries**: old volumes list indexes, prefaces, contents pages
  and "personal notes" as entries without authors. The scraper skips them, so
  a year can have fewer records than volume entries.
- **Repeated entries**: an entry with the same title and first author as an
  earlier one is dropped.

## Data notes

- **GROBID abstracts**: the Anthology has no abstracts for years up to 2016;
  they were filled from the PDFs with GROBID (`abstract_source: grobid`) on
  2026-12-03, after a quality check. Many pre-2000 PDFs are scans with no
  usable text layer or with garbled OCR, so about 14% of COLING papers keep
  `abstract: ""`.
