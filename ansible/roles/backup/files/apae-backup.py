#!/usr/bin/env python3
"""Capture and maintain the APAE single-node k3s recovery archive."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4


class BackupError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def utcnow():
    return datetime.now(timezone.utc)


def snapshot_time(value):
    # restic can emit nanosecond timestamps, while Ubuntu 22.04 uses Python 3.10.
    value = re.sub(r"\.(\d+)", lambda match: "." + match[1][:6].ljust(6, "0"), value)
    return datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else ""))


def run(command, *, destination=None, cwd=None, timeout=900):
    try:
        if destination is not None:
            with destination.open("wb") as output:
                subprocess.run(command, stdout=output, stderr=subprocess.DEVNULL,
                               cwd=cwd, timeout=timeout, check=True)
            return None
        return subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              cwd=cwd, timeout=timeout, check=True, text=True).stdout
    except subprocess.CalledProcessError as error:
        raise BackupError(f"{Path(command[0]).name} failed with exit {error.returncode}") from None
    except subprocess.TimeoutExpired:
        raise BackupError(f"{Path(command[0]).name} timed out") from None


def write_json(path, value):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temporary:
        json.dump(value, temporary, indent=2)
        temporary.write("\n")
        temporary.flush()
        os.fsync(temporary.fileno())
    Path(temporary.name).replace(path)
    directory = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def read_json(path):
    return json.loads(path.read_text())


def notify(variable, status, payload):
    url = os.environ.get(variable, "")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.query or parsed.fragment or parsed.username:
        raise BackupError(f"{variable} must be an HTTPS heartbeat URL")
    path = parsed.path.rstrip("/") + ("/fail" if status == "failure" else "")
    request = Request(urlunsplit(parsed._replace(path=path)),
                      data=json.dumps(payload).encode(), method="POST",
                      headers={"Content-Type": "application/json"})
    try:
        with build_opener(NoRedirect).open(request, timeout=20):
            pass
    except (OSError, ValueError):
        raise BackupError(f"{variable} notification failed") from None


class Backup:
    def __init__(self, config):
        self.config = config
        self.state = Path(config["state_dir"])
        self.stage = self.state / "staging"
        self.recovery = self.state / "resume.json"
        self.receipt = self.state / "last-success.json"
        self.incomplete = self.state / "backup-incomplete"
        self.identity = config["identity"]

    def restic(self, *arguments, **kwargs):
        return run([self.config["restic_bin"], *arguments], **kwargs)

    def kubectl(self, *arguments):
        return run([self.config["k3s_bin"], "kubectl", "--request-timeout=20s", *arguments],
                   timeout=30)

    def postgres(self, arguments, destination):
        postgres = self.config["postgres"]
        run([self.config["k3s_bin"], "kubectl", "-n", postgres["namespace"],
             "exec", postgres["target"], "-c", postgres["container"], "--", *arguments],
            destination=destination)

    def ready(self):
        for _ in range(18):
            try:
                self.kubectl("get", "--raw=/readyz")
                return
            except BackupError:
                time.sleep(3)
        raise BackupError("k3s API did not become ready")

    def recover(self):
        if not self.recovery.exists():
            return
        pending = read_json(self.recovery)
        if pending["start_k3s"]:
            run(["systemctl", "start", "k3s"], timeout=90)
            self.ready()
        run([self.config["resume_hook"]], timeout=120)
        self.recovery.unlink()

    def minio_volume(self):
        minio = self.config["minio"]
        namespace, name = minio["namespace"], minio["pvc"]
        pvc = json.loads(self.kubectl("-n", namespace, "get", "pvc", name, "-o", "json"))
        if pvc["status"]["phase"] != "Bound" or pvc["spec"]["storageClassName"] != "local-path":
            raise BackupError("MinIO PVC must be Bound and use local-path")
        pods = json.loads(self.kubectl("-n", namespace, "get", "pods", "-o", "json"))
        for pod in pods["items"]:
            if pod["status"].get("phase") in {"Succeeded", "Failed"}:
                continue
            if any(volume.get("persistentVolumeClaim", {}).get("claimName") == name
                   for volume in pod["spec"].get("volumes", [])):
                raise BackupError("MinIO PVC is still in use after quiescence")
        pv = json.loads(self.kubectl("get", "pv", pvc["spec"]["volumeName"], "-o", "json"))
        node = self.config["node"]
        selectors = pv["spec"].get("nodeAffinity", {}).get("required", {}).get("nodeSelectorTerms", [])
        if not selectors or any(not any(item["key"] == "kubernetes.io/hostname"
                                        and item["operator"] == "In" and item["values"] == [node]
                                        for item in term.get("matchExpressions", []))
                                for term in selectors):
            raise BackupError("MinIO PV is not pinned to this node")
        path_spec = pv["spec"].get("local") or pv["spec"].get("hostPath")
        if not path_spec:
            raise BackupError("MinIO PV is not a local filesystem volume")
        root = Path(self.config["local_storage_root"]).resolve(strict=True)
        source = Path(path_spec["path"]).resolve(strict=True)
        if root not in source.parents or not source.is_dir() or not (source / ".minio.sys").is_dir():
            raise BackupError("MinIO PV has no initialized data below the configured storage root")
        return source

    def capture(self):
        self.kubectl("get", "--raw=/readyz")
        run(["systemctl", "is-active", "--quiet", "k3s"], timeout=15)
        version_output = run([self.config["k3s_bin"], "--version"], timeout=15)
        if not version_output.startswith(f"k3s version {self.config['k3s_version']} "):
            raise BackupError("running k3s version differs from the backup configuration")
        write_json(self.recovery, {"start_k3s": False})
        try:
            run([self.config["quiesce_hook"]], timeout=120)
            point = utcnow()
            source = self.minio_volume()
            postgres = self.config["postgres"]
            user = postgres["user"]
            self.postgres(["pg_dumpall", "--globals-only", "-U", user, "-l", "postgres"],
                          self.stage / "postgres-globals.sql")
            database_files = {}
            for index, name in enumerate(postgres["databases"]):
                filename = f"postgres-{index}.dump"
                self.postgres(["pg_dump", "-Fc", "--create", "-U", user, "-d", name],
                              self.stage / filename)
                database_files[name] = filename
            run(["tar", "--numeric-owner", "--xattrs", "--acls", "-C", str(source), "-cpf",
                 str(self.stage / "minio.tar"), "."])
            data = Path(self.config["k3s_data_dir"])
            state_paths = [data / "server/db", data / "server/token", Path("/etc/rancher/k3s"),
                           Path("/etc/rancher/node/password")]
            if not (data / "server/db/state.db").is_file() or not all(p.exists() for p in state_paths):
                raise BackupError("required k3s SQLite, token or node files are missing")
            write_json(self.recovery, {"start_k3s": True})
            run(["systemctl", "stop", "k3s"], timeout=90)
            if run(["systemctl", "show", "--property=ActiveState", "--value", "k3s"],
                   timeout=15).strip() != "inactive":
                raise BackupError("k3s did not stop before the SQLite capture")
            run(["tar", "--numeric-owner", "--xattrs", "--acls", "-C", "/", "-cpf",
                 str(self.stage / "k3s.tar"), *(str(path.relative_to("/")) for path in state_paths)])
        finally:
            self.recover()

        manifest = {"capture_id": self.capture_id, "data_point": point.isoformat(),
                    "node": self.config["node"], "k3s_version": self.config["k3s_version"],
                    "postgres_databases": database_files, "minio_pvc": self.config["minio"]["pvc"],
                    "postgres_image": self.config["postgres"]["image"],
                    "minio_image": self.config["minio"]["image"]}
        write_json(self.stage / "manifest.json", manifest)
        with (self.stage / "SHA256SUMS").open("w") as checksums:
            for item in sorted(self.stage.iterdir()):
                if item.name == "SHA256SUMS":
                    continue
                digest = hashlib.sha256()
                with item.open("rb") as artifact:
                    for block in iter(lambda: artifact.read(1024 * 1024), b""):
                        digest.update(block)
                checksums.write(f"{digest.hexdigest()}  {item.name}\n")
        return manifest

    def snapshots(self, *tags):
        return json.loads(self.restic("snapshots", "--json", "--host", self.identity,
                                      "--tag", ",".join(tags)))

    def backup(self):
        self.recover()
        self.incomplete.touch()
        self.capture_id = f"capture-{uuid4().hex}"
        self.clean_staging()
        self.restic("cat", "config", timeout=60)
        if shutil.disk_usage(self.state).free < self.config["min_staging_free_bytes"]:
            raise BackupError("staging filesystem does not have the configured free space")
        self.stage.mkdir(mode=0o700)
        try:
            manifest = self.capture()
            result = self.restic("backup", "--json", "--host", self.identity, "--tag",
                                 self.capture_id, ".", cwd=self.stage, timeout=5400)
            snapshot = next(json.loads(line)["snapshot_id"] for line in result.splitlines()
                            if json.loads(line).get("message_type") == "summary")
            self.restic("tag", "--add", "apae-cluster-complete", snapshot)
            confirmed = self.snapshots(self.capture_id, "apae-cluster-complete")
            if len(confirmed) != 1:
                raise BackupError("could not confirm a unique complete remote snapshot")
            receipt = {"snapshot_id": confirmed[0]["id"], "capture_id": self.capture_id,
                       "data_point": manifest["data_point"], "completed": utcnow().isoformat()}
            notify("BACKUP_HEARTBEAT_URL", "success", receipt)
            write_json(self.receipt, receipt)
            self.incomplete.unlink()
            print(json.dumps(receipt))
        finally:
            self.clean_staging()

    def clean_staging(self):
        if self.stage.exists():
            shutil.rmtree(self.stage)

    def maintain(self, apply):
        if self.recovery.exists() or self.incomplete.exists() or not self.receipt.exists():
            raise BackupError("maintenance suspended without a confirmed complete backup")
        receipt = read_json(self.receipt)
        age = (utcnow() - datetime.fromisoformat(receipt["data_point"])).total_seconds()
        if not 0 <= age < self.config["max_backup_age_seconds"]:
            raise BackupError("maintenance suspended because the last backup is stale")
        snapshots = self.snapshots("apae-cluster-complete")
        latest = max(snapshots, key=lambda item: snapshot_time(item["time"]), default={})
        if latest.get("id") != receipt["snapshot_id"]:
            raise BackupError("latest complete remote snapshot does not match the receipt")
        policy = ("forget", "--host", self.identity, "--tag", "apae-cluster-complete",
                  "--group-by", "host,paths", "--keep-within", "48h", "--keep-within-daily",
                  "7d", "--keep-tag", "preservar")
        print(self.restic(*policy, "--dry-run"))
        if apply:
            print(self.restic("check", "--read-data", timeout=5400))
            print(self.restic(*policy))
            print(self.restic("prune", timeout=5400))
            print(self.restic("check", timeout=1800))
            notify("BACKUP_MAINTENANCE_URL", "success", {"status": "maintenance-complete"})


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="/etc/apae-backup/config.json")
    parser.add_argument("action", choices=("backup", "recover", "maintain", "maintenance-dry-run",
                                           "alert", "maintenance-alert"))
    args = parser.parse_args()
    try:
        if args.action in {"alert", "maintenance-alert"}:
            endpoint = "BACKUP_HEARTBEAT_URL" if args.action == "alert" else "BACKUP_MAINTENANCE_URL"
            notify(endpoint, "failure", {"status": "failed", "action": args.action})
            return 0
        config = read_json(Path(args.config))
        backup = Backup(config)
        with (backup.state / "exclusive.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if args.action == "backup":
                backup.backup()
            elif args.action == "recover":
                try:
                    backup.recover()
                finally:
                    backup.clean_staging()
            else:
                backup.maintain(apply=args.action == "maintain")
        return 0
    except BackupError as error:
        print(error, file=sys.stderr)
    except (OSError, ValueError, KeyError, StopIteration, TypeError):
        print("backup configuration or data is invalid; inspect the backup host", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
