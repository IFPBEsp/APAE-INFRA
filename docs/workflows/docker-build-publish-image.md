# Workflow reutilizável de build, scan e publicação de imagens Docker (`docker-build-publish-image.yml`)

> **Arquivo do workflow:** [`.github/workflows/docker-build-publish-image.yml`](../../.github/workflows/docker-build-publish-image.yml)
> **Documentação detalhada:** [Pipeline reutilizável de build, scan e publicação de imagens Docker](../docker/pipeline-docker-ghcr.md)
> **Assinatura Cosign:** [Assinatura e verificação de imagens Docker com Cosign](../docker/cosign-assinatura-imagens.md)
> **SBOM e proveniência:** [SBOM e atestação de proveniência das imagens Docker](../docker/sbom-proveniencia-imagens.md)
> **Issue de origem:** [APAE-INFRA #189](https://github.com/IFPBEsp/APAE-INFRA/issues/189)

## Objetivo

Centralizar o build, a análise de vulnerabilidades, a publicação e a assinatura de imagens Docker no GitHub Container Registry (GHCR) por meio de um workflow reutilizável (`workflow_call`), consumido pelos demais repositórios da organização.

Esta página documenta a **estrutura do workflow** (gatilhos, inputs, outputs, jobs, secrets e permissões). O fluxo detalhado, a política de tags, a arquitetura e a validação operacional estão em [`docs/docker/pipeline-docker-ghcr.md`](../docker/pipeline-docker-ghcr.md).

## Gatilhos

Este workflow **não possui gatilhos próprios**. Ele só executa quando chamado por outro repositório via `workflow_call`:

```yaml
on:
  workflow_call:
    inputs:
      context: ...
```

Os gatilhos (`push`, `workflow_dispatch`, etc.) são definidos no workflow **caller**. O próprio workflow reutilizável restringe a execução dos jobs:

| Job | Condição |
| --- | --- |
| `build-and-scan` | Executa apenas quando `github.ref == 'refs/heads/main'` e o evento é `push` ou `workflow_dispatch` do **caller**. |
| `publish` | Executa após `build-and-scan` (via `needs`), herdando a mesma restrição indiretamente. |

Em execuções por `pull_request`, o `build-and-scan` não roda e, como o `publish` depende dele, nenhuma imagem é publicada.

## Inputs

Todos os inputs são declarados em `workflow_call` e devem ser informados através da chave `with` na chamada do job:

| Input | Obrigatório | Tipo | Padrão | Descrição |
| --- | --- | --- | --- | --- |
| `context` | Sim | `string` | — | Contexto do build Docker. |
| `dockerfile` | Sim | `string` | — | Caminho do Dockerfile. |
| `image-name` | Sim | `string` | — | Nome da imagem no GHCR, sem registry/owner. |
| `build-args` | Não | `string` | vazio | Build args adicionais, um por linha. |
| `platforms` | Não | `string` | `["linux/amd64"]` | Lista JSON de plataformas, ex.: `["linux/amd64", "linux/arm64"]`. |
| `target` | Não | `string` | vazio | Stage alvo do Dockerfile. |
| `scan-severity` | Não | `string` | `HIGH,CRITICAL` | Severidades que bloqueiam a promoção. |

> [!NOTE]
> O scanner Trivy é executado com `ignore-unfixed: true`. Com a configuração atual, a promoção da imagem é bloqueada **apenas** para vulnerabilidades das severidades selecionadas em `scan-severity` que possuam correção disponível (CVEs corrigidas). Vulnerabilidades sem correção disponível não impedem a promoção.

## Outputs

O workflow expõe os seguintes outputs para os callers:

| Output | Descrição |
| --- | --- |
| `image` | Nome completo da imagem no GHCR. |
| `digest` | Digest OCI final da imagem promovida. |
| `immutable-reference` | Referência imutável `image@sha256:digest`. |
| `sha-tag` | Tag humana baseada no commit (`sha-<short-sha>`). |
| `source-repository` | Repositório de origem da imagem. |
| `source-commit` | Commit completo de origem. |
| `source-ref` | Referência Git de origem. |
| `workflow-run-id` | ID da execução de publicação. |
| `workflow-run-url` | URL da execução de publicação. |

A referência imutável (`immutable-reference`) é a identidade canônica para deploy, auditoria e rollback.

## Estrutura de jobs

| Job | Runner | Descrição |
| --- | --- | --- |
| `build-and-scan` | `ubuntu-latest` | Checkout, verificação da `main`, build por plataforma (matrix), push por digest, scan com Trivy e upload do digest aprovado. |
| `publish` | `ubuntu-latest` | Download dos digests, criação do manifest candidato, atestação de proveniência e SBOM, assinatura Cosign, promoção para tags finais e exportação dos outputs. |

O job `publish` possui concorrência por imagem (`ghcr-publish-<image-name>`), sem cancelamento de execuções em andamento.

## Secrets

Não há secrets customizados. O workflow utiliza exclusivamente o `GITHUB_TOKEN` (`github.token`):

| Uso | Contexto |
| --- | --- |
| Autenticação no GHCR (build e publish) | `docker/login-action` |
| Verificação da `main` atual | `gh api` |
| Scan de vulnerabilidades (Trivy) | `TRIVY_USERNAME` / `TRIVY_PASSWORD` |
| Geração e verificação de SBOM | `registry-username` / `registry-password` |
| Verificação de atestações | `gh attestation verify` |

Não é necessário PAT, chave privada de assinatura de longa duração nem secrets adicionais no caller. A assinatura Cosign é keyless, usando a identidade OIDC do GitHub Actions.

## Permissões

As permissões são definidas **por job** (princípio do menor privilégio):

Job `build-and-scan`:

```yaml
permissions:
  contents: read
  packages: write
```

Job `publish`:

```yaml
permissions:
  contents: read
  packages: write
  id-token: write
  attestations: write
```

| Permissão | Finalidade |
| --- | --- |
| `contents: read` | Checkout do código. |
| `packages: write` | Publicação da imagem e das atestações no GHCR. |
| `id-token: write` | Identidade OIDC para assinatura keyless (Cosign/Sigstore) e atestações. |
| `attestations: write` | Registro das atestações de proveniência e SBOM. |

O **caller** precisa conceder todas essas permissões no nível superior da chamada, mesmo que o reutilizável restrinja `id-token` e `attestations` ao job `publish`.

Todas as actions são referenciadas por SHA completo e o checkout usa `persist-credentials: false`.

## Exemplo de uso

### Chamada básica (caller)

Crie um workflow no repositório consumidor, por exemplo `.github/workflows/publish-backend.yml`:

```yaml
name: Publish backend image

on:
  push:
    branches:
      - main

permissions:
  contents: read
  packages: write
  id-token: write
  attestations: write

jobs:
  publish-backend:
    uses: IFPBEsp/APAE-INFRA/.github/workflows/docker-build-publish-image.yml@main
    with:
      context: ./apps/api
      dockerfile: ./apps/api/Dockerfile
      image-name: apae-geral-backend
      platforms: '["linux/amd64"]'
      scan-severity: HIGH,CRITICAL
```

> [!IMPORTANT]
> A referência adotada para os callers é `IFPBEsp/APAE-INFRA/.github/workflows/docker-build-publish-image.yml@main`. A verificação Cosign exige exatamente a identidade `@refs/heads/main`. Não use `@dev`, tags mutáveis ou SHAs de branches de feature.

### Uso dos outputs

```yaml
jobs:
  publish-backend:
    uses: IFPBEsp/APAE-INFRA/.github/workflows/docker-build-publish-image.yml@main
    with:
      context: ./apps/api
      dockerfile: ./apps/api/Dockerfile
      image-name: apae-geral-backend

  deploy:
    needs: publish-backend
    runs-on: ubuntu-latest
    steps:
      - name: Use immutable reference
        run: echo "${{ needs.publish-backend.outputs.immutable-reference }}"
```

### Build args adicionais

```yaml
with:
  context: ./apps/api
  dockerfile: ./apps/api/Dockerfile
  image-name: apae-geral-backend
  build-args: |
    BACKEND_URL=http://api.exemplo.com
  target: runtime
```

Os build-args `APP_VERSION` e `VCS_REF` são preenchidos automaticamente pelo reutilizável.

### Multi-platforma

```yaml
with:
  context: .
  dockerfile: ./Dockerfile
  image-name: minha-imagem
  platforms: '["linux/amd64", "linux/arm64"]'
```

Para plataformas diferentes de `linux/amd64`, o workflow configura QEMU automaticamente.

## Fluxo resumido

```text
build-and-scan (por plataforma)
  checkout → verifica main → build → push por digest → Trivy → artifact digest
       ↓
publish
  download digests → manifest candidato → atesta proveniência e SBOM
  → assina com Cosign → verifica assinatura → revalida main → promove tags
  → exporta outputs → publica resumo
```

Detalhes de cada etapa, política de tags e validação operacional: [`docs/docker/pipeline-docker-ghcr.md`](../docker/pipeline-docker-ghcr.md).

## Referências

- [Pipeline de build, scan e publicação](../docker/pipeline-docker-ghcr.md)
- [Assinatura Cosign](../docker/cosign-assinatura-imagens.md)
- [SBOM e proveniência](../docker/sbom-proveniencia-imagens.md)
- [Política de tags de imagens Docker](../boas-praticas/16-politica-tags-imagens-docker.md)
- [Publicação pela main dos produtos](publicacao-main-produtos.md)
