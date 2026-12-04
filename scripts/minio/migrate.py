#!/usr/bin/env python3
"""Copy and verify unversioned S3 objects without modifying the source."""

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
    return size, digest.hexdigest(), fields, tags, response["LastModified"]


def create_if_absent(s3, bucket):
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as exc:
        if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        s3.create_bucket(Bucket=bucket)


def migrate(source, destination, options):
    if os.environ["SOURCE_ENDPOINT"].rstrip("/") == os.environ["DESTINATION_ENDPOINT"].rstrip("/"):
        raise MigrationError("Origem e destino devem usar instâncias diferentes")

    buckets = sorted(entry["Name"] for entry in source.list_buckets()["Buckets"])
    expected = {}
    for bucket in buckets:
        require_unversioned(source, bucket)
        if source.list_multipart_uploads(Bucket=bucket, MaxUploads=1).get("Uploads"):
            raise MigrationError("A origem ainda tem uploads multipart incompletos")
        target_bucket = options.archive_bucket or bucket
        expected.setdefault(target_bucket, set())
        if options.apply:
            create_if_absent(destination, target_bucket)
        require_unversioned(destination, target_bucket)
    initial_keys = {bucket: objects(destination, bucket) for bucket in expected}

    entries = []
    copied = 0
    for bucket in buckets:
        target_bucket = options.archive_bucket or bucket
        for key in sorted(objects(source, bucket)):
            target_key = f"{bucket}/{key}" if options.archive_bucket else key
            if target_key in expected[target_bucket]:
                raise MigrationError("Colisão no mapeamento de chaves")
            expected[target_bucket].add(target_key)
            with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024) as content:
                size, sha256, headers, tags, modified = read_object(source, bucket, key, content)
                if options.apply and target_key not in initial_keys[target_bucket]:
                    content.seek(0)
                    request = {
                        "Bucket": target_bucket, "Key": target_key, "Body": content,
                        "ContentLength": size, "IfNoneMatch": "*", **headers,
                    }
                    if tags:
                        request["Tagging"] = urlencode(tags)
                    destination.put_object(**request)
                    copied += 1
            actual = read_object(destination, target_bucket, target_key)
            if actual[:4] != (size, sha256, headers, tags):
                raise MigrationError("Divergência de conteúdo, metadados ou tags no destino")
            entries.append({
                "source_bucket": bucket, "source_key": key, "source_modified": modified,
                "bucket": target_bucket, "key": target_key, "bytes": size, "sha256": sha256,
                "metadata": headers, "tags": tags, "destination_modified": actual[4],
            })

    for bucket, keys in expected.items():
        if objects(destination, bucket) != keys:
            raise MigrationError("O destino contém chaves extras ou perdeu chaves esperadas")
    return {"buckets": len(buckets), "objects": len(entries), "new_objects": copied,
            "bytes": sum(entry["bytes"] for entry in entries)}, entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Copiar chaves ausentes")
    parser.add_argument("--archive-bucket", help="Preservar bucket original no prefixo da chave")
    parser.add_argument("--manifest", type=Path, required=True, help="Arquivo novo em diretório protegido")
    options = parser.parse_args()
    if options.manifest.exists():
        parser.error("O manifesto de evidências precisa ser um arquivo novo")
    try:
        totals, entries = migrate(client("SOURCE"), client("DESTINATION"), options)
        os.umask(0o077)
        with options.manifest.open("x", encoding="utf-8") as output:
            json.dump({"summary": totals, "objects": entries}, output, default=str, indent=2)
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
