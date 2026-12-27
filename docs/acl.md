# ACL (Annual Meeting of the Association for Computational Linguistics)

## Source

All years: `https://aclanthology.org/events/acl-[year]/`

## Dataset coverage

See the generated [coverage and quality report](../statistics.md) for the
actual current year range — it is the source of truth, not this file.

The `events/acl-[year]/` scheme works back to 1979 (the 17th annual
meeting). The Anthology lists the first meeting’s proceedings under
[EarlyMT](https://aclanthology.org/events/earlymt-1963/). Coverage of the
1963–1978 meetings would need a separate scraping approach.

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Track filtering

ACL Anthology event pages list many volumes per year — main proceedings,
workshops, tutorials, findings, system demonstrations, and co-located events.
Only the named conference's own proceedings are scraped: main (or
long/short) papers plus the industry track. Findings volumes belong to a
venue of their own, [ACL Findings](aclfindings.md), and never count as
this venue, whatever the cache says. System demonstrations and tutorials are
left out; student research workshops, workshops and co-located conferences are
separate publications, still an [open question](scope.md).

Each volume is decided by `scrapers/track_policy.py` under the
[inclusion rule](scope.md): recorded decisions are fixed rules, and Gemini (via
Vertex AI) judges only names no rule covers. The decision and its reason are
cached in `data/cache/acl_tracks.json`; to correct one, edit the cache and rerun.
A volume added to the page after its year was cached is judged on the next run.

An undecided volume or a failed Gemini call stops the run and caches nothing.
Settle an undecided one by adding a rule and recording it in
[scope](scope.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | ACL Anthology paper ID (e.g. `P10-1002`) |
| `title` | ✓ |
| `authors` | ✓ |
| `abstract` | Source page, with GROBID/Nougat fallback when absent |
| `pdf_url` | ✓ |
| `bibtex_extra` | editor/address/pages/doi/organization parsed from the Anthology's own BibTeX export block on the same page (no extra request) — see [data-schema.md](data-schema.md#bibtex-generation) |

## Scraper notes

- **Track classification**: an uncached year needs Vertex AI ADC. If the call
  fails, review the generated all-false cache by hand before rerunning.
- **Old years**: many papers through 2016 lack a source-page abstract, so a
  fresh scrape can fail `--require-complete` at the default `archival` level.
  Scrape with `--completeness-level announced`, run GROBID
  over the PDFs into `grobid_output/`, then backfill with `--enrich-missing`
  or `postprocessing/backfill_missing_metadata_fields.py`.

## Data notes

- **Industry track**: included in every year the Anthology lists one; ACL
  2024 has none.
- **GROBID abstracts (years through 2016)**: backfilled from the PDFs on
  2026-11-05 with GROBID 0.9.1 header parsing and
  `postprocessing/backfill_missing_metadata_fields.py --abstract`
  (`abstract_source: grobid`). The text is GROBID's unmodified output and can
  keep footnote markers or a mis-joined hyphen (`stateof-the-art`). An
  abstract that failed a check against the PDF text (garbled text layer, no
  Abstract heading so the first body paragraph was taken, truncation) was not
  written; its TEI is kept under `grobid_output_rejected/`, where the backfill
  cannot read it. The remaining empty abstracts are mostly papers without
  one, image-only scans and OCR-damaged 1980s–1990s scans.
- **Poster and demo volumes**: the 31 papers of `P05-3` were added on
  2026-12-26, and the 39 of `P03-2`, 34 of `P04-3` and 57 of `P07-2` on
  2026-12-27, with GROBID abstracts except for the papers listed in
  [known issues](known-issues.md).
- **Abstracts read from the page image**: 13 papers of 2003 and 2004 have a
  garbled or missing text layer. Their abstracts were transcribed from the
  rendered first page on 2026-12-27 (`abstract_source: pdf_image`) and checked
  against a separate OCR reading; see [known issues](known-issues.md).
- **2026 abstracts**: the few missing from the source page were filled with
  GROBID (`abstract_source: grobid`).
