import hashlib
import json
import os
import tempfile
import unittest
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from automation.local_service.agent_control import (
    InstalledAgentProductionEffect,
    activate_agent_production_root,
    create_agent_activation_backup,
    initialize_agent_production_root,
    rehearse_disabled_agent_activation,
    replace_disabled_agent_production_root,
    replace_enabled_agent_production_root,
    replace_disabled_agent_resend,
    replace_disabled_agent_secrets,
    restore_disabled_agent_production_root,
    validate_agent_production_root,
)
from automation.agent_credentials import prepare_agent_credential_context
from automation.local_service.production import initialize_production_root
from automation.local_service.service import LocalEffectOutcome, LocalEffectStatus
from automation.resend_notifications import recipient_fingerprint
from automation.source_change_hints import SourceChangeHintApplyOutcome


NOW = datetime(2026, 7, 16, 1, 0, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parents[2]


class Baseline:
    def __init__(self):
        self.calls = []

    def run(self, **kwargs):
        self.calls.append(kwargs)
        return LocalEffectOutcome(LocalEffectStatus.NO_DUE_WORK, 0)


class Agent:
    def __init__(self):
        self.calls = []

    def run(self, **kwargs):
        self.calls.append(kwargs)
        return LocalEffectOutcome(LocalEffectStatus.COMPLETED, 1)


class AgentControlTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.internal = self.root / "internal"
        self.repository = self.root / "runtime"
        self.execution = self.root / "external"
        for path in (
            self.internal,
            self.internal / "control",
            self.internal / "monitor",
            self.repository / "automation" / "config",
            self.execution,
        ):
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.agent_source = self.execution / "agent-source"
        self.agent_source.mkdir(mode=0o700)
        subprocess.run(("git", "init", "-q"), cwd=self.agent_source, check=True)
        subprocess.run(
            ("git", "config", "user.name", "Fixture"),
            cwd=self.agent_source, check=True,
        )
        subprocess.run(
            ("git", "config", "user.email", "fixture@example.invalid"),
            cwd=self.agent_source, check=True,
        )
        (self.agent_source / "README.md").write_text("fixture\n", encoding="utf-8")
        subprocess.run(("git", "add", "README.md"), cwd=self.agent_source, check=True)
        subprocess.run(
            ("git", "commit", "-q", "-m", "fixture"),
            cwd=self.agent_source, check=True,
        )
        self.agent_source_commit = subprocess.run(
            ("git", "rev-parse", "HEAD"), cwd=self.agent_source,
            text=True, capture_output=True, check=True,
        ).stdout.strip()
        targets = self.repository / "automation" / "config" / "agent_targets.v1.json"
        targets.write_text(json.dumps({
            "schema_version": 1,
            "targets": [{"venue_id": "icml", "year": 2026}],
        }, indent=2) + "\n", encoding="utf-8")
        registry = ROOT / "automation" / "conferences.json"
        initialize_production_root(self.internal, {
            "schema_version": 1,
            "registry_sha256": hashlib.sha256(registry.read_bytes()).hexdigest(),
            "backup_sha256": "a" * 64,
            "remote_state_generation": "123456789",
            "expected_source_count": 6,
            "smtp_host": "smtp.example.test",
            "smtp_port": 465,
            "smtp_username": "openpapers",
            "email_from": "from@example.test",
            "email_to": "to@example.test",
        }, {
            "schema_version": 1,
            "openreview_username": "review-user",
            "openreview_password": "review-password",
            "smtp_password": "smtp-password",
        })
        self.agent_payload = {
            "schema_version": 2,
            "targets_sha256": hashlib.sha256(targets.read_bytes()).hexdigest(),
            "gemini_project_id": "project-id",
            "gemini_location": "global",
            "gemini_model": "gemini-2.5-flash",
            "monthly_date_lookup_limit": 3,
            "codex_binary": "/usr/bin/false",
            "codex_timeout_seconds": 60,
            "codex_max_output_bytes": 64000,
            "codex_max_changed_files": 100,
            "default_not_ready_delay_hours": 12,
            "minimum_retry_delay_hours": 1,
            "max_suggested_retry_delay_days": 30,
            "failure_backoff_hours": [2, 6, 24, 72],
            "max_consecutive_failures": 5,
            "monthly_run_limit": 120,
            "systemic_failure_threshold": 3,
            "systemic_failure_window_hours": 6,
            "systemic_circuit_delay_hours": 6,
            "minimum_free_bytes": 10_000_000_000,
            "retention_max_retained": 10,
            "retention_max_age_days": 30,
            "retention_max_removals_per_run": 2,
            "resend_recipient_sha256": recipient_fingerprint("to@example.test"),
        }

    def tearDown(self):
        self.temp.cleanup()

    def _configuration(self, *, enabled=False):
        return {
            "schema_version": 2,
            "mode": "agent_production_control",
            "external_effects_enabled": enabled,
            "agent_source_commit": self.agent_source_commit,
            "agent_configuration": self.agent_payload,
        }

    def _run_kwargs(self):
        return {
            "state_path": self.internal / "control" / "state.sqlite3",
            "execution_root": self.execution,
            "scheduled_for": NOW,
            "observed_at": NOW,
        }

    def test_disabled_install_validates_and_never_builds_live_adapters(self):
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(),
            {"schema_version": 2, "resend": None},
        )
        configuration, secrets = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertFalse(configuration.external_effects_enabled)
        self.assertIsNone(secrets)
        baseline = Baseline()
        builds = []
        effect = InstalledAgentProductionEffect(
            repository_root=self.repository,
            baseline=baseline,
            live_builder=lambda **kwargs: builds.append(kwargs),
        )
        result = effect.run(**self._run_kwargs())
        self.assertEqual(result.status, LocalEffectStatus.NO_DUE_WORK)
        self.assertEqual(len(baseline.calls), 1)
        self.assertEqual(builds, [])

    def test_enabled_install_requires_secrets_and_runs_composed_effect(self):
        with self.assertRaisesRegex(ValueError, "secrets are missing"):
            initialize_agent_production_root(
                self.internal, self.repository, self._configuration(enabled=True),
                {"schema_version": 2, "resend": None},
            )
        secrets = {
            "schema_version": 2,
            "resend": {
                "api_key": "placeholder-key",
                "email_from": "from@example.test",
                "email_to": "to@example.test",
            },
        }
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(enabled=True), secrets,
        )
        credentials = prepare_agent_credential_context(self.internal)
        (credentials.codex_home / "auth.json").write_text("{}\n", encoding="utf-8")
        credentials.google_adc.write_text("{}\n", encoding="utf-8")
        os.chmod(credentials.codex_home / "auth.json", 0o600)
        os.chmod(credentials.google_adc, 0o600)
        baseline = Baseline()
        agent = Agent()
        builds = []
        hint_calls = []

        def build(**kwargs):
            builds.append(kwargs)
            return agent

        def apply_hint(*args, **kwargs):
            self.assertEqual(len(agent.calls), 1)
            hint_calls.append((args, kwargs))
            return SourceChangeHintApplyOutcome(1, 0, 0)

        effect = InstalledAgentProductionEffect(
            repository_root=self.repository,
            baseline=baseline,
            live_builder=build,
            hint_applier=apply_hint,
        )
        result = effect.run(**self._run_kwargs())
        self.assertEqual(result.status, LocalEffectStatus.COMPLETED)
        self.assertEqual(result.selection_count, 2)
        self.assertEqual(len(baseline.calls), 1)
        self.assertEqual(len(builds), 1)
        self.assertEqual(
            Path(builds[0]["repository_root"]), self.agent_source.resolve()
        )
        self.assertEqual(len(agent.calls), 1)
        self.assertEqual(len(hint_calls), 1)
        self.assertNotIn("placeholder-key", repr(builds[0]["secrets"]))
        self.assertIs(builds[0]["credentials"].__class__, credentials.__class__)
        self.assertEqual(
            set(builds[0]["scraper_environment"]),
            {"OPENREVIEW_USERNAME", "OPENREVIEW_PASSWORD"},
        )
        self.assertTrue(all(builds[0]["scraper_environment"].values()))

    def test_disabled_replacement_replaces_both_files_and_rejects_activation(self):
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(),
            {"schema_version": 2, "resend": None},
        )
        replacement = self._configuration()
        replacement["agent_configuration"] = dict(
            self.agent_payload, monthly_run_limit=121
        )
        calls = []

        def replace(source, target):
            calls.append(target.name)
            return os.replace(source, target)

        replace_disabled_agent_production_root(
            self.internal, self.repository, self.repository,
            replacement, {"schema_version": 2, "resend": None},
            replace_file=replace,
        )
        self.assertEqual(
            set(calls),
            {".agent-production-config.v2.json", ".agent-production-secrets.v2.json"},
        )
        configuration, _ = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertEqual(configuration.agent.due_policy.monthly_run_limit, 121)
        with self.assertRaisesRegex(ValueError, "cannot enable"):
            replace_disabled_agent_production_root(
                self.internal, self.repository, self.repository,
                self._configuration(enabled=True),
                {"schema_version": 2, "resend": None},
            )

    def test_partial_disabled_replacement_leaves_each_file_independently_valid(self):
        # Without a cross-file marker, an interruption between the two
        # independent file replaces (config succeeds, secrets does not
        # reach its target) no longer fails validation closed the way a
        # marker mismatch used to -- each file is still independently
        # well-formed and schema-valid on its own, just not necessarily
        # from the same "generation". This is an accepted trade-off (see
        # docs/automation.md's security-posture note): the realistic
        # blast radius is small because secrets content rarely changes
        # across a normal replacement.
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(),
            {"schema_version": 2, "resend": None},
        )
        replacement = self._configuration()
        replacement["agent_configuration"] = dict(
            self.agent_payload, monthly_run_limit=121
        )
        calls = 0

        def interrupt(source, target):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("fixture interruption")
            os.replace(source, target)

        with self.assertRaisesRegex(ValueError, "replacement failed"):
            replace_disabled_agent_production_root(
                self.internal, self.repository, self.repository,
                replacement, {"schema_version": 2, "resend": None},
                replace_file=interrupt,
            )
        configuration, _ = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertEqual(configuration.agent.due_policy.monthly_run_limit, 121)

    def test_enabled_replacement_replaces_both_files_and_changes_policy(self):
        secrets = {"schema_version": 2, "resend": {
            "api_key": "placeholder-key",
            "email_from": "from@example.test",
            "email_to": "to@example.test",
        }}
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(enabled=True), secrets,
        )
        replacement = self._configuration(enabled=True)
        replacement["agent_configuration"] = dict(
            self.agent_payload, monthly_run_limit=121
        )
        calls = []

        def replace(source, target):
            calls.append(target.name)
            return os.replace(source, target)

        replace_enabled_agent_production_root(
            self.internal, self.repository, self.repository,
            replacement, secrets, replace_file=replace,
        )

        self.assertEqual(
            set(calls),
            {".agent-production-config.v2.json", ".agent-production-secrets.v2.json"},
        )
        configuration, installed_secrets = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertTrue(configuration.external_effects_enabled)
        self.assertEqual(configuration.agent.due_policy.monthly_run_limit, 121)
        self.assertIsNotNone(installed_secrets)

    def test_enabled_replacement_rejects_disabled_endpoint(self):
        no_secrets = {"schema_version": 2, "resend": None}
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(), no_secrets,
        )
        with self.assertRaisesRegex(ValueError, "enabled current"):
            replace_enabled_agent_production_root(
                self.internal, self.repository, self.repository,
                self._configuration(enabled=True), no_secrets,
            )

    def test_interrupted_enabled_replacement_restores_exact_files(self):
        secrets = {"schema_version": 2, "resend": {
            "api_key": "placeholder-key",
            "email_from": "from@example.test",
            "email_to": "to@example.test",
        }}
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(enabled=True), secrets,
        )
        names = (
            ".agent-production-config.v2.json",
            ".agent-production-secrets.v2.json",
        )
        before = {name: (self.internal / name).read_bytes() for name in names}
        replacement = self._configuration(enabled=True)
        replacement["agent_configuration"] = dict(
            self.agent_payload, monthly_run_limit=121
        )
        calls = 0

        def interrupt(source, target):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("fixture interruption")
            os.replace(source, target)

        with self.assertRaisesRegex(ValueError, "upgrade failed"):
            replace_enabled_agent_production_root(
                self.internal, self.repository, self.repository,
                replacement, secrets, replace_file=interrupt,
            )

        configuration, installed_secrets = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertTrue(configuration.external_effects_enabled)
        self.assertIsNotNone(installed_secrets)
        self.assertEqual(
            before,
            {name: (self.internal / name).read_bytes() for name in names},
        )

    def test_resend_secrets_can_be_installed_without_activation(self):
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(),
            {"schema_version": 2, "resend": None},
        )
        replace_disabled_agent_secrets(
            self.internal, self.repository,
            {"schema_version": 2, "resend": {
                "api_key": "placeholder-key",
                "email_from": "from@example.test",
                "email_to": "to@example.test",
            }},
        )
        configuration, secrets = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertFalse(configuration.external_effects_enabled)
        self.assertIsNotNone(secrets)
        self.assertNotIn("placeholder-key", repr(secrets))

    def test_resend_allowlist_upgrades_legacy_disabled_configuration(self):
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(),
            {"schema_version": 2, "resend": None},
        )

        replace_disabled_agent_resend(
            self.internal,
            self.repository,
            api_key="placeholder-key",
            email_from="from@example.test",
            email_to=("second@example.test", "to@example.test"),
        )

        configuration, secrets = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertFalse(configuration.external_effects_enabled)
        self.assertEqual(len(configuration.agent.resend_recipient_sha256s), 2)
        self.assertEqual(
            secrets.email_to, ("second@example.test", "to@example.test")
        )
        self.assertNotIn("placeholder-key", repr(secrets))

    def test_activation_replaces_both_files_and_retains_disabled_backup(self):
        secrets = {"schema_version": 2, "resend": {
            "api_key": "placeholder-key",
            "email_from": "from@example.test",
            "email_to": "to@example.test",
        }}
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(), secrets,
        )
        backup = self.root / "activation-backup"
        calls = []

        def replace(source, target):
            calls.append(target.name)
            os.replace(source, target)

        activate_agent_production_root(
            self.internal,
            self.repository,
            backup,
            replace_file=replace,
        )

        self.assertEqual(
            set(calls),
            {".agent-production-config.v2.json", ".agent-production-secrets.v2.json"},
        )
        configuration, installed_secrets = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertTrue(configuration.external_effects_enabled)
        self.assertIsNotNone(installed_secrets)
        self.assertTrue(backup.is_dir())

    def test_interrupted_activation_restores_exact_disabled_files(self):
        secrets = {"schema_version": 2, "resend": {
            "api_key": "placeholder-key",
            "email_from": "from@example.test",
            "email_to": "to@example.test",
        }}
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(), secrets,
        )
        names = (
            ".agent-production-config.v2.json",
            ".agent-production-secrets.v2.json",
        )
        before = {name: (self.internal / name).read_bytes() for name in names}
        calls = 0

        def interrupt_once(source, target):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("fixture interruption")
            os.replace(source, target)

        with self.assertRaisesRegex(ValueError, "activation failed"):
            activate_agent_production_root(
                self.internal,
                self.repository,
                self.root / "activation-backup",
                replace_file=interrupt_once,
            )

        configuration, _ = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertFalse(configuration.external_effects_enabled)
        self.assertEqual(
            before,
            {name: (self.internal / name).read_bytes() for name in names},
        )

    def test_explicit_restore_recovers_malformed_configuration(self):
        secrets = {"schema_version": 2, "resend": {
            "api_key": "placeholder-key",
            "email_from": "from@example.test",
            "email_to": "to@example.test",
        }}
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(), secrets,
        )
        backup = self.root / "activation-backup"
        create_agent_activation_backup(
            self.internal, self.repository, backup
        )
        config = self.internal / ".agent-production-config.v2.json"
        config.write_text("{not valid json", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid"):
            validate_agent_production_root(self.internal, self.repository)

        restore_disabled_agent_production_root(
            self.internal, self.repository, backup
        )

        configuration, _ = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertFalse(configuration.external_effects_enabled)

    def test_hand_editing_the_effects_bit_now_takes_effect_directly(self):
        # Intentional behavior change (2026-07-19): activation used to be
        # gated by a marker binding config+secrets+baseline together, so a
        # raw hand-edit of external_effects_enabled left the marker stale
        # and validation refused it -- only activate_agent_production_root
        # (which recomputed the marker) could really flip the bit. Without
        # a marker, each file validates on its own schema merits, so a
        # direct edit of a well-formed config file now takes effect on the
        # next validation, same as calling the dedicated activation
        # function would. Accepted trade-off for a single-maintainer host
        # with no other writer: see docs/automation.md's security-posture
        # note.
        secrets = {"schema_version": 2, "resend": {
            "api_key": "placeholder-key",
            "email_from": "from@example.test",
            "email_to": "to@example.test",
        }}
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(), secrets,
        )
        config = self.internal / ".agent-production-config.v2.json"
        payload = json.loads(config.read_text(encoding="utf-8"))
        payload["external_effects_enabled"] = True
        config.write_text(
            json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        configuration, secrets_out = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertTrue(configuration.external_effects_enabled)
        self.assertIsNotNone(secrets_out)

    def test_disabled_activation_rehearsal_is_byte_exact(self):
        secrets = {"schema_version": 2, "resend": {
            "api_key": "placeholder-key",
            "email_from": "from@example.test",
            "email_to": "to@example.test",
        }}
        initialize_agent_production_root(
            self.internal, self.repository, self._configuration(), secrets,
        )
        names = (
            ".agent-production-config.v2.json",
            ".agent-production-secrets.v2.json",
        )
        before = {name: (self.internal / name).read_bytes() for name in names}

        rehearse_disabled_agent_activation(
            self.internal,
            self.repository,
            self.root / "activation-rehearsal-backup",
        )

        configuration, _ = validate_agent_production_root(
            self.internal, self.repository
        )
        self.assertFalse(configuration.external_effects_enabled)
        self.assertEqual(
            before,
            {name: (self.internal / name).read_bytes() for name in names},
        )


if __name__ == "__main__":
    unittest.main()
