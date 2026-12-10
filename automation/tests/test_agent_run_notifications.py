import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from automation.agent_run_notifications import (
    build_agent_run_email,
    deliver_agent_run_email,
)
from automation.codex_agent import CodexProcessResult, run_claimed_codex_agent
from automation.control_state import AgentRunReportError, ControlStateRepository
from automation.domain import Writer
from automation.due_policy import claim_due_agent_run
from automation.event_dates import (
    EventDateEstimate,
    EventDateTarget,
    initialize_event_dates,
)
from automation.notifications import FailureCategory, TransportFailure, TransportReceipt


NOW = datetime(2026, 7, 15, 14, 0, tzinfo=timezone.utc)


class Provider:
    name = model = prompt_version = "fake"

    def estimate(self, request):
        return EventDateEstimate(NOW.date(), "fixture")


class Invoker:
    def invoke(self, invocation):
        (invocation.cwd / "agent-change.txt").write_text("changed\n", encoding="utf-8")
        return CodexProcessResult(0, json.dumps({
            "disposition": "success",
            "explanation": "Scraped and validated the accepted papers.",
            "suggested_retry_at": None,
            "failure_category": None,
        }), "")


class NotReadyInvoker:
    def invoke(self, invocation):
        (invocation.cwd / "agent-change.txt").write_text("changed\n", encoding="utf-8")
        return CodexProcessResult(0, json.dumps({
            "disposition": "not_ready",
            "explanation": "Proceedings are not published yet.",
            "suggested_retry_at": None,
            "failure_category": None,
        }), "")


class NeedsHumanInvoker:
    def invoke(self, invocation):
        return CodexProcessResult(0, json.dumps({
            "disposition": "needs_human",
            "explanation": "Proxy blocks the archival PDF host.",
            "suggested_retry_at": None,
            "failure_category": None,
        }), "")


class Transport:
    def __init__(self, result, on_send=None):
        self.result = result
        self.on_send = on_send
        self.calls = []

    def send(self, intent, *, idempotency_key):
        self.calls.append((intent, idempotency_key))
        if self.on_send is not None:
            self.on_send()
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


def git(root, *args):
    return subprocess.run(
        ("git", *args), cwd=root, text=True, capture_output=True, check=True
    ).stdout.strip()


class AgentRunNotificationTests(unittest.TestCase):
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
        initialize_event_dates(
            self.state, (EventDateTarget("icml", 2026),), Provider(),
            clock=lambda: NOW,
        )
        self.claim = claim_due_agent_run(self.state, clock=lambda: NOW).claim
        run_claimed_codex_agent(
            self.state, self.repo, self.root / "runs", self.claim,
            clock=lambda: NOW, invoker=Invoker(),
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_delivered_report_contains_review_and_retry_state_and_suppresses_replay(self):
        transport = Transport(TransportReceipt("receipt:accepted"))
        outcome = deliver_agent_run_email(
            self.state, self.claim.run_id, transport, clock=lambda: NOW
        )

        self.assertEqual(outcome.status, "delivered")
        self.assertEqual(len(transport.calls), 1)
        intent, key = transport.calls[0]
        self.assertEqual(key, intent.notification_id)
        for expected in (
            "icml 2026", "success", "Scraped and validated the accepted papers.",
            "agent-change.txt", "Worktree:",
            "Schedule: completed (no further checks)",
            "Production comparison: not configured",
            "Promotion:", "promote-run --state", "--data-root <canonical corpus>",
            self.claim.run_id,
        ):
            self.assertIn(expected, intent.body)

        replay = Transport(TransportReceipt("receipt:unused"))
        suppressed = deliver_agent_run_email(
            self.state, self.claim.run_id, replay, clock=lambda: NOW
        )
        self.assertFalse(suppressed.attempted)
        self.assertEqual(replay.calls, [])

    def _write_metadata(self, root, ids):
        path = Path(root) / "metadata" / "icml" / "icml_2026.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([{"id": i, "title": i} for i in ids]),
                        encoding="utf-8")

    def _build(self, canonical_root):
        with ControlStateRepository(
            self.state, writer=Writer.LOCAL_CONTROL_PLANE, clock=lambda: NOW
        ) as repository:
            worktree = Path(
                repository.get_agent_execution_artifact(self.claim.run_id)
                .worktree_path
            )
            self._write_metadata(worktree / "data", ["a", "b", "c"])
            return build_agent_run_email(
                repository, self.claim.run_id,
                canonical_data_root=canonical_root,
            )

    def test_success_report_compares_run_with_production(self):
        canonical = self.root / "corpus"
        self._write_metadata(canonical, ["a", "b"])
        intent = self._build(canonical)
        self.assertEqual(
            intent.subject, "OpenPapers agent: ICML 2026 success (+1 vs production)"
        )
        self.assertIn(
            "Production comparison: run 3 papers vs production 2; 1 new, "
            "0 production ids absent from the run.", intent.body,
        )
        self.assertIn(f"--data-root {canonical}", intent.body)
        self.assertNotIn("WARNING", intent.body)

    def test_success_report_warns_when_production_ids_are_missing(self):
        canonical = self.root / "corpus"
        self._write_metadata(canonical, ["a", "x", "y"])
        intent = self._build(canonical)
        self.assertTrue(intent.subject.endswith("(+2/-2 vs production)"))
        self.assertIn("WARNING: 2 existing production ids", intent.body)

    def test_success_report_handles_new_matching_and_unreadable_production(self):
        canonical = self.root / "corpus"
        intent = self._build(canonical)
        self.assertTrue(intent.subject.endswith("(3 new)"))
        self.assertIn("production has no file", intent.body)
        self._write_metadata(canonical, ["c", "b", "a"])
        intent = self._build(canonical)
        self.assertIn("nothing to promote", intent.body)
        (canonical / "metadata" / "icml" / "icml_2026.json").write_text(
            "{not json", encoding="utf-8")
        intent = self._build(canonical)
        self.assertIn("production metadata unreadable (JSONDecodeError)",
                      intent.body)
        self.assertTrue(intent.subject.endswith("success"))

    def test_promotion_note_is_absent_for_non_success_dispositions(self):
        needs_human_state = self.root / "needs-human.sqlite3"
        initialize_event_dates(
            needs_human_state, (EventDateTarget("aistats", 2026),), Provider(),
            clock=lambda: NOW,
        )
        claim = claim_due_agent_run(needs_human_state, clock=lambda: NOW).claim
        run_claimed_codex_agent(
            needs_human_state, self.repo, self.root / "needs-human-runs", claim,
            clock=lambda: NOW, invoker=NeedsHumanInvoker(),
        )
        with ControlStateRepository(
            needs_human_state, writer=Writer.LOCAL_CONTROL_PLANE, clock=lambda: NOW
        ) as repository:
            intent = build_agent_run_email(
                repository, claim.run_id, canonical_data_root=self.root,
            )
        self.assertNotIn("Promotion:", intent.body)
        self.assertNotIn("Production comparison", intent.body)
        self.assertIn("Schedule: stopped (needs_human)", intent.body)

    def test_not_ready_disposition_is_delivered_without_sending(self):
        not_ready_state = self.root / "not-ready.sqlite3"
        initialize_event_dates(
            not_ready_state, (EventDateTarget("aistats", 2026),), Provider(),
            clock=lambda: NOW,
        )
        claim = claim_due_agent_run(not_ready_state, clock=lambda: NOW).claim
        run_claimed_codex_agent(
            not_ready_state, self.repo, self.root / "not-ready-runs", claim,
            clock=lambda: NOW, invoker=NotReadyInvoker(),
        )
        transport = Transport(TransportReceipt("receipt:unused"))
        outcome = deliver_agent_run_email(
            not_ready_state, claim.run_id, transport, clock=lambda: NOW
        )
        self.assertEqual(outcome.status, "delivered")
        self.assertFalse(outcome.attempted)
        self.assertEqual(transport.calls, [])
        self.assertEqual(outcome.receipt_id, "suppressed:not_ready")

    def _not_ready_series(self, results):
        """Run one aistats 2026 attempt per result; deliver each report."""
        state = self.root / "series.sqlite3"
        initialize_event_dates(
            state, (EventDateTarget("aistats", 2026),), Provider(),
            clock=lambda: NOW,
        )
        outcomes = []
        for index, result in enumerate(results):
            at = NOW + timedelta(days=15 * index)
            claim = claim_due_agent_run(state, clock=lambda: at).claim
            body = {
                "disposition": "not_ready", "suggested_retry_at": None,
                "failure_category": None, "collected_level": None,
                "human_action": None,
            }
            body.update(result)

            class FixedInvoker:
                def invoke(self, invocation):
                    return CodexProcessResult(0, json.dumps(body), "")

            run_claimed_codex_agent(
                state, self.repo, self.root / f"series-{index}", claim,
                clock=lambda: at, invoker=FixedInvoker(),
            )
            transport = Transport(TransportReceipt(f"receipt:{index}"))
            outcome = deliver_agent_run_email(
                state, claim.run_id, transport, clock=lambda: at
            )
            outcomes.append((outcome, transport))
        return outcomes

    def test_every_third_consecutive_not_ready_is_sent_with_history(self):
        outcomes = self._not_ready_series([
            {"explanation": f"Proceedings 404, check {n}."} for n in range(1, 5)
        ])
        sent = [bool(transport.calls) for _, transport in outcomes]
        self.assertEqual(sent, [False, False, True, False])
        intent = outcomes[2][1].calls[0][0]
        self.assertIn("not_ready x3 in a row", intent.subject)
        self.assertIn("Earlier checks (2 total", intent.body)
        self.assertIn("#1", intent.body)
        self.assertIn("Proceedings 404, check 2.", intent.body)
        self.assertEqual(outcomes[3][0].receipt_id, "suppressed:not_ready")

    def test_archival_wait_after_provisional_collection_is_quiet(self):
        outcomes = self._not_ready_series(
            [{"disposition": "success", "collected_level": "provisional",
              "explanation": "Collected 9003 OpenReview papers."}]
            + [{"explanation": "Proceedings not out yet."}] * 3
            + [{"explanation": "Proceedings missing.",
                "human_action": "Confirm the proceedings URL."}]
        )
        sent = [bool(transport.calls) for _, transport in outcomes]
        # The provisional success is reported; the archival wait is not,
        # except when a human action is named.
        self.assertEqual(sent, [True, False, False, False, True])

    def test_not_ready_naming_a_human_action_is_sent_immediately(self):
        (outcome, transport), = self._not_ready_series([{
            "explanation": "Papers are on OpenReview but its host is blocked.",
            "human_action": "Allow openreview.net for this venue.",
        }])
        self.assertTrue(outcome.attempted)
        intent = transport.calls[0][0]
        self.assertIn("action needed", intent.subject)
        self.assertIn(
            "ACTION NEEDED: Allow openreview.net for this venue.", intent.body)
        self.assertIn(
            "Explanation: Papers are on OpenReview but its host is blocked.",
            intent.body)

    def test_provisional_success_report_is_labeled(self):
        state = self.root / "provisional.sqlite3"
        initialize_event_dates(
            state, (EventDateTarget("neurips", 2026),), Provider(),
            clock=lambda: NOW,
        )
        claim = claim_due_agent_run(state, clock=lambda: NOW).claim

        class ProvisionalInvoker:
            def invoke(self, invocation):
                return CodexProcessResult(0, json.dumps({
                    "disposition": "success",
                    "explanation": "9003 OpenReview papers with PDFs.",
                    "suggested_retry_at": None, "failure_category": None,
                    "collected_level": "provisional", "human_action": None,
                }), "")

        run_claimed_codex_agent(
            state, self.repo, self.root / "provisional-runs", claim,
            clock=lambda: NOW, invoker=ProvisionalInvoker(),
        )
        with ControlStateRepository(
            state, writer=Writer.LOCAL_CONTROL_PLANE, clock=lambda: NOW
        ) as repository:
            intent = build_agent_run_email(repository, claim.run_id)
        self.assertIn("success (provisional)", intent.subject)
        self.assertIn("(provisional collection)", intent.body)
        self.assertIn("Next check (archival version / new items):", intent.body)

    def test_transient_failure_retries_and_permanent_failure_is_visible(self):
        transient = Transport(TransportFailure(FailureCategory.TIMEOUT))
        failed = deliver_agent_run_email(
            self.state, self.claim.run_id, transient, clock=lambda: NOW
        )
        self.assertEqual(failed.status, "retryable")

        retried = deliver_agent_run_email(
            self.state, self.claim.run_id,
            Transport(TransportReceipt("receipt:retry")), clock=lambda: NOW,
        )
        self.assertEqual(retried.status, "delivered")
        self.assertEqual(retried.attempt_number, 2)

        other = self.root / "other.sqlite3"
        initialize_event_dates(
            other, (EventDateTarget("aistats", 2026),), Provider(),
            clock=lambda: NOW,
        )
        claim = claim_due_agent_run(other, clock=lambda: NOW).claim
        run_claimed_codex_agent(
            other, self.repo, self.root / "other-runs", claim,
            clock=lambda: NOW, invoker=Invoker(),
        )
        permanent_transport = Transport(
            TransportFailure(FailureCategory.INVALID_RECIPIENT)
        )
        permanent = deliver_agent_run_email(
            other, claim.run_id, permanent_transport, clock=lambda: NOW
        )
        self.assertEqual(permanent.status, "permanent_failure")
        replay = Transport(TransportReceipt("receipt:unused"))
        self.assertFalse(deliver_agent_run_email(
            other, claim.run_id, replay, clock=lambda: NOW
        ).attempted)
        self.assertEqual(replay.calls, [])

    def test_explicit_namespaced_recovery_is_limited_to_protocol_failure(self):
        failed_transport = Transport(
            TransportFailure(FailureCategory.PROTOCOL_ERROR)
        )
        failed = deliver_agent_run_email(
            self.state, self.claim.run_id, failed_transport, clock=lambda: NOW,
            notification_namespace="rehearsal-first",
        )
        self.assertEqual(failed.status, "permanent_failure")

        recovery_transport = Transport(TransportReceipt("receipt:recovered"))
        recovered = deliver_agent_run_email(
            self.state, self.claim.run_id, recovery_transport, clock=lambda: NOW,
            notification_namespace="rehearsal-recovery",
            retry_permanent_protocol_error=True,
        )
        self.assertEqual(recovered.status, "delivered")
        self.assertEqual(recovered.attempt_number, 2)
        first_key = failed_transport.calls[0][1]
        recovery_key = recovery_transport.calls[0][1]
        self.assertNotEqual(first_key, recovery_key)

        with self.assertRaisesRegex(AgentRunReportError, "namespace"):
            deliver_agent_run_email(
                self.state, self.claim.run_id,
                Transport(TransportReceipt("receipt:unused")), clock=lambda: NOW,
                notification_namespace="bad namespace",
            )

    def test_lease_loss_after_acceptance_leaves_visible_in_flight_state(self):
        class Clock:
            value = NOW

            def __call__(self):
                return self.value

            def expire(self):
                self.value += timedelta(seconds=301)

        from automation.control_state import LeaseLostError

        clock = Clock()
        transport = Transport(
            TransportReceipt("receipt:accepted"), on_send=clock.expire
        )
        with self.assertRaises(LeaseLostError):
            deliver_agent_run_email(
                self.state, self.claim.run_id, transport, clock=clock
            )
        replay = Transport(TransportReceipt("receipt:unused"))
        outcome = deliver_agent_run_email(
            self.state, self.claim.run_id, replay, clock=clock
        )
        self.assertEqual(outcome.status, "in_flight")
        self.assertFalse(outcome.attempted)
        self.assertEqual(replay.calls, [])


if __name__ == "__main__":
    unittest.main()
