# Known issues

This page records known paper-level exceptions in the canonical corpus. It
covers missing or invalid PDFs, replacement PDFs and abstracts, and records
that were removed, merged or kept despite a caveat. It also records known
gaps in edition coverage.

Counts per year (missing PDFs, invalid PDFs, missing abstracts) are in the
generated [coverage and quality report](../statistics.md). Scraper behavior
and venue-wide data caveats are in each venue's page.

An ID is the record's `id` field in the metadata JSON; its form depends on
the source (a PMLR slug, an ACL Anthology ID, an OpenReview ID, a NeurIPS
hash, ...) and it is unique only within a venue and year. The links point to
the source record or to the proceedings listing when there is no individual
paper page.

For every paper without a valid PDF, `python postprocessing/generate_statistics.py --check`
requires a row in the first table with its venue, year and backticked `id`
in the corresponding columns. Remove the row once the corpus has a valid PDF.

## Papers without a valid PDF

"Missing" means no PDF is stored. "Truncated" means the file lacks the
trailing `%%EOF` marker (see [validation](validation.md)). Every paper below
still has a record in the corpus.

| Venue | Year | ID | Title | Problem | Status |
|---|---:|---|---|---|---|
| AAMAS | 2019 | [`p1207`](https://www.ifaamas.org/Proceedings/aamas2019/forms/contents.htm) | Maximizing the Spread of an Opinion when Tertium Datur Est | Missing. The listed PDF returned 404 in the 2026-12-03 check. | No replacement identified in that check. |
| AAMAS | 2019 | [`p1216`](https://www.ifaamas.org/Proceedings/aamas2019/forms/contents.htm) | Obtaining Costly Unverifiable Valuations from a Single Agent | Missing. The listed PDF returned 404 in the 2026-12-03 check. | The authors posted an [expanded version on arXiv](https://arxiv.org/abs/1804.08314). |
| AAMAS | 2019 | [`p1261`](https://www.ifaamas.org/Proceedings/aamas2019/forms/contents.htm) | Extracting Dialogical Explanations for Review Aggregations with Argumentative Dialogical Agents | Missing. The listed PDF returned 404 in the 2026-12-03 check. | King's College London hosts an [accepted author manuscript](https://kclpure.kcl.ac.uk/portal/en/publications/extracting-dialogical-explanations-for-review-aggregations-with-a/). |
| AAMAS | 2019 | [`p1270`](https://www.ifaamas.org/Proceedings/aamas2019/forms/contents.htm) | Gradual Semantics Accounting for Varied-Strength Attacks | Missing. The listed PDF returned 404 in the 2026-12-03 check. | No replacement identified in that check. |
| ACL | 1979 | [`P79-1024`](https://aclanthology.org/P79-1024/) | An Application of Automated Language Understanding Techniques to the Generation of Data Base Elements | Missing. The Anthology record has no PDF link, and the [conventional PDF URL](https://aclanthology.org/P79-1024.pdf) returns 404. | No replacement identified. |
| AISTATS | 1999 | [`viswanathan99a`](https://proceedings.mlr.press/r2/viswanathan99a.html) | A Note on the Comparison of Polynomial Selection Methods | Missing. The PMLR PDF returns 404. | No replacement identified. |
| AISTATS | 1999 | [`oates99a`](https://proceedings.mlr.press/r2/oates99a.html) | Efficient Mining of Statistical Dependencies | Missing. The PMLR PDF returns 404. | IJCAI [published a same-title paper](https://ijcai.org/proceedings/1999/113) by the same authors. The workshop version remains unverified. |
| AISTATS | 1999 | [`ghosh99a`](https://proceedings.mlr.press/r2/ghosh99a.html) | Model choice: A minimum posterior predictive loss approach | Missing. The PMLR PDF returns 404. | A [same-title 1998 Biometrika article](https://www.microsoft.com/en-us/research/wp-content/uploads/2017/01/gelfand_biometrika_1998.pdf) exists. The workshop version remains unverified. |
| ECCV | 2026 | [`189_ECCV_2026_paper`](https://eccv.ecva.net/virtual/2026/poster/3172) | Same Person, Different Depiction: Counterfactual Evaluation of Vision-Language Models on Individuals with Limb Deficiencies | Truncated. The virtual-site download lacks the trailing PDF marker. | Springer lists the [archival chapter](https://doi.org/10.1007/978-3-032-36969-7_37). The [ECVA open-access mirror](https://www.ecva.net/papers.php) has yet to list 2026. |
| ECCV | 2026 | [`1507_ECCV_2026_paper`](https://eccv.ecva.net/virtual/2026/poster/3451) | OmniSch: A Multimodal PCB Schematic Benchmark For Structured Diagram Visual Reasoning | Truncated at the virtual-site source. | The [author project](https://www.omnisch.com/) links a preprint. |
| ECCV | 2026 | [`4160_ECCV_2026_paper`](https://eccv.ecva.net/virtual/2026/poster/4028) | A²-Edit: Precise Reference-Guided Image Editing of Arbitrary Objects and Ambiguous Masks | Truncated at the virtual-site source. | An earlier preprint was identified in the 2026-11-03 check. |
| ECCV | 2026 | [`7569_ECCV_2026_paper`](https://eccv.ecva.net/virtual/2026/poster/4816) | SA-V2V: Training-Free Subject-Aware Video-to-Video Personalization | Truncated at the virtual-site source. | The [author project](https://parksoobin1219.github.io/SA-V2V/) now links an arXiv copy. Its camera-ready status remains unverified. |
| ECCV | 2026 | [`12161_ECCV_2026_paper`](https://eccv.ecva.net/virtual/2026/poster/5670) | Steering 3D Generations: Preference Alignment via Direct Reward and Preference Optimization | Truncated at the virtual-site source. | No open camera-ready replacement identified. |
| IJCAI | 2023 | [`2023-500`](https://www.ijcai.org/proceedings/2023/500) | Multi-Task Learning via Time-Aware Neural ODE | Truncated. The [proceedings download](https://ijcai.org/proceedings/2023/0500.pdf) ends mid-`startxref`. | No replacement identified. |
| NAACL | 2001 | [`N01-1022`](https://aclanthology.org/N01-1022/) | Refining Tabular Parsers for TAGs | Missing. The Anthology record has no PDF link, and the [conventional PDF URL](https://aclanthology.org/N01-1022.pdf) returns 404. | The author posted [full text on ResearchGate](https://www.researchgate.net/publication/220816768_Refining_Tabular_Parsers_for_TAGs). Its downloadable PDF remains unverified. |
| NeurIPS | 2012 | [`12780ea688a71dabc284b064add459a4`](https://papers.nips.cc/paper_files/paper/2012/hash/12780ea688a71dabc284b064add459a4-Abstract.html) | A dynamic excitatory-inhibitory network in a VLSI chip for spiking information reregistrations | Missing. The proceedings PDF returns 404. | No replacement identified; a formerly indexed CiteSeerX copy is gone. |

## PDFs from a non-official copy

The corpus stores a replacement PDF for each of these papers. The table
records the copy in use and why it was chosen.

| Venue | Year | ID | Title | PDF used | Why |
|---|---:|---|---|---|---|
| AAMAS | 2023 | [`p58`](https://www.ifaamas.org/Proceedings/aamas2023/forms/contents.htm) | EXPODE: EXploiting POlicy Discrepancy for Efficient Exploration in Multi-agent Reinforcement Learning | The ACM Digital Library copy of the proceedings ([`10.5555/3545946.3598619`](https://doi.org/10.5555/3545946.3598619)) | The contents page links `p58.pdf`, which returns 404 (IFAAMAS holds the paper as `p59.pdf`), and ifaamas.org was unreachable on 2026-12-19 |
| AISTATS | 2018 | [`derezinski18a`](https://proceedings.mlr.press/v84/derezinski18a.html) | Subsampling for Ridge Regression via Regularized Volume Sampling | arXiv `1710.05110` | The PMLR PDF answers 404 |
| COLT | 2013 | [`Telgarsky13`](https://proceedings.mlr.press/v30/Telgarsky13.html) | Boosting with the Logistic Loss is Consistent | arXiv `1305.2648` | The PMLR PDF answers 404 |
| CoRL | 2026 | [`S3FVTypVnZ`](https://openreview.net/forum?id=S3FVTypVnZ) | UniLatent: Cross-Embodiment Transfer via Latent Observation Alignment | arXiv `2611.10061` | The accepted OpenReview note has no PDF attachment |
| ECCV | 2026 | [`5826_ECCV_2026_paper`](https://eccv.ecva.net/virtual/2026/poster/4420) | Weight-Space Mixture-of-Experts for Implicit Neural Representation Classification | arXiv `2607.29463v1` (labelled "ECCV 2026" by its authors) | The source PDF is truncated |
| ECCV | 2026 | [`7104_ECCV_2026_paper`](https://eccv.ecva.net/virtual/2026/poster/4703) | LineGraph2Road: Structural Graph Reasoning on Line Graphs for Road Network Extraction | arXiv `2602.23290v2` (camera-ready with the supplementary appended) | The source PDF is truncated |
| EMNLP | 2022 | [`2022.emnlp-main.804`](https://aclanthology.org/2022.emnlp-main.804/) | Efficient Large Scale Language Modeling with Mixtures of Experts | arXiv `2112.10684` | The Anthology [PDF URL](https://aclanthology.org/2022.emnlp-main.804.pdf) currently serves a different paper, [`2022.emnlp-main.616`](https://aclanthology.org/2022.emnlp-main.616/). |
| NeurIPS | 2012 | [`9e7ba617ad9e69b39bd0c29335b79629`](https://papers.nips.cc/paper_files/paper/2012/hash/9e7ba617ad9e69b39bd0c29335b79629-Abstract.html) | An Integer Optimization Approach to Associative Classification | [The authors' MIT-hosted copy](https://www.mit.edu/~dbertsim/papers/Machine%20Learning%20under%20a%20Modern%20Optimization%20Lens/An%20Integer%20Optimization%20Approach%20to%20Associative%20Classification.pdf) | The proceedings PDF answers 404 |

The records carry `pdf_source` (`acm`, `arxiv` or `author`), except the two ECCV
papers, whose `pdf_url` points at arXiv through `_PDF_URL_OVERRIDES` in
`scrapers/eccv.py`. CoRL's fallback is `pdf_fallbacks` in `scrapers/corl.py`.

## Abstracts not from the source page

Paper-level cases only. Abstracts backfilled in bulk with GROBID
(`abstract_source: grobid`) are described in the data notes of
[ACL](acl.md#data-notes), [EMNLP](emnlp.md#data-notes),
[NAACL](naacl.md#data-notes), [EACL](eacl.md#data-notes),
[COLING](coling.md#data-notes) and [AAMAS](aamas.md#data-notes). Other missing
abstracts appear in [statistics.md](../statistics.md). The erratum below is
a validator exception.

| Venue | Year | ID | Title | Abstract |
|---|---:|---|---|---|
| EMNLP | 2024 | [`2024.emnlp-industry.61`](https://aclanthology.org/2024.emnlp-industry.61/) | Intelligent Predictive Maintenance RAG framework for Power Plants: Enhancing QA with StyleDFS and Domain Specific Instruction Tuning | Copied from the PDF's first page (`abstract_source: pdf_text`) |
| EMNLP | 2024 | [`2024.emnlp-industry.67`](https://aclanthology.org/2024.emnlp-industry.67/) | MARS: Multilingual Aspect-centric Review Summarisation | Copied from the PDF's first page (`abstract_source: pdf_text`) |
| NeurIPS | 2012 | [`12780ea688a71dabc284b064add459a4`](https://papers.nips.cc/paper_files/paper/2012/hash/12780ea688a71dabc284b064add459a4-Abstract.html) | A dynamic excitatory-inhibitory network in a VLSI chip for spiking information reregistrations | From the printed conference book (`abstract_source: conference_book`) |
| NeurIPS | 2012 | [`9e7ba617ad9e69b39bd0c29335b79629`](https://papers.nips.cc/paper_files/paper/2012/hash/9e7ba617ad9e69b39bd0c29335b79629-Abstract.html) | An Integer Optimization Approach to Associative Classification | Extracted from the authors' PDF (`abstract_source: grobid`) |
| TACL | 2026 | [`2026.tacl-1.119`](https://aclanthology.org/2026.tacl-1.119/) | Erratum: Language Models Can Resolve Reference Compositionally, But It’s Not Their Native Strength: The Case of the Personal Relation Task | None: an Anthology erratum, which the validator allows to have no abstract |

## Removed, merged or questionable records

| Venue | Year | ID | Title | What happened |
|---|---:|---|---|---|
| NeurIPS | 2026 | [`SgCKaaYRfX`](https://openreview.net/forum?id=SgCKaaYRfX) | Grounding Driving VLA via Inverse Kinematics | **Removed** with its PDF on 2026-12-19 after the maintainer treated it as withdrawn. On that date the authenticated OpenReview API returned 403 and the conference schedule omitted it. Its code repository had closed on 2026-12-09. |
| NeurIPS | 2026 | [`AcrP0wGLpF`](https://openreview.net/forum?id=AcrP0wGLpF) | RINO: Renormalization Group Distillation with No Labels | **Kept** on the strength of the OpenReview acceptance. It was absent from the conference schedule on 2026-12-19. |
| AISTATS | 1995 | [`fisher95a`](https://proceedings.mlr.press/r0/fisher95a.html) | Frontmatter | **Kept** as a separate front-matter record |
| AISTATS | 1995 | [`fisher95b`](https://proceedings.mlr.press/r0/fisher95b.html) | Index | **Kept** as a separate index record |
| AISTATS | 1997 | [`madigan97a`](https://proceedings.mlr.press/r1/madigan97a.html) | Preface | **Kept** as a separate preface record |
| AISTATS | 2007 | [`meila07a`](https://proceedings.mlr.press/v2/meila07a.html) | Preface | **Kept** as a separate preface record |
| AISTATS | 2005 | [`cowell05a`](https://proceedings.mlr.press/r5/cowell05a.html) | Frontmatter and Preface | **Kept** as a separate front-matter record |
| CoRL | 2023 | [`gieselmann23a`](https://proceedings.mlr.press/v229/gieselmann23a.html), [`rana23a`](https://proceedings.mlr.press/v229/rana23a.html) | — | **Deduplicated**. The PMLR volume page lists each paper twice. The corpus keeps one record per paper. |
| COLING | 1969 | [`C69-7001`](https://aclanthology.org/C69-7001/) | Discourse Referents | **Deduplicated**. The corpus keeps [`C69-6902`](https://aclanthology.org/C69-6902/). |
| COLING | 1986 | [`C86-1065`](https://aclanthology.org/C86-1065/) | Domain Dependent Natural Language Understanding | **Deduplicated**. The corpus keeps [`C86-1062`](https://aclanthology.org/C86-1062/). |
| COLING | 1990 | [`C90-3006`](https://aclanthology.org/C90-3006/), [`C90-3059`](https://aclanthology.org/C90-3059/), [`C90-3091`](https://aclanthology.org/C90-3091/) | — | **Deduplicated**. The corpus keeps, respectively, [`C90-2006`](https://aclanthology.org/C90-2006/), [`C90-1021`](https://aclanthology.org/C90-1021/) and [`C90-3090`](https://aclanthology.org/C90-3090/). |
| COLING | 1996 | [`C96-2176`](https://aclanthology.org/C96-2176/) | The Internet a “natural” channel for language learning | **Deduplicated**. The corpus keeps [`C96-2175`](https://aclanthology.org/C96-2175/). |
| EACL | 2003 | [`E03-1062`](https://aclanthology.org/E03-1062/), [`E03-1063`](https://aclanthology.org/E03-1063/), [`E03-1082`](https://aclanthology.org/E03-1082/), [`E03-1083`](https://aclanthology.org/E03-1083/) | — | **Deduplicated** by title and first author. The corpus keeps the longer versions, respectively [`E03-1019`](https://aclanthology.org/E03-1019/), [`E03-1016`](https://aclanthology.org/E03-1016/), [`E03-1015`](https://aclanthology.org/E03-1015/) and [`E03-1022`](https://aclanthology.org/E03-1022/). |

## Editions not collected

Use [statistics.md](../statistics.md) for the actual years covered. A gap can
reflect a skipped year, an uncollected edition, or joint proceedings filed
under another venue.

| Venue | Not collected | Reason |
|---|---|---|
| ACL | 1963–1978 | The [meeting history](https://aclanthology.org/www.mt-archive.info/Nerbonne-2002.pdf) records these years. The scraper uses Anthology `events/acl-[year]/` listings starting in 1979. |
| AISTATS | 1985, 1989, 1991, 1993 | The [meeting archive](https://aistats.org/other.html) lists these editions, and the [1993 site](https://aistats.org/aistats1993/) links to the published volume. The corpus starts with PMLR's 1995 reissue. |
| COLT | Before 2011 | Not on PMLR; not implemented |
| CVPR | Before 2013 | Not on `openaccess.thecvf.com`; not implemented |
| COLING | 1971, 1976, 1978 | The [ICCL conference history](https://ufal.mff.cuni.cz/iccl/coling-conferences) confirms all three editions. The corpus has no COLING records for them. |
| COLING | 1984, 1998, 2006 | Held jointly with ACL; the papers are in ACL |
| EACL | 1997 | Held jointly with ACL; the papers are in ACL |
| ECAI | Through 2004 | The [EurAI archive](https://oldwebsite.eurai.org/library/ECAI_proceedings.html) lists earlier proceedings. The scraper's configured volumes start in 2006. |
| ECAI | 2018, 2022, 2026 | The joint proceedings are collected under IJCAI. See [EurAI's conference history](https://eurai.org/ecai/history). |
| ICCV | 2011 and earlier | Not on `openaccess.thecvf.com`; not implemented |
| ICML | Before 2013 | The [PMLR archive](https://proceedings.mlr.press/) starts with ICML 2013. Earlier editions use other sources. |
| IJCAI | Before 2017 | The [IJCAI proceedings archive](https://ijcai.org/all_proceedings/) lists the earlier editions. The scraper covers 2017 onward. |
| AAAI | 1980–2008 editions | The [AAAI Digital Library](https://ocs.aaai.org/Library/AAAI/aaai-library.php) indexes earlier conferences. The current scraper uses the OJS archive. |
| AAMAS | 2002–2012 | The [IFAAMAS proceedings archive](https://ifaamas.org/proceedings.html) links to ACM for 2002–2006 and hosts the 2007–2012 editions. The corpus starts in 2013. |
| ECCV | 1990–2016 | [ECVA's conference history](https://www.ecva.net/) lists earlier editions. The open proceedings mirror used by the scraper starts in 2018. |
| UAI | 1985–2014 | [AUAI's archive](https://www.auai.org/uai2014/past.shtml) and [2014 conference site](https://auai.org/uai2014/index.shtml) record these editions. PMLR also has reissues for [2009](https://proceedings.mlr.press/r7/) through [2014](https://proceedings.mlr.press/r12/). The corpus starts in 2015. |
