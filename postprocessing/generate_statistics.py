"""Generate the tracked dataset coverage and quality report.

The metadata and PDF trees are the source of truth.  The generated Markdown is
deterministic: use ``--write`` to update it and ``--check`` in automation to
fail when the tracked report or README coverage summary is stale.  ``--check``
also fails when a paper without a valid PDF has no row in the "Papers without
a valid PDF" table of ``docs/known-issues.md``, or when a whole AAAI issue is
missing.
"""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DATA_ROOT, METADATA_DIR  # noqa: E402
from postprocessing.aaai_issues import missing_issues  # noqa: E402
from utils import pdf_file_problem  # noqa: E402

NAMES = {
    "neurips": "NeurIPS", "icml": "ICML", "iclr": "ICLR", "aaai": "AAAI",
    "cvpr": "CVPR", "colt": "COLT", "uai": "UAI", "jmlr": "JMLR",
    "aistats": "AISTATS", "ijcai": "IJCAI", "acl": "ACL", "emnlp": "EMNLP",
    "naacl": "NAACL", "iccv": "ICCV", "eccv": "ECCV", "tacl": "TACL",
    "eacl": "EACL", "coling": "COLING", "colm": "COLM", "corl": "CoRL",
    "aamas": "AAMAS", "ecai": "ECAI", "tmlr": "TMLR",
    "aclfindings": "ACL Findings", "cvprfindings": "CVPR Findings",
}
ORDER = list(NAMES)
FIELDS = ("title", "authors", "abstract", "bibtex")
README_START = "<!-- BEGIN GENERATED COVERAGE -->"
README_END = "<!-- END GENERATED COVERAGE -->"
PDF_GAPS_HEADING = "## Papers without a valid PDF"
PDF_GAP_ID = re.compile(r".*<br>`([^`]+)`")


def _pdf_file(data_root, pdf_path):
    if not pdf_path:
        return None
    relative = pdf_path[5:] if pdf_path.startswith("data/") else pdf_path
    return data_root / relative


def scan(metadata_root: Path, data_root: Path, pdf_gaps: list | None = None,
         issue_gaps: list | None = None):
    """Count quality fields per venue-year.

    When ``pdf_gaps`` is given, ``(venue, year, id)`` of every paper without a
    valid PDF is appended to it. When ``issue_gaps`` is given, ``(venue, year,
    volume, number)`` of every missing AAAI issue is appended to it.
    """
    stats = {}
    errors = []
    for path in sorted(metadata_root.glob("*/*.json")):
        conf = path.parent.name
        try:
            year = int(path.stem.rsplit("_", 1)[-1])
            papers = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(papers, list):
                raise ValueError("top-level JSON value is not a list")
        except Exception as exc:
            errors.append(f"{path}: {exc}")
            continue

        if conf == "aaai" and issue_gaps is not None:
            issue_gaps.extend(
                (conf, year, volume, number) for volume, number
                in missing_issues(papers, year, data_root / "cache"))
        row = Counter(papers=len(papers))
        row["provisional_papers"] = sum(
            paper.get("publication_status") == "provisional" for paper in papers)
        ids = Counter(p.get("id") for p in papers if p.get("id"))
        row["duplicate_ids"] = sum(count - 1 for count in ids.values() if count > 1)
        for paper in papers:
            for field in FIELDS:
                if not paper.get(field):
                    row[f"missing_{field}"] += 1
            pdf = _pdf_file(data_root, paper.get("pdf_path"))
            if pdf is None or not pdf.is_file():
                problem = "missing_pdfs"
            else:
                try:
                    invalid = pdf_file_problem(pdf, min_size=1024) is not None
                except OSError:
                    invalid = True
                problem = "invalid_pdfs" if invalid else "pdfs"
            row[problem] += 1
            if problem != "pdfs" and pdf_gaps is not None:
                pdf_gaps.append((conf, year, paper.get("id")))
        stats.setdefault(conf, {})[year] = row

    if errors:
        raise RuntimeError("Metadata scan failed:\n" + "\n".join(errors))
    return stats


def undocumented_pdf_gaps(pdf_gaps: list, known_issues: str) -> list:
    """Return the gaps that have no row in the known-issues PDF table.

    Read the venue and year from their columns and the backticked ID that
    ends the Paper cell ("Title<br>`id`") in the "Papers without a valid
    PDF" section.
    """
    _, found, rest = ("\n" + known_issues).partition(f"\n{PDF_GAPS_HEADING}\n")
    documented = set()
    if found:
        section = rest.split("\n## ", 1)[0]
        for line in section.splitlines():
            if not line.startswith("|"):
                continue
            cells = line.split("|")
            if len(cells) < 5:
                continue
            venue, year, id_cell = (cell.strip() for cell in cells[1:4])
            match = PDF_GAP_ID.fullmatch(id_cell)
            if match:
                documented.add((venue, year, match[1]))
    return [
        (venue, year, paper_id) for venue, year, paper_id in pdf_gaps
        if paper_id is None
        or (NAMES.get(venue, venue.upper()), str(year), str(paper_id)) not in documented
    ]


def format_years(years):
    years = sorted(years)
    groups = []
    start = previous = years[0]
    for year in years[1:]:
        if year == previous + 1:
            previous = year
            continue
        groups.append(str(start) if start == previous else f"{start}–{previous}")
        start = previous = year
    groups.append(str(start) if start == previous else f"{start}–{previous}")
    return ", ".join(groups)


def _total(rows, key):
    return sum(row[key] for row in rows)


def render_readme_coverage(stats):
    """Render the compact README list from the same canonical scan."""
    confs = [conf for conf in ORDER if conf in stats] + sorted(set(stats) - set(ORDER))
    lines = []
    for conf in confs:
        archival = [
            year for year, row in stats[conf].items()
            if not row.get("provisional_papers")
        ]
        provisional = [
            year for year, row in stats[conf].items()
            if row.get("provisional_papers")
        ]
        parts = []
        if archival:
            parts.append(format_years(archival))
        if provisional:
            parts.append(f"provisional: {format_years(provisional)}")
        lines.append(
            f"- **{NAMES.get(conf, conf.upper())}** ({'; '.join(parts)})")
    return "\n".join(lines)


def replace_generated_section(text, start, end, content):
    """Replace one marker-delimited generated section."""
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"expected exactly one {start!r}/{end!r} marker pair")
    prefix, remainder = text.split(start, 1)
    _, suffix = remainder.split(end, 1)
    return f"{prefix}{start}\n{content}\n{end}{suffix}"


def render(stats):
    confs = [conf for conf in ORDER if conf in stats] + sorted(set(stats) - set(ORDER))
    out = [
        "# Dataset Coverage and Quality Report", "",
        "_Generated by `postprocessing/generate_statistics.py`. Do not edit by hand._", "",
        "Which papers lack a valid PDF, and other paper-level exceptions, are "
        "listed in [known issues](docs/known-issues.md).", "",
        "## Coverage Summary", "",
        "| Conference | Actual years | Provisional years | Papers | Valid PDFs | Missing abstracts |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    grand = Counter()
    for conf in confs:
        rows = list(stats[conf].values())
        totals = Counter({key: _total(rows, key) for key in (
            "papers", "pdfs", "missing_abstract")})
        grand.update(totals)
        provisional_years = sum(
            bool(row.get("provisional_papers")) for row in rows)
        grand["provisional_years"] += provisional_years
        out.append(
            f"| {NAMES.get(conf, conf.upper())} | {format_years(stats[conf])} | "
            f"{provisional_years:,} | "
            f"{totals['papers']:,} | {totals['pdfs']:,} | {totals['missing_abstract']:,} |")
    out.append(
        f"| **Total** | | **{grand['provisional_years']:,}** | "
        f"**{grand['papers']:,}** | **{grand['pdfs']:,}** | "
        f"**{grand['missing_abstract']:,}** |")
    out.extend(["", "## Detailed Quality by Conference", ""])

    columns = ("papers", "pdfs", "missing_pdfs", "invalid_pdfs",
               "missing_abstract", "missing_authors", "missing_bibtex", "duplicate_ids")
    for conf in confs:
        out.extend([
            f"### {NAMES.get(conf, conf.upper())}", "",
            "| Year | Status | Papers | Valid PDFs | Missing PDFs | Invalid PDFs | Missing abstracts | Missing authors | Missing BibTeX | Duplicate IDs |",
            "|---:|:---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for year, row in sorted(stats[conf].items()):
            status = "provisional" if row.get("provisional_papers") else "archival"
            out.append(f"| {year} | {status} | " + " | ".join(
                f"{row[column]:,}" for column in columns) + " |")
        rows = list(stats[conf].values())
        out.append("| **Total** | | " + " | ".join(
            f"**{_total(rows, column):,}**" for column in columns) + " |")
        out.append("")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata-root", type=Path, default=METADATA_DIR)
    parser.add_argument("--data-root", type=Path, default=DATA_ROOT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    pdf_gaps = []
    issue_gaps = []
    try:
        stats = scan(args.metadata_root, args.data_root,
                     pdf_gaps if args.check or args.write else None,
                     issue_gaps)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1
    if not stats:
        print(f"No metadata found under {args.metadata_root}", file=sys.stderr)
        return 1
    rendered = render(stats)
    if not (args.check or args.write):
        sys.stdout.write(rendered)
        return 0

    repo_root = Path(__file__).resolve().parents[1]
    target = repo_root / "statistics.md"
    readme = repo_root / "README.md"
    known_issues = repo_root / "docs" / "known-issues.md"
    try:
        undocumented = undocumented_pdf_gaps(
            pdf_gaps, known_issues.read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"Cannot read {known_issues}: {exc}", file=sys.stderr)
        return 1
    gap_report = "".join(
        f"\n  {NAMES.get(conf, conf.upper())} {year} `{pid}`"
        for conf, year, pid in undocumented)
    gap_message = (
        f"{len(undocumented)} paper(s) without a valid PDF have no row under "
        f"'{PDF_GAPS_HEADING}' in {known_issues}:{gap_report}")
    issue_message = "Missing whole issues:" + "".join(
        f"\n  {NAMES[conf]} {year} Vol. {volume} No. {number}"
        for conf, year, volume, number in issue_gaps)
    try:
        readme_rendered = replace_generated_section(
            readme.read_text(encoding="utf-8"), README_START, README_END,
            render_readme_coverage(stats))
    except (OSError, ValueError) as exc:
        print(f"Cannot update README coverage: {exc}", file=sys.stderr)
        return 1
    if args.write:
        target.write_text(rendered, encoding="utf-8")
        readme.write_text(readme_rendered, encoding="utf-8")
        print(f"Wrote {target}")
        print(f"Updated coverage in {readme}")
        if undocumented:
            print(f"Warning: {gap_message}", file=sys.stderr)
        if issue_gaps:
            print(f"Warning: {issue_message}", file=sys.stderr)
    elif args.check:
        stale = False
        if not target.is_file() or target.read_text(encoding="utf-8") != rendered:
            print(f"{target} is stale; run with --write", file=sys.stderr)
            stale = True
        if readme.read_text(encoding="utf-8") != readme_rendered:
            print(f"README coverage is stale; run with --write", file=sys.stderr)
            stale = True
        if undocumented:
            print(gap_message, file=sys.stderr)
            stale = True
        if issue_gaps:
            print(issue_message, file=sys.stderr)
            stale = True
        if stale:
            return 1
        print(f"{target} and README coverage are up to date; "
              f"all {len(pdf_gaps)} paper(s) without a valid PDF are documented")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
