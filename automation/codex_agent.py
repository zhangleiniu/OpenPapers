"""Uninstalled Codex CLI runner confined to an isolated Git worktree."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping, Protocol

from automation.control_state import (
    DEFAULT_LEASE_TTL_SECONDS,
    AgentRunAttemptRecord,
    AgentRunClaim,
    ControlStateRepository,
)
from automation.configuration import load_venue_catalog
from automation.domain import Writer
from automation.due_policy import (
    PROVISIONAL_EXPLANATION_PREFIX,
    AgentRunResult,
    DuePolicy,
    complete_agent_run,
)


RESULT_SCHEMA = Path(__file__).with_name("schemas") / "v1" / "agent-run-result.json"


@dataclass(frozen=True)
class CodexRunConfig:
    codex_binary: str = "codex"
    timeout_seconds: int = 3600
    max_output_bytes: int = 8_000_000
    max_changed_files: int = 500

    def __post_init__(self) -> None:
        for value, field in (
            (self.timeout_seconds, "timeout_seconds"),
            (self.max_output_bytes, "max_output_bytes"),
            (self.max_changed_files, "max_changed_files"),
        ):
            if not isinstance(value, int) or isinstance(value, bool) or value < 1:
                raise ValueError(f"{field} must be a positive integer")


@dataclass(frozen=True)
class CodexInvocation:
    argv: tuple[str, ...]
    cwd: Path
    timeout_seconds: int


@dataclass(frozen=True)
class CodexProcessResult:
    returncode: int
    stdout: str
    stderr: str


class CodexInvoker(Protocol):
    def invoke(self, invocation: CodexInvocation) -> CodexProcessResult:
        """Run one bounded Codex process or raise TimeoutExpired."""


class SubprocessCodexInvoker:
    """Run Codex with an explicit environment.

    ``redact_values`` are secrets placed in that environment (for example
    the OpenReview password scrapers need); they are replaced in the
    captured output so the agent cannot echo them into a persisted result.
    """

    def __init__(
        self,
        environment: Mapping[str, str] | None = None,
        *,
        redact_values: tuple[str, ...] = (),
    ) -> None:
        self._environment = (
            os.environ.copy() if environment is None else dict(environment)
        )
        self._redact_values = tuple(
            sorted({value for value in redact_values if value}, key=len, reverse=True)
        )

    def _redact(self, text: str) -> str:
        for value in self._redact_values:
            text = text.replace(value, "[REDACTED]")
        return text

    def invoke(self, invocation: CodexInvocation) -> CodexProcessResult:
        completed = subprocess.run(
            invocation.argv,
            cwd=invocation.cwd,
            env=self._environment,
            text=True,
            capture_output=True,
            timeout=invocation.timeout_seconds,
            check=False,
        )
        return CodexProcessResult(
            completed.returncode,
            self._redact(completed.stdout),
            self._redact(completed.stderr),
        )


@dataclass(frozen=True)
class CodexExecutionOutcome:
    result: AgentRunResult
    worktree_path: Path
    branch_name: str
    base_commit: str
    changed_files: tuple[str, ...]
    returncode: int | None
    timed_out: bool


def _catalog_venue(venue_id: str) -> Mapping[str, object]:
    catalog = load_venue_catalog()
    venue = next(
        (item for item in catalog["venues"] if item["venue_id"] == venue_id),
        None,
    )
    if venue is None:
        raise ValueError("agent venue is not in the catalog")
    return venue


def _network_arguments(venue_id: str) -> tuple[str, ...]:
    """Return a workspace-sandbox network allowlist for one catalog venue."""
    venue = _catalog_venue(venue_id)
    domains = sorted(set(
        venue["official_domains"] + venue["archival_domains"]
        + venue.get("provisional_domains", [])
    ))
    rules = ", ".join(f'"{domain}"="allow"' for domain in domains)
    return (
        "--config", "sandbox_workspace_write.network_access=true",
        "--config", "features.network_proxy.enabled=true",
        "--config", f"features.network_proxy.domains={{ {rules} }}",
    )


def _is_continuous(venue_id: str) -> bool:
    return _catalog_venue(venue_id)["lifecycle"]["kind"] == "continuous"


def _git(root: Path, *args: str) -> str:
    completed = subprocess.run(
        ("git", *args), cwd=root, text=True, capture_output=True, check=False
    )
    if completed.returncode != 0:
        raise RuntimeError(f"git command failed: {' '.join(args)}")
    return completed.stdout.strip()


def _git_status_lines(root: Path) -> tuple[str, ...]:
    """Return raw `git status --porcelain=v1` lines, one file change each.

    Unlike `_git`, this must not `.strip()` the combined output: porcelain
    status codes use a leading space for "worktree only" changes (e.g.
    " M path"), and stripping the whole string eats that space off the
    first line whenever it's the character at position zero, silently
    corrupting that entry's status/path split for any later parser.
    """
    completed = subprocess.run(
        ("git", "status", "--porcelain=v1", "--untracked-files=all"),
        cwd=root, text=True, capture_output=True, check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError("git command failed: status --porcelain=v1")
    return tuple(filter(None, completed.stdout.split("\n")))


PROMPT_HISTORY_LIMIT = 6
_MAX_CORPUS_METADATA_BYTES = 512 * 1024 * 1024


@dataclass(frozen=True)
class CorpusSummary:
    """Read-only facts about one venue/year in the canonical corpus."""

    papers: int
    provisional: int
    with_pdf: int

    @property
    def provisional_collected(self) -> bool:
        return self.papers > 0 and self.provisional > 0 \
            and self.with_pdf == self.papers


def corpus_summary(
    canonical_data_root: Path | None, venue_id: str, year: int,
) -> CorpusSummary | None:
    """Summarize canonical metadata; None when absent or unreadable.

    The agent's worktree never contains the canonical corpus, so this is the
    only way a run learns that a provisional release was already collected
    outside automation (for example by the maintainer by hand).
    """
    if canonical_data_root is None:
        return None
    path = Path(canonical_data_root) / "metadata" / venue_id / f"{venue_id}_{year}.json"
    try:
        if path.stat().st_size > _MAX_CORPUS_METADATA_BYTES:
            return None
        records = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(records, list):
        return None
    records = [record for record in records if isinstance(record, dict)]
    return CorpusSummary(
        papers=len(records),
        provisional=sum(
            record.get("publication_status") == "provisional" for record in records
        ),
        with_pdf=sum(bool(record.get("pdf_path")) for record in records),
    )
_HISTORY_EXPLANATION_CHARS = 700


def _previous_attempts(
    state_path: Path, claim: AgentRunClaim, clock: Callable[[], datetime],
) -> tuple[AgentRunAttemptRecord, ...]:
    """Completed earlier attempts for the claimed venue/year, oldest first."""
    with ControlStateRepository(
        Path(state_path), writer=Writer.LOCAL_CONTROL_PLANE, clock=clock,
    ) as repository:
        attempts = repository.list_agent_run_attempts(claim.venue_id, claim.year)
    return tuple(
        attempt for attempt in attempts
        if attempt.run_id != claim.run_id and attempt.disposition != "active"
    )


def _history_section(history: tuple[AgentRunAttemptRecord, ...]) -> str:
    if not history:
        return "This is the first automated check of this venue/year."
    recent = history[-PROMPT_HISTORY_LIMIT:]
    lines = [
        f"Earlier automated checks of this venue/year ({len(history)} total; "
        f"the last {len(recent)} shown, oldest first):"
    ]
    for attempt in recent:
        explanation = " ".join((attempt.explanation or "").split())
        if len(explanation) > _HISTORY_EXPLANATION_CHARS:
            explanation = explanation[:_HISTORY_EXPLANATION_CHARS] + "..."
        lines.append(
            f"- #{attempt.attempt_number} {attempt.started_at[:16]}Z "
            f"{attempt.disposition}: {explanation}"
        )
    return "\n".join(lines)


def provisional_already_collected(
    history, corpus: CorpusSummary | None,
) -> bool:
    """True once the venue/year is waiting only for its archival version."""
    return any(
        attempt.disposition == "success"
        and (attempt.explanation or "").startswith(PROVISIONAL_EXPLANATION_PREFIX)
        for attempt in history
    ) or (corpus is not None and corpus.provisional_collected)


def _consecutive_not_ready(history: tuple[AgentRunAttemptRecord, ...]) -> int:
    count = 0
    for attempt in reversed(history):
        if attempt.disposition != "not_ready":
            break
        count += 1
    return count


def _prompt(
    claim: AgentRunClaim,
    policy: DuePolicy,
    *,
    is_continuous: bool,
    history: tuple[AgentRunAttemptRecord, ...] = (),
    corpus: CorpusSummary | None = None,
) -> str:
    started = datetime.fromisoformat(claim.started_at.replace("Z", "+00:00"))
    earliest = (started + policy.minimum_retry_delay).astimezone(timezone.utc)
    latest = (started + policy.max_suggested_retry_delay).astimezone(timezone.utc)
    earliest_text = earliest.isoformat().replace("+00:00", "Z")
    latest_text = latest.isoformat().replace("+00:00", "Z")
    venue, year = claim.venue_id, claim.year
    provisional_done = next((
        attempt for attempt in reversed(history)
        if attempt.disposition == "success"
        and (attempt.explanation or "").startswith(PROVISIONAL_EXPLANATION_PREFIX)
    ), None)
    if is_continuous:
        stage = f"""
{venue} publishes continuously with no discrete edition: success means this
check's scrape is complete and up to date as of now, not that the venue is
permanently done. Expect to be invoked again later
({policy.recurring_recheck_interval} after this success) to pick up newly
published items since this check. Report collected_level "archival"."""
    elif provisional_done is not None or (
        corpus is not None and corpus.provisional_collected
    ):
        collected_by = (
            f"Attempt #{provisional_done.attempt_number} "
            f"({provisional_done.started_at[:10]})"
            if provisional_done is not None
            else "The canonical corpus"
        )
        stage = f"""
Stage: ARCHIVAL UPGRADE. {collected_by} already holds the public provisional
release, and the maintainer promotes such data into the canonical corpus. Do
not collect the provisional release again. Only determine whether the official
archival proceedings now exist. If they do, make the scraper read them (records
tagged publication_status "archival"), scrape and validate at level archival,
and return success with collected_level "archival"; the maintainer merges them
over the provisional records, which keeps every stable paper ID and replaces
the PDFs. If they do not, return not_ready with a retry time for the archival
release; proceedings usually take months, so prefer an announced or
historically typical proceedings date near the end of the window over short
polling. First compare the corpus counts below with the accepted papers public
now, counted from the live paper list the scraper reads (for OpenReview venues,
the authenticated accepted list), after reading docs/{venue}.md and
docs/known-issues.md for differences already explained. A total quoted in a
blog post, fact sheet, or news item is a snapshot that ignores later
withdrawals: a difference from it alone is not a gap, so mention it in the
explanation only. If the live list has papers the corpus lacks, or PDFs are
missing, return needs_human with human_action stating the gap and how you
counted it (the corpus is outside this worktree)."""
    else:
        stage = f"""
Stage: FIRST COLLECTION. The goal of OpenPapers is to give researchers a
venue's papers as soon as they are public. Collect {venue} {year} as soon as
its accepted papers are publicly released in ANY form, with PDFs: the official
archival proceedings if they exist, otherwise the venue's official OpenReview
group, its official conference/virtual site, or a public accepted-paper list
(for example papercopilot) whose PDFs you then fetch from OpenReview, the
official site, or arXiv. Do not wait for proceedings that are months away when
papers are already public: that is the failure this prompt exists to prevent.
Tag pre-proceedings records publication_status "provisional" so a later
archival scrape upgrades them in place, scrape with `python3 main.py {venue} {year}`,
then validate with `python3 postprocessing/validate_year.py {venue} {year}
--data-root data --metadata-root data/metadata --level metadata
--require-pdfs` and return success with collected_level "provisional" (or
"archival" when the proceedings themselves were scraped). Metadata without
PDFs is not a success.
Before deciding, read docs/{venue}.md and the scraper to see how earlier years
were collected and reuse that route; a new year often only needs its
source identifiers (OpenReview group, track names, list URL) updated."""
    corpus_line = ""
    if corpus is not None:
        corpus_line = (
            f"\nCanonical corpus now (read by the controller; not in this "
            f"worktree): {corpus.papers} {venue} {year} papers, "
            f"{corpus.provisional} tagged provisional, {corpus.with_pdf} with PDFs."
        )
    escalation = ""
    repeats = _consecutive_not_ready(history)
    if repeats >= 2 and "FIRST COLLECTION" in stage:
        escalation = f"""
The last {repeats} checks all ended not_ready. Do not repeat their reasoning:
identify which assumption kept them waiting, test a different route, and say
in the explanation what is different this time. If a human could unblock it,
return needs_human with human_action instead of waiting again."""
    return f"""Handle {venue} {year} for OpenPapers in this isolated worktree. Investigate the
web and repository, reuse or repair the scraper, run the scrape and required
validation when ready, and leave all useful edits in this worktree. Never
commit, push, merge, deploy, edit Git metadata, or modify another checkout.
{stage}

{_history_section(history)}{corpus_line}
{escalation}
Python: `python3` on PATH is the service's interpreter with the scrapers'
dependencies installed; run the repository's scrapers and validator with it
rather than writing standalone replacements.
Access: command network is limited to this venue's allowlisted domains
(official, archival, and provisional hosts such as openreview.net and
arxiv.org). OPENREVIEW_USERNAME/OPENREVIEW_PASSWORD are set in your
environment: OpenReview challenges anonymous API and PDF requests, so use the
authenticated client in scrapers/openreview.py (OpenReviewClient) for both.
Never print, log, or write these credentials anywhere. If a source obstructs
access to public papers or PDFs, try legitimate routes first (authenticated
API, official mirrors, arXiv), then technical workarounds (browser-like
requests, session reuse); keep request rates moderate. Never use other
people's credentials, exploit vulnerabilities, or fetch paywalled content.
Conclude PDFs are unreachable only after both. If a host you need
is not allowlisted, a credential is missing, or a policy question blocks you,
return needs_human and put the exact action (the domain to allow, the
credential, the decision) in human_action.

Scope: the tracks the scraper collects today are past decisions, not a
definition of what belongs in OpenPapers. When the venue publicly lists a group
of papers the scraper does not collect (a new or renamed track, journal-track
presentations), look for a recorded decision in docs/{venue}.md and
docs/scope.md; a group listed there as open is already known. If there is none,
do not dismiss the group as out of scope and do not collect it: name it
in human_action with its source, its paper count, and whether it contains
peer-reviewed full papers, so the maintainer can decide. This alone does not
change the disposition; not_ready may carry a human_action. If the scraper stops
because a maintainer decision is needed on a track, do not add a rule or edit
the track cache yourself: return needs_human and name the track the same way.
Keep human_action under 1000 characters.

Return only the required structured result: success only after scrape and
validation complete; not_ready only when the papers are genuinely not public
yet; needs_human when a person must act; failed for operational or code
failure. collected_level is set only for success. human_action is null unless
the maintainer must do something. The explanation must state what is public
right now (with counts), what you did, what blocks completion, and what changed
since the previous check.

For not_ready, investigate the most relevant next publication signal and set
suggested_retry_at to a concrete UTC timestamp between {earliest_text} and
{latest_text} when there is a credible timing basis. Check actively during a
conference or partial/rapid official release; otherwise use an announced
camera-ready, revision, or proceedings date when available. Do not minimize
normal agent use merely to save calls: a venue may release thousands of papers.
Use null only when no defensible time in that window exists. Explain the timing
basis briefly, but do not treat a date or source change as readiness proof.
For a provisional success, suggested_retry_at may name when to look for the
archival proceedings (same window); otherwise null."""


_LEGACY_RESULT_FIELDS = frozenset(
    {"disposition", "explanation", "suggested_retry_at", "failure_category"}
)
_RESULT_FIELDS = _LEGACY_RESULT_FIELDS | {"collected_level", "human_action"}


def parse_codex_result(raw: str) -> AgentRunResult:
    try:
        body = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Codex returned malformed structured output") from exc
    # The four-field form predates collected_level/human_action; it is still
    # accepted (as an archival success, no human action) for compatibility.
    if not isinstance(body, dict) or set(body) not in (
        _RESULT_FIELDS, _LEGACY_RESULT_FIELDS
    ):
        raise ValueError("Codex result fields are invalid")
    disposition = body["disposition"]
    explanation = body["explanation"]
    failure = body["failure_category"]
    level = body.get("collected_level")
    action = body.get("human_action")
    if (
        disposition not in {"success", "not_ready", "needs_human", "failed"}
        or not isinstance(explanation, str)
        or not explanation.strip()
        or len(explanation) > 4000
        or (failure is not None and not isinstance(failure, str))
        or (isinstance(failure, str) and (not failure.strip() or len(failure) > 200))
        or (disposition == "failed" and not isinstance(failure, str))
        or level not in {None, "provisional", "archival"}
        or (level is not None and disposition != "success")
        or (action is not None and (
            not isinstance(action, str) or not action.strip() or len(action) > 1000
        ))
    ):
        raise ValueError("Codex result values are invalid")
    suggested = body["suggested_retry_at"]
    if suggested is not None:
        try:
            suggested = datetime.fromisoformat(suggested.replace("Z", "+00:00"))
        except (AttributeError, ValueError) as exc:
            raise ValueError("Codex retry time is invalid") from exc
        if suggested.tzinfo is None or suggested.utcoffset() is None:
            raise ValueError("Codex retry time is invalid")
        suggested = suggested.astimezone(timezone.utc)
    provisional = disposition == "success" and level == "provisional"
    if disposition != "not_ready" and not provisional and suggested is not None:
        raise ValueError("Codex retry suggestion is inconsistent")
    if disposition != "failed":
        failure = None
    return AgentRunResult(
        disposition, explanation, suggested, failure,
        collected_level=level if disposition == "success" else None,
        human_action=action.strip() if isinstance(action, str) else None,
    )


def run_claimed_codex_agent(
    state_path: Path,
    repository_root: Path,
    runs_root: Path,
    claim: AgentRunClaim,
    *,
    clock: Callable[[], datetime],
    invoker: CodexInvoker,
    policy: DuePolicy = DuePolicy(),
    config: CodexRunConfig = CodexRunConfig(),
    canonical_data_root: Path | None = None,
) -> CodexExecutionOutcome:
    """Run one claimed Codex task and apply its validated due-state result.

    ``canonical_data_root`` (optional, read-only) lets the prompt report what
    the canonical corpus already holds for the claimed venue/year.
    """
    repository_root = Path(repository_root).resolve()
    runs_root = Path(runs_root).resolve()
    primary_head = _git(repository_root, "rev-parse", "HEAD")
    primary_status = _git(repository_root, "status", "--porcelain=v1", "--untracked-files=all")
    if primary_status:
        raise RuntimeError("primary checkout must be clean before agent execution")
    suffix = claim.run_id.split(":", 1)[-1][:16]
    worktree = runs_root / suffix
    branch = f"automation/agent/{suffix}"
    runs_root.mkdir(parents=True, exist_ok=True)
    if worktree.exists():
        raise RuntimeError("agent worktree path already exists")
    _git(repository_root, "worktree", "add", "-b", branch, str(worktree), primary_head)
    artifact_started = clock()
    with ControlStateRepository(
        Path(state_path), writer=Writer.LOCAL_CONTROL_PLANE,
        clock=lambda: artifact_started,
    ) as repository:
        lease = repository.acquire_lease(
            "agent-execution", ttl_seconds=DEFAULT_LEASE_TTL_SECONDS
        )
        try:
            repository.begin_agent_execution_artifact(
                claim,
                runs_root=runs_root,
                worktree_path=worktree,
                branch_name=branch,
                base_commit=primary_head,
                started_at=artifact_started,
                lease=lease,
            )
        finally:
            repository.release_lease(lease)
    is_continuous = _is_continuous(claim.venue_id)
    history = _previous_attempts(state_path, claim, clock)
    corpus = corpus_summary(canonical_data_root, claim.venue_id, claim.year)
    invocation = CodexInvocation(
        (
            config.codex_binary, "--ask-for-approval", "never", "exec",
            "--ephemeral", "--ignore-user-config", "--ignore-rules",
            "--sandbox", "workspace-write", "--cd", str(worktree),
            "--config", 'mcp_servers={}', "--config", 'web_search="cached"',
            *_network_arguments(claim.venue_id),
            "--output-schema", str(RESULT_SCHEMA),
            _prompt(
                claim, policy, is_continuous=is_continuous, history=history,
                corpus=corpus,
            ),
        ),
        worktree,
        config.timeout_seconds,
    )
    timed_out = False
    returncode = None
    try:
        process = invoker.invoke(invocation)
        returncode = process.returncode
        if len(process.stdout.encode()) + len(process.stderr.encode()) \
                > config.max_output_bytes:
            result = AgentRunResult("failed", "Codex output exceeded the limit.", failure_category="output_limit")
        elif process.returncode != 0:
            result = AgentRunResult("failed", "Codex exited unsuccessfully.", failure_category="process_exit")
        else:
            try:
                result = parse_codex_result(process.stdout)
            except ValueError:
                result = AgentRunResult("failed", "Codex returned invalid structured output.", failure_category="invalid_result")
    except subprocess.TimeoutExpired:
        timed_out = True
        result = AgentRunResult("failed", "Codex exceeded its execution timeout.", failure_category="timeout")
    if _git(worktree, "rev-parse", "HEAD") != primary_head:
        result = AgentRunResult("needs_human", "Codex changed Git HEAD; automatic handling stopped.")
    if _git(repository_root, "rev-parse", "HEAD") != primary_head or _git(
        repository_root, "status", "--porcelain=v1", "--untracked-files=all"
    ) != primary_status:
        raise RuntimeError("primary checkout changed during agent execution")
    all_changed = _git_status_lines(worktree)
    changed = all_changed[:config.max_changed_files]
    if len(all_changed) > config.max_changed_files:
        result = AgentRunResult(
            "failed", "Changed-file inventory exceeded the retained limit.",
            failure_category="inventory_limit",
        )
    complete_agent_run(
        state_path, claim, result, clock=clock, policy=policy,
        changed_files=changed, returncode=returncode, timed_out=timed_out,
        is_continuous=is_continuous,
    )
    return CodexExecutionOutcome(result, worktree, branch, primary_head, changed, returncode, timed_out)
