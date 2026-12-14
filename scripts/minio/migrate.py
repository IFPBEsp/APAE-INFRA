#!/usr/bin/env python3
"""Copy, verify and reconcile unversioned S3 objects without modifying the source."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

CONTENT_FIELDS = (
    "CacheControl", "ContentDisposition", "ContentEncoding", "ContentLanguage",
    "ContentType", "Expires", "Metadata", "WebsiteRedirectLocation",
)


class MigrationError(Exception):
    """A verified precondition or integrity check failed."""


def client(prefix):
    return boto3.client(
        "s3",
        endpoint_url=os.environ[f"{prefix}_ENDPOINT"],
        aws_access_key_id=os.environ[f"{prefix}_ACCESS_KEY"],
        aws_secret_access_key=os.environ[f"{prefix}_SECRET_KEY"],
        region_name=os.environ.get(f"{prefix}_REGION", "us-east-1"),
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def objects(s3, bucket):
    paginator = s3.get_paginator("list_objects_v2")
    return {
        entry["Key"]
        for page in paginator.paginate(Bucket=bucket)
        for entry in page.get("Contents", [])
    }


def require_unversioned(s3, bucket):
    if s3.get_bucket_versioning(Bucket=bucket).get("Status"):
        raise MigrationError("A operação exige origem e destino sem versionamento")
    try:
        lock = s3.get_object_lock_configuration(Bucket=bucket)
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ObjectLockConfigurationNotFoundError":
            raise
    else:
        if lock.get("ObjectLockConfiguration", {}).get("ObjectLockEnabled"):
            raise MigrationError("A operação exige buckets sem Object Lock")


def read_object(s3, bucket, key, copy_to=None):
    response = s3.get_object(Bucket=bucket, Key=key)
    if response.get("ServerSideEncryption") or response.get("StorageClass", "STANDARD") != "STANDARD":
        response["Body"].close()
        raise MigrationError("Objeto exige preservar criptografia ou classe de armazenamento")
    digest = hashlib.sha256()
    size = 0
    with response["Body"] as body:
        for block in iter(lambda: body.read(1024 * 1024), b""):
            digest.update(block)
            size += len(block)
            if copy_to is not None:
                copy_to.write(block)
    if size != response["ContentLength"]:
        raise MigrationError("Leitura incompleta de objeto")
    fields = {name: response[name] for name in CONTENT_FIELDS if name in response}
    tags = s3.get_object_tagging(Bucket=bucket, Key=key)["TagSet"]
    tags = sorted((tag["Key"], tag["Value"]) for tag in tags)
    return size, digest.hexdigest(), fields, tags, response["LastModified"], response["ETag"]


def bucket_exists(s3, bucket):
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as exc:
        if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        return False
    return True


def require_distinct_endpoints():
    if os.environ["SOURCE_ENDPOINT"].rstrip("/") == os.environ["DESTINATION_ENDPOINT"].rstrip("/"):
        raise MigrationError("Origem e destino devem usar instâncias diferentes")


def put_object(s3, bucket, key, content, record, **condition):
    size, _, headers, tags = record[:4]
    content.seek(0)
    request = {"Bucket": bucket, "Key": key, "Body": content,
               "ContentLength": size, **headers, **condition}
    if tags:
        request["Tagging"] = urlencode(tags)
    s3.put_object(**request)


def source_map(source, archive_bucket):
    buckets = sorted(entry["Name"] for entry in source.list_buckets()["Buckets"])
    targets = {}
    for bucket in buckets:
        require_unversioned(source, bucket)
        if source.list_multipart_uploads(Bucket=bucket, MaxUploads=1).get("Uploads"):
            raise MigrationError("A origem ainda tem uploads multipart incompletos")
        target_bucket = archive_bucket or bucket
        mapping = targets.setdefault(target_bucket, {})
        for key in sorted(objects(source, bucket)):
            target_key = f"{bucket}/{key}" if archive_bucket else key
            if target_key in mapping:
                raise MigrationError("Colisão no mapeamento de chaves")
            mapping[target_key] = (bucket, key)
    return buckets, targets


def migrate(source, destination, options):
    require_distinct_endpoints()
    buckets, targets = source_map(source, options.archive_bucket)
    entries = []
    copied = 0
    for bucket, mapping in targets.items():
        if options.apply and not bucket_exists(destination, bucket):
            destination.create_bucket(Bucket=bucket)
        require_unversioned(destination, bucket)
        initial_keys = objects(destination, bucket)
        for key, (source_bucket, source_key) in mapping.items():
            with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as content:
                original = read_object(source, source_bucket, source_key, content)
                if options.apply and key not in initial_keys:
                    put_object(destination, bucket, key, content, original, IfNoneMatch="*")
                    copied += 1
            actual = read_object(destination, bucket, key)
            if actual[:4] != original[:4]:
                raise MigrationError("Divergência de conteúdo, metadados ou tags no destino")
            size, sha256, headers, tags, modified, _ = original
            entries.append({
                "source_bucket": source_bucket, "source_key": source_key, "source_modified": modified,
                "bucket": bucket, "key": key, "bytes": size, "sha256": sha256,
                "metadata": headers, "tags": tags, "destination_modified": actual[4],
            })
        if objects(destination, bucket) != set(mapping):
            raise MigrationError("O destino contém chaves extras ou perdeu chaves esperadas")
    return {"buckets": len(buckets), "objects": len(entries), "new_objects": copied,
            "bytes": sum(entry["bytes"] for entry in entries)}, entries


def fingerprint(record):
    # Normalize the datetimes and tuples exactly as they are stored in the plan.
    return json.loads(json.dumps(record[:4], default=str, sort_keys=True))


def plan_reconciliation(source, destination, archive_bucket, quarantine_bucket):
    require_distinct_endpoints()
    _, targets = source_map(source, archive_bucket)
    if not targets:
        raise MigrationError("A reconciliação exige ao menos um bucket de origem")
    if quarantine_bucket in targets or not bucket_exists(destination, quarantine_bucket):
        raise MigrationError("Use um bucket de quarentena existente, separado dos destinos")
    require_unversioned(destination, quarantine_bucket)
    plan = {
        "version": 1,
        "endpoints": [hashlib.sha256(os.environ[f"{prefix}_ENDPOINT"].rstrip("/").encode()).hexdigest()
                      for prefix in ("SOURCE", "DESTINATION")],
        "archive_bucket": archive_bucket,
        "quarantine_bucket": quarantine_bucket,
        "buckets": {},
        "changes": [],
    }
    for bucket, mapping in targets.items():
        exists = bucket_exists(destination, bucket)
        plan["buckets"][bucket] = exists
        if exists:
            require_unversioned(destination, bucket)
            if destination.list_multipart_uploads(Bucket=bucket, MaxUploads=1).get("Uploads"):
                raise MigrationError("O destino ainda tem uploads multipart incompletos")
        keys = objects(destination, bucket) if exists else set()
        for key in sorted(set(mapping) | keys):
            origin = mapping.get(key)
            original = fingerprint(read_object(source, *origin)) if origin is not None else None
            current = fingerprint(read_object(destination, bucket, key)) if key in keys else None
            if original == current:
                continue
            action = "extra" if original is None else "missing" if current is None else "different"
            change = {"action": action, "bucket": bucket, "key": key,
                      "source": list(origin) if origin is not None else None,
                      "expected": original, "destination": current}
            if current is not None:
                identity = json.dumps([bucket, key, current], sort_keys=True).encode()
                change["quarantine_key"] = f"reconciliation/{hashlib.sha256(identity).hexdigest()}"
            plan["changes"].append(change)
    return plan


def preserve_destination(destination, quarantine, change):
    bucket, key = change["bucket"], change["key"]
    saved_key = change["quarantine_key"]
    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as content:
        current = read_object(destination, bucket, key, content)
        if fingerprint(current) != change["destination"]:
            raise MigrationError("Objeto de destino mudou após a aprovação")
        try:
            put_object(destination, quarantine, saved_key, content, current, IfNoneMatch="*")
        except ClientError as exc:
            if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                raise
        if read_object(destination, quarantine, saved_key)[:4] != current[:4]:
            raise MigrationError("Cópia de quarentena não confere")
    return current


def reconcile(source, destination, options, approved):
    quarantine = options.quarantine_bucket
    if plan_reconciliation(source, destination, options.archive_bucket, quarantine) != approved:
        raise MigrationError("O plano mudou. Gere um novo plano e revise as operações restantes")
    for bucket, exists in approved["buckets"].items():
        if not exists:
            destination.create_bucket(Bucket=bucket)
    for change in approved["changes"]:
        bucket, key = change["bucket"], change["key"]
        previous = preserve_destination(destination, quarantine, change) if change["destination"] else None
        if change["action"] == "extra":
            if read_object(destination, bucket, key) != previous:
                raise MigrationError("Objeto extra mudou após a cópia de quarentena")
            destination.delete_object(Bucket=bucket, Key=key, IfMatch=previous[5])
            continue
        with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as content:
            original = read_object(source, *change["source"], content)
            if fingerprint(original) != change["expected"]:
                raise MigrationError("Objeto de origem mudou após a aprovação")
            if previous is not None and read_object(destination, bucket, key) != previous:
                raise MigrationError("Objeto divergente mudou após a cópia de quarentena")
            condition = {"IfMatch": previous[5]} if previous else {"IfNoneMatch": "*"}
            put_object(destination, bucket, key, content, original, **condition)
    totals, entries = migrate(source, destination, options)
    totals["new_objects"] = sum(change["action"] == "missing" for change in approved["changes"])
    totals["replaced_objects"] = sum(change["action"] == "different" for change in approved["changes"])
    totals["quarantined_extras"] = sum(change["action"] == "extra" for change in approved["changes"])
    return totals, entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Copiar chaves ausentes")
    mode.add_argument("--plan", action="store_true", help="Gerar plano de reconciliação sem escrever no S3")
    mode.add_argument("--reconcile", type=Path, metavar="PLANO", help="Aplicar plano aprovado com escritas congeladas")
    parser.add_argument("--quarantine-bucket", help="Bucket protegido para preservar objetos do destino")
    parser.add_argument("--archive-bucket", help="Preservar bucket original no prefixo da chave")
    parser.add_argument("--manifest", type=Path, required=True, help="Arquivo novo em diretório protegido")
    options = parser.parse_args()
    if options.manifest.exists():
        parser.error("O manifesto de evidências precisa ser um arquivo novo")
    planning = options.plan or options.reconcile is not None
    if planning != bool(options.quarantine_bucket):
        parser.error("Use --quarantine-bucket somente com --plan ou --reconcile")
    try:
        source, destination = client("SOURCE"), client("DESTINATION")
        if options.plan:
            report = plan_reconciliation(source, destination, options.archive_bucket, options.quarantine_bucket)
            totals = {action: sum(change["action"] == action for change in report["changes"])
                      for action in ("missing", "different", "extra")}
        else:
            if options.reconcile:
                approved = json.loads(options.reconcile.read_text(encoding="utf-8"))
                totals, entries = reconcile(source, destination, options, approved)
            else:
                totals, entries = migrate(source, destination, options)
            report = {"summary": totals, "objects": entries}
        os.umask(0o077)
        with options.manifest.open("x", encoding="utf-8") as output:
            json.dump(report, output, default=str, indent=2)
            output.write("\n")
    except ClientError as exc:
        print(f"S3 {exc.operation_name}: {exc.response['Error']['Code']}", file=sys.stderr)
        return 1
    except MigrationError as exc:
        print(f"Verificação interrompida: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError) as exc:
        print(f"Verificação interrompida: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(json.dumps(totals, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
