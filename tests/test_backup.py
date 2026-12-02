"""The retention integration tests use a disposable local restic repository."""

from datetime import timedelta
import importlib.util
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

RUNNER = Path(__file__).resolve().parents[1] / "ansible/roles/backup/files/apae-backup.py"
spec = importlib.util.spec_from_file_location("apae_backup", RUNNER)
backup_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup_module)
RESTIC = os.environ.get("APAE_TEST_RESTIC") or shutil.which("restic")


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.backup = backup_module.Backup({
            "state_dir": str(self.root), "identity": "apae-test",
            "restic_bin": RESTIC, "max_backup_age_seconds": 28800,
            "resume_hook": "/test/resume", "min_staging_free_bytes": 1,
        })

    def test_recovery_restores_k3s_before_releasing_writes(self):
        backup_module.write_json(self.backup.recovery, {"start_k3s": True})
        calls = []
        with patch.object(backup_module, "run", side_effect=lambda cmd, **_: calls.append(cmd)):
            with patch.object(self.backup, "ready", side_effect=lambda: calls.append("ready")):
                self.backup.recover()
        self.assertEqual(calls, [["systemctl", "start", "k3s"], "ready", ["/test/resume"]])
        self.assertFalse(self.backup.recovery.exists())

    def test_failed_resumption_keeps_recovery_marker(self):
        backup_module.write_json(self.backup.recovery, {"start_k3s": False})
        with patch.object(backup_module, "run", side_effect=backup_module.BackupError("resume failed")):
            with self.assertRaises(backup_module.BackupError):
                self.backup.recover()
        self.assertTrue(self.backup.recovery.exists())

    def test_maintenance_rejects_missing_stale_and_failed_backups(self):
        with patch.object(self.backup, "restic") as restic:
            with self.assertRaisesRegex(backup_module.BackupError, "without a confirmed"):
                self.backup.maintain(apply=True)
            backup_module.write_json(self.backup.receipt, {
                "data_point": (backup_module.utcnow() - timedelta(hours=9)).isoformat(),
                "snapshot_id": "sentinel",
            })
            with self.assertRaisesRegex(backup_module.BackupError, "stale"):
                self.backup.maintain(apply=True)
            self.backup.incomplete.touch()
            with self.assertRaisesRegex(backup_module.BackupError, "without a confirmed"):
                self.backup.maintain(apply=True)
        restic.assert_not_called()

    def test_failed_capture_leaves_maintenance_blocked_and_staging_removed(self):
        with patch.object(self.backup, "restic"):
            with patch.object(self.backup, "capture", side_effect=backup_module.BackupError("capture failed")):
                with self.assertRaisesRegex(backup_module.BackupError, "capture failed"):
                    self.backup.backup()
        self.assertTrue(self.backup.incomplete.exists())
        self.assertFalse(self.backup.stage.exists())
        self.assertFalse(self.backup.receipt.exists())

    def test_corruption_prevents_maintenance_deletion(self):
        now = backup_module.utcnow().isoformat()
        backup_module.write_json(self.backup.receipt, {"data_point": now, "snapshot_id": "sentinel"})
        with patch.object(self.backup, "snapshots", return_value=[{"id": "sentinel", "time": now}]):
            with patch.object(self.backup, "restic", side_effect=["Dry run", backup_module.BackupError("corrupt")]) as restic:
                with self.assertRaisesRegex(backup_module.BackupError, "corrupt"):
                    self.backup.maintain(apply=True)
        self.assertEqual(restic.call_count, 2)
        self.assertIn("--dry-run", restic.call_args_list[0].args)
        self.assertEqual(restic.call_args_list[1].args, ("check", "--read-data"))

    @unittest.skipUnless(RESTIC, "set APAE_TEST_RESTIC to use the pinned restic binary")
    def test_success_uses_confirmed_id_and_maintenance_ignores_incomplete_snapshots(self):
        env = {"RESTIC_REPOSITORY": str(self.root / "repo"), "RESTIC_PASSWORD": "synthetic-only",
               "RESTIC_CACHE_DIR": str(self.root / "cache")}

        def capture_fixture():
            (self.backup.stage / "synthetic").write_text("APAE #108\n")
            return {"data_point": backup_module.utcnow().isoformat()}

        with patch.dict(os.environ, env):
            self.backup.restic("init")
            with patch.object(self.backup, "capture", side_effect=capture_fixture):
                with patch.object(backup_module, "notify") as notify:
                    self.backup.backup()
                    receipt = backup_module.read_json(self.backup.receipt)
                    notify.assert_called_once_with("BACKUP_HEARTBEAT_URL", "success", receipt)
            self.assertFalse(self.backup.incomplete.exists())
            restored = self.root / "restore"
            self.backup.restic("restore", receipt["snapshot_id"], "--target", str(restored), "--verify")
            self.assertEqual((restored / "synthetic").read_text(), "APAE #108\n")

            incomplete_source = self.root / "partial"
            incomplete_source.mkdir()
            (incomplete_source / "artifact").write_text("partial")
            self.backup.restic("backup", "--host", "apae-test", "--tag", "capture-incomplete",
                               ".", cwd=incomplete_source)
            with patch.object(backup_module, "notify") as notify:
                self.backup.maintain(apply=True)
                notify.assert_called_once_with("BACKUP_MAINTENANCE_URL", "success",
                                               {"status": "maintenance-complete"})
            self.assertEqual(len(self.backup.snapshots("capture-incomplete")), 1)
            self.assertEqual(len(self.backup.snapshots("apae-cluster-complete")), 1)


if __name__ == "__main__":
    unittest.main()
