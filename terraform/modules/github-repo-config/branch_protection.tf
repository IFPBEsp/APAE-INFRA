# Proteção de branches (main e dev).
# O endereço do resource permanece github_branch_protection.protection para
# não quebrar o import já existente em terraform/environments/github/imports.tf.
locals {
  # Padrões do módulo completados pelos ajustes de var.branch_protection_settings
  # (issue #161). coalesce ignora null, então false explícito é preservado.
  branch_protection = {
    for branch in var.protected_branches : branch => {
      enforce_admins                  = coalesce(try(var.branch_protection_settings[branch].enforce_admins, null), var.branch_enforce_admins)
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

  # Omitido quando a revisão é exigida por um ruleset (ex.: APAE).
  dynamic "required_pull_request_reviews" {
    for_each = local.branch_protection[each.key].require_pull_request_reviews ? [local.branch_protection[each.key]] : []
    content {
      dismiss_stale_reviews           = required_pull_request_reviews.value.dismiss_stale_reviews
      required_approving_review_count = required_pull_request_reviews.value.required_approving_review_count
      require_code_owner_reviews      = false
      require_last_push_approval      = required_pull_request_reviews.value.require_last_push_approval
    }
  }

  # Só declara required_status_checks para branches presentes em
  # var.branch_status_checks. Contexts devem ser o nome exato do check no PR
  # (ex.: "Commitlint / Validate commits and PR title"), nunca o nome do workflow.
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
