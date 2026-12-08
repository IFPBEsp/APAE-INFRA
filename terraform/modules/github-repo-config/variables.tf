variable "repository_name" {
  description = "Nome do repositório existente no GitHub (ex: APAE-INFRA)"
  type        = string
}

variable "protected_branches" {
  description = "Lista de branches para aplicar regras de proteção"
  type        = list(string)
  default     = ["main", "dev"]
}

variable "branch_status_checks" {
  description = "Mapa de configurações de required_status_checks indexado pelo nome/padrão da branch"
  type = map(object({
    strict   = optional(bool, false)
    contexts = optional(list(string), [])
  }))
  default = {}
}

variable "branch_enforce_admins" {
  description = "Aplica as regras de proteção também aos administradores do repositório"
  type        = bool
  default     = true
}

variable "required_approving_review_count" {
  description = "Número mínimo de revisões necessárias para aprovar um PR"
  type        = number
  default     = 1
}

variable "branch_protection_settings" {
  description = <<-EOT
    Ajustes da proteção clássica por branch, indexados pelo nome (que precisa constar em `protected_branches`).
    Campos omitidos usam o padrão do módulo.
    - enforce_admins: aplica as regras também aos administradores (padrão: var.branch_enforce_admins).
    - require_pull_request_reviews: declara o bloco de revisão obrigatória (padrão: true).
      Use false quando a revisão é exigida por um ruleset do repositório, para não duplicá-la.
    - required_approving_review_count: aprovações exigidas (padrão: var.required_approving_review_count).
    - dismiss_stale_reviews: descarta aprovações após novos commits (padrão: true).
    - require_last_push_approval: exige aprovação de quem não fez o último push (padrão: false).
    - require_conversation_resolution: exige discussões resolvidas antes do merge (padrão: false).
  EOT
  type = map(object({
    enforce_admins                  = optional(bool)
    require_pull_request_reviews    = optional(bool)
    required_approving_review_count = optional(number)
    dismiss_stale_reviews           = optional(bool)
    require_last_push_approval      = optional(bool)
    require_conversation_resolution = optional(bool)
  }))
  default = {}

  validation {
    condition     = alltrue([for name in keys(var.branch_protection_settings) : contains(var.protected_branches, name)])
    error_message = "Toda chave de branch_protection_settings precisa constar em protected_branches."
  }
}

variable "environments" {
  description = "Lista de environments a serem criados no repositório"
  type        = list(string)
  default = [
    "terraform-plan",
    "terraform-apply",
    "release-approval",
    "production-promotion",
    "gitops-image-updater",
  ]
}

variable "environment_protection" {
  description = <<-EOT
    Regras de proteção por environment, indexadas pelo nome (que precisa constar em `environments`).
    - reviewer_users: logins que podem aprovar o deployment (0 a 6; vazio = sem required reviewers).
    - prevent_self_review: impede que quem disparou a execução a aprove.
    - can_admins_bypass: permite que administradores ignorem as regras.
    - deployment_branches: padrões de branch autorizados a fazer deploy; vazio mantém qualquer branch
      (e não declara deployment_branch_policy, preservando null na API).
  EOT
  type = map(object({
    reviewer_users      = optional(list(string), [])
    prevent_self_review = optional(bool)
    can_admins_bypass   = optional(bool)
    deployment_branches = optional(list(string), [])
  }))
  default = {}

  validation {
    condition     = alltrue([for name in keys(var.environment_protection) : contains(var.environments, name)])
    error_message = "Toda chave de environment_protection precisa constar em environments."
  }

  validation {
    condition = alltrue([
      for settings in values(var.environment_protection) :
      length(settings.reviewer_users) <= 6
    ])
    error_message = "Cada environment protegido precisa de no máximo 6 revisores em reviewer_users."
  }

  # Omitir prevent_self_review (null) ou usar false sem revisores é aceito,
  # como no gitops-image-updater do APAE-INFRA; true sem revisores não tem efeito
  # na API e geraria diferença permanente no plan.
  validation {
    condition = alltrue([
      for settings in values(var.environment_protection) :
      length(settings.reviewer_users) > 0 || settings.prevent_self_review != true
    ])
    error_message = "prevent_self_review = true exige ao menos um revisor em reviewer_users."
  }
}

variable "manage_default_labels" {
  description = <<-EOT
    Gerencia o catálogo padrão de labels do APAE-INFRA (Fibonacci e tipos de tarefa).
    Use false em repositórios que já têm labels próprias: o catálogo padrão sobrescreveria
    cor e descrição das labels importadas e criaria labels que o time não usa.
  EOT
  type        = bool
  default     = true
}

variable "custom_labels" {
  description = "Labels adicionais específicas que queira passar além das padrão"
  type = map(object({
    color       = string
    description = optional(string, "")
  }))
  default = {}
}
