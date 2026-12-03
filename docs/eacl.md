# EACL (Conference of the European Chapter of the Association for Computational Linguistics)

## Source

All years: `https://aclanthology.org/events/eacl-[year]/`

## Dataset coverage

See the generated [coverage and quality report](../statistics.md) for the
actual current year range. EACL is not held every year; the Anthology lists
1983–1995 (odd years), 1999, 2003, 2006, 2009, 2012, 2014, 2017, 2021, 2023,
2024 and 2026.

**EACL 1997 is not scraped**: it was held jointly with ACL, and its only
volume (`P97-1`) is already in the [ACL](./acl.md) dataset as `acl/1997`.
Its cache entry marks every volume `false`, so a run finds no papers.

## Track filtering

Same policy as [ACL](./acl.md): the conference's own proceedings only —
main (or long/short) papers plus the industry track; never Findings, system
demonstrations, tutorials, student research workshops, workshops, or
co-located events (EACL 1999's CoNLL volume `W99-07` is excluded).

The labels in `$SCRAPER_DATA_ROOT/cache/eacl_tracks.json` were written by
rule from that policy on 2026-12-03, not by Gemini. Included volumes:
`E83-1` … `E95-1`, `E99-1`, `E03-1`, `E06-1`, `E09-1`, `E12-1`, `E14-1` +
`E14-4` (short papers), `E17-1` + `E17-2`, `2021.eacl-main`,
`2023.eacl-main`, `2024.eacl-long` + `-short`, `2026.eacl-long` + `-short` +
`-industry`. A year missing from the cache falls back to Gemini labeling;
edit the cache and rerun to correct a year.

## Data fields

Identical to [ACL](./acl.md#data-fields) (`bibtex_extra` comes from the
Anthology's BibTeX block on each paper page).

## Known issues

- Old volumes list section headings as entries without authors (e.g.
  EACL 1993 `E93-1001` "Contributed Papers"); the scraper skips them, so a
  year can have fewer records than volume entries.
- EACL 2003 lists four papers twice (`E03-1062/1063/1082/1083` repeat the
  title and first author of `E03-1019/1016/1015/1022` with a shorter PDF);
  the scraper keeps one record per title and first author.
- Years up to 2014 have no abstract on the Anthology page; they were filled
  from the PDFs with GROBID (`abstract_source: grobid`) on 2026-12-03. Papers
  whose scan yields no usable abstract keep `abstract: ""`.
