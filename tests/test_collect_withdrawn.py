import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from postprocessing.collect_withdrawn import collect, merge_records


def reply(kind, cdate, **content):
    return {"invitations": [f"V/Submission1/-/{kind}", "V/-/Edit"],
            "cdate": cdate, "content": {k: {"value": v} for k, v in content.items()}}


def note(paper_id, *replies):
    return {"id": paper_id, "details": {"replies": list(replies)},
            "content": {"title": {"value": f"Paper {paper_id}"},
                        "authors": {"value": ["A. Author"]}}}


ACCEPT = reply("Decision", 1000, decision="Accept (Poster)")


class CollectWithdrawnTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.corpus = self.root / "metadata/icml/icml_2026.json"
        self.corpus.parent.mkdir(parents=True)
        self.corpus.write_text(json.dumps([
            {"id": "slug26a", "title": "Paper kept", "url": "https://pmlr/x",
             "source_ids": {"openreview": "kept"}}]))
        self.pages = {}
        self.client = Mock(headers={})
        self.client.session.get.side_effect = lambda url, params, headers: Mock(
            json=lambda: {"notes": self.pages.get(
                params["content.venueid"].rsplit("/", 1)[-1], [])})
        self.client.session.download_file.side_effect = self._download

    def _download(self, url, path, **kwargs):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"%PDF-")
        return True

    def _collect(self, write=True):
        return {r["id"]: r for r in collect(
            self.client, "icml", 2026, self.root, write)}

    def test_only_accepted_papers_are_collected(self):
        self.pages["Withdrawn_Submission"] = [
            note("never", reply("Withdrawal", 5)),
            note("rejected", reply("Decision", 1, decision="Reject")),
            note("poster", ACCEPT, reply("Withdrawal", 2000)),
        ]
        self.pages["Retracted_Acceptance"] = [
            note("kept", ACCEPT, reply("Retraction", 2000, comment="A flaw."),
                 reply("Retraction_Approval", 3000, comment="Approved.")),
        ]
        records = self._collect()
        self.assertEqual(set(records), {"poster", "kept"})
        self.assertEqual(records["poster"]["reason_category"], "unstated")
        self.assertEqual(records["poster"]["corpus_status"], "absent")
        kept = records["kept"]
        self.assertEqual(kept["withdrawal_type"], "retracted")
        self.assertEqual(kept["reason_category"], "unclassified")
        self.assertEqual(kept["requests"][0]["statement"], "A flaw.")
        self.assertEqual(kept["approved_at"], "1970-01-01T00:00:03Z")
        self.assertEqual((kept["corpus_status"], kept["corpus_id"]),
                         ("present", "slug26a"))
        self.assertTrue((self.root / kept["pdf_path"]).is_file())

    def test_acceptance_revoked_by_the_venue_is_marked_as_such(self):
        self.pages["Desk_Rejected_Submission"] = [
            note("early", reply("Desk_Rejection", 1, desk_reject_comments="Late.")),
            note("late", ACCEPT,
                 reply("Desk_Rejection", 2000, desk_reject_comments="Missing author.")),
        ]
        records = self._collect()
        self.assertEqual(set(records), {"late"})
        self.assertEqual(records["late"]["withdrawal_type"], "revoked")
        self.assertEqual(records["late"]["revocation_comment"], "Missing author.")
        self.assertEqual(records["late"]["requests"], [])

    def test_older_iclr_years_use_the_v1_api(self):
        old = {"id": "old", "content": {"title": " Old paper", "authors": ["A"]},
               "details": {"replies": [
                   {"invitation": "V/Paper1/-/Decision", "cdate": 1000,
                    "content": {"decision": "Accept: poster"}},
                   {"invitation": "V/Paper1/-/Withdraw", "cdate": 2000,
                    "content": {"withdrawal confirmation": "I agree."}}]}}
        calls = []

        def get(url, params, headers):
            calls.append((url, params.get("invitation")))
            return Mock(json=lambda: {"notes": [old]})

        self.client.session.get.side_effect = get
        record, = collect(self.client, "iclr", 2023, self.root, True)
        self.assertEqual(calls, [(
            "https://api.openreview.net/notes",
            "ICLR.cc/2023/Conference/-/Withdrawn_Submission")])
        self.assertEqual(record["title"], "Old paper")
        self.assertEqual(record["decision"], "Accept: poster")
        self.assertEqual(len(record["requests"]), 1)

    def test_rerun_keeps_vanished_papers_curation_and_first_evidence(self):
        self.pages["Retracted_Acceptance"] = [note("kept", ACCEPT)]
        self._collect()
        target = self.root / "withdrawn/metadata/icml/icml_2026.json"
        records = json.loads(target.read_text())
        self.assertEqual(records[0]["observations"], [])
        records[0]["notes"] = "checked by hand"
        observations = [{"observed_at": "2026-12-24", "text": "Not listed.",
                         "url": "https://example.org"}]
        records[0]["observations"] = observations
        target.write_text(json.dumps(records))
        evidence = self.root / "withdrawn/evidence/icml/2026/kept.json"
        first = evidence.read_bytes()

        self.corpus.write_text("[]")
        self.pages["Retracted_Acceptance"] = [note("kept", ACCEPT, reply("Retraction", 9))]
        record = self._collect()["kept"]
        self.assertEqual(record["notes"], "checked by hand")
        self.assertEqual(record["observations"], observations)
        self.assertEqual(record["corpus_status"], "removed")
        self.assertEqual(evidence.read_bytes(), first)

        self.pages.clear()
        self.assertIn("kept", self._collect())

    def test_listing_writes_nothing_and_a_failed_request_raises(self):
        self.pages["Retracted_Acceptance"] = [note("kept", ACCEPT)]
        self.assertIn("kept", self._collect(write=False))
        self.assertFalse((self.root / "withdrawn").exists())
        self.client.session.get.side_effect = lambda *args, **kwargs: None
        with self.assertRaisesRegex(RuntimeError, "request failed"):
            self._collect()

    def test_new_statement_replaces_unstated_reason(self):
        merged = merge_records(
            [{"id": "a", "reason_category": "unstated"}],
            [{"id": "a", "reason_category": "unclassified"}])
        self.assertEqual(merged[0]["reason_category"], "unclassified")


if __name__ == "__main__":
    unittest.main()
