# Repositório de Infraestrutura
# Regras de environments e checks refletem o inventário da API (issue #160).
# Alterações devem preservar proteções existentes; ver docs/evidencias e o
# inventário coletado antes do apply.
module "apae_infra" {
  source          = "../../modules/github-repo-config"
  repository_name = "APAE-INFRA"

  # main ainda não tinha proteção no GitHub; será criada neste apply.
  # dev já existe e é importada em imports.tf.
  protected_branches = ["main", "dev"]

  # Contexts = nome exato do check no PR (não o nome do workflow).
  # main sem required_status_checks até o time definir os checks da branch.
  # dev preserva o Commitlint obrigatório (critério da issue #160).
  branch_status_checks = {
    dev = {
      strict   = false
      contexts = ["Commitlint / Validate commits and PR title"]
    }
  }

  environments = [
    "terraform-plan",
    "terraform-apply",
    "release-approval",
    "production-promotion",
    "gitops-image-updater",
    # Ambiente do ansible-apply (#110): ainda não existe no GitHub;
    # será criado neste apply com as regras abaixo.
    "production",
  ]

  environment_protection = {
    # Inventário API 2026-12-03: reviewers henriquetomazzz+LuizArtur29,
    # prevent_self_review=false, can_admins_bypass=false, sem branch policy.
    terraform-plan = {
      reviewer_users      = ["henriquetomazzz", "LuizArtur29"]
      prevent_self_review = false
      can_admins_bypass   = false
      deployment_branches = []
    }

    # Inventário: reviewer henriquetomazzz, self-review bloqueado,
    # bypass desligado, deploy só da main.
    terraform-apply = {
      reviewer_users      = ["henriquetomazzz"]
      prevent_self_review = true
      can_admins_bypass   = false
      deployment_branches = ["main"]
    }

    # Inventário: reviewer henriquetomazzz, self-review bloqueado,
    # bypass LIGADO, deploy só da dev.
    release-approval = {
      reviewer_users      = ["henriquetomazzz"]
      prevent_self_review = true
      can_admins_bypass   = true
      deployment_branches = ["dev"]
    }

    # Inventário: reviewer henriquetomazzz, self-review bloqueado,
    # bypass LIGADO, deploy só da dev.
    production-promotion = {
      reviewer_users      = ["henriquetomazzz"]
      prevent_self_review = true
      can_admins_bypass   = true
      deployment_branches = ["dev"]
    }

    # Inventário: sem required reviewers; can_admins_bypass=true;
    # deploy só da dev (branch policy existe na API).
    gitops-image-updater = {
      reviewer_users      = []
      can_admins_bypass   = true
      deployment_branches = ["dev"]
    }

    # ansible-apply.yml (#110): somente main, com aprovação de outra
    # pessoa e sem bypass de admin. Secrets ficam fora do state.
    production = {
      reviewer_users      = ["henriquetomazzz", "LuizArtur29"]
      prevent_self_review = true
      can_admins_bypass   = false
      deployment_branches = ["main"]
    }
  }
}

# No futuro, basta descomentar para padronizar os demais repositórios da APAE:
# module "apae_backend" {
#   source          = "../../modules/github-repo-config"
#   repository_name = "APAE-BACKEND"
# }

# module "apae_frontend" {
#   source          = "../../modules/github-repo-config"
#   repository_name = "APAE-FRONTEND"
# }
