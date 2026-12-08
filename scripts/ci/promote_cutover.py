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


def workloads(overlay):
    rendered = subprocess.check_output(["kustomize", "build", overlay], text=True)
    found = {}

    def visit(value, owner):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in ("containers", "initContainers", "ephemeralContainers"):
                    if not isinstance(child, list):
                        fail("Lista de containers invalida.")
                    for container in child:
                        found[(*owner, key, container["name"])] = (
                            container["image"], container.get("imagePullPolicy", ""))
                else:
                    visit(child, owner)
        elif isinstance(value, list):
            for child in value:
                visit(child, owner)

    for document in yaml.safe_load_all(rendered):
        if isinstance(document, dict):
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
            affected = [key for key, (reference, _) in before.items()
                        if image_name(reference) in {previous_names[image], image}]
            if not affected:
                fail(f"Imagem ausente nos workloads de producao: {image}")
            for key in affected:
                reference, policy = after[key]
                if reference != expected:
                    fail(f"O Kustomize nao aplicou o digest em producao: {image}")
                if policy == "Never":
                    fail("O overlay de producao ainda força imagePullPolicy Never; "
                         "remova o patch de imagens locais antes da promocao automatica.")
        changed_images = {f"{image}@{digest}" for image, digest in targets.items()}
        for key, (reference, policy) in after.items():
            if reference in changed_images and image_name(before[key][0]) in (
                set(previous_names.values()) | set(targets)
            ):
                continue
            if before[key] != (reference, policy):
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
        path = apply(application, targets)
        if not git("status", "--porcelain", "--", str(path), capture=True).stdout.strip():
            print("Producao ja usa os digests verificados; nenhum commit necessario.")
            write_output(commit="", changed="false")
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
            write_output(commit=sha, changed="true")
            return
        print(f"Push recusado (tentativa {attempt}); a branch avancou, reaplicando.", file=sys.stderr)
    fail("Nao foi possivel publicar o commit de producao apos novas tentativas.")


if __name__ == "__main__":
    main()
