# Cenários dos repositórios de aplicação (issue #161).
mock_provider "github" {
  mock_data "github_repository" {
    defaults = { name = "APAE", node_id = "R_y" }
  }
}

run "padrao_do_apae_infra_inalterado" {
  command = plan
  variables {
    repository_name = "APAE-INFRA"
  }
  assert {
    condition     = contains(keys(github_issue_label.labels), "terraform")
    error_message = "catálogo padrão de labels"
  }
  assert {
    condition = alltrue([
      for b in ["main", "dev"] :
      github_branch_protection.protection[b].enforce_admins == true &&
      github_branch_protection.protection[b].require_conversation_resolution == false &&
      github_branch_protection.protection[b].required_pull_request_reviews[0].dismiss_stale_reviews == true &&
      github_branch_protection.protection[b].required_pull_request_reviews[0].required_approving_review_count == 1 &&
      github_branch_protection.protection[b].required_pull_request_reviews[0].require_last_push_approval == false
    ])
    error_message = "padrões de proteção"
  }
}

run "labels_do_produto_sem_catalogo_padrao" {
  command = plan
  variables {
    repository_name       = "APAE"
    manage_default_labels = false
    custom_labels = {
      "1"    = { color = "000000", description = "Complexidade 1" }
      "Alta" = { color = "8a325c" }
    }
  }
  assert {
    condition     = toset(keys(github_issue_label.labels)) == toset(["1", "Alta"])
    error_message = "somente as labels informadas"
  }
  assert {
    condition     = github_issue_label.labels["Alta"].description == ""
    error_message = "descrição vazia por padrão"
  }
}

run "protecao_por_branch" {
  command = plan
  variables {
    repository_name    = "APAE"
    protected_branches = ["dev", "main"]
    branch_protection_settings = {
      dev  = { enforce_admins = true, require_pull_request_reviews = false }
      main = { enforce_admins = false, dismiss_stale_reviews = false, require_conversation_resolution = true }
    }
  }
  assert {
    condition     = length(github_branch_protection.protection["dev"].required_pull_request_reviews) == 0
    error_message = "revisão delegada ao ruleset"
  }
  assert {
    condition     = github_branch_protection.protection["main"].enforce_admins == false
    error_message = "enforce_admins false explícito"
  }
  assert {
    condition     = github_branch_protection.protection["main"].required_pull_request_reviews[0].dismiss_stale_reviews == false
    error_message = "dismiss_stale_reviews false explícito"
  }
  assert {
    condition     = github_branch_protection.protection["main"].require_conversation_resolution == true
    error_message = "resolução de discussões"
  }
}

run "sem_branches_protegidas" {
  command = plan
  variables {
    repository_name    = "apae-site-comemorativo"
    protected_branches = []
    environments       = ["gitops-dispatch"]
  }
  assert {
    condition     = length(github_branch_protection.protection) == 0
    error_message = "nenhuma proteção"
  }
}

run "environment_so_com_branch_policy" {
  command = plan
  variables {
    repository_name = "APAE"
    environments    = ["gitops-dispatch"]
    environment_protection = {
      gitops-dispatch = {
        reviewer_users      = []
        prevent_self_review = false
        can_admins_bypass   = true
        deployment_branches = ["main"]
      }
    }
  }
  assert {
    condition     = length(github_repository_environment.environments["gitops-dispatch"].reviewers) == 0
    error_message = "sem regra de revisores"
  }
  assert {
    condition     = github_repository_environment.environments["gitops-dispatch"].can_admins_bypass == true
    error_message = "bypass preservado"
  }
  assert {
    condition     = keys(github_repository_environment_deployment_policy.branches) == ["gitops-dispatch:main"]
    error_message = "policy da main"
  }
}

# Mesmo formato do gitops-image-updater do APAE-INFRA (#160): sem revisores e
# sem prevent_self_review.
run "aceita_sem_revisores_e_sem_prevent_self_review" {
  command = plan
  variables {
    repository_name = "APAE-INFRA"
    environments    = ["gitops-image-updater"]
    environment_protection = {
      gitops-image-updater = {
        reviewer_users      = []
        can_admins_bypass   = true
        deployment_branches = ["dev"]
      }
    }
  }
  assert {
    condition     = github_repository_environment.environments["gitops-image-updater"].prevent_self_review == null
    error_message = "prevent_self_review omitido"
  }
  assert {
    condition     = length(github_repository_environment.environments["gitops-image-updater"].reviewers) == 0
    error_message = "sem regra de revisores"
  }
}

run "rejeita_self_review_sem_revisores" {
  command = plan
  variables {
    repository_name = "APAE"
    environments    = ["gitops-dispatch"]
    environment_protection = {
      gitops-dispatch = { prevent_self_review = true, deployment_branches = ["main"] }
    }
  }
  expect_failures = [var.environment_protection]
}

run "rejeita_ajuste_de_branch_nao_protegida" {
  command = plan
  variables {
    repository_name            = "APAE"
    protected_branches         = ["dev"]
    branch_protection_settings = { main = { enforce_admins = false } }
  }
  expect_failures = [var.branch_protection_settings]
}
