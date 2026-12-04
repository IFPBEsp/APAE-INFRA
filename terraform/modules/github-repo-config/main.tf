terraform {
  required_version = ">= 1.5.0"

  required_providers {
    github = {
      source  = "integrations/github"
      version = "~> 6.0"
    }
  }
}

data "github_repository" "repo" {
  name = var.repository_name
}

locals {
  default_labels = {
    "1"  = { color = "1b9e4b", description = "Fibonacci: trivial, mudança pontual sem investigação" }
    "2"  = { color = "55b95c", description = "Fibonacci: pequeno, escopo claro e baixo risco" }
    "3"  = { color = "9ecb5d", description = "Fibonacci: moderado, mais de uma etapa sem incerteza" }
    "5"  = { color = "d9cb5a", description = "Fibonacci: considerável, múltiplas etapas ou dependência externa" }
    "8"  = { color = "e8a33d", description = "Fibonacci: grande, escopo amplo ou parcialmente indefinido" }
    "13" = { color = "e2683d", description = "Fibonacci: muito grande, alta incerteza, candidata a divisão" }

    "feature"   = { color = "61f378", description = "Nova capacidade ou funcionalidade para infraestrutura ou plataforma." }
    "bug"       = { color = "d73a4a", description = "Correção de comportamento incorreto ou inesperado." }
    "infra"     = { color = "bfd4f2", description = "Tarefas relacionadas à infraestrutura" }
    "terraform" = { color = "862078", description = "Infraestrutura como código, módulos e configurações Terraform." }
    "ci"        = { color = "5c90b2", description = "Pipelines de build, testes e integração contínua." }
    "docs"      = { color = "0075CA", description = "Melhorias ou adições à documentação" }
    "blocked"   = { color = "000000", description = "Impedido por dependência externa" }
  }

  all_labels = merge(var.manage_default_labels ? local.default_labels : {}, var.custom_labels)
}

resource "github_issue_label" "labels" {
  for_each    = local.all_labels
  repository  = data.github_repository.repo.name
  name        = each.key
  color       = each.value.color
  description = each.value.description
}

locals {
  # Padrões do módulo (política do APAE-INFRA) completados pelos ajustes por branch.
  # coalesce ignora null, então false informado explicitamente é preservado.
  branch_protection = {
    for branch in var.protected_branches : branch => {
      enforce_admins                  = coalesce(try(var.branch_protection_settings[branch].enforce_admins, null), true)
      require_pull_request_reviews    = coalesce(try(var.branch_protection_settings[branch].require_pull_request_reviews, null), true)
      required_approving_review_count = coalesce(try(var.branch_protection_settings[branch].required_approving_review_count, null), var.required_approving_review_count)
      dismiss_stale_reviews           = coalesce(try(var.branch_protection_settings[branch].dismiss_stale_reviews, null), true)
      require_last_push_approval      = coalesce(try(var.branch_protection_settings[branch].require_last_push_approval, null), false)
      require_conversation_resolution = coalesce(try(var.branch_protection_settings[branch].require_conversation_resolution, null), false)
    }
  }
}

resource "github_branch_protection" "protection" {
  for_each      = toset(var.protected_branches)
  repository_id = data.github_repository.repo.node_id
  pattern       = each.key

  enforce_admins                  = local.branch_protection[each.key].enforce_admins
  require_conversation_resolution = local.branch_protection[each.key].require_conversation_resolution

  dynamic "required_pull_request_reviews" {
    for_each = local.branch_protection[each.key].require_pull_request_reviews ? [local.branch_protection[each.key]] : []
    content {
      dismiss_stale_reviews           = required_pull_request_reviews.value.dismiss_stale_reviews
      required_approving_review_count = required_pull_request_reviews.value.required_approving_review_count
      require_code_owner_reviews      = false
      require_last_push_approval      = required_pull_request_reviews.value.require_last_push_approval
    }
  }

  dynamic "required_status_checks" {
    for_each = contains(keys(var.branch_status_checks), each.key) ? [var.branch_status_checks[each.key]] : []
    content {
      strict   = required_status_checks.value.strict
      contexts = required_status_checks.value.contexts
    }
  }

  allows_deletions    = false
  allows_force_pushes = false
}

locals {
  # Environments sem entrada em environment_protection permanecem sem regras.
  environment_protection = {
    for name in var.environments : name => var.environment_protection[name]
    if contains(keys(var.environment_protection), name)
  }

  environment_reviewer_logins = toset(flatten([
    for settings in values(local.environment_protection) : settings.reviewer_users
  ]))

  # flatten evita o merge() de lista vazia, que falha quando nenhum
  # environment restringe branches.
  environment_deployment_branches = {
    for item in flatten([
      for name, settings in local.environment_protection : [
        for pattern in settings.deployment_branches : {
          key         = "${name}:${pattern}"
          environment = name
          pattern     = pattern
        }
      ]
    ]) : item.key => { environment = item.environment, pattern = item.pattern }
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

  # Sem revisores, o bloco é omitido para não criar uma regra vazia.
  dynamic "reviewers" {
    for_each = length(try(local.environment_protection[each.key].reviewer_users, [])) > 0 ? [local.environment_protection[each.key]] : []
    content {
      users = [for login in reviewers.value.reviewer_users : data.github_user.environment_reviewers[login].id]
    }
  }

  # Deploy apenas das branches listadas (custom branch policies).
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