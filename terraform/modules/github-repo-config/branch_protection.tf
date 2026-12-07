# Proteção de branches (main e dev).
# O endereço do resource permanece github_branch_protection.protection para
# não quebrar o import já existente em terraform/environments/github/imports.tf.
resource "github_branch_protection" "protection" {
  for_each      = toset(var.protected_branches)
  repository_id = data.github_repository.repo.node_id
  pattern       = each.key

  enforce_admins = var.branch_enforce_admins

  required_pull_request_reviews {
    dismiss_stale_reviews           = true
    required_approving_review_count = var.required_approving_review_count
    require_code_owner_reviews      = false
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
