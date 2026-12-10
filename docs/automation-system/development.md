# Automation development workflow

This page defines the common development and verification workflow for
`automation/` changes. Read [`README.md`](./README.md) and
[`architecture.md`](./architecture.md) first.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -r automation/requirements.txt
```

## Commands

Run the deterministic baseline monitor:

```bash
python automation/monitor.py
python automation/monitor.py --venue icml --year 2026
python automation/monitor.py --no-write
```

The production date estimator is `automation/providers/gemini.py::
GeminiEventDateProvider`, called once per venue/year by
`automation/event_dates.py` before it is due. A stricter, evidence-strict
discovery adapter with its own CLI (`automation/run_discovery.py`) used to
exist alongside it but was never wired into scheduling and was removed on
2026-07-18; `automation/discovery.py` now holds only the small request/error
contract both still share. The date-only path is installed behind the
enabled production gate; development and test commands inject fakes and
make no automatic call.
`automation.event_dates.initialize_event_dates` tests inject an
`EventDateProvider`; there is deliberately no standalone automatic live command:

```bash
python -m unittest automation.tests.test_event_dates -v
python -m unittest automation.tests.test_due_policy -v
python -m unittest automation.tests.test_codex_agent -v
python -m unittest automation.tests.test_agent_worktree_retention -v
python -m unittest automation.tests.test_agent_run_notifications -v
python -m unittest automation.tests.test_agent_production -v
python -m unittest automation.tests.test_control_state_migration -v
python -m unittest automation.tests.test_agent_status -v
python -m unittest automation.tests.test_source_change_hints -v
```

The Codex standing prompt states the readiness policy (collect on the first
public release, with PDFs; archival upgrade later — see `architecture.md`)
and lists the venue/year's earlier attempts; tests in
`automation/tests/test_codex_agent.py` pin its stage wording. It receives the
due policy's accepted retry window. For
`not_ready`, it asks for an evidence-based UTC `suggested_retry_at`, with timely
checks during active/partial publication and an announced revision/proceedings
date used when appropriate. It may still return null; the controller then uses
its configured fallback. Tests must not infer a retry from explanation text.

Monitor-change hint tests use sanitized event mappings and temporary journal /
current-schema databases. A changed available event is de-identified to venue/year,
advances at most one existing future schedule after the wake's ordinary work,
and creates no attempt. Replay, missing schedules, unconfigured targets, and a
newer agent run are deterministic; the next wake still owns every due-policy
gate.

The fake-tested production composition is selected by the installed service.
It returns before constructing adapters whenever
`external_effects_enabled=false`; the current production installation is
enabled, so ordinary development must continue using injected fake adapters.
Its private configuration contract pins the tracked target file hash,
Gemini project/location/model, an absolute Codex binary path, monthly/systemic
agent limits, a separate monthly date-lookup ceiling, worktree retention
bounds, and a bounded sorted list of SHA-256 fingerprints for approved plain
recipients. Legacy schema-2 single-recipient configuration remains readable;
interactive configuration upgrades it to schema 3. Resend API key, sender, and
recipient values are supplied
separately at runtime and must never be committed.

The tracked target file is a bounded cohort policy (schema 3): an explicit
allowlist of the 13 formulaic annual/periodic venues plus manually confirmed
one-off `extra_targets` entries. It does not enroll continuous JMLR because
terminal `success` would miss later papers in the same year. Its
America/Chicago rollover adds the next year in October and moves the active
window in January while preserving all older durable state; ICCV/ECCV are
emitted only for years matching their catalog
`interval_years`/`cycle_anchor_year` cadence. Tests that exercise the
boundary inject an explicit date; ordinary runtime loading uses the local
calendar.

Post-install credential preparation and safe status checks use the dedicated
role and private internal root. These commands do not call a model or send
email:

```bash
python -m automation.agent_credentials --internal-root <private-root> prepare
python -m automation.agent_credentials --internal-root <private-root> status
```

`codex-login`, `google-adc-login`, and `configure-resend` are interactive
operator actions. Resend configuration additionally requires the fixed service
to be stopped, the exact `--confirm-service-stopped` flag, and a non-secret
`--recipient-count` from 1 through 10. Recipient addresses are prompted
individually and must be unique. Never pipe or paste their credential values
into logs, prompts, or tracked files.

Live adapter checks are intentionally three subcommands with three unrelated
flags:

```bash
python -m automation.agent_canary --internal-root <private-root> \
  --repository-root <runtime> --external-root <execution-root> \
  gemini --venue icml --year 2026 --authorize-gemini-live
python -m automation.agent_canary --internal-root <private-root> \
  --repository-root <runtime> --external-root <execution-root> \
  codex --venue icml --year 2026 --authorization-id <id> \
  --authorize-codex-live
python -m automation.agent_canary --internal-root <private-root> \
  --repository-root <runtime> --external-root <execution-root> \
  resend --authorization-id <id> --authorize-resend-live
```

These examples document interfaces; they are not standing live authorization.
One canary flag never authorizes either other adapter or automatic activation.

External-effects control is a separate four-command boundary. `audit` probes
the fixed LaunchDaemon and is read-only (it used to also require a
`--cloud-proof` file proving the retained Cloud Scheduler/Cloud Run rollback
path was paused; that path and the proof requirement were both removed on
2026-07-18 — see `docs/automation.md`'s "Retired cloud rollback path"):

```bash
python -m automation.agent_activation audit \
  --internal-root <private-root> --repository-root <runtime> \
  --execution-root <execution-root> --state <control-state>
```

`rehearse-disabled`, `activate`, and `rollback` additionally require a stopped
service, a fresh private backup destination, and different exact authorization
flags. These interfaces are documented for review; no flag shown in
documentation is standing authority to run it. In particular, disabled
rehearsal/refresh permission cannot be reused with
`--authorize-external-effects-activation`.

The migration helper has two explicit modes. `audit` is read-only and never
prints the supplied path. `rehearse` creates and migrates a new SQLite backup
inside an already-created private directory; it refuses an existing
destination:

```bash
python -m automation.control_state_migration audit --state <control-state>
python -m automation.control_state_migration rehearse \
  --state <control-state> --rehearsal-root <private-empty-directory>
```

Run those commands as the dedicated service role for production evidence.
They do not authorize installation or production migration. See
[`installation-readiness.md`](./installation-readiness.md).

**Removed 2026-07-19**: `automation/upgrade_safety.py` (byte-exact whole-tree
SHA256 manifest verification against a `--expected-commit`, and a 7-stage
`UpgradeStage` state machine with enforced `stage+1`-only transitions and a
`rollback-plan` generator). It verified that the runtime being installed was
a tamper-free copy of a specific commit — a threat model with no realistic
actor on this single-maintainer, physically-controlled host — at the cost of
requiring every upgrade to start from a clean `git commit` before the
candidate could even be built. `upgrade-enabled.zsh` (untracked,
`data/automation/agent-upgrade/`) now does a plain backup →
swap-runtime-directory → restart → single post-restart health read instead;
the git-commit/clean-worktree check that confirms *which* commit is running
is still worth keeping for your own bookkeeping and stayed in the script,
just without the parallel manifest+hash system re-proving what git already
proves. See `docs/automation.md`'s security-posture note for the fuller
reassessment.

Enabled production status is also read-only:

```bash
python -m automation.agent_status report \
  --internal-root <private-root> --repository-root <runtime> \
  --execution-root <execution-root> --state <control-state>
```

The command writes no SQLite, calls no provider, sends no email, and changes
no service/cloud state. The disabled-only refresh command rejects enabled
production and must not be used for future upgrades.

**Removed 2026-07-19**: the two-retained-worktree canary drift proof
(`agent_status.py::create_canary_proof`/`read_canary_proof`, a
`--canary-proof` flag on `report`, and the `canary-proof` subcommand) that
used to compare `codex_installed`/`icml_2026` worktree HEAD/branch/status/
remote-count against a private baseline. It existed to catch the installed
runtime being modified outside the deploy pipeline — a threat model with no
realistic actor on this single-maintainer, physically-controlled host. See
`docs/automation.md`'s security-posture note for the fuller reassessment;
this was one of three tamper-detection mechanisms cut in that pass (the
others: `upgrade_safety.py`'s byte-exact whole-tree hashing and the
`.production-control.v1.json`/`.agent-production-control.v2.json`
integrity-marker chain).

The venue dashboard is a narrower scheduling view and does not need cloud or
canary proofs. Run it as the account that can read the installed database from
the installed runtime directory:

```bash
<installed-python> -m automation.agent_dashboard \
  --state <control-state> --bind 127.0.0.1 --port 8765
```

The schema-2 tracked edition calendar supplies reproducibly verified dates;
every entry records its official HTTPS source, verification date, and whether
the value starts the whole event, main program, or a journal volume. These
provenance fields are validated but never rendered or fetched by the
dashboard. The control state's own estimates fill future editions that are not
yet curated.
The dashboard does not inspect canonical metadata or claim dataset quality —
`statistics.md` remains the source of truth for downloaded coverage.

It refuses any bind other than `127.0.0.1`, rereads state immutably on each
page request, and has no mutation endpoint. Production manages that backend as
a LaunchDaemon. A separate `_openpapers` Caddy LaunchDaemon exposes it over
HTTPS; publicly reachable at
[dashboard.mustcite.com](https://dashboard.mustcite.com) via Cloudflare
Tunnel. Host-specific binding/credential details live in `current-handoff.md`
(host-local, not published).

The page shows one row per catalog venue even when not enrolled. When multiple
years exist, actionable or attention-required work takes precedence over a
newer sleeping or terminal target; year is only a tie-breaker. Rows are ordered
so the venue closest to producing new data sorts first, with a colored progress
indicator next to its phase. The monitor badge represents static registry
configuration, not live monitor health. The
username is `openpapers`. The manually installed leaf certificate expires on
2026-12-03 and is not eligible for Caddy automatic renewal. Renewal requires a
replacement NIU DoIT certificate, matching private key, complete intermediate
chain, hostname/validity verification, and an atomic proxy-only swap retaining
the prior Caddyfile as rollback. Never move the Caddy private key or password
verifier. Do not weaken SQLite permissions or expose the application listener
directly.

## Checks

Minimum checks for an automation-only code change:

```bash
python -m unittest discover -s automation/tests -v
python -m compileall -q automation
python postprocessing/generate_statistics.py --check
git diff --check
```

Run the broader suite when shared scraper, config, validator, or utility
code changes:

```bash
python -m unittest discover -v
python -m compileall -q main.py config.py utils.py scrapers postprocessing automation
```

Use saved sanitized fixtures for tests. A live network call, live agent
invocation, or Mac installation requires the package to state that
explicitly and the operator to authorize it separately — no package inherits
that permission by default.

The production runner sets `sandbox_workspace_write.network_access=true`
together with Codex's network proxy and an exact allowlist for the claimed
venue's cataloged official and archival domains. Preserve both assertions in
`test_codex_agent.py`: removing the toggle prevents real scrapes, while
removing the proxy broadens every run beyond its venue scope.

Isolated success rehearsals namespace report source identity with their
create-once authorization ID. For an older rehearsal already retained as
`permanent_failure/protocol_error` because of a cross-database idempotency-key
collision, `automation.agent_report_recovery` revalidates the worktree and can
make one separately authorized namespaced report attempt. It does not rerun
Codex or the scraper and cannot reopen another permanent category.

## Change workflow

1. Read the required docs in `README.md`'s order.
2. Identify which roadmap phase (in `roadmap.md`) the change belongs to and
   its acceptance criteria. Do not select work from `archive/work-packages.md`.
3. Create a local ExecPlan under `.agent/plans/` when `.agent/PLANS.md`
   requires one (multi-component features, schema/storage migrations, a new
   executable capability, or material security/operational risk — a new
   frequency-gate or agent-execution module qualifies; a small fixture or
   doc fix does not).
4. Implement the narrowest change that satisfies the phase's acceptance
   criteria. Keep strict types at scheduling, isolation, budget, persistence,
   and notification boundaries; do not constrain the coding agent with a
   deterministic list of allowed source or scraper actions.
5. Run the checks above.
6. Update `README.md`'s "Current implementation"/"Not yet active or built" split and
   `roadmap.md`'s status table in the same change if phase status, persisted
   schemas, or safety policy changed.
7. Inspect the full diff and exclude local agent context before committing.

## Documentation hygiene

- Non-archive pages describe only current behavior or the active target.
- Historical P0-P6 packages, canary reviews, and deleted component designs
  stay under `docs/automation-system/archive/`.
- `docs/local-p4*-operations.md` files are ignored, host-specific operational
  records. Preserve them locally for audit/rollback, but never link them as
  required public documentation or copy their private details into Git.
- `docs/automation.md` describes the deployed monitor and rollback boundary;
  this directory describes the target control plane.
- A frequent LaunchDaemon wakeup is not a conference check. Documentation
  must distinguish local due selection from network, discovery, and agent
  effects.
