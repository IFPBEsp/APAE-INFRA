# Evidências — Issue #160

Checks obrigatórios e proteções de environments via Terraform no APAE-INFRA.

## 1. Inventário antes do apply

Arquivo: [`inventario-antes.txt`](inventario-antes.txt)

Coletado via API do GitHub em 2026-12-03, antes de qualquer `terraform apply`.

| Item | Estado observado |
| --- | --- |
| Branch `dev` | Protegida; check `Commitlint / Validate commits and PR title` (`strict=false`); `enforce_admins=false`; **sem** `required_pull_request_reviews` na API |
| Branch `main` | **Sem** branch protection (HTTP 404) |
| `terraform-plan` | Reviewers `henriquetomazzz` + `LuizArtur29`; `prevent_self_review=false`; `can_admins_bypass=false`; **sem** deployment branch policy |
| `terraform-apply` | Reviewer `henriquetomazzz`; self-review impedido; bypass off; policy → `main` |
| `release-approval` | Reviewer `henriquetomazzz`; self-review impedido; **bypass on**; policy → `dev` |
| `production-promotion` | Reviewer `henriquetomazzz`; self-review impedido; **bypass on**; policy → `dev` |
| `gitops-image-updater` | Sem reviewers; **bypass on**; policy → `dev` |
| `production` | **Não existe** no GitHub (será criada no apply para o ansible-apply #110) |

Secrets dos environments permanecem **fora** do state (não importados).

## 2. Validação local (sem HCP)

O `terraform init` com backend HCP falha sem permissão na organização
`ifpb-esp-apae`. O plan/apply deste ambiente roda na **pipeline** do GitHub
Actions (job `validate-plan`, environment `terraform-plan`, secret
`TF_TOKEN_app_terraform_io`).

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

`main` fica **sem** `required_status_checks` neste PR até o time definir os
contexts (critério em aberto da issue).

## 5. Apply pós-merge + plan limpo

Após o merge na `dev` (ou apply manual autorizado no HCP pela pipeline/workflow
de apply):

1. `terraform apply` → log.
2. Novo `terraform plan` → **0 to change** (ou apenas drift de recursos fora do escopo).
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
| Proteções existentes preservadas (Commitlint `dev`) | Inventário + testes do módulo + plan sem remoção de check |
| Gatilhos compatíveis com checks | Sem `paths` no `on:` de workflows de check; job `changes` documentado |
| Environments inventariados e importados | `inventario-antes.txt` + blocos `import` em `imports.tf` |
| Módulo configura proteções por environment | `environment_protection` + testes `inventario_preservado` |
| Testes de bloqueio e aprovação | Seção 6 (preencher após o apply) |
| Plan sem remoções não aprovadas | Seção 3 (comentar no PR) |
| Apply + plan limpo | Seção 5 |
| Documentação atualizada | READMEs do módulo e de `terraform/environments/github` |

## 8. Responsáveis e manutenção

| Papel | Quem |
| --- | --- |
| Aprovação `terraform-plan` / `terraform-apply` | `henriquetomazzz`, `LuizArtur29` (plan); `henriquetomazzz` (apply) |
| Aprovação `release-approval` / `production-promotion` | `henriquetomazzz` |
| Alteração de proteções | PR em `terraform/environments/github` + review do time; nunca alterar só na UI sem refletir no Terraform |
| Secrets de environments | Cadastrados na UI; **nunca** no `.tf` nem no state |
