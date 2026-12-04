#!/usr/bin/env bash
set -euo pipefail
umask 077

# Run on the k3s node. Only rehearsal mode can restore a dump.
namespace=apae-data-rehearsal
pod=postgresql-0
admin=apae_cluster_admin
workdir=$(mktemp -d)
trap 'rm -rf -- "$workdir"' EXIT

k() { sudo -n k3s kubectl -n "$namespace" "$@"; }

source_pg() {
  sudo -n docker exec -i apae-postgres sh -ec '
    program=$1
    shift
    exec "$program" -U "${POSTGRES_USER:-postgres}" "$@"
  ' sh "$@"
}

target_pg() {
  k exec -i "$pod" -- "$@"
}

case "${1:---restore}" in
  --restore|--verify) ;;
  --verify-cut) namespace=apae-data ;;
  *) echo 'Uso: rehearse.sh [--restore|--verify|--verify-cut]' >&2; exit 2 ;;
esac

k rollout status statefulset/postgresql --timeout=120s
policies=$(k get netpol -o name)
isolation=$(k get netpol postgresql-isolation -o jsonpath='{.spec.policyTypes}{"|"}{.spec.ingress}{"|"}{.spec.egress}')
if [[ "$policies" != networkpolicy.networking.k8s.io/postgresql-isolation ||
      "$isolation" != '["Ingress","Egress"]||' ]]; then
  echo 'O destino de ensaio precisa estar isolado.' >&2
  exit 1
fi
if [[ "${1:---restore}" == --restore ]]; then
  existing_db=$(target_pg psql -XAt -U "$admin" -d postgres -c "SELECT 1 FROM pg_database WHERE datname='apae'" </dev/null)
  if [[ -n "$existing_db" ]]; then
    echo 'O banco apae já existe no destino de ensaio.' >&2
    exit 1
  fi
  [[ "$(source_pg psql -XAt -d postgres -c "SELECT datname FROM pg_database WHERE NOT datistemplate ORDER BY datname" </dev/null)" == $'apae\npostgres' ]]

  source_pg pg_dumpall --globals-only --no-role-passwords </dev/null > "$workdir/globals.sql"
  source_pg pg_dump -Fc -d apae </dev/null > "$workdir/apae.dump"
  source_pg pg_dump -Fc -d postgres </dev/null > "$workdir/postgres.dump"
  (
    cd "$workdir"
    sha256sum globals.sql apae.dump postgres.dump > SHA256SUMS
    sha256sum -c SHA256SUMS
  )

  target_pg psql -X --single-transaction -v ON_ERROR_STOP=1 -U "$admin" -d postgres < "$workdir/globals.sql"
  target_pg pg_restore --exit-on-error -U "$admin" --create -d postgres < "$workdir/apae.dump"
  target_pg pg_restore --exit-on-error -U "$admin" --single-transaction -d postgres < "$workdir/postgres.dump"
fi

# PostgreSQL 16.16 deparses the text-array casts in these three CHECKs per item.
normalize_ddl() {
  sed -E '
    /^-- Dumped (from database|by pg_dump) version /d
    /^\\(un)?restrict /d
    /CONSTRAINT chk_(disponibilidades_(day|shift)|usuarios_cargo) CHECK/ {
      s/\(\(ARRAY\[([^]]*)\]\)::text\[\]\)/(ARRAY[\1])/
      s/\((\x27[_A-Z]+\x27::character varying)\)::text/\1/g
    }
  '
}

source_pg pg_dump --schema-only --create -d apae </dev/null |
  normalize_ddl > "$workdir/source-schema.sql"
target_pg pg_dump -U "$admin" --schema-only --create -d apae </dev/null |
  normalize_ddl > "$workdir/target-schema.sql"
if ! cmp -s "$workdir/source-schema.sql" "$workdir/target-schema.sql"; then
  echo 'DDL ou metadados de apae divergiram; inspecione a comparação em ambiente restrito.' >&2
  exit 1
fi
echo 'OK: DDL, owners, ACLs e extensões de apae conferidos'

role_query="SELECT rolname, rolsuper, rolinherit, rolcreaterole, rolcreatedb, rolcanlogin,
                   rolreplication, rolbypassrls, rolconnlimit, rolvaliduntil
            FROM pg_roles WHERE rolname IN ('apae_admin', 'apae_app') ORDER BY rolname"
source_pg psql -XAt -d postgres -c "$role_query" </dev/null > "$workdir/source-roles"
target_pg psql -XAt -U "$admin" -d postgres -c "$role_query" </dev/null > "$workdir/target-roles"
cmp -s "$workdir/source-roles" "$workdir/target-roles"
echo 'OK: atributos das roles legadas conferidos'

# Fingerprint sorted row representations without displaying records or hashes.
cat > "$workdir/rows.sql" <<'SQL'
SET TIME ZONE 'UTC';
SELECT format(
  'SELECT %L, count(*), md5(coalesce(string_agg(hash, %L ORDER BY hash), %L))
   FROM (SELECT md5(row_to_json(t)::text) AS hash FROM %I.%I AS t) AS rows',
  format('%I.%I', schemaname, tablename), '', '', schemaname, tablename
)
FROM pg_tables
WHERE schemaname IN ('apae_geral', 'atendimento', 'gestao_escolar', 'site_comemorativo')
ORDER BY schemaname, tablename
\gexec
SELECT schemaname, sequencename, last_value FROM pg_sequences
WHERE schemaname IN ('apae_geral', 'atendimento', 'gestao_escolar', 'site_comemorativo')
ORDER BY schemaname, sequencename;
SQL
source_pg psql -XqAt -v ON_ERROR_STOP=1 -d apae < "$workdir/rows.sql" > "$workdir/source-rows"
target_pg psql -XqAt -v ON_ERROR_STOP=1 -U "$admin" -d apae < "$workdir/rows.sql" > "$workdir/target-rows"
cmp -s "$workdir/source-rows" "$workdir/target-rows"
echo 'OK: contagens, conteúdo das tabelas e valores das sequências conferidos'

echo 'Comparação do ensaio concluída; os arquivos temporários são removidos ao sair.'
