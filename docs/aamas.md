# AAMAS (International Conference on Autonomous Agents and Multiagent Systems)

## Source

Official IFAAMAS open-access proceedings, one contents page per year:
`https://www.ifaamas.org/Proceedings/aamas[year]/forms/contents.htm`
(verified for 2013–2026). Each entry links its PDF and gives its start page;
there is no per-paper HTML page.

## Track filtering

Rule-based on section headings (no LLM). Sections whose heading matches
keynote/invited talks, extended abstracts/posters, demos, doctoral
consortium, dissertation awards, Blue Sky Ideas, JAAMAS or AAAI journal
tracks, tutorials, workshops, competitions, or panels are excluded. What
remains is "Full Research Papers" / "Research Paper Track" (2019+) or the
per-session full-paper sections of older years.

## Data fields

| Field | Notes |
|-------|-------|
| `id` | PDF file stem (e.g. `p407`, `NLVD8864`) |
| `title`, `authors`, `pdf_url` | ✓ (affiliations dropped) |
| `track` | Section heading |
| `abstract` | **Empty** — not published on the contents page. Fill from PDFs with `--enrich-missing` after GROBID processing |
| `bibtex_extra` | booktitle (edition-specific), pages (end page = next entry's start − 1), address |

## Known issues

- Abstracts require the GROBID/Nougat fallback, so use
  `--completeness-level announced` for an initial `--require-complete` run.
- The last paper in the proceedings gets a single start page.
