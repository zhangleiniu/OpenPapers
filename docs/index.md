# Documentation

## Using the dataset

- [Current dataset coverage and quality](../statistics.md)
- [Known issues: paper-level exceptions and uncollected editions](./known-issues.md)
- [What belongs in the corpus: inclusion rule and open questions](./scope.md)
- [Data schema](./data-schema.md)
- [Validation and generated statistics](./validation.md)

## Running and maintaining the scrapers

- [Installation and configuration](../README.md#quickstart)
- [Processing pipeline](./pipeline.md)
- [Google Cloud / Vertex AI setup](./GOOGLE_CLOUD_SETUP.md)

## Automation

- [Current automation deployment and monitoring](./automation.md)
- [Automation system development](./automation-system/README.md)
  - [Target architecture](./automation-system/architecture.md)
  - [Implementation roadmap](./automation-system/roadmap.md)
  - [Development workflow](./automation-system/development.md)
  - [Local-first decision](./automation-system/local-first-decision.md)
  - [Abandoned design archive](./automation-system/archive/README.md)

## Venue implementations

[AAAI](./aaai.md), [AAMAS](./aamas.md), [ACL](./acl.md),
[ACL Findings](./aclfindings.md),
[AISTATS](./aistats.md), [COLING](./coling.md), [COLM](./colm.md),
[COLT](./colt.md), [CoRL](./corl.md), [CVPR](./cvpr.md),
[CVPR Findings](./cvprfindings.md), [EACL](./eacl.md),
[ECAI](./ecai.md), [ECCV](./eccv.md), [EMNLP](./emnlp.md), [ICCV](./iccv.md),
[ICLR](./iclr.md), [ICML](./icml.md), [IJCAI](./ijcai.md), [JMLR](./jmlr.md),
[NAACL](./naacl.md), [NeurIPS](./neurips.md), [TACL](./tacl.md),
[TMLR](./tmlr.md), and [UAI](./uai.md).

Each venue page documents implementation strategy, scraper notes and
venue-wide data notes; paper-level exceptions are in
[known issues](./known-issues.md).
Actual downloaded years and counts are generated from the canonical data store
and belong in `statistics.md`, not in manually maintained venue pages.
