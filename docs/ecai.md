# ECAI (European Conference on Artificial Intelligence)

## Source

Official open-access proceedings published by IOS Press in the *Frontiers in
Artificial Intelligence and Applications* (FAIA) series:

| Step | URL |
|------|-----|
| Volume listing (25/page) | `https://ebooks.iospress.nl/volume/[slug]?page=N` |
| Article (abstract, DOI) | `https://ebooks.iospress.nl/volumearticle/[id]` |
| PDF | `POST https://ebooks.iospress.nl/Download/Pdf` with `id=[id]` |

Configured years: 2006, 2008, 2010, 2012, 2014, 2016, 2020, 2023, 2024, 2025.
ECAI 2018, 2022 and 2026 were held jointly with IJCAI (see [IJCAI](./ijcai.md));
there was no separate 2019/2021 edition. Add new volume slugs to `_VOLUMES`
in `scrapers/ecai.py`.

## Dataset coverage

See the generated [coverage and quality report](../statistics.md).

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Track filtering

The listing marks sections with authorless divider entries. Entries in
sections named front matter, "Frontiers in AI" / "Frontiers of Artificial
Intelligence" (invited keynote papers; the latter is ECAI 2012's name), journal track,
demo track, PAIS (*Prestigious Applications of Intelligent Systems*, a
co-located conference), short papers/posters/extended abstracts, doctoral,
workshops, tutorials, or indexes are excluded, and so is any entry shorter
than 5 pages. ECAI 2025: 623 main-track papers out of 715 listing entries.

## Data fields

| Field | Notes |
|-------|-------|
| `id` | DOI suffix (e.g. `FAIA250778`) |
| `title`, `authors`, `abstract` | ✓ |
| `track` | Section divider (e.g. "Machine Learning") |
| `pdf_url` | Informational; the download is a form POST using `article_id` |
| `bibtex_extra` | series, FAIA volume, pages, DOI |

One extra request per paper (the article page), at 1 request/second.
