"""The retention integration tests use a disposable local restic repository."""

from datetime import timedelta
import importlib.util
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

RUNNER = Path(__file__).resolve().parents[1] / "ansible/roles/backup/files/apae-backup.py"
spec = importlib.util.spec_from_file_location("apae_backup", RUNNER)
backup_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup_module)
RESTIC = os.environ.get("APAE_TEST_RESTIC") or shutil.which("restic")


class BackupTest(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ, {"BACKUP_DISCORD_SUCCESS_URL": ""})
        environment.start()
        self.addCleanup(environment.stop)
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

    def test_minio_preflight_accepts_retained_volume_and_capture_requires_no_pod(self):
        self.backup.config.update(node="apae-node", local_storage_root=str(self.root),
                                  minio={"namespace": "apae-storage", "pvc": "minio-data",
                                         "storage_class": "local-path-retain"})
        volume = self.root / "pvc-minio"
        (volume / ".minio.sys").mkdir(parents=True)
        pvc = {"metadata": {"uid": "minio-claim"}, "status": {"phase": "Bound"},
               "spec": {"volumeName": "pv-minio", "storageClassName": "local-path-retain"}}
        pv = {"spec": {"storageClassName": "local-path-retain", "claimRef": {"uid": "minio-claim"},
                       "hostPath": {"path": str(volume)}, "nodeAffinity": {"required": {"nodeSelectorTerms": [
                           {"matchExpressions": [{"key": "kubernetes.io/hostname", "operator": "In",
                                                   "values": ["apae-node"]}]},
                       ]}}}}
        attached = {"items": [{"status": {"phase": "Running"}, "spec": {
            "volumes": [{"persistentVolumeClaim": {"claimName": "minio-data"}}],
        }}]}
        responses = [json.dumps(item) for item in (pvc, {"provisioner": "rancher.io/local-path"}, pv)]
        with patch.object(self.backup, "kubectl", side_effect=responses) as kubectl:
            self.assertEqual(self.backup.minio_volume(require_unmounted=False), volume)
            kubectl.assert_any_call("get", "storageclass", "local-path-retain", "-o", "json")
        with patch.object(self.backup, "kubectl", side_effect=[*responses, json.dumps(attached)]):
            with self.assertRaisesRegex(backup_module.BackupError, "still in use"):
                self.backup.minio_volume(require_unmounted=True)
        pv["spec"]["claimRef"]["uid"] = "another-claim"
        with patch.object(self.backup, "kubectl", side_effect=[*responses[:2], json.dumps(pv)]):
            with self.assertRaisesRegex(backup_module.BackupError, "does not belong"):
                self.backup.minio_volume(require_unmounted=False)

    def test_postgres_dumps_use_local_peer_socket(self):
        self.backup.config.update(k3s_bin="/usr/local/bin/k3s", postgres={
            "namespace": "apae-data", "target": "statefulset/postgresql", "container": "postgres",
        })
        with patch.object(backup_module, "run") as run:
            self.backup.postgres(["pg_dump", "-U", "apae_cluster_admin", "-d", "apae"])
        self.assertEqual(run.call_args.args[0][-8:], [
            "--", "pg_dump", "-h", "/var/run/postgresql", "-U", "apae_cluster_admin", "-d", "apae",
        ])

    def test_preflight_rejects_drift_in_database_list(self):
        postgres = {"namespace": "apae-data", "target": "statefulset/postgresql", "container": "postgres",
                    "user": "apae_cluster_admin", "image": "postgres@sha256:fixture", "databases": ["apae"]}
        minio = {"namespace": "apae-storage", "target": "deployment/minio", "container": "minio",
                 "image": "silo@sha256:fixture"}
        self.backup.config.update(k3s_bin="/test/k3s", k3s_version="v1.36.5+k3s1",
                                  postgres=postgres, minio=minio)
        workloads = [json.dumps({"kind": "StatefulSet", "spec": {"template": {"spec": {
            "containers": [{"name": service["container"], "image": service["image"]}],
        }}}}) for service in (postgres, minio)]
        with patch.object(backup_module, "run", return_value="k3s version v1.36.5+k3s1 (test)"), \
                patch.object(self.backup, "kubectl", side_effect=["ok", *workloads]), \
                patch.object(self.backup, "minio_volume") as minio_volume, \
                patch.object(self.backup, "postgres", return_value='["apae", "extra"]'):
            with self.assertRaisesRegex(backup_module.BackupError, "database inventory differs"):
                self.backup.preflight()
        minio_volume.assert_called_once_with(require_unmounted=False)

    def test_failed_resumption_keeps_recovery_marker(self):
        backup_module.write_json(self.backup.recovery, {"start_k3s": False})
        with patch.object(backup_module, "run", side_effect=backup_module.BackupError("resume failed")):
            with self.assertRaises(backup_module.BackupError):
                self.backup.recover()
        self.assertTrue(self.backup.recovery.exists())

    def test_managed_pause_journals_workloads_and_restores_minio_first(self):
        self.backup.config["postgres"] = {"user": "apae_cluster_admin"}
        pending = {"start_k3s": False, "workloads": [
            {"name": "api", "namespace": "apae-prod", "replicas": 1, "touched": False},
            {"name": "atendimento", "namespace": "apae-prod", "replicas": 0, "touched": False},
            {"name": "minio", "namespace": "apae-storage", "replicas": 1, "touched": False},
        ]}
        backup_module.write_json(self.backup.recovery, pending)
        events = []

        def scale(item, *, current, desired):
            journal = backup_module.read_json(self.backup.recovery)
            persisted = next(entry for entry in journal["workloads"] if entry["name"] == item["name"])
            self.assertEqual(persisted["touched"], item["replicas"] > 0)
            events.append(("scale", item["name"], current, desired))

        with patch.object(self.backup, "scale", side_effect=scale), \
                patch.object(self.backup, "wait_for_workload", side_effect=lambda item, ready: events.append(("wait", item["name"], ready))), \
                patch.object(self.backup, "postgres", return_value="0"):
            self.backup.pause(pending)
            self.backup.recover()

        self.assertEqual(events, [
            ("scale", "api", 1, 0), ("scale", "atendimento", 0, 0),
            ("wait", "api", False), ("wait", "atendimento", False),
            ("scale", "minio", 1, 0), ("wait", "minio", False),
            ("scale", "minio", 0, 1), ("wait", "minio", True),
            ("scale", "api", 0, 1), ("wait", "api", True),
        ])
        self.assertFalse(self.backup.recovery.exists())

    def test_managed_resume_continues_other_backends_after_one_fails(self):
        pending = {"start_k3s": False, "workloads": [
            {"name": name, "replicas": 1, "touched": True} for name in ("api", "atendimento", "minio")
        ]}
        backup_module.write_json(self.backup.recovery, pending)

        def wait(item, *, ready):
            if item["name"] == "atendimento":
                raise backup_module.BackupError("atendimento failed")

        with patch.object(self.backup, "scale") as scale, patch.object(self.backup, "wait_for_workload", side_effect=wait):
            with self.assertRaisesRegex(backup_module.BackupError, "atendimento failed"):
                self.backup.recover()
        self.assertEqual([call.args[0]["name"] for call in scale.call_args_list], ["minio", "atendimento", "api"])
        saved = backup_module.read_json(self.backup.recovery)
        self.assertEqual([item["name"] for item in saved["workloads"] if item["touched"]], ["atendimento"])

    def test_active_reconciliation_or_unfinished_jobs_refuse_pause(self):
        self.backup.config["pause_argo_apps"] = ["apae-geral-prod"]
        auto = {"spec": {"syncPolicy": {"automated": {}}}}
        with patch.object(self.backup, "kubectl", return_value=json.dumps(auto)) as kubectl:
            with self.assertRaisesRegex(backup_module.BackupError, "can reconcile"):
                self.backup.check_pause_controllers(["apae-prod"])
        kubectl.assert_called_once()
        job = {"items": [{"kind": "Job", "spec": {}, "status": {}}]}
        with patch.object(self.backup, "kubectl", side_effect=['{"spec": {}}', json.dumps(job)]):
            with self.assertRaisesRegex(backup_module.BackupError, "unsuspended Job"):
                self.backup.check_pause_controllers(["apae-prod"])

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

    def test_backup_refuses_unmounted_production_staging_before_capture(self):
        staging = self.root / "mount"
        staging.mkdir()
        backup = backup_module.Backup({**self.backup.config, "staging_mount": str(staging)})
        with patch.object(backup, "restic") as restic, patch.object(backup, "capture") as capture:
            with self.assertRaisesRegex(backup_module.BackupError, "not mounted"):
                backup.backup()
        self.assertTrue(backup.incomplete.exists())
        self.assertFalse(backup.stage.exists())
        restic.assert_not_called()
        capture.assert_not_called()

    def test_staging_mount_accepts_encrypted_block_device_only(self):
        staging = self.root / "mount"
        backup = backup_module.Backup({**self.backup.config, "staging_mount": str(staging)})
        with patch.object(Path, "is_mount", return_value=True), \
                patch.object(backup_module, "run", side_effect=["/dev/sda3\n", "part\n"]):
            with self.assertRaisesRegex(backup_module.BackupError, "encrypted block device"):
                backup.verify_staging_mount()
        with patch.object(Path, "is_mount", return_value=True), \
                patch.object(backup_module, "run", side_effect=["/dev/mapper/staging\n", "crypt\n"]):
            backup.verify_staging_mount()
        self.assertEqual(backup.recovery.parent, self.root)
        self.assertEqual(backup.stage.parent, staging)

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

    def test_discord_confirmation_is_optional_and_uses_a_confirmed_webhook(self):
        endpoint = "https://discord.com/api/webhooks/123/synthetic-token"
        receipt = {"snapshot_id": "0123456789abcdef", "data_point": "2026-12-07T19:51:59+00:00"}
        with patch.object(backup_module, "build_opener") as build_opener:
            send = build_opener.return_value.open
            backup_module.confirm_backup_in_discord(receipt)
            send.assert_not_called()
            with patch.dict(os.environ, {"BACKUP_DISCORD_SUCCESS_URL": endpoint}):
                backup_module.confirm_backup_in_discord(receipt)
        request, = send.call_args.args
        self.assertEqual(request.full_url, endpoint + "?wait=true")
        self.assertEqual(request.get_header("User-agent"),
                         "DiscordBot (https://github.com/IFPBEsp/APAE-INFRA, 1.0)")
        payload = json.loads(request.data)
        self.assertEqual(payload["allowed_mentions"], {"parse": []})
        self.assertIn("0123456789ab", payload["content"])
        self.assertIn("07/12/2026 às 16:51:59 (Recife)", payload["content"])

    def test_discord_rejects_a_healthchecks_url_instead_of_using_it(self):
        with patch.dict(os.environ, {"BACKUP_DISCORD_SUCCESS_URL": "https://hc-ping.com/synthetic"}), \
                patch.object(backup_module, "post_json") as post:
            with self.assertRaisesRegex(backup_module.BackupError, "HTTPS Discord webhook"):
                backup_module.notify_discord("test", required=True)
        post.assert_not_called()

    def test_discord_rejection_reports_only_safe_status_codes(self):
        endpoint = "https://discord.com/api/webhooks/123/synthetic-token"
        with patch.dict(os.environ, {"BACKUP_DISCORD_SUCCESS_URL": endpoint}):
            for body, detail in ((b'{"code":50013,"message":"synthetic-token"}',
                                  "HTTP 403, Discord code 50013"),
                                 (b"<html>synthetic-token</html>", "HTTP 403")):
                with self.subTest(detail=detail), patch.object(backup_module, "post_json") as post:
                    post.side_effect = HTTPError(endpoint, 403, "Forbidden", None, BytesIO(body))
                    with self.assertRaises(backup_module.BackupError) as error:
                        backup_module.notify_discord("test", required=True)
                    self.assertEqual(str(error.exception), f"Discord backup confirmation failed ({detail})")

    @unittest.skipUnless(RESTIC, "set APAE_TEST_RESTIC to use the pinned restic binary")
    def test_success_uses_confirmed_id_and_maintenance_ignores_incomplete_snapshots(self):
        env = {"RESTIC_REPOSITORY": str(self.root / "repo"), "RESTIC_PASSWORD": "synthetic-only",
               "RESTIC_CACHE_DIR": str(self.root / "cache"),
               "BACKUP_DISCORD_SUCCESS_URL": "https://discord.com/api/webhooks/123/synthetic-token"}

        def capture_fixture():
            (self.backup.stage / "synthetic").write_text("APAE #108\n")
            return {"data_point": backup_module.utcnow().isoformat()}

        def discord_unavailable(url, payload, *, timeout, user_agent):
            self.assertTrue(self.backup.receipt.exists())
            self.assertFalse(self.backup.incomplete.exists())
            raise HTTPError(url, 503, "Unavailable", None, BytesIO())

        with patch.dict(os.environ, env):
            self.backup.restic("init")
            with patch.object(self.backup, "capture", side_effect=capture_fixture):
                with patch.object(backup_module, "notify") as notify, \
                        patch.object(backup_module, "post_json", side_effect=discord_unavailable) as post:
                    self.backup.backup()
                    receipt = backup_module.read_json(self.backup.receipt)
                    notify.assert_called_once_with("BACKUP_HEARTBEAT_URL", "success", receipt)
                    post.assert_called_once()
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
