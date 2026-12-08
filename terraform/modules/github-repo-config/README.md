# Módulo Terraform: Configuração de Repositório GitHub (`github-repo-config`)

Módulo reutilizável para padronização e governança de configurações em repositórios da organização `IFPBEsp`.

## Estrutura

| Arquivo | Responsabilidade |
| --- | --- |
| `main.tf` | Provider requirements, data source do repositório e labels |
| `branch_protection.tf` | `github_branch_protection` para `main` e `dev` |
| `environments.tf` | `github_repository_environment` + deployment branch policies |
| `variables.tf` | Entradas (checks por branch, environments e proteções) |
| `outputs.tf` | Saídas para inspeção |

## Recursos Gerenciados

1. **Labels (`github_issue_label`):**
   - Escala de Fibonacci: `1`, `2`, `3`, `5`, `8`, `13`.
   - Categorias padrão: `feature`, `bug`, `infra`, `terraform`, `docs`, `ci`, `blocked`.
   - Permite inclusão de rótulos específicos através da variável `custom_labels` (`description` é opcional).
   - `manage_default_labels = false` desliga o catálogo padrão. Use em repositórios que já têm labels próprias e declare-as em `custom_labels` com os valores atuais.
2. **Branch Protection (`github_branch_protection`):**
   - Aplicado por padrão nas branches `main` e `dev`.
   - Exige revisão de Pull Request com pelo menos 1 aprovação (`dismiss_stale_reviews = true`).
   - `branch_protection_settings` ajusta os padrões por branch: `enforce_admins`, `require_pull_request_reviews` (false quando a revisão vem de um ruleset), `required_approving_review_count`, `dismiss_stale_reviews`, `require_last_push_approval` e `require_conversation_resolution`.
   - Status checks obrigatórios parametrizáveis por branch via `branch_status_checks`.
   - **Os `contexts` devem ser o nome exato do check no PR** (ex.: `Commitlint / Validate commits and PR title`), e não o nome do workflow.
   - Impede force push (`allows_force_pushes = false`) e exclusão de branch (`allows_deletions = false`).
   - `branch_enforce_admins` controla se administradores também seguem as regras (padrão `true`).
3. **Environments (`github_repository_environment`):**
   - Lista configurável via `environments` (padrão: os 5 environments das pipelines do APAE-INFRA + `production` no caller).
   - Proteções por ambiente via `environment_protection`:
     - `reviewer_users`: 0 a 6 logins (vazio = sem required reviewers).
     - `prevent_self_review`, `can_admins_bypass`. Sem revisores, `prevent_self_review` deve ser omitido ou `false`; `true` é rejeitado.
     - `deployment_branches`: cria `deployment_branch_policy` custom + `github_repository_environment_deployment_policy`; **vazio não declara o bloco** (preserva `deployment_branch_policy = null` na API).
   - Secrets e variáveis dos ambientes **não** são gerenciados aqui (fora do state).

## Compatibilidade com import (issue #160)

Os endereços dos resources **não mudaram** em relação ao PR #157:

- `module.apae_infra.github_issue_label.labels["…"]`
- `module.apae_infra.github_branch_protection.protection["dev"]`
- `module.apae_infra.github_repository_environment.environments["…"]`
- `module.apae_infra.github_repository_environment_deployment_policy.branches["env:branch"]`

Os ajustes da issue #161 (`branch_protection_settings`, `manage_default_labels`) também não mudam endereços. Os repositórios de aplicação usam os mesmos endereços em `module.apae_geral`, `module.apae_atendimento`, `module.apae_gestao_escolar` e `module.apae_site_comemorativo`.

## Testes

```bash
cd terraform/modules/github-repo-config
terraform init -backend=false
terraform test
```

Os testes em `tests/` usam provider mockado e não acessam o GitHub.

Para repositórios de aplicação, ver [Configurações do GitHub dos repositórios de aplicação](../../../docs/terraform/08-repositorios-de-aplicacao.md).

## Como Utilizar

```hcl
module "meu_repositorio" {
  source          = "../../modules/github-repo-config"
  repository_name = "NOME-DO-REPOSITORIO"

  branch_status_checks = {
    dev = {
      strict   = false
      contexts = ["Commitlint / Validate commits and PR title"]
    }
  }

  environment_protection = {
    terraform-plan = {
      reviewer_users      = ["login-revisor-1", "login-revisor-2"]
      prevent_self_review = false
      can_admins_bypass   = false
      deployment_branches = []
    }
    production = {
      reviewer_users      = ["login-do-revisor"]
      prevent_self_review = true
      can_admins_bypass   = false
      deployment_branches = ["main"]
    }
  }
}
```

## Checklist antes de alterar proteções

1. Inventariar a API (`gh api …/environments`, `…/branches/<b>/protection`).
2. Nunca reduzir proteção sem aprovação na issue/PR.
3. `terraform plan` sem remoções inesperadas → revisão → `apply` → novo `plan` limpo.
