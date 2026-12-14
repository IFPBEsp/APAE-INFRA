#!/usr/bin/env bash
# Coleta somente leitura na VPS antes do congelamento da issue #169.
set -euo pipefail

if (( EUID != 0 )); then
    printf 'Execute na VPS com sudo.\n' >&2
    exit 2
fi

if (( $# != 1 )) || [[ ! $1 =~ ^[a-f0-9]{40}$ ]]; then
    printf 'Uso: sudo bash %s <commit completo da main do APAE-INFRA>\n' "$0" >&2
    exit 2
fi
revision=$1
failed=0

require() {
    local description=$1 actual=$2 expected=$3
    if [[ $actual == "$expected" ]]; then
        printf 'OK %s (%s)\n' "$description" "$actual"
    else
        printf 'PENDENTE %s (atual=%s, esperado=%s)\n' \
            "$description" "${actual:-ausente}" "$expected"
        failed=1
    fi
}

kube() {
    k3s kubectl --request-timeout=15s "$@"
}

require_kube() {
    local description=$1 expected=$2 actual
    shift 2
    actual=$(kube "$@")
    require "$description" "$actual" "$expected"
}

source_sql() {
    timeout 20s docker exec apae-postgres sh -ec '
        export PGOPTIONS="-c default_transaction_read_only=on -c statement_timeout=5000"
        exec psql -XAt -v ON_ERROR_STOP=1 -U "${POSTGRES_USER:-postgres}" -d postgres "$@"
    ' sh -c "$1"
}

target_sql() {
    kube -n apae-data exec postgresql-0 -- env \
        'PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=5000' \
        psql -XAt -v ON_ERROR_STOP=1 -U apae_cluster_admin -d postgres -c "$1"
}

printf 'Coleta %s | revisão GitOps esperada %s\n' "$(date -Is)" "$revision"

require_kube 'nó Ready' True get nodes -o 'jsonpath={.items[*].status.conditions[?(@.type=="Ready")].status}'
require_kube 'PVC PostgreSQL' Bound -n apae-data get pvc postgresql-data -o 'jsonpath={.status.phase}'
require_kube 'PVC MinIO' Bound -n apae-storage get pvc minio-data -o 'jsonpath={.status.phase}'
require_kube 'PostgreSQL pronto' 1 -n apae-data get statefulset postgresql -o 'jsonpath={.status.readyReplicas}'
require_kube 'MinIO pronto' 1 -n apae-storage get deployment minio -o 'jsonpath={.status.readyReplicas}'

for app in apae-root postgresql minio; do
    require_kube "$app acompanha Git" main -n argocd get application "$app" -o 'jsonpath={.spec.source.targetRevision}'
    require_kube "$app sincronizado" Synced -n argocd get application "$app" -o 'jsonpath={.status.sync.status}'
    require_kube "$app revisão aplicada" "$revision" -n argocd get application "$app" -o 'jsonpath={.status.operationState.syncResult.revision}'
done

for app in apae-geral-prod apae-atendimento-prod gestao-escolar-prod site-comemorativo-prod; do
    # Um bloco automated vazio habilita auto-sync. enabled=false o desabilita.
    require_kube "$app sincronização automática" desativada -n argocd get application "$app" -o \
        'go-template={{if eq (index .spec.syncPolicy "automated") nil}}desativada{{else if eq .spec.syncPolicy.automated.enabled false}}desativada{{else}}ativada{{end}}'
done

legacy_minio=$(docker inspect --type container --format '{{.State.Running}}' apae-minio-shared)
require 'MinIO Compose disponível para captura' "$legacy_minio" true
legacy=$(docker ps --filter label=com.docker.compose.project --format '{{.Names}}')
while IFS= read -r container; do
    case "$container" in
        ''|apae-postgres|apae-minio-shared) ;;
        *) require "container Compose $container" ativo parado ;;
    esac
done <<< "$legacy"

pods=$(kube -n apae-prod get pods --field-selector 'status.phase!=Succeeded,status.phase!=Failed' -o name)
require 'pods ativos em apae-prod' "$(awk 'NF { n++ } END { print n+0 }' <<< "$pods")" 0
schedules=$(kube -n apae-prod get cronjobs -o 'go-template={{range .items}}{{if not .spec.suspend}}{{.metadata.name}}{{"\n"}}{{end}}{{end}}')
require 'CronJobs em apae-prod sem suspensão' "$(awk 'NF { n++ } END { print n+0 }' <<< "$schedules")" 0

database_query="SELECT count(*) FROM pg_database WHERE datname = 'apae';"
banco_origem=$(source_sql "$database_query")
banco_destino=$(target_sql "$database_query")
prepared=$(source_sql 'SELECT count(*) FROM pg_prepared_xacts;')
require 'banco apae na origem' "$banco_origem" 1
require 'banco apae no destino antes da restauração' "$banco_destino" 0
sessions=$(source_sql "
    SELECT count(*) FROM pg_stat_activity
    WHERE pid <> pg_backend_pid() AND backend_type = 'client backend';
")
printf 'Sessões adicionais na origem (instantâneo): %s\n' "$sessions"

exit "$failed"
