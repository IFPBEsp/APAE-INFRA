#!/bin/sh
set -eu
umask 077

validate_credential() {
    case "$1" in
        ''|*[!a-zA-Z0-9_-]*) echo "Credencial ausente ou fora do formato esperado" >&2; exit 1 ;;
    esac
}

validate_credential "$MINIO_ROOT_USER"
validate_credential "$MINIO_ROOT_PASSWORD"
validate_credential "$GERAL_ACCESS_KEY"
validate_credential "$GERAL_SECRET_KEY"
validate_credential "$ATENDIMENTO_ACCESS_KEY"
validate_credential "$ATENDIMENTO_SECRET_KEY"
validate_credential "$GESTAO_ACCESS_KEY"
validate_credential "$GESTAO_SECRET_KEY"

if [ "$(printf '%s\n' "$MINIO_ROOT_USER" "$GERAL_ACCESS_KEY" \
    "$ATENDIMENTO_ACCESS_KEY" "$GESTAO_ACCESS_KEY" | sort -u | wc -l)" -ne 4 ]; then
    echo "As quatro identidades S3 precisam ser distintas" >&2
    exit 1
fi

export MC_HOST_shared="http://${MINIO_ROOT_USER}:${MINIO_ROOT_PASSWORD}@${MINIO_AUTHORITY:-minio:9000}"
export MC_CONFIG_DIR
MC_CONFIG_DIR=$(mktemp -d)
trap 'rm -rf "$MC_CONFIG_DIR"' EXIT
mc ready shared

provision_bucket() {
    bucket=$1
    access_key=$2
    secret_key=$3
    policy="minio-$bucket"

    mc mb --ignore-existing "shared/$bucket"
    mc admin policy create shared "$policy" "/opt/provision/$bucket.json"
    mc admin user add shared "$access_key" "$secret_key" >/dev/null
    policies=$(mc admin policy entities shared --user "$access_key" --json)
    case "$policies" in
        *"\"$policy\""*) ;;
        *) mc admin policy attach shared "$policy" --user "$access_key" >/dev/null ;;
    esac
    echo "Bucket e política provisionados: $bucket"
}

provision_bucket apae-geral "$GERAL_ACCESS_KEY" "$GERAL_SECRET_KEY"
provision_bucket apae-atendimento "$ATENDIMENTO_ACCESS_KEY" "$ATENDIMENTO_SECRET_KEY"
provision_bucket apae-gestao-escolar "$GESTAO_ACCESS_KEY" "$GESTAO_SECRET_KEY"
