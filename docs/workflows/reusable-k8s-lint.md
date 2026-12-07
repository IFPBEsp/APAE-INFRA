# Workflow reutilizável de lint de manifests Kubernetes

## Objetivo

O workflow `.github/workflows/k8s-lint-reusable.yml` centraliza a validação de manifests Kubernetes utilizados pelos repositórios APAE.

A validação é executada em três camadas:

1. `yamllint` para sintaxe e estrutura YAML;
2. `kubeconform` para validação de schema Kubernetes e CRDs;
3. `kube-linter` para boas práticas e segurança.

Quando o input `kustomize-paths` é informado, os manifests são renderizados
com o Kustomize **v5.8.1** (`kustomize build`) antes das camadas 2 e 3, e a
versão efetiva é exibida nos logs (`kustomize version`) antes da renderização.

O workflow não realiza deploy e não requer acesso ao cluster.

---

## Kustomize padronizado

O lint usa o mesmo Kustomize aprovado dos testes GitOps:

- instalação e verificação do SHA-256 centralizadas em
  `.github/actions/setup-kustomize/action.yml` (v5.8.1, Linux x86_64);
- a action é referenciada pela sintaxe de autorreferência
  `$/.github/actions/setup-kustomize`, que resolve para o APAE-INFRA no
  commit em execução, mesmo quando o workflow é chamado por um repositório
  consumidor — nenhum arquivo local do checkout chamador é exigido;
- a renderização usa o binário standalone `kustomize build`, nunca
  `kubectl kustomize`, para não depender da versão embutida no runner.

---

## Atualização da versão do Kustomize

Para alterar a versão (ex.: `v5.8.1` → `vX.Y.Z`):

1. Baixar o tarball oficial Linux x86_64 e o checksum da release:

   ```bash
   curl -fsSLO "https://github.com/kubernetes-sigs/kustomize/releases/download/kustomize/vX.Y.Z/kustomize_vX.Y.Z_linux_amd64.tar.gz"
   curl -fsSLO "https://github.com/kubernetes-sigs/kustomize/releases/download/kustomize/vX.Y.Z/checksums.txt"
   sha256sum -c --ignore-missing checksums.txt
   ```

   O valor do `sha256sum` (ou a linha de `checksums.txt` correspondente a
   `kustomize_vX.Y.Z_linux_amd64.tar.gz`) é o novo checksum.

2. Atualizar `.github/actions/setup-kustomize/action.yml`, no `env` do
   primeiro step:

   - `KUSTOMIZE_VERSION` → `X.Y.Z` (sem o `v`);
   - `KUSTOMIZE_SHA256` → novo checksum SHA-256.

3. Executar localmente a suíte GitOps e validar os renders:

   ```bash
   kustomize version
   kustomize build kubernetes/apae-geral/overlays/dev
   python3 -m unittest discover -s tests -v
   ```

4. Abrir um PR e conferir nos logs do lint que a nova versão aparece em
   `Show Kustomize version` antes da renderização.

Essa action é a única fonte da versão: lint Kubernetes, testes GitOps e
workflows de release a compartilham, então a atualização em um único arquivo
mantém todos em sincronia.

> Repositórios consumidores fixam o workflow reutilizável por
> `<commit-sha>`; eles passam a usar a nova versão quando o pin é atualizado
> para um commit que já contém a action atualizada.

---

## Inputs

### `manifests-path`

Diretório que contém os manifests Kubernetes.

Valor padrão:

```text
kubernetes
```

Exemplo:

```yaml
with:
  manifests-path: "kubernetes"
```

### `kustomize-paths`

Diretórios raiz do Kustomize a serem renderizados com `kustomize build`, um
por linha. Quando informado, o Kustomize v5.8.1 é instalado com verificação
de checksum, a versão é exibida nos logs e os manifests renderizados são
validados pelo `kubeconform` e pelo `kube-linter`.

Valor padrão:

```text
vazio
```

Quando vazio, nenhum manifesto é renderizado e o Kustomize não é instalado.

Exemplo:

```yaml
with:
  kustomize-paths: |
    kubernetes/apae-geral/base
    kubernetes/apae-geral/overlays/dev
```

### `kubernetes-version`

Versão Kubernetes utilizada pelo `kubeconform` para validação de schema.

Esse valor é opcional e deve refletir, quando definido, a versão Kubernetes correspondente ao K3s do ambiente alvo.

Exemplo:

```yaml
with:
  kubernetes-version: "1.xx.x"
```

Enquanto a versão alvo não estiver definida, o input pode permanecer vazio.

### `ignore-missing-schemas`

Controla o comportamento quando um recurso customizado não possui schema disponível.

Valor padrão:

```text
false
```

O comportamento padrão é intencionalmente estrito para evitar que CRDs sem schema sejam ignorados silenciosamente.

---

## Uso no APAE-INFRA

O workflow local:

```text
.github/workflows/k8s-lint.yml
```

chama o reusable workflow para:

```text
kubernetes/
argocd/
```

A execução ocorre em Pull Requests que alterem esses diretórios.

---

## Reutilização em repositórios de aplicação

Caso um repositório de aplicação passe a possuir manifests próprios, ele pode reutilizar o workflow central.

Exemplo:

```yaml
name: Kubernetes Manifests Lint

on:
  pull_request:
    paths:
      - "kubernetes/**"

permissions:
  contents: read

jobs:
  k8s-lint:
    uses: IFPBEsp/APAE-INFRA/.github/workflows/k8s-lint-reusable.yml@<commit-sha>
    with:
      manifests-path: "kubernetes"
```

A referência <commit-sha> deve ser substituída pelo SHA completo do commit do PR aprovado no APAE-INFRA.

Evitar referências mutáveis como:

```text
@main
@dev
@v1
```

---

## Repositórios previstos

O workflow poderá ser reutilizado futuramente por:

- `IFPBEsp/APAE`
- `IFPBEsp/APAE-gestao-escolar`
- `IFPBEsp/APAE-atendimento`
- `IFPBEsp/apae-site-comemorativo`

Nenhum desses repositórios precisa adotar o workflow enquanto não possuir manifests Kubernetes próprios.

---

## Ferramentas utilizadas

```text
kustomize
yamllint
kubeconform
kube-linter
```

Responsabilidades:

```text
kustomize     → renderização dos overlays e bases (kustomize build, v5.8.1)
yamllint      → sintaxe YAML
kubeconform   → schema Kubernetes e CRDs
kube-linter   → boas práticas e segurança
```
