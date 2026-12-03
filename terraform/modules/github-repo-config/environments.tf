# Environments usados pelas pipelines do APAE-INFRA.
# Proteções (reviewers, prevent_self_review, can_admins_bypass e
# deployment_branches) são declaradas via var.environment_protection e
# refletem o inventário da API — não removem regras já existentes.
locals {
  # Environments sem entrada em environment_protection permanecem sem regras.
  environment_protection = {
    for name in var.environments : name => var.environment_protection[name]
    if contains(keys(var.environment_protection), name)
  }

  environment_reviewer_logins = toset(flatten([
    for settings in values(local.environment_protection) : settings.reviewer_users
  ]))

  # flatten + map evita merge() com lista vazia (erro do Terraform).
  environment_deployment_branches = {
    for item in flatten([
      for name, settings in local.environment_protection : [
        for pattern in settings.deployment_branches : {
          key         = "${name}:${pattern}"
          environment = name
          pattern     = pattern
        }
      ]
      ]) : item.key => {
      environment = item.environment
      pattern     = item.pattern
    }
  }
}

# Os revisores são informados por login; a API de environments exige o ID numérico.
data "github_user" "environment_reviewers" {
  for_each = local.environment_reviewer_logins
  username = each.key
}

resource "github_repository_environment" "environments" {
  for_each    = toset(var.environments)
  repository  = data.github_repository.repo.name
  environment = each.key

  prevent_self_review = try(local.environment_protection[each.key].prevent_self_review, null)
  can_admins_bypass   = try(local.environment_protection[each.key].can_admins_bypass, null)

  # Só declara reviewers quando há ao menos 1 login (evita limpar regras
  # manuais de environments sem required reviewers, ex.: gitops-image-updater).
  dynamic "reviewers" {
    for_each = try(length(local.environment_protection[each.key].reviewer_users), 0) > 0 ? [local.environment_protection[each.key]] : []
    content {
      users = [for login in reviewers.value.reviewer_users : data.github_user.environment_reviewers[login].id]
    }
  }

  # Deploy apenas das branches listadas (custom branch policies).
  # Ambientes sem deployment_branches (ex.: terraform-plan) não recebem o
  # bloco — preserva deployment_branch_policy = null na API.
  dynamic "deployment_branch_policy" {
    for_each = length(try(local.environment_protection[each.key].deployment_branches, [])) > 0 ? [1] : []
    content {
      protected_branches     = false
      custom_branch_policies = true
    }
  }
}

resource "github_repository_environment_deployment_policy" "branches" {
  for_each       = local.environment_deployment_branches
  repository     = data.github_repository.repo.name
  environment    = github_repository_environment.environments[each.value.environment].environment
  branch_pattern = each.value.pattern
}
