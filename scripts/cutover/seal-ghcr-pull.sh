#!/usr/bin/env bash
# Gera kubernetes/infra/ghcr-pull/production/ghcr-pull-sealedsecret.yaml com escopo strict.
set -euo pipefail
# Com xtrace (bash -x ou SHELLOPTS herdado) o PAT expandido iria para o log. Nao religar.
{ set +x; } 2>/dev/null

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd -- "$SCRIPT_DIR/../.." && pwd)
DEFAULT_OUTPUT="$REPO_ROOT/kubernetes/infra/ghcr-pull/production/ghcr-pull-sealedsecret.yaml"

output=$DEFAULT_OUTPUT
username=${GHCR_USERNAME:-}
cert_file=${SEALED_SECRETS_CERT:-}
kubeconfig=${KUBECONFIG:-}
controller_name=${SEALED_SECRETS_CONTROLLER_NAME:-sealed-secrets-controller}
controller_namespace=${SEALED_SECRETS_CONTROLLER_NAMESPACE:-kube-system}
token_stdin=false

usage() {
  cat <<'EOF'
Uso: seal-ghcr-pull.sh --username <usuario-github> [opcoes]

Opcoes:
  -u, --username <usuario>      Usuario GitHub dono do PAT classic (read:packages)
  -c, --cert <arquivo.pem>      Certificado publico do sealed-secrets-controller (modo offline)
  -k, --kubeconfig <arquivo>    Kubeconfig para buscar a chave publica direto no cluster
  -o, --output <arquivo.yaml>   Caminho de saida do SealedSecret
      --token-stdin             Le o token da primeira linha de stdin (sem prompt)
  -h, --help                    Exibe esta ajuda

Variaveis de ambiente opcionais:
  GHCR_USERNAME                 Substitui --username
  GHCR_READ_TOKEN               PAT classic somente com read:packages (evita prompt)
  SEALED_SECRETS_CERT           Equivalente a --cert
EOF
}

while (( $# > 0 )); do
  case "$1" in
    -u|--username)
      username=${2:-}
      shift 2
      ;;
    -c|--cert)
      cert_file=${2:-}
      shift 2
      ;;
    -k|--kubeconfig)
      kubeconfig=${2:-}
      shift 2
      ;;
    -o|--output)
      output=${2:-}
      shift 2
      ;;
    --token-stdin)
      token_stdin=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      printf 'Opcao desconhecida: %s\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -z "$username" ]]; then
  if [[ -t 0 ]]; then
    read -r -p 'Usuario GitHub dono do PAT (read:packages): ' username
  else
    printf 'Informe --username <usuario-github> ou GHCR_USERNAME.\n' >&2
    exit 2
  fi
fi

if [[ -z "$username" ]]; then
  printf 'Usuario GitHub nao pode ser vazio.\n' >&2
  exit 2
fi

token=${GHCR_READ_TOKEN:-}
# O token segue apenas para os subprocessos que precisam dele.
unset GHCR_READ_TOKEN
if [[ "$token_stdin" == true ]]; then
  IFS= read -r token || true
elif [[ -z "$token" ]]; then
  if [[ -t 0 ]]; then
    read -r -s -p 'PAT classic do GHCR (read:packages): ' token
    printf '\n' >&2
  else
    printf 'Defina GHCR_READ_TOKEN ou use --token-stdin em execucao nao interativa.\n' >&2
    exit 2
  fi
fi

if [[ -z "$token" || "$token" == *"SUBSTITUIR"* || "$token" == *"PLACEHOLDER"* ]]; then
  printf 'Token GHCR ausente ou invalido.\n' >&2
  exit 2
fi

for cmd in kubeseal python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    printf 'Dependencia obrigatoria ausente no PATH: %s\n' "$cmd" >&2
    exit 2
  fi
done

if ! python3 -c 'import yaml' >/dev/null 2>&1; then
  printf 'Dependencia obrigatoria ausente: PyYAML (python3-yaml).\n' >&2
  exit 2
fi

if [[ -n "$cert_file" && ! -r "$cert_file" ]]; then
  printf 'Certificado publico ilegivel: %s\n' "$cert_file" >&2
  exit 2
fi

kubeseal_args=(
  --scope strict
  --format yaml
  --controller-name "$controller_name"
  --controller-namespace "$controller_namespace"
)

if [[ -n "$cert_file" ]]; then
  kubeseal_args+=(--cert "$cert_file")
elif [[ -n "$kubeconfig" ]]; then
  kubeseal_args+=(--kubeconfig "$kubeconfig")
fi

mkdir -p "$(dirname -- "$output")"
tmp_out=$(mktemp)
trap 'rm -f "$tmp_out"' EXIT

GHCR_USER_ENV="$username" GHCR_TOKEN_ENV="$token" python3 - <<'PY' \
  | kubeseal "${kubeseal_args[@]}" > "$tmp_out"
import base64
import json
import os

username = os.environ["GHCR_USER_ENV"]
token = os.environ["GHCR_TOKEN_ENV"]
auth = base64.b64encode(f"{username}:{token}".encode("utf-8")).decode("ascii")
dockerconfig = json.dumps(
    {"auths": {"ghcr.io": {"username": username, "password": token, "auth": auth}}},
    separators=(",", ":"),
)
secret = {
    "apiVersion": "v1",
    "kind": "Secret",
    "metadata": {"name": "ghcr-pull", "namespace": "apae-prod"},
    "type": "kubernetes.io/dockerconfigjson",
    "data": {
        ".dockerconfigjson": base64.b64encode(dockerconfig.encode("utf-8")).decode("ascii")
    },
}
print(json.dumps(secret))
PY

GHCR_TOKEN_ENV="$token" python3 - "$tmp_out" <<'PY'
import os
from pathlib import Path
import sys
import yaml

path = Path(sys.argv[1])
raw_token = os.environ["GHCR_TOKEN_ENV"]
text = path.read_text(encoding="utf-8")
if raw_token in text:
    raise SystemExit("Erro de seguranca: token em texto puro encontrado na saida.")

doc = yaml.safe_load(text)
if not isinstance(doc, dict) or doc.get("kind") != "SealedSecret":
    raise SystemExit("Saida gerada nao e um SealedSecret valido.")

meta = doc.get("metadata") or {}
spec = doc.get("spec") or {}
tpl = spec.get("template") or {}
tpl_meta = tpl.get("metadata") or {}
encrypted = (spec.get("encryptedData") or {}).get(".dockerconfigjson", "")

if meta.get("name") != "ghcr-pull" or meta.get("namespace") != "apae-prod":
    raise SystemExit("SealedSecret gerado fora de apae-prod/ghcr-pull.")
if tpl.get("type") != "kubernetes.io/dockerconfigjson":
    raise SystemExit("Template do SealedSecret deve ser kubernetes.io/dockerconfigjson.")
if tpl_meta.get("name") != "ghcr-pull" or tpl_meta.get("namespace") != "apae-prod":
    raise SystemExit("Escopo strict invalido no template do SealedSecret.")
if not encrypted or "SUBSTITUIR" in encrypted:
    raise SystemExit("Campo encryptedData..dockerconfigjson nao foi cifrado.")

# O kubeseal emite creationTimestamp nulo, que o lint de manifests rejeita.
meta.pop("creationTimestamp", None)
tpl_meta.pop("creationTimestamp", None)
path.write_text("---\n" + yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
PY

mv "$tmp_out" "$output"
printf 'SealedSecret gerado com sucesso em %s\n' "$output"
