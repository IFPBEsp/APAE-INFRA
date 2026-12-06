# Imports declarativos (Terraform >= 1.5) dos recursos já existentes no GitHub.
# Endereços usam module.apae_infra (nome do módulo em main.tf).
# IDs: labels/branch protection = "REPO:nome"; environments = "REPO:nome";
# deployment policies = "REPO:environment:policy_id", com o ID numérico da
# API (formato exigido pelo provider integrations/github 6.13.0).

# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------
import {
  to = module.apae_infra.github_issue_label.labels["1"]
  id = "APAE-INFRA:1"
}

import {
  to = module.apae_infra.github_issue_label.labels["2"]
  id = "APAE-INFRA:2"
}

import {
  to = module.apae_infra.github_issue_label.labels["3"]
  id = "APAE-INFRA:3"
}

import {
  to = module.apae_infra.github_issue_label.labels["5"]
  id = "APAE-INFRA:5"
}

import {
  to = module.apae_infra.github_issue_label.labels["8"]
  id = "APAE-INFRA:8"
}

import {
  to = module.apae_infra.github_issue_label.labels["13"]
  id = "APAE-INFRA:13"
}

import {
  to = module.apae_infra.github_issue_label.labels["feature"]
  id = "APAE-INFRA:feature"
}

import {
  to = module.apae_infra.github_issue_label.labels["bug"]
  id = "APAE-INFRA:bug"
}

import {
  to = module.apae_infra.github_issue_label.labels["infra"]
  id = "APAE-INFRA:infra"
}

import {
  to = module.apae_infra.github_issue_label.labels["terraform"]
  id = "APAE-INFRA:terraform"
}

import {
  to = module.apae_infra.github_issue_label.labels["ci"]
  id = "APAE-INFRA:ci"
}

# ---------------------------------------------------------------------------
# Branch protection
# ---------------------------------------------------------------------------
# dev: já existente (Commitlint obrigatório). main NÃO é importada —
# ainda não existe no GitHub e será criada no apply.
import {
  to = module.apae_infra.github_branch_protection.protection["dev"]
  id = "APAE-INFRA:dev"
}

# ---------------------------------------------------------------------------
# Environments (existentes na API — não apagar configurações manuais)
# ---------------------------------------------------------------------------
import {
  to = module.apae_infra.github_repository_environment.environments["terraform-plan"]
  id = "APAE-INFRA:terraform-plan"
}

import {
  to = module.apae_infra.github_repository_environment.environments["terraform-apply"]
  id = "APAE-INFRA:terraform-apply"
}

import {
  to = module.apae_infra.github_repository_environment.environments["release-approval"]
  id = "APAE-INFRA:release-approval"
}

import {
  to = module.apae_infra.github_repository_environment.environments["production-promotion"]
  id = "APAE-INFRA:production-promotion"
}

import {
  to = module.apae_infra.github_repository_environment.environments["gitops-image-updater"]
  id = "APAE-INFRA:gitops-image-updater"
}

# production (ansible-apply #110) ainda não existe no GitHub:
# não há import; o apply a cria com as regras de main.tf.

# ---------------------------------------------------------------------------
# Deployment branch policies (custom branch policies)
# ---------------------------------------------------------------------------
# Formato do import (provider 6.13.0): REPO:environment:policy_id.
# IDs numéricos coletados da API em 2026-12-06:
#   gh api repos/IFPBEsp/APAE-INFRA/environments/<env>/deployment-branch-policies
import {
  to = module.apae_infra.github_repository_environment_deployment_policy.branches["terraform-apply:main"]
  id = "APAE-INFRA:terraform-apply:68873425"
}

import {
  to = module.apae_infra.github_repository_environment_deployment_policy.branches["release-approval:dev"]
  id = "APAE-INFRA:release-approval:65434903"
}

import {
  to = module.apae_infra.github_repository_environment_deployment_policy.branches["production-promotion:dev"]
  id = "APAE-INFRA:production-promotion:65435158"
}

import {
  to = module.apae_infra.github_repository_environment_deployment_policy.branches["gitops-image-updater:dev"]
  id = "APAE-INFRA:gitops-image-updater:65294328"
}
