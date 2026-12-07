mock_provider "github" {
  mock_data "github_repository" {
    defaults = { name = "APAE-INFRA", node_id = "R_x" }
  }
  mock_data "github_user" {
    defaults = { id = "12345" }
  }
}

variables {
  repository_name = "APAE-INFRA"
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
    "production",
  ]
  environment_protection = {
    terraform-plan = {
      reviewer_users      = ["henriquetomazzz", "LuizArtur29"]
      prevent_self_review = false
      can_admins_bypass   = false
      deployment_branches = []
    }
    terraform-apply = {
      reviewer_users      = ["henriquetomazzz"]
      prevent_self_review = true
      can_admins_bypass   = false
      deployment_branches = ["main"]
    }
    release-approval = {
      reviewer_users      = ["henriquetomazzz"]
      prevent_self_review = true
      can_admins_bypass   = true
      deployment_branches = ["dev"]
    }
    production-promotion = {
      reviewer_users      = ["henriquetomazzz"]
      prevent_self_review = true
      can_admins_bypass   = true
      deployment_branches = ["dev"]
    }
    gitops-image-updater = {
      reviewer_users      = []
      can_admins_bypass   = true
      deployment_branches = ["dev"]
    }
    production = {
      reviewer_users      = ["henriquetomazzz", "LuizArtur29"]
      prevent_self_review = true
      can_admins_bypass   = false
      deployment_branches = ["main"]
    }
  }
}

run "inventario_preservado" {
  command = plan

  assert {
    condition     = github_repository_environment.environments["terraform-plan"].prevent_self_review == false
    error_message = "terraform-plan prevent_self_review deve ser false"
  }

  assert {
    condition     = github_repository_environment.environments["terraform-plan"].can_admins_bypass == false
    error_message = "terraform-plan can_admins_bypass deve ser false"
  }

  assert {
    condition     = length(github_repository_environment.environments["terraform-plan"].deployment_branch_policy) == 0
    error_message = "terraform-plan não deve ter deployment_branch_policy"
  }

  assert {
    condition     = github_repository_environment.environments["terraform-apply"].can_admins_bypass == false
    error_message = "terraform-apply can_admins_bypass deve ser false"
  }

  assert {
    condition     = github_repository_environment.environments["release-approval"].can_admins_bypass == true
    error_message = "release-approval can_admins_bypass deve ser true"
  }

  assert {
    condition     = github_repository_environment.environments["production-promotion"].can_admins_bypass == true
    error_message = "production-promotion can_admins_bypass deve ser true"
  }

  assert {
    condition     = github_repository_environment.environments["gitops-image-updater"].can_admins_bypass == true
    error_message = "gitops-image-updater can_admins_bypass deve ser true"
  }

  assert {
    condition     = length(github_repository_environment.environments["gitops-image-updater"].reviewers) == 0
    error_message = "gitops-image-updater não deve ter reviewers"
  }

  assert {
    condition = length([
      for k, v in github_repository_environment_deployment_policy.branches : k
      if k == "terraform-apply:main"
    ]) == 1
    error_message = "terraform-apply deve permitir apenas main"
  }

  assert {
    condition = length([
      for k in keys(github_repository_environment_deployment_policy.branches) : k
      if startswith(k, "release-approval:")
    ]) == 1
    error_message = "release-approval deve ter 1 branch policy"
  }

  assert {
    condition = length([
      for k in keys(github_repository_environment_deployment_policy.branches) : k
      if startswith(k, "gitops-image-updater:")
    ]) == 1
    error_message = "gitops-image-updater deve ter 1 branch policy"
  }

  assert {
    condition = length([
      for k in keys(github_repository_environment_deployment_policy.branches) : k
      if startswith(k, "terraform-plan:")
    ]) == 0
    error_message = "terraform-plan não deve ter deployment policy"
  }
}

run "branch_status_checks_dev_commitlint" {
  command = plan

  assert {
    condition = contains(
      one(github_branch_protection.protection["dev"].required_status_checks).contexts,
      "Commitlint / Validate commits and PR title"
    )
    error_message = "dev deve exigir o check Commitlint com o nome exato"
  }

  assert {
    condition     = one(github_branch_protection.protection["dev"].required_status_checks).strict == false
    error_message = "dev strict deve ser false (estado atual da API)"
  }

  assert {
    condition     = contains(keys(github_branch_protection.protection), "main")
    error_message = "main deve estar em protected_branches"
  }
}

run "rejeita_environment_desconhecido" {
  command = plan
  variables {
    environment_protection = { qa = { reviewer_users = ["x"] } }
  }
  expect_failures = [var.environment_protection]
}

run "rejeita_mais_de_seis_revisores" {
  command = plan
  variables {
    environment_protection = {
      terraform-plan = {
        reviewer_users = ["a", "b", "c", "d", "e", "f", "g"]
      }
    }
  }
  expect_failures = [var.environment_protection]
}
