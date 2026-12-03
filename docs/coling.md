# COLING (International Conference on Computational Linguistics)

## Source

All years: `https://aclanthology.org/events/coling-[year]/`

## Dataset coverage

See the generated [coverage and quality report](../statistics.md). COLING is
biennial (1965 onward; 2025 followed 2024). The 2024 edition was held
jointly with LREC as LREC-COLING 2024; its main volume `2024.lrec-main` is
the official COLING 2024 proceedings and is included.

**Not scraped, because the same papers are already in the
[ACL](./acl.md) dataset:** COLING 1984 (`P84-1`, joint with ACL), COLING
1998 (COLING-ACL; `C98-1`/`C98-2` mirror `P98-1`/`P98-2`) and COLING 2006
(COLING/ACL, `P06-1`/`P06-2`). Their cache entries mark every volume
`false`, so a run finds no papers.

## Track filtering

Same policy as [ACL](./acl.md): the conference's own proceedings only —
main papers plus the industry track; never Findings, system
demonstrations, tutorials, workshops, or co-located events. COLING-specific
choices:

- Included: the poster volumes of 2008, 2010 and 2012 (`C08-2`, `C10-2`,
  `C12-2`: refereed papers in the conference's own proceedings; ACL 2006
  likewise includes the COLING/ACL poster volume) and all 79 COLING 1969
  preprint volumes.
- Excluded: `C82-2` ("Coling 1982 Abstracts", one- or two-page abstracts)
  and `C02-2` ("Project Notes").

The labels in `$SCRAPER_DATA_ROOT/cache/coling_tracks.json` were written by
rule from that policy on 2026-12-03, not by Gemini. A year missing from the
cache falls back to Gemini labeling; edit the cache and rerun to correct a
year.

## Data fields

Identical to [ACL](./acl.md#data-fields).

## Known issues

- Old volumes list indexes, prefaces, contents pages and "personal notes"
  as entries without authors; the scraper skips them, so a year can have
  fewer records than volume entries.
- A few papers are listed twice with the same title and first author
  (`C86-1065`, `C90-3006`, `C90-3059`, `C90-3091`, `C96-2176`, `C69-7001`);
  the scraper keeps one record per title and first author.
- Years up to 2016 have no abstract on the Anthology page; they were filled
  from the PDFs with GROBID (`abstract_source: grobid`) on 2026-12-03, after
  a quality gate. Many pre-2000 PDFs are scans without a usable text layer or
  with garbled OCR, so about 14% of COLING papers keep `abstract: ""`.
