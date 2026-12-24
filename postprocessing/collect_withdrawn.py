"""Collect papers whose acceptance was later withdrawn or revoked.

OpenReview moves such papers out of the accepted list, so the canonical corpus
alone cannot show them. This tool scans OpenReview's withdrawn, retracted and
desk-rejected groups, keeps the papers that carry an accept decision, and stores them under
``<data-root>/withdrawn/``, outside ``metadata/`` so that nothing downstream
mistakes them for accepted papers. See docs/data-schema.md.

Records are only ever added or refreshed: a paper whose page later disappears
keeps its record, its captured discussion and its PDF.
"""

import argparse
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DATA_ROOT  # noqa: E402
from scrapers.openreview import API_BASE, SITE_BASE, OpenReviewClient, unwrap  # noqa: E402
from utils import RobustSession  # noqa: E402

VENUES = {"iclr": "ICLR.cc", "icml": "ICML.cc", "neurips": "NeurIPS.cc"}
GROUPS = {
    "Withdrawn_Submission": "withdrawn",
    "Retracted_Acceptance": "retracted",
    "Desk_Rejected_Submission": "revoked",  # by the venue, after acceptance
}
# ICLR used API v1 until 2023; its withdrawn papers sit under an invitation.
API_V1 = "https://api.openreview.net"
V1_LAST_YEAR = 2023
PAGE_SIZE = 200
# Set by a person; a refresh never overwrites them.
CURATED_FIELDS = ("reason_category", "confidence", "notes", "observations")


def _utc(milliseconds: Optional[int]) -> Optional[str]:
    if not milliseconds:
        return None
    moment = datetime.fromtimestamp(milliseconds / 1000, timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _replies(note: Dict, kind: str) -> List[Dict]:
    """Replies whose original invitation is ``kind``, oldest first."""
    found = [
        reply for reply in (note.get("details") or {}).get("replies", [])
        if (reply.get("invitations") or [reply.get("invitation", "")])[0]
        .rsplit("/", 1)[-1] == kind
    ]
    return sorted(found, key=lambda reply: reply.get("cdate") or 0)


def _text(reply: Dict, field: str) -> str:
    return str(unwrap((reply.get("content") or {}).get(field)) or "").strip()


def accept_decision(note: Dict) -> Optional[Dict]:
    """Return the note's latest decision when it is an acceptance."""
    decisions = _replies(note, "Decision")
    if decisions and _text(decisions[-1], "decision").lower().startswith("accept"):
        return decisions[-1]
    return None


def build_record(note: Dict, venue: str, year: int, kind: str) -> Dict:
    """Convert one accepted-then-withdrawn note to a withdrawn-paper record."""
    content = note.get("content") or {}
    decision = accept_decision(note)
    requests = [
        {"requested_at": _utc(reply.get("cdate")),
         "statement": _text(reply, "comment")}
        for name in ("Withdraw", "Withdrawal", "Retraction")
        for reply in _replies(note, name)
    ]
    approvals = _replies(note, "Retraction_Approval")
    revocations = _replies(note, "Desk_Rejection") if kind == "revoked" else []
    revocation_comment = (
        _text(revocations[-1], "desk_reject_comments") if revocations else "")
    stated = bool(revocation_comment) or any(
        request["statement"] for request in requests)
    return {
        "id": note["id"],
        "title": str(unwrap(content.get("title", ""))).strip(),
        "authors": unwrap(content.get("authors", [])),
        "abstract": unwrap(content.get("abstract", "")),
        "keywords": unwrap(content.get("keywords", [])),
        "year": year,
        "conference": venue,
        "openreview_url": f"{SITE_BASE}/forum?id={note['id']}",
        "withdrawal_type": kind,
        "decision": _text(decision, "decision") if decision else "",
        "decided_at": _utc(decision.get("cdate")) if decision else None,
        "requests": requests,
        "approved_at": _utc(approvals[-1].get("cdate")) if approvals else None,
        "approval_comment": _text(approvals[-1], "comment") if approvals else "",
        "revoked_at": _utc(revocations[-1].get("cdate")) if revocations else None,
        "revocation_comment": revocation_comment,
        "reason_category": "unclassified" if stated else "unstated",
        "confidence": "confirmed",
        "notes": "",
        "observations": [],
    }


def merge_records(existing: List[Dict], collected: List[Dict]) -> List[Dict]:
    """Refresh collected records, keeping curated fields and vanished papers."""
    merged = {record["id"]: record for record in existing}
    for record in collected:
        old = merged.get(record["id"], {})
        curated = {
            field: old[field] for field in CURATED_FIELDS if old.get(field)
        }
        if curated.get("reason_category") == "unstated":
            del curated["reason_category"]  # a statement may have been added
        merged[record["id"]] = {**old, **record, **curated}
    return sorted(merged.values(), key=lambda record: record["id"])


def _title_key(title: str) -> str:
    return re.sub(r"\W+", "", title.lower())


def set_corpus_status(records: List[Dict], papers: List[Dict]) -> None:
    """Mark each record present in, removed from, or absent from the corpus."""
    by_id = {}
    for paper in papers:
        by_id[paper["id"]] = paper
        openreview_id = (paper.get("source_ids") or {}).get("openreview")
        if openreview_id:
            by_id[openreview_id] = paper
    by_title = {_title_key(paper["title"]): paper for paper in papers}
    for record in records:
        paper = by_id.get(record["id"]) or by_title.get(_title_key(record["title"]))
        if paper:
            record["corpus_status"] = "present"
            record["corpus_id"] = paper["id"]
            record["corpus_url"] = paper.get("url", "")
        elif record.get("corpus_status") in {"present", "removed"}:
            record["corpus_status"] = "removed"
        else:
            record["corpus_status"] = "absent"


def _uses_v1(venue: str, year: int) -> bool:
    return venue == "iclr" and year <= V1_LAST_YEAR


def fetch_accepted_withdrawn(client: OpenReviewClient, venue: str,
                             year: int) -> List[tuple]:
    """Return ``(kind, note)`` for every accepted paper later withdrawn."""
    found = []
    if _uses_v1(venue, year):
        api = API_V1
        queries = [("withdrawn", {
            "invitation": f"{VENUES[venue]}/{year}/Conference/-/Withdrawn_Submission"})]
    else:
        api = API_BASE
        queries = [(kind, {
            "content.venueid": f"{VENUES[venue]}/{year}/Conference/{group}"})
            for group, kind in GROUPS.items()]
    for kind, query in queries:
        offset = 0
        while True:
            response = client.session.get(
                f"{api}/notes",
                params={
                    **query,
                    "details": "replies", "limit": PAGE_SIZE, "offset": offset,
                },
                headers=client.headers,
            )
            if response is None:
                raise RuntimeError(f"OpenReview request failed: {venue} {year} {kind}")
            notes = response.json().get("notes", [])
            found.extend((kind, note) for note in notes if accept_decision(note))
            offset += len(notes)
            if len(notes) < PAGE_SIZE:
                break
    return found


def _write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".tmp")
    partial.write_text(
        json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    partial.replace(path)


def _load(path: Path) -> List[Dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def attach_pdf(record: Dict, data_root: Path) -> None:
    """Record the stored PDF's path and hash, when there is one."""
    relative = Path("withdrawn/papers") / record["conference"] / \
        str(record["year"]) / f"{record['id']}.pdf"
    path = data_root / relative
    if path.is_file():
        record["pdf_path"] = str(relative)
        record["pdf_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    else:
        record["pdf_path"] = ""


def collect(client: OpenReviewClient, venue: str, year: int, data_root: Path,
            write: bool) -> List[Dict]:
    """Collect one venue-year and, with ``write``, store its records."""
    found = fetch_accepted_withdrawn(client, venue, year)
    root = data_root / "withdrawn"
    target = root / "metadata" / venue / f"{venue}_{year}.json"
    records = merge_records(
        _load(target),
        [build_record(note, venue, year, kind) for kind, note in found])
    set_corpus_status(
        records, _load(data_root / "metadata" / venue / f"{venue}_{year}.json"))
    if not write or not records:
        return records
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for _, note in found:
        evidence = root / "evidence" / venue / str(year) / f"{note['id']}.json"
        if not evidence.exists():  # the first capture is the one to keep
            _write_json(evidence, {"captured_at": now, "note": note})
        client.session.download_file(
            f"{API_V1 if _uses_v1(venue, year) else API_BASE}/pdf?id={note['id']}",
            root / "papers" / venue / str(year) / f"{note['id']}.pdf",
            headers={**client.headers, "Accept": "application/pdf"})
    seen = {note["id"] for _, note in found}
    for record in records:
        if record["id"] in seen:
            record.setdefault("first_seen_at", now)
            record["last_seen_at"] = now
        attach_pdf(record, data_root)
    _write_json(target, records)
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("years", type=int, nargs="+")
    parser.add_argument("--venue", choices=sorted(VENUES), action="append")
    parser.add_argument("--data-root", type=Path, default=DATA_ROOT)
    parser.add_argument("--write", action="store_true",
                        help="store the records (default: only list them)")
    args = parser.parse_args()
    client = OpenReviewClient(RobustSession(delay=0.3, timeout=60))
    jobs = [(venue, year) for venue in args.venue or sorted(VENUES)
            for year in args.years]
    with ThreadPoolExecutor(4) as pool:
        results = pool.map(
            lambda job: collect(client, *job, args.data_root, args.write), jobs)
        for (venue, year), records in zip(jobs, results):
            print(f"{venue} {year}: {len(records)}")
            for record in records:
                print("  ", record["id"], record["withdrawal_type"],
                      record["corpus_status"], record["reason_category"],
                      "pdf" if record.get("pdf_path") else "no-pdf",
                      record["title"][:80])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
