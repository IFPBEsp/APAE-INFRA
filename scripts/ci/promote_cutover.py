#!/usr/bin/env python3
"""Grava digests verificados no overlay de produção do corte e publica o commit.

Executado pelo receptor GitOps somente depois das verificações do GHCR,
da proveniência, do SBOM e do Cosign. O diretório atual deve ser um checkout
da branch de produção, com remoto ``origin`` autenticado por variáveis
``GIT_CONFIG_*`` (sem persistir credenciais no disco).

Variáveis de ambiente:
  APPLICATION         produto autorizado (apae-geral, apae-atendimento,
                      apae-gestao-escolar ou site-comemorativo)
  TARGETS_JSON        lista JSON de objetos {"image", "digest"}
  SOURCE_REPOSITORY   repositório do produto
  SOURCE_COMMIT       commit verificado do produto
  PRODUCTION_BRANCH   branch lida pelo Argo CD em produção
  COMMIT_AUTHOR_NAME  autor do commit (bot do App)
  COMMIT_AUTHOR_EMAIL e-mail do autor do commit
  VERIFICATION_RUN    URL da execução do receptor
  GITHUB_OUTPUT       arquivo de outputs do Actions (opcional)

Travas antes do commit (todas falham fechadas):
  - cada container atualizado precisa de ``imagePullPolicy`` diferente de
    ``Never`` (o patch ``local-images.yaml`` pode continuar com ``IfNotPresent``);
  - cada Pod atualizado precisa de ``imagePullSecrets`` com ``ghcr-pull``, no
    próprio Pod ou no ServiceAccount renderizado pelo overlay;
  - toda migration presente no commit de origem precisa estar listada em
    ``migrations-confirmed.txt`` no overlay ``cutover``; senão a promoção fica
    retida (saída ``held=true``) sem commit.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

OVERLAYS = {
    "apae-geral": ("kubernetes/apae-geral/overlays/cutover", 2),
    "apae-atendimento": ("kubernetes/apae-atendimento/overlays/cutover", 2),
    "apae-gestao-escolar": ("kubernetes/gestao-escolar/overlays/cutover", 2),
    "site-comemorativo": ("kubernetes/site-comemorativo/overlays/cutover", 1),
}
REPOSITORIES = {
    "apae-geral": "IFPBEsp/APAE",
    "apae-atendimento": "IFPBEsp/APAE-atendimento",
    "apae-gestao-escolar": "IFPBEsp/APAE-gestao-escolar",
    "site-comemorativo": "IFPBEsp/apae-site-comemorativo",
}
# Diretório das migrations no repositório de cada produto.
MIGRATIONS = {
    "apae-geral": "apps/api/src/main/resources/db/migration",
    "apae-atendimento": "backend/atendimento/src/main/resources/db/migration",
    "apae-gestao-escolar": "api/src/main/resources/db/migration",
    "site-comemorativo": "prisma/migrations",
}
CONFIRMED_MIGRATIONS = "migrations-confirmed.txt"
PULL_SECRET = "ghcr-pull"
ALLOWED_BRANCHES = {"deploy/k3s-cutover-169"}
MAX_ATTEMPTS = 3


def fail(message):
    raise SystemExit(f"::error::{message}")


def git(*args, capture=False, check=True):
    return subprocess.run(["git", *args], check=check, text=True,
                          capture_output=capture)


def image_name(reference):
    return reference.split("@", 1)[0].split(":", 1)[0]


def validate_targets(application, targets):
    if application not in OVERLAYS:
        fail("Aplicacao nao autorizada para producao.")
    expected_count = OVERLAYS[application][1]
    if not isinstance(targets, list) or len(targets) != expected_count:
        fail("Quantidade de imagens incompativel com o produto.")
    result = {}
    for item in targets:
        if not isinstance(item, dict) or set(item) != {"image", "digest"}:
            fail("Imagem de producao com campos invalidos.")
        image, digest = item["image"], item["digest"]
        if application == "site-comemorativo":
            allowed = {"ghcr.io/ifpbesp/apae-site-comemorativo"}
        else:
            allowed = {f"ghcr.io/ifpbesp/{application}-backend",
                       f"ghcr.io/ifpbesp/{application}-frontend"}
        if image not in allowed or image in result:
            fail("Imagem nao autorizada para o produto.")
        if not isinstance(digest, str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
            fail("Digest invalido.")
        result[image] = digest
    return result


def secret_names(entries):
    if not isinstance(entries, list):
        return set()
    return {entry.get("name") for entry in entries if isinstance(entry, dict)}


def workloads(overlay):
    """Mapeia cada container para (imagem, imagePullPolicy, pull configurado)."""
    rendered = subprocess.check_output(["kustomize", "build", overlay], text=True)
    documents = [doc for doc in yaml.safe_load_all(rendered) if isinstance(doc, dict)]
    accounts = {}
    for document in documents:
        if document.get("kind") == "ServiceAccount":
            metadata = document.get("metadata") or {}
            accounts[(metadata.get("namespace", ""), metadata.get("name", ""))] = secret_names(
                document.get("imagePullSecrets"))
    found = {}

    def visit(value, owner):
        if isinstance(value, dict):
            pull = None
            for key, child in value.items():
                if key in ("containers", "initContainers", "ephemeralContainers"):
                    if not isinstance(child, list):
                        fail("Lista de containers invalida.")
                    if pull is None:
                        account = value.get("serviceAccountName") or "default"
                        secrets = secret_names(value.get("imagePullSecrets")) | accounts.get(
                            (owner[1], account), set())
                        pull = PULL_SECRET in secrets
                    for container in child:
                        found[(*owner, key, container["name"])] = (
                            container["image"], container.get("imagePullPolicy", ""), pull)
                else:
                    visit(child, owner)
        elif isinstance(value, list):
            for child in value:
                visit(child, owner)

    for document in documents:
        metadata = document.get("metadata") or {}
        owner = (document.get("kind", ""), metadata.get("namespace", ""), metadata.get("name", ""))
        visit(document, owner)
    return found


def apply(application, targets):
    """Edita o overlay e valida a renderização; restaura o arquivo em falha."""
    overlay = OVERLAYS[application][0]
    path = Path(overlay) / "kustomization.yaml"
    if not path.is_file():
        fail(f"Overlay de producao ausente: {overlay}")

    before = workloads(overlay)
    original_bytes = path.read_bytes()
    data = yaml.safe_load(original_bytes)
    if not isinstance(data, dict) or not isinstance(data.get("images"), list):
        fail("Kustomization de producao sem lista images.")

    previous_names = {}
    for image, digest in targets.items():
        matches = [entry for entry in data["images"]
                   if isinstance(entry, dict) and entry.get("name") == image]
        if len(matches) != 1:
            fail(f"O overlay de producao precisa de exatamente uma regra para {image}.")
        entry = matches[0]
        previous_names[image] = entry.get("newName", image)
        entry.pop("newTag", None)
        entry["newName"] = image
        entry["digest"] = digest

    try:
        if yaml.safe_load(original_bytes) != data:
            path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
        after = workloads(overlay)
        if set(before) != set(after):
            fail("A atualizacao alterou o conjunto de workloads de producao.")
        for image, digest in targets.items():
            expected = f"{image}@{digest}"
            affected = [key for key, (reference, _, _) in before.items()
                        if image_name(reference) in {previous_names[image], image}]
            if not affected:
                fail(f"Imagem ausente nos workloads de producao: {image}")
            for key in affected:
                reference, policy, pull = after[key]
                if reference != expected:
                    fail(f"O Kustomize nao aplicou o digest em producao: {image}")
                if policy == "Never":
                    fail("O overlay de producao ainda força imagePullPolicy Never; "
                         "troque para IfNotPresent no patch local-images.yaml do produto "
                         "antes da promocao automatica.")
                if not pull:
                    fail(f"O Pod de {key[2]} nao referencia imagePullSecrets {PULL_SECRET} "
                         "no proprio spec nem no ServiceAccount renderizado; o k3s nao "
                         "conseguiria baixar a imagem privada do GHCR.")
        changed_images = {f"{image}@{digest}" for image, digest in targets.items()}
        for key, (reference, policy, pull) in after.items():
            if reference in changed_images and image_name(before[key][0]) in (
                set(previous_names.values()) | set(targets)
            ):
                continue
            if before[key] != (reference, policy, pull):
                fail("A atualizacao alterou imagens de outros servicos.")
    except BaseException:
        path.write_bytes(original_bytes)
        raise
    return path


def verify_source_is_main_head(repository, commit):
    head = subprocess.run(
        ["gh", "api", "--method", "GET", f"repos/{repository}/git/ref/heads/main", "--jq", ".object.sha"],
        check=True, text=True, capture_output=True,
    ).stdout.strip()
    if not re.fullmatch(r"[a-f0-9]{40}", head) or head != commit:
        fail("O commit da imagem nao e mais o HEAD da main do produto; producao nao foi alterada.")


def source_migrations(application, repository, commit):
    """Lista as migrations do commit de origem pela API (falha fechada)."""
    directory = MIGRATIONS[application]
    tree = json.loads(subprocess.run(
        ["gh", "api", "--method", "GET", f"repos/{repository}/git/trees/{commit}?recursive=1"],
        check=True, text=True, capture_output=True,
    ).stdout)
    if tree.get("truncated"):
        fail("Arvore do produto truncada pela API; nao foi possivel listar as migrations.")
    paths = [item["path"] for item in tree.get("tree", []) if isinstance(item, dict)]
    if directory not in paths:
        fail(f"Diretorio de migrations ausente no produto ({directory}); revise a regra MIGRATIONS.")
    prefix = directory + "/"
    found = set()
    for item in tree["tree"]:
        path = item.get("path", "")
        if item.get("type") != "blob" or not path.startswith(prefix):
            continue
        relative = path[len(prefix):]
        if application == "site-comemorativo":
            if relative.endswith("/migration.sql"):
                found.add(relative.rsplit("/", 1)[0])
        elif relative.endswith(".sql"):
            found.add(relative)
    return found


def confirmed_migrations(application):
    path = Path(OVERLAYS[application][0]) / CONFIRMED_MIGRATIONS
    if not path.is_file():
        return set()
    return {line.strip() for line in path.read_text().splitlines()
            if line.strip() and not line.lstrip().startswith("#")}


def write_output(**values):
    output = os.environ.get("GITHUB_OUTPUT")
    if not output:
        return
    with open(output, "a", encoding="utf-8") as handle:
        for key, value in values.items():
            handle.write(f"{key}={value}\n")


def main():
    application = os.environ["APPLICATION"]
    branch = os.environ["PRODUCTION_BRANCH"]
    repository = os.environ["SOURCE_REPOSITORY"]
    commit = os.environ["SOURCE_COMMIT"]
    if branch not in ALLOWED_BRANCHES:
        fail("Branch de producao nao autorizada.")
    if REPOSITORIES.get(application) != repository:
        fail("Repositorio de origem nao autorizado para producao.")
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        fail("Commit de origem invalido.")
    try:
        targets = validate_targets(application, json.loads(os.environ["TARGETS_JSON"]))
    except ValueError:
        fail("TARGETS_JSON malformado.")

    lines = [f"- {image}@{digest}" for image, digest in sorted(targets.items())]
    message = "\n".join([
        f"chore(gitops): atualiza producao de {application} para sha-{commit[:7]}",
        "",
        f"Origem: {repository}@{commit}",
        *lines,
        f"Verificacao: {os.environ.get('VERIFICATION_RUN', '')}",
    ]) + "\n"

    for attempt in range(1, MAX_ATTEMPTS + 1):
        git("fetch", "--no-tags", "--depth=1", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
        git("checkout", "--quiet", "--detach", f"refs/remotes/origin/{branch}")
        pending = sorted(source_migrations(application, repository, commit)
                         - confirmed_migrations(application))
        if pending:
            print("::warning::Promocao retida: migrations sem confirmacao em producao "
                  f"({', '.join(pending)}). Execute o Job de migration e registre-as em "
                  f"{OVERLAYS[application][0]}/{CONFIRMED_MIGRATIONS}.")
            write_output(commit="", changed="false", held="true")
            return
        path = apply(application, targets)
        if not git("status", "--porcelain", "--", str(path), capture=True).stdout.strip():
            print("Producao ja usa os digests verificados; nenhum commit necessario.")
            write_output(commit="", changed="false", held="false")
            return
        verify_source_is_main_head(repository, commit)
        git("add", "--", str(path))
        staged = git("diff", "--cached", "--name-only", capture=True).stdout.split()
        if staged != [path.as_posix()]:
            fail("O commit de producao incluiria arquivos fora do overlay autorizado.")
        subprocess.run(
            ["git", "-c", f"user.name={os.environ['COMMIT_AUTHOR_NAME']}",
             "-c", f"user.email={os.environ['COMMIT_AUTHOR_EMAIL']}",
             "commit", "--quiet", "--no-verify", "--file=-"],
            input=message, text=True, check=True)
        pushed = git("push", "--quiet", "origin", f"HEAD:refs/heads/{branch}", check=False, capture=True)
        if pushed.returncode == 0:
            sha = git("rev-parse", "HEAD", capture=True).stdout.strip()
            print(f"Producao atualizada em {branch}: {sha}")
            write_output(commit=sha, changed="true", held="false")
            return
        print(f"Push recusado (tentativa {attempt}); a branch avancou, reaplicando.", file=sys.stderr)
    fail("Nao foi possivel publicar o commit de producao apos novas tentativas.")


if __name__ == "__main__":
    main()
