# What belongs in the corpus

The tracks a scraper collects are past decisions, not the definition of the
corpus. Judge a group of papers by what the corpus is for: citation analysis,
research recommendation, and dataset work.

Rule (confirmed by the maintainer on 2026-12-26):

1. Collect peer-reviewed full AI/ML papers that researchers are likely to cite.
2. File each paper once, under the venue that published it. A journal paper
   presented at a conference belongs to the journal.
3. Leave out abstracts, demos, tutorials, doctoral consortia, talks, and
   short versions of papers published elsewhere.
4. Record every group left out here or in the venue's page, with the reason.
   A group with no record is an open question, not an exclusion.

The ACL-family, IJCAI and AAAI scrapers apply this through
`scrapers/track_policy.py`: decisions recorded here are fixed rules there, and
Gemini judges only track names no rule covers. When it is not sure, the run
stops for a maintainer's decision. Labels cached for earlier years are kept
until a change to them is approved.

## Audit of 2026-12-26

Counts come from the official listings, matched to the corpus by title.

| Group | Papers | In corpus | Status |
|---|---:|---|---|
| Findings of ACL, EMNLP, NAACL, EACL, AACL/IJCNLP (2020–2026, 23 volumes) | 15,746 | 14,865 | Accepted 2026-12-26 as a [separate venue](aclfindings.md). Collected except 2021 (881), held back until one missing abstract is settled. Replaces the 2026-11-02 decision to leave it out |
| TMLR (2022–2026) | 5,369 | All | Accepted and [collected](tmlr.md) 2026-12-26 |
| CVPR 2026 Findings | 941 | All | Accepted and collected 2026-12-26 as a [separate venue](cvprfindings.md) |
| IJCAI Survey Track (2018–2026) | 322 | All but 2023 | Accepted 2026-12-26. 2023 is held back: see the note below |
| NeurIPS 2021 Datasets and Benchmarks | 174 | All | Accepted and collected 2026-12-26. Published on a separate site; the same track is collected from 2022 on |
| IJCAI special tracks (2018, 2019, 2020, 2022) | 157 | All | Accepted and collected 2026-12-26. Special tracks of the other years are collected too |
| ICLR Blogposts (2025, 2026) | 107 | None | Open. Not conventional papers |
| ECAI: PAIS (2023–2025) | 82 | None | Open. Applied full papers of a co-located conference |
| AAAI: IAAI and EAAI | Not counted | None | Open. Separate co-located conferences |
| IJCAI journal track and sister-conference papers | Not totalled | None | Leave out under rule 3. AAAI's journal track is collected, so the two venues differ |
| Workshops and conferences co-located with the ACL family (WMT, CoNLL, *SEM, IWSLT and others) | About 700 volumes | None | Open. Peer-reviewed, but separate publications |
| ACL-family student research workshops | 43 volumes | None | Open |
| ACL poster and demo volumes of 2003, 2004, 2005 and 2007 (`P03-2`, `P04-3`, `P05-3`, `P07-2`) | 161 | 31 (2005) | Accepted 2026-12-26. 2003, 2004 and 2007 are held back: see the note below. Short papers and demos in one volume |
| IJCAI 2023 "AI for Good - Projects" | 8 | None | Accepted 2026-12-26; held back with the rest of IJCAI 2023, see the note below |
| IJCAI Early Career | Not totalled | None | Leave out under rule 1: researchers' overviews of their own work |
| COLING 1969: two collections of abstracts | 19 | None | Leave out (decided 2026-12-26); removed the same day, see [known issues](known-issues.md). Its index and bulletins never had records |
| AAAI: journal track, senior member papers, new faculty highlights | Not counted | All | Open. Partly short versions or overviews, which rule 3 leaves out elsewhere |
| AAMAS: excluded sections | Not counted | None | Not checked: ifaamas.org did not respond |

Held back (2026-12-26): a year is added only when it validates without any
issue. IJCAI 2023 (41 new papers) contains `2023-500`, whose official PDF is
truncated ([known issues](known-issues.md)). ACL 2003, 2004 and 2007 (130 new
papers) contain 7, 6 and 4 papers without an abstract, 10 of them already in
the corpus; most have a PDF without readable text.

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
