# EACL (Conference of the European Chapter of the Association for Computational Linguistics)

## Source

All years: `https://aclanthology.org/events/eacl-[year]/`

## Dataset coverage

See the generated [coverage and quality report](../statistics.md) for the
actual current year range. EACL is not held every year (recent editions:
2014, 2017, 2021, 2023, 2024, 2026).

## Track filtering

Same as [ACL](./acl.md): the event's volume list is classified once by
Gemini (via Vertex AI) and cached in `data/cache/eacl_tracks.json`. Edit the
cache and rerun to correct a year. For EACL 2024 the model selected Volume 1
(long papers) and Volume 2 (short papers).

## Data fields

Identical to [ACL](./acl.md#data-fields) (`bibtex_extra` comes from the
Anthology's BibTeX block on each paper page).
