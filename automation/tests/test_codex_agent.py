import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from automation.codex_agent import (
    CodexInvocation,
    CodexProcessResult,
    SubprocessCodexInvoker,
    _network_arguments,
    _prompt,
    CorpusSummary,
    corpus_summary,
    parse_codex_result,
    run_claimed_codex_agent,
)
from automation.control_state import AgentRunAttemptRecord, ControlStateRepository
from automation.due_policy import DuePolicy, claim_due_agent_run
from automation.domain import Writer
from automation.event_dates import EventDateEstimate, EventDateTarget, initialize_event_dates


NOW = datetime(2026, 7, 15, 14, 0, tzinfo=timezone.utc)


class Provider:
    name = model = prompt_version = "fake"
    def estimate(self, request):
        return EventDateEstimate(NOW.date(), "fixture")


class FakeInvoker:
    def __init__(self, *, timeout=False, malformed=False, inconsistent=False,
                 result=None):
        self.timeout = timeout
        self.malformed = malformed
        self.inconsistent = inconsistent
        self.result = result
        self.invocation = None

    def invoke(self, invocation):
        self.invocation = invocation
        if self.timeout:
            raise subprocess.TimeoutExpired(invocation.argv, invocation.timeout_seconds)
        (invocation.cwd / "agent-change.txt").write_text("changed\n", encoding="utf-8")
        output = "bad" if self.malformed else json.dumps({
            "disposition": "success", "explanation": "fixture success",
            "suggested_retry_at": None, "failure_category": None,
        })
        if self.result is not None:
            output = json.dumps(self.result)
        if self.inconsistent:
            output = json.dumps({
                "disposition": "not_ready", "explanation": "not ready",
                "suggested_retry_at": None, "failure_category": "not_ready",
            })
        return CodexProcessResult(0, output, "")


def git(root, *args):
    return subprocess.run(("git", *args), cwd=root, text=True,
                          capture_output=True, check=True).stdout.strip()


class CodexAgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.name", "Fixture")
        git(self.repo, "config", "user.email", "fixture@example.invalid")
        (self.repo / "README.md").write_text("fixture\n", encoding="utf-8")
        git(self.repo, "add", "README.md")
        git(self.repo, "commit", "-q", "-m", "fixture")
        self.state = self.root / "state.sqlite3"
        initialize_event_dates(self.state, (EventDateTarget("icml", 2026),),
                               Provider(), clock=lambda: NOW)
        self.claim = claim_due_agent_run(self.state, clock=lambda: NOW).claim

    def tearDown(self):
        self.temp.cleanup()

    def test_success_edits_only_worktree_and_uses_safe_codex_flags(self):
        before = git(self.repo, "rev-parse", "HEAD")
        invoker = FakeInvoker()
        outcome = run_claimed_codex_agent(
            self.state, self.repo, self.root / "runs", self.claim,
            clock=lambda: NOW, invoker=invoker,
        )

        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), before)
        self.assertFalse((self.repo / "agent-change.txt").exists())
        self.assertTrue((outcome.worktree_path / "agent-change.txt").exists())
        self.assertIn("?? agent-change.txt", outcome.changed_files)
        argv = invoker.invocation.argv
        for flag in ("--ephemeral", "--ignore-user-config", "--ignore-rules",
                     "workspace-write", "never", "--output-schema"):
            self.assertIn(flag, argv)
        self.assertIn('mcp_servers={}', argv)
        self.assertIn("sandbox_workspace_write.network_access=true", argv)
        self.assertIn("features.network_proxy.enabled=true", argv)
        network_policy = next(
            item for item in argv if item.startswith("features.network_proxy.domains=")
        )
        self.assertIn('"icml.cc"="allow"', network_policy)
        self.assertIn('"proceedings.mlr.press"="allow"', network_policy)
        self.assertNotIn('"*"="allow"', network_policy)
        self.assertLess(argv.index("--ask-for-approval"), argv.index("exec"))
        self.assertEqual(outcome.result.disposition, "success")
        with ControlStateRepository(
            self.state, writer=Writer.LOCAL_CONTROL_PLANE, clock=lambda: NOW
        ) as repository:
            artifact = repository.get_agent_execution_artifact(self.claim.run_id)
            report = repository.get_agent_run_report(self.claim.run_id)
        self.assertEqual(artifact.lifecycle, "terminal")
        self.assertEqual(artifact.changed_files, ("?? agent-change.txt",))
        self.assertEqual(artifact.retention_status, "retained")
        self.assertEqual(report.status, "pending")
        self.assertEqual(report.schedule_status, "completed")

    def test_network_allowlist_is_exactly_scoped_to_claimed_venue(self):
        arguments = _network_arguments("colt")
        policy = arguments[-1]
        self.assertIn('"learningtheory.org"="allow"', policy)
        self.assertIn('"proceedings.mlr.press"="allow"', policy)
        # Provisional hosts are part of an annual venue's own scope...
        self.assertIn('"openreview.net"="allow"', policy)
        self.assertIn('"api2.openreview.net"="allow"', policy)
        # ...but another venue's official site never is.
        self.assertNotIn("icml.cc", policy)
        self.assertNotIn("neurips.cc", policy)
        self.assertNotIn('"*"', policy)
        # A continuous journal declares no provisional hosts.
        self.assertNotIn("openreview.net", _network_arguments("jmlr")[-1])
        neurips = _network_arguments("neurips")[-1]
        self.assertIn('"papers.nips.cc"="allow"', neurips)
        self.assertIn('"openreview.net"="allow"', neurips)
        with self.assertRaisesRegex(ValueError, "not in the catalog"):
            _network_arguments("unknown")

    def test_prompt_requests_bounded_evidence_based_not_ready_retry(self):
        invoker = FakeInvoker()
        policy = DuePolicy(
            minimum_retry_delay=timedelta(hours=1),
            max_suggested_retry_delay=timedelta(days=30),
        )
        run_claimed_codex_agent(
            self.state, self.repo, self.root / "runs", self.claim,
            clock=lambda: NOW, invoker=invoker, policy=policy,
        )

        prompt = invoker.invocation.argv[-1]
        self.assertIn("suggested_retry_at", prompt)
        self.assertIn("2026-07-15T15:00:00Z", prompt)
        self.assertIn("2026-08-14T14:00:00Z", prompt)
        self.assertIn("thousands of papers", prompt)
        self.assertIn("do not treat a date or source change as readiness proof", prompt)

    def test_retry_timestamp_requires_timezone_and_normalizes_to_utc(self):
        with self.assertRaisesRegex(ValueError, "retry time"):
            parse_codex_result(json.dumps({
                "disposition": "not_ready", "explanation": "Not ready.",
                "suggested_retry_at": "2026-07-16T09:00:00",
                "failure_category": None,
            }))
        result = parse_codex_result(json.dumps({
            "disposition": "not_ready", "explanation": "Not ready.",
            "suggested_retry_at": "2026-07-16T09:00:00-05:00",
            "failure_category": None,
        }))
        self.assertEqual(
            result.suggested_retry_at,
            datetime(2026, 7, 16, 14, 0, tzinfo=timezone.utc),
        )

    def test_timeout_and_malformed_output_fail_closed_and_preserve_worktree(self):
        for invoker, category, disposition, venue, suffix in (
            (FakeInvoker(timeout=True), "timeout", "failed", "icml", "runs"),
            (FakeInvoker(malformed=True), "invalid_result", "failed", "aistats", "runs2"),
            (FakeInvoker(inconsistent=True), None, "not_ready", "ijcai", "runs3"),
        ):
            with self.subTest(category=category, venue=venue):
                if category != "timeout":
                    state = self.root / f"{venue}.sqlite3"
                    initialize_event_dates(state, (EventDateTarget(venue, 2026),),
                                           Provider(), clock=lambda: NOW)
                    claim = claim_due_agent_run(state, clock=lambda: NOW).claim
                    runs = self.root / suffix
                else:
                    state, claim, runs = self.state, self.claim, self.root / "runs"
                outcome = run_claimed_codex_agent(
                    state, self.repo, runs, claim, clock=lambda: NOW, invoker=invoker
                )
                self.assertEqual(outcome.result.disposition, disposition)
                self.assertEqual(outcome.result.failure_category, category)
                self.assertTrue(outcome.worktree_path.exists())

    def test_continuous_venue_success_never_terminates_and_prompt_explains_it(self):
        continuous_state = self.root / "continuous.sqlite3"
        with ControlStateRepository(
            continuous_state, writer=Writer.LOCAL_CONTROL_PLANE, clock=lambda: NOW,
        ) as repository:
            lease = repository.acquire_lease("fixture-continuous")
            try:
                repository.register_continuous_event_date(
                    "jmlr", 2026, registered_at=NOW, lease=lease,
                )
                repository.ensure_scheduled_agent_target(
                    "jmlr", 2026, next_check_at=NOW, registered_at=NOW,
                    lease=lease,
                )
            finally:
                repository.release_lease(lease)
        claim = claim_due_agent_run(continuous_state, clock=lambda: NOW).claim
        invoker = FakeInvoker()

        outcome = run_claimed_codex_agent(
            continuous_state, self.repo, self.root / "continuous-runs", claim,
            clock=lambda: NOW, invoker=invoker,
        )

        self.assertEqual(outcome.result.disposition, "success")
        prompt = invoker.invocation.argv[-1]
        self.assertIn("publishes continuously", prompt)
        self.assertIn("permanently done", prompt)
        with ControlStateRepository(
            continuous_state, writer=Writer.LOCAL_CONTROL_PLANE,
            clock=lambda: NOW,
        ) as repository:
            schedule = repository.get_agent_schedule("jmlr", 2026)
        self.assertEqual(schedule.status, "scheduled")
        self.assertIsNotNone(schedule.next_check_at)
        self.assertEqual(schedule.last_disposition, "success")

    def test_non_continuous_prompt_has_no_continuous_note(self):
        invoker = FakeInvoker()
        run_claimed_codex_agent(
            self.state, self.repo, self.root / "runs", self.claim,
            clock=lambda: NOW, invoker=invoker,
        )
        prompt = invoker.invocation.argv[-1]
        self.assertNotIn("publishes continuously", prompt)


    def _result(self, disposition, **fields):
        body = {
            "disposition": disposition, "explanation": f"fixture {disposition}",
            "suggested_retry_at": None, "failure_category": None,
            "collected_level": None, "human_action": None,
        }
        body.update(fields)
        return body

    def _schedule(self, venue="icml", year=2026):
        with ControlStateRepository(
            self.state, writer=Writer.LOCAL_CONTROL_PLANE, clock=lambda: NOW,
        ) as repository:
            return repository.get_agent_schedule(venue, year)

    def _attempts(self, venue="icml", year=2026):
        with ControlStateRepository(
            self.state, writer=Writer.LOCAL_CONTROL_PLANE, clock=lambda: NOW,
        ) as repository:
            return repository.list_agent_run_attempts(venue, year)

    def _run(self, result, *, at, runs):
        claim = claim_due_agent_run(self.state, clock=lambda: at).claim
        self.assertIsNotNone(claim)
        invoker = FakeInvoker(result=result)
        outcome = run_claimed_codex_agent(
            self.state, self.repo, self.root / runs, claim,
            clock=lambda: at, invoker=invoker,
        )
        return outcome, invoker.invocation.argv[-1]

    def test_result_contract_validates_level_and_human_action(self):
        provisional = parse_codex_result(json.dumps(self._result(
            "success", collected_level="provisional",
            suggested_retry_at="2026-08-01T00:00:00Z",
        )))
        self.assertEqual(provisional.collected_level, "provisional")
        self.assertIsNotNone(provisional.suggested_retry_at)
        for invalid in (
            self._result("not_ready", collected_level="provisional"),
            self._result("success", collected_level="draft"),
            self._result("success", collected_level="archival",
                         suggested_retry_at="2026-08-01T00:00:00Z"),
            self._result("not_ready", human_action=""),
            self._result("not_ready", human_action="x" * 1001),
        ):
            with self.subTest(invalid=invalid), \
                    self.assertRaises(ValueError):
                parse_codex_result(json.dumps(invalid))
        legacy = parse_codex_result(json.dumps({
            "disposition": "success", "explanation": "done",
            "suggested_retry_at": None, "failure_category": None,
        }))
        self.assertIsNone(legacy.collected_level)
        self.assertIsNone(legacy.human_action)

    def test_provisional_success_stays_open_and_next_run_only_seeks_archival(self):
        outcome = run_claimed_codex_agent(
            self.state, self.repo, self.root / "runs", self.claim,
            clock=lambda: NOW,
            invoker=FakeInvoker(result=self._result(
                "success", collected_level="provisional",
                explanation="9003 papers and PDFs from OpenReview",
            )),
        )
        self.assertEqual(outcome.result.collected_level, "provisional")
        schedule = self._schedule()
        self.assertEqual(schedule.status, "scheduled")
        self.assertEqual(schedule.last_disposition, "success")
        self.assertEqual(
            schedule.next_check_at, "2026-07-29T14:00:00Z")  # 14-day default
        first = self._attempts()[0]
        self.assertTrue(first.explanation.startswith("[provisional collection] "))

        later = NOW + timedelta(days=15)
        outcome, prompt = self._run(
            self._result("success", collected_level="archival"),
            at=later, runs="runs-archival",
        )
        self.assertIn("ARCHIVAL UPGRADE", prompt)
        self.assertNotIn("FIRST COLLECTION", prompt)
        self.assertIn("#1", prompt)
        self.assertIn("9003 papers and PDFs from OpenReview", prompt)
        self.assertEqual(self._schedule().status, "completed")

    def test_first_collection_prompt_collects_any_public_release(self):
        invoker = FakeInvoker()
        run_claimed_codex_agent(
            self.state, self.repo, self.root / "runs", self.claim,
            clock=lambda: NOW, invoker=invoker,
        )
        prompt = invoker.invocation.argv[-1]
        self.assertIn("FIRST COLLECTION", prompt)
        self.assertIn("publicly released in ANY form", prompt)
        self.assertIn("Metadata without\nPDFs is not a success", prompt)
        self.assertIn("OpenReviewClient", prompt)
        self.assertIn("docs/icml.md", prompt)
        self.assertIn("first automated check", prompt)
        self.assertNotIn("canonical papers", prompt)

    def test_repeated_not_ready_prompt_demands_a_different_route(self):
        run_claimed_codex_agent(
            self.state, self.repo, self.root / "runs", self.claim,
            clock=lambda: NOW,
            invoker=FakeInvoker(result=self._result(
                "not_ready", explanation="proceedings 404")),
        )
        at = NOW + timedelta(days=4)
        _, prompt = self._run(
            self._result("not_ready", explanation="still 404"),
            at=at, runs="runs-2",
        )
        self.assertNotIn("Do not repeat their reasoning", prompt)
        _, prompt = self._run(
            self._result("needs_human", human_action="Allow example.org."),
            at=at + timedelta(days=4), runs="runs-3",
        )
        self.assertIn("The last 2 checks all ended not_ready", prompt)
        self.assertIn("proceedings 404", prompt)
        self.assertIn("still 404", prompt)
        latest = self._attempts()[-1]
        self.assertEqual(latest.disposition, "needs_human")
        self.assertTrue(latest.explanation.endswith(
            " | Human action: Allow example.org."))
        self.assertEqual(self._schedule().status, "needs_human")

    def test_corpus_with_provisional_pdfs_skips_to_archival_stage(self):
        corpus = self.root / "corpus"
        metadata = corpus / "metadata" / "icml"
        metadata.mkdir(parents=True)
        (metadata / "icml_2026.json").write_text(json.dumps([
            {"id": "a", "publication_status": "provisional",
             "pdf_path": "papers/icml/2026/a.pdf"},
            {"id": "b", "publication_status": "provisional",
             "pdf_path": "papers/icml/2026/b.pdf"},
        ]), encoding="utf-8")
        invoker = FakeInvoker()
        run_claimed_codex_agent(
            self.state, self.repo, self.root / "runs", self.claim,
            clock=lambda: NOW, invoker=invoker, canonical_data_root=corpus,
        )
        prompt = invoker.invocation.argv[-1]
        self.assertIn("ARCHIVAL UPGRADE", prompt)
        self.assertIn("The canonical corpus already holds", prompt)
        self.assertIn("2 icml 2026 papers, 2 tagged provisional, 2 with PDFs",
                      prompt)

    def test_archival_stage_checks_corpus_and_does_not_push_for_new_routes(self):
        corpus = self.root / "corpus"
        metadata = corpus / "metadata" / "icml"
        metadata.mkdir(parents=True)
        (metadata / "icml_2026.json").write_text(json.dumps([
            {"id": "a", "publication_status": "provisional",
             "pdf_path": "papers/icml/2026/a.pdf"},
        ]), encoding="utf-8")
        history = tuple(
            AgentRunAttemptRecord(
                f"run-{n}", "icml", 2026, n, "2026-07-0{n}T00:00:00Z",
                "2026-07-0{n}T00:00:00Z", "not_ready", "Proceedings 404.",
                None, None,
            ) for n in (1, 2, 3)
        )
        prompt = _prompt(
            self.claim, DuePolicy(), is_continuous=False, history=history,
            corpus=corpus_summary(corpus, "icml", 2026),
        )
        self.assertIn("ARCHIVAL UPGRADE", prompt)
        self.assertIn("If the live list has papers the corpus lacks", prompt)
        self.assertIn("docs/known-issues.md", prompt)
        self.assertIn("a difference from it alone is not a gap", prompt)
        self.assertNotIn("Do not repeat their reasoning", prompt)

    def test_every_stage_reports_tracks_without_a_recorded_decision(self):
        collected = CorpusSummary(papers=1, provisional=1, with_pdf=1)
        for is_continuous, corpus in (
            (False, None), (False, collected), (True, None),
        ):
            with self.subTest(is_continuous=is_continuous, corpus=corpus):
                prompt = _prompt(
                    self.claim, DuePolicy(), is_continuous=is_continuous,
                    corpus=corpus,
                )
                self.assertIn("past decisions, not a\ndefinition", prompt)
                self.assertIn("recorded decision in docs/icml.md and\ndocs/scope.md",
                              prompt)
                self.assertIn("not_ready may carry a human_action", prompt)
                self.assertIn("do not add a rule or edit\nthe track cache",
                              prompt)

    def test_missing_or_partial_corpus_keeps_first_collection_stage(self):
        corpus = self.root / "corpus"
        metadata = corpus / "metadata" / "icml"
        metadata.mkdir(parents=True)
        (metadata / "icml_2026.json").write_text(json.dumps([
            {"id": "a", "publication_status": "provisional", "pdf_path": ""},
        ]), encoding="utf-8")
        for root in (corpus, self.root / "absent"):
            with self.subTest(root=root):
                self.assertNotIn("ARCHIVAL UPGRADE", _prompt(
                    self.claim, DuePolicy(), is_continuous=False,
                    corpus=corpus_summary(root, "icml", 2026),
                ))

    def test_subprocess_invoker_redacts_environment_secrets(self):
        invoker = SubprocessCodexInvoker(
            {"PATH": "/usr/bin:/bin", "OPENREVIEW_PASSWORD": "s3cr3t-value"},
            redact_values=("s3cr3t-value",),
        )
        result = invoker.invoke(CodexInvocation(
            ("/bin/sh", "-c",
             'echo "pw=$OPENREVIEW_PASSWORD"; echo "$OPENREVIEW_PASSWORD" >&2'),
            self.root, 30,
        ))
        self.assertEqual(result.stdout, "pw=[REDACTED]\n")
        self.assertEqual(result.stderr, "[REDACTED]\n")


if __name__ == "__main__":
    unittest.main()
