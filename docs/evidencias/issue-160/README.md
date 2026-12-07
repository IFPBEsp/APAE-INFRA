# Evidências — Issue #160

Checks obrigatórios e proteções de environments via Terraform no APAE-INFRA.

## 1. Inventário antes do apply

Arquivo: [`inventario-antes.txt`](inventario-antes.txt)

Coletado via API do GitHub em 2026-12-03, antes de qualquer `terraform apply`.

| Item | Estado observado |
| --- | --- |
| Branch `dev` | Protegida (clássica); check `Commitlint / Validate commits and PR title` (`strict=false`); `enforce_admins=false`; **sem** `required_pull_request_reviews` na API; ruleset `Protect dev` ativo (ver 1.1) |
| Branch `main` | **Sem** proteção clássica (HTTP 404); ruleset `Protect main` ativo exigindo `TFLint` e `Trivy config` (ver 1.1) |
| `terraform-plan` | Reviewers `henriquetomazzz` + `LuizArtur29`; `prevent_self_review=false`; `can_admins_bypass=false`; **sem** deployment branch policy |
| `terraform-apply` | Reviewer `henriquetomazzz`; self-review impedido; bypass off; policy → `main` |
| `release-approval` | Reviewer `henriquetomazzz`; self-review impedido; **bypass on**; policy → `dev` |
| `production-promotion` | Reviewer `henriquetomazzz`; self-review impedido; **bypass on**; policy → `dev` |
| `gitops-image-updater` | Sem reviewers; **bypass on**; policy → `dev` |
| `production` | **Não existe** no GitHub (será criada no apply para o ansible-apply #110) |

Secrets dos environments permanecem **fora** do state (não importados).

### 1.1 Rulesets ativos (regras efetivas fora do Terraform)

Coletado via `gh api repos/IFPBEsp/APAE-INFRA/rulesets` em 2026-12-06. A
proteção clássica (`/branches/<ref>/protection`) e os rulesets são caminhos
distintos e **somam**: o GitHub aplica a regra mais estrita entre os dois.
Por isso a `main` continua bloqueada para force push/exclusão e exige
`TFLint`/`Trivy config` mesmo sem proteção clássica.

| Ruleset | ID | Ref alvo | Enforcement | Regras efetivas |
| --- | --- | --- | --- | --- |
| `Protect main` | 21353415 | `refs/heads/main` | `active` | `deletion`; `non_fast_forward` (sem force push); `pull_request` (1 aprovação, dismiss stale reviews, resolução de threads obrigatória, aprovação extra para mudanças não atribuídas, merge/squash/rebase); `required_status_checks` → `TFLint`, `Trivy config` |
| `Protect dev` | 21352821 | `refs/heads/dev` | `active` | Mesmas regras de `pull_request`/`deletion`/`non_fast_forward`; `required_status_checks` → `TFLint`, `Trivy config`, `Commitlint / Validate commits and PR title`, `call-gitleaks / gitleaks` |

`strict_required_status_checks_policy=false` e `do_not_enforce_on_create=false`
em ambos. Contexts = nome exato do check no PR (`integration_id` 15368).

#### Alinhamento com o código deste PR

| Camada | O que declara hoje | Situação |
| --- | --- | --- |
| Proteção clássica (Terraform, `github_branch_protection`) | `dev` com check `Commitlint / Validate commits and PR title`; `main` criada **sem** `required_status_checks` até o time definir os contexts | Gerenciada por este PR |
| Rulesets (Settings → Rules → Rulesets) | Checks `TFLint`/`Trivy config` em `main`; `TFLint`/`Trivy config`/`Commitlint`/`Gitleaks` em `dev` + regras de PR | **Fora** do Terraform; gerenciados manualmente na UI |

Os checks vistos hoje em PRs de `dev` e `main` vêm dos rulesets, não da
proteção clássica declarada no `branch_status_checks` do caller. Este PR não
altera nem reduz nenhuma regra de ruleset.

**Pendência futura mapeada na issue #160:** migrar os rulesets `Protect main`
e `Protect dev` para o Terraform (recurso `github_repository_ruleset`),
preservando os mesmos contexts e regras, e depois decidir com o time se a
proteção clássica permanece complementar ou é consolidada. Até lá, alterações
de regra efetiva continuam sendo feitas em **Settings → Rules → Rulesets** e
registradas na issue.

## 2. Validação local (sem HCP)

O `terraform init` com backend HCP falha sem permissão na organização
`ifpb-esp-apae`. O **plan** deste ambiente roda na **pipeline** do GitHub
Actions (job `validate-plan`, environment `terraform-plan`, secret
`TF_TOKEN_app_terraform_io`); o **apply** é manual — fluxo completo na
seção 5.

Executado localmente com `terraform init -backend=false`:

```text
terraform validate  → Success
terraform test      → 4 passed, 0 failed
  - inventario_preservado
  - branch_status_checks_dev_commitlint
  - rejeita_environment_desconhecido
  - rejeita_mais_de_seis_revisores
```

## 3. Plan na pipeline (pós-push deste PR)

Printar/salvar do comentário do workflow `Terraform PR Validation` no PR:

1. **Init (validate)**, **Validate**, **Init (plan)** e **Plan** = `success`.
2. Bloco `terraform plan` completo (ou log do job `Terraform github`).
3. Critérios de revisão do plan:
   - **0** em `Plan: … to destroy` / `will be destroyed`.
   - `import` dos 5 environments + 4 deployment policies + branch protection `dev`.
   - `+ create` de branch protection `main` e do environment `production` (ainda inexistentes).
   - Qualquer `- update` **reduzindo** proteção (reviewers, bypass, check do Commitlint) → **não aprovar**.
   - Updates esperados de *reforço* (ex.: `enforce_admins` false→true, inclusão de
     `required_pull_request_reviews` que a API mostrava ausente) → revisar com o time.

Salvar o plan como:

```text
docs/evidencias/issue-160/plan-pr-<numero-do-pr>.txt
```

ou anexar o comentário do bot no corpo do PR.

## 4. Checks obrigatórios vs. gatilhos (sem pendência eterna)

| Check (contexto exato) | Workflow | Comportamento em PR sem mudança relevante |
| --- | --- | --- |
| `Commitlint / Validate commits and PR title` | `commitlint.yml` | Sempre roda em PR (sem `paths`); bot: job skipped |
| Demais checks de `dev` (se adicionados depois) | — | Só adicionar contexto se o workflow **sempre** reportar resultado em todo PR |

Regra: **não** usar `paths`/`paths-ignore` no `on.pull_request` de um workflow
cujo job seja `required_status_checks`; filtrar no job `changes` e pular os
demais (padrão já usado em `terraform-validate.yml`).

`main` fica **sem** `required_status_checks` na proteção clássica neste PR até
o time definir os contexts (critério em aberto da issue). Os checks `TFLint` e
`Trivy config` continuam obrigatórios nela pelo ruleset `Protect main`
(seção 1.1), que este PR não altera.

## 5. Apply pós-merge + plan limpo

### 5.1 Como o plan deste workspace é disparado e aprovado

1. PR para `dev` alterando `terraform/**` → workflow **Terraform PR Validation**
   (`.github/workflows/terraform-validate.yml`), sem filtro `paths` no gatilho
   (job `changes` decide).
2. Job `Terraform github` (matriz por environment, aqui `github`) usa o
   environment GitHub **`terraform-plan`**: fica em *Review deployments* até
   `henriquetomazzz` ou `LuizArtur29` aprovar (`prevent_self_review=false`,
   `can_admins_bypass=false`, sem branch policy — ver inventário 1).
3. Com a aprovação, o job roda `terraform init`/`terraform plan` com
   `TF_TOKEN_app_terraform_io` contra o workspace HCP **`apae-infra-github`**
   (working directory `terraform/environments/github`).
4. O resultado vai para o comentário do bot no PR (critérios de revisão na
   seção 3). Este job **não executa apply**.

### 5.2 Como o apply é disparado, qual ref é usada e quem aprova

Não existe workflow de apply para este workspace: `.github/workflows/terraform-apply.yml`
(começa em `main`, com `paths: terraform/**`) aponta para
`terraform/environments/dev` e usa os environments `terraform-apply-plan` e
`terraform-apply`. Portanto o apply de `terraform/environments/github` é
**manual**, feito por mantenedor com permissão de escrita na org HCP
`ifpb-esp-apae`:

```bash
git fetch origin dev
git checkout <SHA_DO_MERGE_DO_PR>     # SHA exato do merge do PR na dev
cd terraform/environments/github
terraform login                      # uma vez por máquina (HCP Terraform)
terraform init
terraform plan                       # conferir antes de aplicar
terraform apply
```

Não usar `git checkout dev && git pull`: isso aponta para o topo atual da
`dev` e pode incluir commits posteriores ao merge deste PR, ou seja, uma
configuração diferente da revisada no plan. O `<SHA_DO_MERGE_DO_PR>` é o SHA
do commit de merge do PR na branch `dev` (visível em *Commits* do PR ou em
`git log origin/dev --merges --oneline` após o `git fetch`).

Alternativa equivalente: **Trigger a run** no HCP Terraform no workspace
`apae-infra-github` (mesmo ref/state/lock).

Ao disparar uma nova run **manualmente pela UI** do HCP Terraform, antes de
aplicar confirmar a **versão da configuração** associada ao run (commit SHA /
Configuration Version): ela precisa ser a do `<SHA_DO_MERGE_DO_PR>`. Uma run
disparada sem essa conferência pode herdar uma Configuration Version
desatualizada já associada ao workspace e aplicar configuração antiga. Se a
versão não corresponder, selecionar a Configuration Version correta (ou
recriar o run a partir do SHA do merge) antes de aprovar o apply.

| Pergunta | Resposta |
| --- | --- |
| **Disparo** | Manual (CLI local autenticado no HCP ou *Trigger a run* na UI do HCP); sem pipeline automática para este workspace |
| **Ref/branch** | `dev`, no commit do merge do PR (a mesma configuração revisada no plan). Nunca aplicar de branch de feature ou de PR não mergeado |
| **Quem aprova** | (1) PR aprovado conforme rulesets da seção 1.1 + plan revisado sem remoções (seção 3); (2) execução por mantenedor com acesso de escrita no HCP. Não há gate adicional de environment nesta etapa |
| **`terraform-apply` (environment GitHub)** | **Não** protege este workspace: reviewer `henriquetomazzz`, policy `main`, self-review impedido — ele é consumido apenas pelo job `apply` do workflow `Terraform Apply` de `terraform/environments/dev` |

**Pendência (#160):** criar pipeline de apply para
`terraform/environments/github` com gate de aprovação no environment
`terraform-apply` e `concurrency` por workspace, repetindo o padrão do
workflow de `terraform/environments/dev`.

**Drift:** após o merge, `.github/workflows/terraform-drift.yml` (cron diário
09:00 UTC, environment `terraform-drift`) roda `terraform plan -refresh-only`
para todos os environments, incluindo `github`, e abre issue quando detecta
divergência.

### 5.3 Evidência do plan limpo pós-apply

1. `terraform apply` → salvar o log (HCP: página **Runs** do workspace
   `apae-infra-github`, ou saída do CLI).
2. Na mesma ref (`dev`, HEAD do merge), rodar de novo o plan e confirmar
   **0 mudanças**. Esperado: `No changes. Your infrastructure matches the
   configuration.` (`Plan: 0 to add, 0 to change, 0 to destroy`). Drift de
   recursos **fora** deste escopo deve ser explicado, não ignorado:

   ```bash
   cd terraform/environments/github
   terraform plan -no-color | tee ../../../docs/evidencias/issue-160/plan-limpo-pos-apply.txt
   ```

3. Re-inventariar a API e colar o diff contra o inventário do passo 1:

   ```bash
   {
     echo "## Inventário depois do apply $(date -u +%FT%TZ)"
     gh api repos/IFPBEsp/APAE-INFRA/branches/dev/protection | jq .
     gh api repos/IFPBEsp/APAE-INFRA/branches/main/protection | jq .
     for env in terraform-plan terraform-apply release-approval production-promotion gitops-image-updater production; do
       gh api "repos/IFPBEsp/APAE-INFRA/environments/$env" | jq '{name, can_admins_bypass, deployment_branch_policy, protection_rules}'
       gh api "repos/IFPBEsp/APAE-INFRA/environments/$env/deployment-branch-policies" | jq . || true
     done
   } | tee docs/evidencias/issue-160/inventario-depois.txt
   ```

4. Anexar `plan-limpo-pos-apply.txt` e `inventario-depois.txt` nesta pasta e
   referenciá-los na issue #160 (critério *Apply realizado após revisão,
   seguido de novo plan sem diferenças inesperadas*).

## 6. Testes operacionais (bloqueio e aprovações)

| Cenário | Como testar | Evidência esperada |
| --- | --- | --- |
| Merge bloqueado sem check | PR sem Commitlint verde (ou reverter o título para forçar falha) | Botão merge desabilitado + check vermelho |
| Merge bloqueado sem aprovação de PR | PR sem review | `Required approving review` pendente |
| `terraform-plan` exige review | Disparar job que usa `environment: terraform-plan` | Fica em **Review deployments** antes do job |
| Self-review impedido (quando `prevent_self_review=true`) | Quem iniciou tenta aprovar | Opção de approve do próprio solicitante indisponível |
| Branch policy dos environments | Job em ref diferente da permitida (ex.: `gitops-image-updater` fora de `dev`) | Deployment recusado pelo GitHub |
| Admin bypass | Conforme `can_admins_bypass` de cada environment | Bypass permitido/bloqueado conforme inventário |

Prints: página de checks do PR; tela **Environments → Review deployments**;
log do job recusado por branch policy.

## 7. Critérios da issue → onde está a evidência

| Critério | Evidência |
| --- | --- |
| Checks de `main`/`dev` definidos e no Terraform | `branch_status_checks` em `main.tf` do caller; `main` sem contexts (pendente de decisão do time) |
| Regras efetivas (rulesets) inventariadas e pendência de migração explícita | Seção 1.1 + issue #160 |
| Proteções existentes preservadas (Commitlint `dev`) | Inventário + testes do módulo + plan sem remoção de check |
| Gatilhos compatíveis com checks | Sem `paths` no `on:` de workflows de check; job `changes` documentado |
| Environments inventariados e importados | `inventario-antes.txt` + blocos `import` em `imports.tf` |
| Módulo configura proteções por environment | `environment_protection` + testes `inventario_preservado` |
| Testes de bloqueio e aprovação | Seção 6 (preencher após o apply) |
| Plan sem remoções não aprovadas | Seção 3 (comentar no PR) |
| Apply + plan limpo | Seções 5.2–5.3 |
| Documentação atualizada | READMEs do módulo e de `terraform/environments/github` |

## 8. Responsáveis e manutenção

| Papel | Quem |
| --- | --- |
| Aprovação `terraform-plan` / `terraform-apply` | `henriquetomazzz`, `LuizArtur29` (plan); `henriquetomazzz` (apply do workflow de `terraform/environments/dev`, ver 5.2) |
| Apply de `terraform/environments/github` | Mantenedor com escrita no HCP `ifpb-esp-apae`, após PR aprovado (ver 5.2) |
| Aprovação `release-approval` / `production-promotion` | `henriquetomazzz` |
| Alteração de proteções | PR em `terraform/environments/github` + review do time; nunca alterar só na UI sem refletir no Terraform. Rulesets (seção 1.1) só na UI, com registro na issue #160 até a migração |
| Secrets de environments | Cadastrados na UI; **nunca** no `.tf` nem no state |
