# ACL Findings (Findings of the Association for Computational Linguistics)

## Source

| Step | URL |
|------|-----|
| All years → volumes | `https://aclanthology.org/venues/findings/` |
| Volume | `https://aclanthology.org/volumes/[year].findings-[conference]/` (2020+) |
| Paper | `https://aclanthology.org/[id]/` (parsed exactly like ACL papers) |

Findings is a publication of its own for papers accepted at ACL, EMNLP, NAACL,
EACL and AACL/IJCNLP but not in the main proceedings. It is a separate venue
here, not part of those conferences (decided 2026-12-26, [scope](scope.md)).

Every paper of every volume is included, so there is no track filtering and no
Gemini/Vertex AI dependency. Front matter (`*.0`) is excluded by ID. A page
that cannot be read, or a volume without papers, stops the year instead of
leaving a volume out.

## Dataset coverage

See the generated [coverage and quality report](../statistics.md). The year is
the Anthology volume year. New volumes appear several times a year, one per
conference.

Paper-level exceptions (papers without a valid PDF, replacement PDFs,
removed or merged records) and editions not collected are listed in
[known issues](known-issues.md).

## Data fields

| Field | Notes |
|-------|-------|
| `id` | Anthology ID (e.g. `2024.findings-acl.1`); it names the conference |
| `title`, `authors`, `pdf_url` | ✓ |
| `abstract` | Missing on some Anthology pages, including the whole `2021.findings-acl` volume; see below |
| `bibtex` | `@inproceedings`; `booktitle` names the conference |
| `bibtex_extra` | booktitle/editor/pages/doi/address/organization from the Anthology's BibTeX block |

## Scraper notes

- **Volumes are selected by ID**: `2025.findings-ijcnlp` is listed under the
  title of the main conference, so a title match would miss it.

## Data notes

- **Abstracts not on the source page**: filled from the PDFs on 2026-12-26 with
  GROBID (`abstract_source: grobid`), by the procedure and with the text
  artifacts described in [ACL's data notes](acl.md#data-notes): 38 in 2023, 62
  in 2024, 20 in 2025 and 14 in 2026. That procedure's check does not notice an
  abstract that stops too early, so each was also compared with the length of
  the PDF's abstract, and the suspects were read.
- **2021 is not in the corpus yet** (881 papers): the PDF of
  `2021.findings-acl.232` has no text layer, so its abstract is still missing.
