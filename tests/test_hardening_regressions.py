"""Regression tests for the 0.2.15 hardening fixes.

Each test reproduces a defect reported against 0.2.14 and fails on that release:
symlinked paths reaching protected Timeshift snapshots, SMTP TLS without
certificate verification, interrupted restores skipping rollback, a failed
stream-buffer start leaving the sender running, and runtime logs that Git did
not ignore. Only temporary files, mocks and harmless local processes are used.
"""

from __future__ import annotations

from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from timeshift_btrfs_sync import commands, mail, restore, tree_ops
from timeshift_btrfs_sync.btrfs_ops import BtrfsOps
from timeshift_btrfs_sync.cli import TerminationRequested
from timeshift_btrfs_sync.commands import Completed
from timeshift_btrfs_sync.config import ConfigError, load_config
from timeshift_btrfs_sync.endpoint import CommandEndpoint

import test_restore_snapshot as restore_harness


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _delete(root, protected, *, endpoint=None):
    """Dry-run the shared tree engine with the filesystem probes faked."""

    ops = BtrfsOps(endpoint or CommandEndpoint.local("test"), "", "btrfs")
    with (
        patch.object(tree_ops, "_path_exists", return_value=(True, "")),
        patch.object(BtrfsOps, "meta", return_value=None),
        patch.object(tree_ops, "list_direct_entries", return_value=([], "")),
    ):
        return tree_ops.delete_subvolume_tree(
            ops, str(root), protected_roots=[str(item) for item in protected],
            allow_empty_ordinary_root=True, dry_run=True,
        )


class SymlinkProtectionTests(unittest.TestCase):
    """Protection must hold for the physical path, not only for the path text."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.snapshots = self.base / "top/timeshift-btrfs/snapshots"
        self.snapshots.mkdir(parents=True)
        self.addCleanup(self._tmp.cleanup)

    def test_root_reaching_protected_tree_through_symlink_is_refused(self) -> None:
        (self.base / "backup").symlink_to(self.snapshots)
        result = _delete(self.base / "backup/2026-01-01_00-00-00", [self.snapshots])
        self.assertTrue(any("protected" in error for error in result.errors), result.errors)

    def test_ancestor_of_protected_tree_reached_through_symlink_is_refused(self) -> None:
        (self.base / "alias").symlink_to(self.base / "top")
        result = _delete(self.base / "top", [self.base / "alias/timeshift-btrfs/snapshots"])
        self.assertTrue(any("contains protected root" in error for error in result.errors), result.errors)

    def test_separate_physical_paths_are_still_allowed(self) -> None:
        other = self.base / "backup/2026-01-01_00-00-00"
        other.mkdir(parents=True)
        result = _delete(other, [self.snapshots])
        self.assertFalse(any("protected" in error for error in result.errors), result.errors)

    def remote_endpoint(self, realpath_status: int, realpath_output: str) -> MagicMock:
        """A remote endpoint whose one probe call answers like the source host would."""

        import base64

        def frame(key: str, status: int, text: str) -> str:
            return f"TSBTRFS_TREE_PROBE\t{key}\t{status}\t{base64.b64encode(text.encode()).decode()}\n"

        endpoint = MagicMock(spec=CommandEndpoint)
        endpoint.label = endpoint.location = "remote"
        endpoint.source = object()
        endpoint.shell_command.side_effect = lambda argv: " ".join(argv)
        endpoint.run_shell.return_value = Completed(
            0,
            frame("exists", 0, "") + frame("realpath", realpath_status, realpath_output)
            + frame("show", 1, "not a subvolume") + frame("entries", 0, ""),
            "",
        )
        return endpoint

    def test_remote_paths_are_resolved_on_their_own_host_without_sudo(self) -> None:
        endpoint = self.remote_endpoint(0, "/snaps/2026-01-01_00-00-00\n/snaps\n")
        ops = BtrfsOps(endpoint, "sudo -n", "btrfs")
        result = tree_ops.delete_subvolume_tree(
            ops, "/backup-link/2026-01-01_00-00-00", protected_roots=["/snaps"],
            allow_empty_ordinary_root=True, dry_run=True,
        )
        self.assertTrue(any("protected" in error for error in result.errors), result.errors)
        script = endpoint.run_shell.call_args.args[0]
        self.assertIn("realpath -m -- /backup-link/2026-01-01_00-00-00 /snaps", script)
        self.assertNotIn("sudo -n realpath", script)
        self.assertEqual(endpoint.run_shell.call_count, 1, "resolution must share the single probe call")

    def test_unresolvable_remote_paths_fail_closed(self) -> None:
        endpoint = self.remote_endpoint(127, "realpath: not found")
        ops = BtrfsOps(endpoint, "", "btrfs")
        result = tree_ops.delete_subvolume_tree(
            ops, "/cache/2026-01-01_00-00-00", protected_roots=["/snaps"],
            allow_empty_ordinary_root=True, dry_run=True,
        )
        self.assertTrue(any("cannot resolve" in error for error in result.errors), result.errors)

    def write_local_config(self, *, target: Path, cache: Path) -> Path:
        path = self.base / "config.toml"
        path.write_text(
            'name = "symlink-test"\n[source]\nmode = "local"\n'
            f'snapshot_root = "{self.snapshots}"\ncache_root = "{cache}"\n'
            'subvolumes = ["@"]\nsudo = ""\n'
            f'[destination]\ntarget_root = "{target}"\nsudo = ""\n',
            encoding="utf-8",
        )
        return path

    def test_local_config_rejects_target_resolving_inside_snapshots(self) -> None:
        (self.base / "backup").symlink_to(self.snapshots)
        config = self.write_local_config(target=self.base / "backup/repo", cache=self.base / "top/cache")
        with self.assertRaisesRegex(ConfigError, "overlap"):
            load_config(config)

    def test_local_config_rejects_cache_containing_snapshots_through_symlink(self) -> None:
        (self.base / "cache-link").symlink_to(self.base / "top")
        config = self.write_local_config(target=self.base / "backup", cache=self.base / "cache-link")
        with self.assertRaisesRegex(ConfigError, "snapshot_root must not be inside"):
            load_config(config)

    def test_local_config_with_separate_roots_still_loads(self) -> None:
        config = self.write_local_config(target=self.base / "backup", cache=self.base / "top/cache")
        self.assertEqual(load_config(config).destination.target_root, self.base / "backup")


class _RecordingSMTP:
    instances: list["_RecordingSMTP"] = []

    def __init__(self, *args, **kwargs) -> None:
        self.kwargs = kwargs
        self.starttls_kwargs = None
        _RecordingSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> bool:
        return False

    def starttls(self, *args, **kwargs) -> None:
        self.starttls_kwargs = kwargs

    def login(self, *args) -> None:
        pass

    def send_message(self, *args) -> None:
        pass


def _verifies(context) -> bool:
    return isinstance(context, ssl.SSLContext) and context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname


class SmtpTlsVerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        _RecordingSMTP.instances = []

    def send(self, **overrides) -> _RecordingSMTP:
        options = dict(enabled=True, smtp_host="smtp.example.com", from_addr="a@example.com", to_addr="b@example.com")
        options.update(overrides)
        name = "SMTP_SSL" if options.get("smtp_ssl") else "SMTP"
        with patch.object(mail.smtplib, name, _RecordingSMTP):
            mail.send_status(mail.MailConfig(**options), {"status": "ok"}, attachments=[])
        return _RecordingSMTP.instances[-1]

    def test_implicit_tls_verifies_certificate_and_hostname(self) -> None:
        smtp = self.send(smtp_ssl=True, starttls=False)
        self.assertTrue(_verifies(smtp.kwargs.get("context")))

    def test_starttls_verifies_certificate_and_hostname(self) -> None:
        smtp = self.send()
        self.assertTrue(_verifies((smtp.starttls_kwargs or {}).get("context")))

    def test_private_ca_file_is_trusted_without_disabling_verification(self) -> None:
        with patch.object(mail.ssl, "create_default_context", wraps=ssl.create_default_context) as factory, \
                patch.object(ssl.SSLContext, "load_verify_locations"):
            smtp = self.send(tls_ca_file="/etc/ssl/private-ca.pem")
        factory.assert_called_once_with(cafile="/etc/ssl/private-ca.pem")
        self.assertTrue(_verifies(smtp.starttls_kwargs["context"]))

    def test_tls_ca_file_must_exist(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.toml"
            path.write_text(
                'name = "mail-test"\n[source]\nmode = "local"\nsnapshot_root = "/s"\nsubvolumes = ["@"]\n'
                '[destination]\ntarget_root = "/t"\n'
                '[mail]\ntls_ca_file = "/missing/private-ca.pem"\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ConfigError, "tls_ca_file does not exist"):
                load_config(path)


FakeSource, S2, info = restore_harness.FakeSource, restore_harness.S2, restore_harness.info


class RestoreInterruptRollbackTests(unittest.TestCase):
    """Ctrl+C and SIGTERM during a restore must still remove the partial receive."""

    make_config = restore_harness.RestoreSnapshotTests.make_config
    backup = restore_harness.RestoreSnapshotTests.backup
    single_plan = restore_harness.RestoreSnapshotTests.single_plan
    meta_side_effect = restore_harness.RestoreSnapshotTests.meta_side_effect

    def interrupt_receive(self, interrupt: BaseException):
        with tempfile.TemporaryDirectory() as directory:
            plan = self.single_plan(Path(directory) / "target")
            source = FakeSource(False, plan.restore_names)
            config = self.make_config(next(iter(plan.backups.values())).path.parents[1], remote=False)
            repository = restore.BackupRepository.from_config(config)
            with (
                patch.object(restore.BackupRepository, "from_config", return_value=repository),
                patch.object(restore.SourceRunner, "from_mode", return_value=source),
                patch.object(restore, "_build_restore_plan", return_value=(plan, {}, "")),
                patch.object(restore, "_source_path_exists", return_value=(False, "")),
                patch.object(restore.BtrfsOps, "meta", autospec=True, side_effect=self.meta_side_effect),
                patch.object(restore, "stream_pipeline", side_effect=interrupt),
                patch.object(restore, "_cleanup_restore_attempt", return_value=[]) as cleanup,
                patch("builtins.input", side_effect=[restore.RESTORE_RETENTION_CONFIRMATION, "RESTORE SNAPSHOT", S2]),
            ):
                with self.assertRaises(type(interrupt)):
                    restore.restore_backups(
                        config, snapshot_name=S2, restore_all=False, dry_run=False, danger_confirmed=True,
                        allow_no_common_parent=False, allow_os_identity_mismatch=False,
                    )
        return cleanup

    def test_ctrl_c_during_receive_rolls_back(self) -> None:
        cleanup = self.interrupt_receive(KeyboardInterrupt())
        cleanup.assert_called_once()
        self.assertEqual(cleanup.call_args.kwargs["committed_names"], [])

    def test_sigterm_during_receive_rolls_back(self) -> None:
        cleanup = self.interrupt_receive(TerminationRequested(15))
        cleanup.assert_called_once()


class PipelineStartupTests(unittest.TestCase):
    def test_sender_is_stopped_when_stream_buffer_cannot_start(self) -> None:
        started: list = []
        real_popen = commands.subprocess.Popen

        def tracking_popen(*args, **kwargs):
            process = real_popen(*args, **kwargs)
            started.append(process)
            return process

        with tempfile.TemporaryDirectory() as directory, \
                patch.object(commands.subprocess, "Popen", side_effect=tracking_popen):
            with self.assertRaises(FileNotFoundError):
                commands.stream_pipeline(
                    ["sleep", "30"], ["true"], middle_cmd=[str(Path(directory) / "missing-mbuffer")], verbose=False,
                )
        self.assertEqual(len(started), 1, "only the sender should have started")
        sender = started[0]
        running = sender.poll() is None
        if running:
            sender.kill()
            sender.wait()
        self.assertFalse(running, "sender kept running after the stream buffer failed to start")


class RuntimeLogIgnoreTests(unittest.TestCase):
    def test_every_split_run_log_suffix_is_ignored(self) -> None:
        patterns = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        for suffix in ("log", "err", "btrfs", "mbuffer", "succes"):
            with self.subTest(suffix=suffix):
                self.assertIn(f"*.{suffix}", patterns)


if __name__ == "__main__":
    unittest.main()
