# Repositórios de aplicação (issue #161).
#
# Cada bloco reproduz o estado inventariado na API em 2026-12-04, para que o
# primeiro plan mostre apenas imports (imports_produtos.tf). Mudanças de
# política propostas aos responsáveis de cada produto estão em
# docs/terraform/08-repositorios-de-aplicacao.md e entram em PRs separados,
# um produto por vez, depois de aprovadas.
#
# Fora do escopo do Terraform aqui:
# - rulesets (APAE: "Review obrigatório"; Atendimento: "regra dev" e
#   "regra main"), que continuam valendo e são inventariados na documentação;
# - environments criados por integrações (copilot, github-pages, Preview e
#   Production da Vercel), que não são usados pelos workflows;
# - secrets e variáveis dos environments, que não devem ir para o state.
#
# Environments sem revisores usam prevent_self_review = false, valor que a API
# devolve nesse caso; true geraria diferença permanente no plan.

# IFPBEsp/APAE (Geral)
module "apae_geral" {
  source                = "../../modules/github-repo-config"
  repository_name       = "APAE"
  manage_default_labels = false
  custom_labels         = local.labels_apae_geral

  protected_branches = ["dev", "main"]

  # "CI Back-end" roda em todo PR para dev e main, sem filtro de caminhos, por
  # isso pode ser obrigatório. "CI Front-end" filtra apps/apae/** e ficaria
  # pendente nos PRs que não mexem no front; não entra como obrigatório.
  branch_status_checks = {
    dev  = { strict = false, contexts = ["Build do projeto back-end"] }
    main = { strict = false, contexts = ["Build do projeto back-end"] }
  }

  # A revisão de PR é exigida pelo ruleset "Review obrigatório" (default
  # branch, dev e releases/**). A proteção clássica não tem o bloco de revisão.
  branch_protection_settings = {
    dev  = { enforce_admins = true, require_pull_request_reviews = false }
    main = { enforce_admins = true, require_pull_request_reviews = false }
  }

  environments = ["gitops-dispatch"]
  environment_protection = {
    gitops-dispatch = {
      reviewer_users      = []
      prevent_self_review = false
      can_admins_bypass   = true
      deployment_branches = ["main"]
    }
  }
}

# IFPBEsp/APAE-atendimento
module "apae_atendimento" {
  source                = "../../modules/github-repo-config"
  repository_name       = "APAE-atendimento"
  manage_default_labels = false
  custom_labels         = local.labels_apae_atendimento

  protected_branches = ["dev", "main"]

  # Nenhum check obrigatório hoje. "CI Pipeline" (Frontend Check e Backend
  # Check) roda em todo PR para dev, sem filtro de caminhos: é a proposta de
  # checks obrigatórios para dev, pendente de validação com o time.
  branch_protection_settings = {
    dev = {
      enforce_admins                  = true
      required_approving_review_count = 1
      dismiss_stale_reviews           = true
      require_conversation_resolution = true
    }
    main = {
      enforce_admins                  = true
      required_approving_review_count = 1
      dismiss_stale_reviews           = true
      require_conversation_resolution = true
    }
  }

  environments = ["gitops-dispatch"]
  environment_protection = {
    gitops-dispatch = {
      reviewer_users      = []
      prevent_self_review = false
      can_admins_bypass   = true
      deployment_branches = ["main"]
    }
  }
}

# IFPBEsp/APAE-gestao-escolar
module "apae_gestao_escolar" {
  source                = "../../modules/github-repo-config"
  repository_name       = "APAE-gestao-escolar"
  manage_default_labels = false
  custom_labels         = local.labels_apae_gestao_escolar

  protected_branches = ["dev", "main"]

  # Não há workflow de CI que rode em todo PR (só SCA, Semgrep e Hadolint,
  # todos com filtro de caminhos), então nenhum check pode ser obrigatório
  # sem deixar PRs pendentes.
  branch_protection_settings = {
    dev = {
      enforce_admins                  = false
      required_approving_review_count = 1
      dismiss_stale_reviews           = false
    }
    main = {
      enforce_admins                  = false
      required_approving_review_count = 1
      dismiss_stale_reviews           = false
    }
  }

  # O caller de publicação (branch 106 do produto) usa este nome. Os demais
  # produtos e a documentação usam gitops-dispatch; renomear exige alterar o
  # workflow e recadastrar o secret, por isso fica como proposta.
  environments = ["apae-gitops-dispatcher"]
  environment_protection = {
    apae-gitops-dispatcher = {
      reviewer_users      = []
      prevent_self_review = false
      can_admins_bypass   = true
      deployment_branches = ["main"]
    }
  }
}

# IFPBEsp/apae-site-comemorativo
module "apae_site_comemorativo" {
  source                = "../../modules/github-repo-config"
  repository_name       = "apae-site-comemorativo"
  manage_default_labels = false
  custom_labels         = local.labels_apae_site_comemorativo

  # A main não tem proteção clássica nem ruleset. Proteger a branch muda o
  # fluxo do time, então fica como proposta até a validação com o produto.
  protected_branches = []

  environments = ["gitops-dispatch"]
  environment_protection = {
    gitops-dispatch = {
      reviewer_users      = []
      prevent_self_review = false
      can_admins_bypass   = true
      deployment_branches = ["main"]
    }
  }
}
