#!/usr/bin/env python3
"""Capture and maintain the APAE single-node k3s recovery archive."""

import argparse
import fcntl
import hashlib
from http.client import HTTPException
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
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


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


def post_json(url, payload, *, timeout, user_agent=None):
    headers = {"Content-Type": "application/json"}
    if user_agent:
        headers["User-Agent"] = user_agent
    request = Request(url, data=json.dumps(payload).encode(), method="POST",
                      headers=headers)
    with build_opener(NoRedirect).open(request, timeout=timeout):
        pass


def notify(variable, status, payload):
    url = os.environ.get(variable, "")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.query or parsed.fragment or parsed.username:
        raise BackupError(f"{variable} must be an HTTPS heartbeat URL")
    path = parsed.path.rstrip("/") + ("/fail" if status == "failure" else "")
    try:
        post_json(urlunsplit(parsed._replace(path=path)), payload, timeout=20)
    except (OSError, ValueError):
        raise BackupError(f"{variable} notification failed") from None


def notify_discord(message, *, required=False):
    url = os.environ.get("BACKUP_DISCORD_SUCCESS_URL", "").strip()
    if not url and not required:
        return
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise BackupError("BACKUP_DISCORD_SUCCESS_URL is invalid") from None
    if (parsed.scheme != "https" or parsed.netloc != "discord.com" or parsed.query or parsed.fragment
            or not re.fullmatch(r"/api/(?:v[0-9]+/)?webhooks/[0-9]+/[A-Za-z0-9_-]+", parsed.path)):
        raise BackupError("BACKUP_DISCORD_SUCCESS_URL must be an HTTPS Discord webhook URL")
    try:
        post_json(urlunsplit(parsed._replace(query="wait=true")),
                  {"content": message, "allowed_mentions": {"parse": []}}, timeout=10,
                  user_agent="DiscordBot (https://github.com/IFPBEsp/APAE-INFRA, 1.0)")
    except HTTPError as error:
        detail = f"HTTP {error.code}"
        with error:
            try:
                response = json.loads(error.read(4096))
            except (ValueError, OSError, HTTPException):
                response = None
        if isinstance(response, dict) and type(response.get("code")) is int:
            detail += f", Discord code {response['code']}"
        raise BackupError(f"Discord backup confirmation failed ({detail})") from None
    except (OSError, ValueError):
        raise BackupError("Discord backup confirmation failed") from None


def confirm_backup_in_discord(receipt):
    if not os.environ.get("BACKUP_DISCORD_SUCCESS_URL", "").strip():
        return
    try:
        point = datetime.fromisoformat(receipt["data_point"]).astimezone(ZoneInfo("America/Recife"))
        notify_discord("✅ APAE — Backup do cluster confirmado no R2.\n"
                       f"Snapshot: `{receipt['snapshot_id'][:12]}`\n"
                       f"Ponto dos dados: {point:%d/%m/%Y às %H:%M:%S} (Recife)")
        print("Discord acknowledged the backup confirmation.")
    except (BackupError, ZoneInfoNotFoundError) as error:
        print(f"Warning: {error}", file=sys.stderr)


class Backup:
    def __init__(self, config):
        self.config = config
        self.state = Path(config["state_dir"])
        self.staging_mount = config.get("staging_mount")
        self.staging_root = Path(self.staging_mount) if self.staging_mount else self.state
        self.stage = self.staging_root / "staging"
        self.recovery = self.state / "resume.json"
        self.receipt = self.state / "last-success.json"
        self.incomplete = self.state / "backup-incomplete"
        self.identity = config["identity"]

    def restic(self, *arguments, **kwargs):
        return run([self.config["restic_bin"], *arguments], **kwargs)

    def kubectl(self, *arguments):
        return run([self.config["k3s_bin"], "kubectl", "--request-timeout=20s", *arguments],
                   timeout=30)

    def postgres(self, arguments, destination=None, *, timeout=900):
        postgres = self.config["postgres"]
        program, *options = arguments
        return run([self.config["k3s_bin"], "kubectl", "-n", postgres["namespace"],
                    "exec", postgres["target"], "-c", postgres["container"], "--", program,
                    "-h", "/var/run/postgresql", *options],
                   destination=destination, timeout=timeout)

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
            pending["start_k3s"] = False
            write_json(self.recovery, pending)
        if "workloads" in pending:
            failures = []
            for index, item in enumerate(reversed(pending["workloads"])):
                if not item["touched"]:
                    continue
                try:
                    self.scale(item, current=0, desired=item["replicas"])
                    self.wait_for_workload(item, ready=True)
                    item["touched"] = False
                    write_json(self.recovery, pending)
                except BackupError as error:
                    if index == 0:  # Keep backends paused until MinIO is ready.
                        raise
                    failures.append(str(error))
            if failures:
                raise BackupError("; ".join(failures))
        else:
            run([self.config["resume_hook"]], timeout=120)
        self.recovery.unlink()

    def deployment(self, namespace, name):
        return json.loads(self.kubectl("-n", namespace, "get", "deployment", name, "-o", "json"))

    def check_pause_controllers(self, namespaces):
        for app in self.config["pause_argo_apps"]:
            resource = json.loads(self.kubectl("-n", "argocd", "get", "applications.argoproj.io",
                                               app, "-o", "json"))
            automated = resource["spec"].get("syncPolicy", {}).get("automated")
            phase = (resource.get("status", {}).get("operationState") or {}).get("phase")
            if (automated is not None and automated.get("enabled") is not False
                    or resource.get("operation") or phase in {"Running", "Terminating"}):
                raise BackupError(f"Argo CD Application {app} can reconcile during the backup pause")
        for namespace in sorted(namespaces):
            resources = json.loads(self.kubectl("-n", namespace, "get", "cronjob,job,hpa", "-o", "json"))
            for item in resources["items"]:
                kind = item["kind"]
                if kind == "CronJob" and item["spec"].get("suspend") is True:
                    continue
                if kind == "Job" and any(condition["type"] in {"Complete", "Failed"}
                                         and condition["status"] == "True"
                                         for condition in item.get("status", {}).get("conditions", [])):
                    continue
                raise BackupError(f"{namespace} has an active or unsuspended {kind}; backup pause refused")

    def prepare_pause(self):
        writers = self.config.get("pause_writers", [])
        if not writers:
            return {"start_k3s": False}
        minio = self.config["minio"]
        kind, name = minio["target"].split("/", 1)
        if kind != "deployment":
            raise BackupError("the managed MinIO pause requires a Deployment")
        targets = [*writers, {"namespace": minio["namespace"], "name": name}]
        if len({(target["namespace"], target["name"]) for target in targets}) != len(targets):
            raise BackupError("the managed pause has duplicate deployments")
        self.check_pause_controllers({target["namespace"] for target in targets})
        workloads = []
        for target in targets:
            deployment = self.deployment(target["namespace"], target["name"])
            selector = deployment["spec"]["selector"]
            if selector != {"matchLabels": {"app": target["name"]}}:
                raise BackupError(f"deployment {target['name']} does not have the expected Pod selector")
            workloads.append({**target, "uid": deployment["metadata"]["uid"],
                              "replicas": deployment["spec"]["replicas"], "touched": False})
        if workloads[-1]["replicas"] != 1:
            raise BackupError("the managed MinIO backup requires one replica before capture")
        return {"start_k3s": False, "workloads": workloads}

    def scale(self, item, *, current, desired):
        namespace, name = item["namespace"], item["name"]
        deployment = self.deployment(namespace, name)
        if deployment["metadata"]["uid"] != item["uid"]:
            raise BackupError(f"deployment {name} was replaced during backup")
        replicas = deployment["spec"]["replicas"]
        if replicas == desired:
            return
        if replicas != current:
            raise BackupError(f"deployment {name} replica count changed during backup")
        self.kubectl("-n", namespace, "scale", f"deployment/{name}", f"--replicas={desired}",
                     f"--current-replicas={current}",
                     f"--resource-version={deployment['metadata']['resourceVersion']}")

    def wait_for_workload(self, item, *, ready):
        namespace, name = item["namespace"], item["name"]
        desired = item["replicas"] if ready else 0
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            deployment = self.deployment(namespace, name)
            if deployment["metadata"]["uid"] != item["uid"] or deployment["spec"]["replicas"] != desired:
                raise BackupError(f"deployment {name} changed while waiting for replicas")
            if ready:
                status = deployment.get("status", {})
                if (status.get("observedGeneration", 0) >= deployment["metadata"]["generation"]
                        and status.get("updatedReplicas", 0) == desired
                        and status.get("availableReplicas", 0) == desired):
                    return
            else:
                pods = json.loads(self.kubectl("-n", namespace, "get", "pods", "-l", f"app={name}", "-o", "json"))
                if not pods["items"]:
                    return
            time.sleep(3)
        raise BackupError(f"deployment {name} did not become {'ready' if ready else 'drained'}")

    def pause(self, pending):
        if "workloads" not in pending:
            run([self.config["quiesce_hook"]], timeout=120)
            return
        writers, minio = pending["workloads"][:-1], pending["workloads"][-1]
        for wave in (writers, [minio]):
            for item in wave:
                if item["replicas"]:
                    item["touched"] = True
                    write_json(self.recovery, pending)
                self.scale(item, current=item["replicas"], desired=0)
            for item in wave:
                self.wait_for_workload(item, ready=False)
        postgres = self.config["postgres"]
        sessions = self.postgres([
            "psql", "-X", "-w", "-At", "-v", "ON_ERROR_STOP=1", "-U", postgres["user"], "-d", "postgres", "-c",
            "SELECT count(*) FROM pg_stat_activity WHERE backend_type = 'client backend' "
            "AND datname NOT IN ('postgres', 'template0', 'template1')",
        ], timeout=20)
        if sessions.strip() != "0":
            raise BackupError("PostgreSQL still has client sessions in application databases after the pause")

    def minio_volume(self, *, require_unmounted):
        minio = self.config["minio"]
        namespace, name = minio["namespace"], minio["pvc"]
        pvc = json.loads(self.kubectl("-n", namespace, "get", "pvc", name, "-o", "json"))
        storage_class = minio.get("storage_class", "local-path")
        if pvc["status"]["phase"] != "Bound" or pvc["spec"].get("storageClassName") != storage_class:
            raise BackupError("MinIO PVC must be Bound with the configured StorageClass")
        provisioner = json.loads(self.kubectl("get", "storageclass", storage_class, "-o", "json"))
        if provisioner.get("provisioner") != "rancher.io/local-path":
            raise BackupError("MinIO StorageClass must use the k3s Local Path Provisioner")
        pv = json.loads(self.kubectl("get", "pv", pvc["spec"]["volumeName"], "-o", "json"))
        if (pv["spec"].get("storageClassName") != storage_class
                or pv["spec"].get("claimRef", {}).get("uid") != pvc["metadata"]["uid"]):
            raise BackupError("MinIO PV does not belong to the configured claim")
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
        if require_unmounted:
            pods = json.loads(self.kubectl("-n", namespace, "get", "pods", "-o", "json"))
            for pod in pods["items"]:
                if pod["status"].get("phase") in {"Succeeded", "Failed"}:
                    continue
                if any(volume.get("persistentVolumeClaim", {}).get("claimName") == name
                       for volume in pod["spec"].get("volumes", [])):
                    raise BackupError("MinIO PVC is still in use after quiescence")
        return source

    def preflight(self):
        self.kubectl("get", "--raw=/readyz")
        run(["systemctl", "is-active", "--quiet", "k3s"], timeout=15)
        version_output = run([self.config["k3s_bin"], "--version"], timeout=15)
        if not version_output.startswith(f"k3s version {self.config['k3s_version']} "):
            raise BackupError("running k3s version differs from the backup configuration")
        self.minio_volume(require_unmounted=False)
        postgres = self.config["postgres"]
        for service in (postgres, self.config["minio"]):
            target = service["target"]
            target = target if "/" in target else f"pod/{target}"
            resource = json.loads(self.kubectl("-n", service["namespace"], "get", target, "-o", "json"))
            pod_spec = resource["spec"] if resource["kind"] == "Pod" else resource["spec"]["template"]["spec"]
            if not any(container["name"] == service["container"] and container["image"] == service["image"]
                       for container in pod_spec["containers"]):
                raise BackupError(f"{target} container or image differs from the backup configuration")
        result = self.postgres([
            "psql", "-X", "-w", "-At", "-v", "ON_ERROR_STOP=1", "-U", postgres["user"], "-d", "postgres", "-c",
            "SELECT COALESCE(json_agg(datname ORDER BY datname), '[]') FROM pg_database "
            "WHERE datallowconn AND NOT datistemplate AND datname <> 'postgres'",
        ], timeout=30)
        if sorted(json.loads(result)) != sorted(postgres["databases"]):
            raise BackupError("PostgreSQL database inventory differs from the backup configuration")

    def capture(self):
        self.preflight()
        pending = self.prepare_pause()
        write_json(self.recovery, pending)
        try:
            self.pause(pending)
            point = utcnow()
            source = self.minio_volume(require_unmounted=True)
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
            if "workloads" in pending:
                self.check_pause_controllers({item["namespace"] for item in pending["workloads"]})
                for item in pending["workloads"]:
                    self.wait_for_workload(item, ready=False)
            pending["start_k3s"] = True
            write_json(self.recovery, pending)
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
        if "workloads" in pending:
            manifest["workload_replicas"] = [
                {key: item[key] for key in ("namespace", "name", "replicas")} for item in pending["workloads"]
            ]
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
        self.verify_staging_mount()
        self.clean_staging()
        self.restic("cat", "config", timeout=60)
        if shutil.disk_usage(self.staging_root).free < self.config["min_staging_free_bytes"]:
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
        confirm_backup_in_discord(receipt)

    def verify_staging_mount(self):
        if not self.staging_mount:
            return
        if not self.staging_root.is_mount():
            raise BackupError("the configured staging filesystem is not mounted")
        source = run(["findmnt", "-nro", "SOURCE", "--mountpoint", str(self.staging_root)], timeout=15).strip()
        if not source.startswith("/dev/") or run(["lsblk", "-dno", "TYPE", source], timeout=15).strip() != "crypt":
            raise BackupError("the configured staging filesystem must use an encrypted block device")

    def clean_staging(self):
        if not self.stage.exists():
            return
        self.verify_staging_mount()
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
    parser.add_argument("action", choices=("preflight", "backup", "recover", "maintain", "maintenance-dry-run",
                                           "alert", "maintenance-alert", "discord-success-test"))
    args = parser.parse_args()
    try:
        if args.action in {"alert", "maintenance-alert"}:
            endpoint = "BACKUP_HEARTBEAT_URL" if args.action == "alert" else "BACKUP_MAINTENANCE_URL"
            notify(endpoint, "failure", {"status": "failed", "action": args.action})
            return 0
        if args.action == "discord-success-test":
            notify_discord("🧪 APAE — Teste de entrega das confirmações de backup.", required=True)
            print("Discord acknowledged the test message.")
            return 0
        config = read_json(Path(args.config))
        backup = Backup(config)
        if args.action == "preflight":
            backup.verify_staging_mount()
            backup.preflight()
            backup.prepare_pause()
            print("Backup sources verified; no workloads changed.")
            return 0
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
