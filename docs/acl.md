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
long/short) papers plus the industry track. Findings volumes are a separate
publication and are never included (enforced in code, regardless of the
cached labels); system demonstrations, tutorials, student research
workshops, workshops, and co-located events are excluded too.

On first run for a given year, the full track list is sent to Gemini (via
Vertex AI) for classification. The result is cached in
`data/cache/acl_tracks.json`. If the model mislabels a year, edit the cache
file directly and rerun — the cached result will be used as-is.

If the API call fails, a skeleton entry with all tracks set to
`is_full_regular: false` is written to the cache file, and the run is
aborted with instructions to label manually.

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
- **2026 abstracts**: the few missing from the source page were filled with
  GROBID (`abstract_source: grobid`).
