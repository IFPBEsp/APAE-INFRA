# Workflow de validação do Terraform (`terraform-validate.yml`)

> **Arquivo do workflow:** [`.github/workflows/terraform-validate.yml`](../../.github/workflows/terraform-validate.yml)
> **Issue de origem:** [APAE-INFRA #189](https://github.com/IFPBEsp/APAE-INFRA/issues/189)

## Objetivo

Validar automaticamente as alterações de Terraform em Pull Requests, executando formatação, lint, verificação de configuração, descoberta de ambientes, validação e plano (`terraform plan`) sem aplicar mudanças na infraestrutura.

O resultado do plano é publicado em um comentário único e atualizável no Pull Request.

## Gatilhos

O workflow é disparado em todo `pull_request` com destino às branches `dev` e `main`:

```yaml
on:
  pull_request:
    branches:
      - dev
      - main
```

O gatilho **não** usa filtro `paths` de propósito: com o filtro, o workflow nem seria criado nos PRs que não mexem em Terraform e os checks obrigatórios ficariam pendentes, travando o merge. A seleção de caminhos é feita no job `changes`, que compara a base e a head do PR e só executa os demais jobs quando houver alteração em:

- `terraform/**`;
- `.tflint.hcl`;
- `.trivyignore`;
- `.github/workflows/terraform-validate.yml`.

Nos demais PRs, os jobs de validação aparecem como pulados, o que o GitHub conta como sucesso. Se o job `changes` falhar, a validação roda mesmo assim (na dúvida, valida).

## Inputs

Este workflow não possui inputs. Ele não é reutilizável (`workflow_call`) e não expõe `workflow_dispatch`; a configuração é feita pelas variáveis de ambiente fixas no arquivo:

| Variável | Valor | Descrição |
| --- | --- | --- |
| `TF_VERSION` | `1.13.5` | Versão do Terraform utilizada. |
| `TFLINT_VERSION` | `v0.64.0` | Versão do TFLint utilizada. |
| `TF_IN_AUTOMATION` | `true` | Indica execução em automação ao Terraform. |
| `TF_INPUT` | `false` | Impede prompts interativos. |

As versões devem ser atualizadas no próprio workflow, preferencialmente em PR dedicado.

## Secrets

| Secret | Onde é usado | Descrição |
| --- | --- | --- |
| `TF_TOKEN_app_terraform_io` | Job `validate-plan` (etapas `Terraform Init for plan` e `Terraform Plan`) | Token do Terraform Cloud/Enterprise usado para inicializar o backend e executar o plano. |

Os demais jobs (`fmt`, `tflint`, `trivy`, `discover`) não utilizam secrets. O token `github.token` é usado apenas para baixar os plugins do TFLint, evitando o limite de requisições da API do GitHub.

## Permissões

Permissões declaradas no nível do workflow:

```yaml
permissions:
  contents: read
```

O job `comment` amplia apenas o necessário para publicar o resultado no PR:

```yaml
permissions:
  contents: read
  pull-requests: write
```

Actions externas são referenciadas por SHA completo e o checkout usa `persist-credentials: false`.

Ambiente protegido: o job `validate-plan` usa o environment `terraform-plan`. Required reviewers, prevenção de self-review e bypass de admin são configurados em *Settings > Environments > terraform-plan*, fora do YAML.

## Exemplo de uso

Abra um Pull Request para `dev` ou `main` alterando arquivos do Terraform, por exemplo:

```text
terraform/environments/homologacao/main.tf
```

Conferir na aba *Checks* do PR a execução dos jobs:

| Job | O que verifica |
| --- | --- |
| Detect Terraform Changes | Identifica se o PR altera arquivos relevantes. |
| Terraform Format | `terraform fmt -check -recursive -diff terraform`. |
| TFLint | `tflint --recursive` com [`.tflint.hcl`](../../.tflint.hcl). |
| Trivy config | Varredura de configuração; somente `HIGH` e `CRITICAL` bloqueiam. |
| Discover Terraform Environments | Lista os root modules em `terraform/environments/`. |
| Terraform `<ambiente>` | `terraform init`, `validate` e `plan` por ambiente, com comentário no PR. |
| Publish Terraform Plan | Publica/atualiza o comentário consolidado no PR. |

Em PRs sem alterações de Terraform, os jobs de validação aparecem como pulados e os checks obrigatórios passam, sem travar o merge.

O plano truncado em 18000 bytes é sinalizado no próprio comentário; a saída completa fica nos logs da execução.

## Concorrência

Cada PR possui um grupo de concorrência próprio, cancelando execuções anteriores do mesmo PR:

```yaml
concurrency:
  group: terraform-pr-${{ github.event.pull_request.number }}
  cancel-in-progress: true
```

## Verificação de limites de caminho

O `validate-plan` só roda quando o PR veio do próprio repositório (não de fork), evitando execução de plano com credenciais em código externo:

```yaml
github.event.pull_request.head.repo.full_name == github.repository
```
