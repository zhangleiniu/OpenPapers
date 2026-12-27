# What belongs in the corpus

The tracks a scraper collects are past decisions, not the definition of the
corpus. Judge a group of papers by what the corpus is for: citation analysis,
research recommendation, and dataset work.

Proposed rule (2026-12-26, not yet confirmed by the maintainer):

1. Collect peer-reviewed full AI/ML papers that researchers are likely to cite.
2. File each paper once, under the venue that published it. A journal paper
   presented at a conference belongs to the journal.
3. Leave out abstracts, demos, tutorials, doctoral consortia, talks, and
   short versions of papers published elsewhere.
4. Record every group left out here or in the venue's page, with the reason.
   A group with no record is an open question, not an exclusion.

## Audit of 2026-12-26

Counts come from the official listings, matched to the corpus by title.

| Group | Papers | In corpus | Status |
|---|---:|---|---|
| Findings of ACL, EMNLP, NAACL, EACL, AACL/IJCNLP (2020–2026, 23 volumes) | 15,746 | None | Accepted 2026-12-26 as a separate venue; not yet collected. Replaces the 2026-11-02 decision to leave it out |
| TMLR (2022–2026) | 5,368 | None | Accepted; scraper added, [not yet collected](tmlr.md) |
| CVPR 2026 Findings | 941 | None | Accepted 2026-12-26 as a separate venue; not yet collected |
| IJCAI Survey Track (2018–2026) | 322 | None | Accepted 2026-12-26; not yet collected |
| NeurIPS 2021 Datasets and Benchmarks | 174 | None | Accepted 2026-12-26; not yet collected. Published on a separate site; the same track is collected from 2022 on |
| IJCAI special tracks (2018, 2019, 2020, 2022) | 157 | None | Accepted 2026-12-26; not yet collected. Special tracks of 2025 and 2026 are collected |
| ICLR Blogposts (2025, 2026) | 107 | None | Open. Not conventional papers |
| ECAI: PAIS (2023–2025) | 82 | None | Open. Applied full papers of a co-located conference |
| AAAI: IAAI and EAAI | Not counted | None | Open. Separate co-located conferences |
| IJCAI journal track and sister-conference papers | Not totalled | None | Leave out under rule 3. AAAI's journal track is collected, so the two venues differ |
| AAMAS: excluded sections | Not counted | None | Not checked: ifaamas.org did not respond |

No missing track was found in the NeurIPS (2022–2026), ICML (2021–2026) or
ICLR (2021–2026) conference schedules, apart from blog posts, education and
outreach posters, and papers published in journals or ReScience. Older years
of these venues, and tracks of COLT, UAI, AISTATS, ECCV, COLM and CoRL, were
not checked.

## How often uncollected venues are cited

References of 600 papers from 2026 (100 each, drawn at random from NeurIPS,
ICML, ICLR, CVPR, ACL and EMNLP), matched by venue name. The share is of papers
with at least one match; expect a few false matches.

| Venue | Papers citing it |
|---|---:|
| Findings (ACL family) | 36% |
| JMLR (collected, for comparison) | 18% |
| TMLR | 14% |
| TPAMI | 13% |
| ACM Multimedia | 10% |
| KDD | 10% |
| ICRA, IROS, RSS | 10% |
| WACV | 7% (24% of CVPR papers) |
| SIGGRAPH / TOG | 7% |
| SIGIR | 6% |
| Annals of Statistics | 3% |
