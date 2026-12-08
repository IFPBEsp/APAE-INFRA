# Imports dos recursos já existentes nos repositórios de aplicação (issue #161).
# Gerado a partir do inventário da API em 2026-12-04. Nada aqui cria, altera
# ou remove recursos: o plan deve mostrar somente imports e 0 to destroy.
# IDs: label = repo:nome; proteção = repo:padrão; environment = repo:env;
# deployment policy = repo:env:id_da_policy.

# ---------------------------------------------------------------- APAE (Geral)

import {
  to = module.apae_geral.github_branch_protection.protection["dev"]
  id = "APAE:dev"
}

import {
  to = module.apae_geral.github_branch_protection.protection["main"]
  id = "APAE:main"
}

import {
  to = module.apae_geral.github_repository_environment.environments["gitops-dispatch"]
  id = "APAE:gitops-dispatch"
}

import {
  to = module.apae_geral.github_repository_environment_deployment_policy.branches["gitops-dispatch:main"]
  id = "APAE:gitops-dispatch:65403345"
}

import {
  to = module.apae_geral.github_issue_label.labels["1"]
  id = "APAE:1"
}

import {
  to = module.apae_geral.github_issue_label.labels["13"]
  id = "APAE:13"
}

import {
  to = module.apae_geral.github_issue_label.labels["2"]
  id = "APAE:2"
}

import {
  to = module.apae_geral.github_issue_label.labels["3"]
  id = "APAE:3"
}

import {
  to = module.apae_geral.github_issue_label.labels["5"]
  id = "APAE:5"
}

import {
  to = module.apae_geral.github_issue_label.labels["8"]
  id = "APAE:8"
}

import {
  to = module.apae_geral.github_issue_label.labels["agendamentos"]
  id = "APAE:agendamentos"
}

import {
  to = module.apae_geral.github_issue_label.labels["Alta"]
  id = "APAE:Alta"
}

import {
  to = module.apae_geral.github_issue_label.labels["backend"]
  id = "APAE:backend"
}

import {
  to = module.apae_geral.github_issue_label.labels["Baixa"]
  id = "APAE:Baixa"
}

import {
  to = module.apae_geral.github_issue_label.labels["bug"]
  id = "APAE:bug"
}

import {
  to = module.apae_geral.github_issue_label.labels["build"]
  id = "APAE:build"
}

import {
  to = module.apae_geral.github_issue_label.labels["chore"]
  id = "APAE:chore"
}

import {
  to = module.apae_geral.github_issue_label.labels["database"]
  id = "APAE:database"
}

import {
  to = module.apae_geral.github_issue_label.labels["DevOps"]
  id = "APAE:DevOps"
}

import {
  to = module.apae_geral.github_issue_label.labels["documentation"]
  id = "APAE:documentation"
}

import {
  to = module.apae_geral.github_issue_label.labels["enhancement"]
  id = "APAE:enhancement"
}

import {
  to = module.apae_geral.github_issue_label.labels["Entrega 1"]
  id = "APAE:Entrega 1"
}

import {
  to = module.apae_geral.github_issue_label.labels["Entrega 2"]
  id = "APAE:Entrega 2"
}

import {
  to = module.apae_geral.github_issue_label.labels["feature"]
  id = "APAE:feature"
}

import {
  to = module.apae_geral.github_issue_label.labels["frontend"]
  id = "APAE:frontend"
}

import {
  to = module.apae_geral.github_issue_label.labels["horizontal"]
  id = "APAE:horizontal"
}

import {
  to = module.apae_geral.github_issue_label.labels["hotfix"]
  id = "APAE:hotfix"
}

import {
  to = module.apae_geral.github_issue_label.labels["issue-pai"]
  id = "APAE:issue-pai"
}

import {
  to = module.apae_geral.github_issue_label.labels["migration-destrutiva-aprovada"]
  id = "APAE:migration-destrutiva-aprovada"
}

import {
  to = module.apae_geral.github_issue_label.labels["mobile"]
  id = "APAE:mobile"
}

import {
  to = module.apae_geral.github_issue_label.labels["mvp"]
  id = "APAE:mvp"
}

import {
  to = module.apae_geral.github_issue_label.labels["pacientes"]
  id = "APAE:pacientes"
}

import {
  to = module.apae_geral.github_issue_label.labels["poc"]
  id = "APAE:poc"
}

import {
  to = module.apae_geral.github_issue_label.labels["Possible security concern"]
  id = "APAE:Possible security concern"
}

import {
  to = module.apae_geral.github_issue_label.labels["produto-cadastramento"]
  id = "APAE:produto-cadastramento"
}

import {
  to = module.apae_geral.github_issue_label.labels["profissionais"]
  id = "APAE:profissionais"
}

import {
  to = module.apae_geral.github_issue_label.labels["QA"]
  id = "APAE:QA"
}

import {
  to = module.apae_geral.github_issue_label.labels["rebote"]
  id = "APAE:rebote"
}

import {
  to = module.apae_geral.github_issue_label.labels["Refatoração"]
  id = "APAE:Refatoração"
}

import {
  to = module.apae_geral.github_issue_label.labels["release"]
  id = "APAE:release"
}

import {
  to = module.apae_geral.github_issue_label.labels["Review effort 1/5"]
  id = "APAE:Review effort 1/5"
}

import {
  to = module.apae_geral.github_issue_label.labels["Review effort 2/5"]
  id = "APAE:Review effort 2/5"
}

import {
  to = module.apae_geral.github_issue_label.labels["Review effort 3/5"]
  id = "APAE:Review effort 3/5"
}

import {
  to = module.apae_geral.github_issue_label.labels["Sprint - 1"]
  id = "APAE:Sprint - 1"
}

import {
  to = module.apae_geral.github_issue_label.labels["Sprint - 2"]
  id = "APAE:Sprint - 2"
}

import {
  to = module.apae_geral.github_issue_label.labels["Sprint - 3"]
  id = "APAE:Sprint - 3"
}

import {
  to = module.apae_geral.github_issue_label.labels["Sprint - 4 (buffer)"]
  id = "APAE:Sprint - 4 (buffer)"
}

import {
  to = module.apae_geral.github_issue_label.labels["Test"]
  id = "APAE:Test"
}

import {
  to = module.apae_geral.github_issue_label.labels["Treinamento"]
  id = "APAE:Treinamento"
}

import {
  to = module.apae_geral.github_issue_label.labels["Tríade"]
  id = "APAE:Tríade"
}

import {
  to = module.apae_geral.github_issue_label.labels["web"]
  id = "APAE:web"
}

# ---------------------------------------------------------------- APAE-atendimento

import {
  to = module.apae_atendimento.github_branch_protection.protection["dev"]
  id = "APAE-atendimento:dev"
}

import {
  to = module.apae_atendimento.github_branch_protection.protection["main"]
  id = "APAE-atendimento:main"
}

import {
  to = module.apae_atendimento.github_repository_environment.environments["gitops-dispatch"]
  id = "APAE-atendimento:gitops-dispatch"
}

import {
  to = module.apae_atendimento.github_repository_environment_deployment_policy.branches["gitops-dispatch:main"]
  id = "APAE-atendimento:gitops-dispatch:69240216"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["1"]
  id = "APAE-atendimento:1"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["2"]
  id = "APAE-atendimento:2"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["3"]
  id = "APAE-atendimento:3"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["5"]
  id = "APAE-atendimento:5"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["8"]
  id = "APAE-atendimento:8"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["backend"]
  id = "APAE-atendimento:backend"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["bug"]
  id = "APAE-atendimento:bug"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["build"]
  id = "APAE-atendimento:build"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["cd"]
  id = "APAE-atendimento:cd"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["ci"]
  id = "APAE-atendimento:ci"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["database"]
  id = "APAE-atendimento:database"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["dependecies"]
  id = "APAE-atendimento:dependecies"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["deploy"]
  id = "APAE-atendimento:deploy"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["DevOps"]
  id = "APAE-atendimento:DevOps"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["documentation"]
  id = "APAE-atendimento:documentation"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["enhancement"]
  id = "APAE-atendimento:enhancement"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["feature"]
  id = "APAE-atendimento:feature"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["fix"]
  id = "APAE-atendimento:fix"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["frontend"]
  id = "APAE-atendimento:frontend"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["integration"]
  id = "APAE-atendimento:integration"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["prototype"]
  id = "APAE-atendimento:prototype"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["QA"]
  id = "APAE-atendimento:QA"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["refactor"]
  id = "APAE-atendimento:refactor"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["responsivity"]
  id = "APAE-atendimento:responsivity"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["Review effort 1/5"]
  id = "APAE-atendimento:Review effort 1/5"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["Review effort 2/5"]
  id = "APAE-atendimento:Review effort 2/5"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["Review effort 3/5"]
  id = "APAE-atendimento:Review effort 3/5"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["Review effort 4/5"]
  id = "APAE-atendimento:Review effort 4/5"
}

import {
  to = module.apae_atendimento.github_issue_label.labels["test"]
  id = "APAE-atendimento:test"
}

# ---------------------------------------------------------------- APAE-gestao-escolar

import {
  to = module.apae_gestao_escolar.github_branch_protection.protection["dev"]
  id = "APAE-gestao-escolar:dev"
}

import {
  to = module.apae_gestao_escolar.github_branch_protection.protection["main"]
  id = "APAE-gestao-escolar:main"
}

import {
  to = module.apae_gestao_escolar.github_repository_environment.environments["apae-gitops-dispatcher"]
  id = "APAE-gestao-escolar:apae-gitops-dispatcher"
}

import {
  to = module.apae_gestao_escolar.github_repository_environment_deployment_policy.branches["apae-gitops-dispatcher:main"]
  id = "APAE-gestao-escolar:apae-gitops-dispatcher:69239069"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["1"]
  id = "APAE-gestao-escolar:1"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["2"]
  id = "APAE-gestao-escolar:2"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["3"]
  id = "APAE-gestao-escolar:3"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["5"]
  id = "APAE-gestao-escolar:5"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["8"]
  id = "APAE-gestao-escolar:8"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["backend"]
  id = "APAE-gestao-escolar:backend"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["bug"]
  id = "APAE-gestao-escolar:bug"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["build"]
  id = "APAE-gestao-escolar:build"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["database"]
  id = "APAE-gestao-escolar:database"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["dependencies"]
  id = "APAE-gestao-escolar:dependencies"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["deploy"]
  id = "APAE-gestao-escolar:deploy"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["DevOps"]
  id = "APAE-gestao-escolar:DevOps"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["documentation"]
  id = "APAE-gestao-escolar:documentation"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["enhancement"]
  id = "APAE-gestao-escolar:enhancement"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["feature"]
  id = "APAE-gestao-escolar:feature"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["fix"]
  id = "APAE-gestao-escolar:fix"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["frontend"]
  id = "APAE-gestao-escolar:frontend"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["integration"]
  id = "APAE-gestao-escolar:integration"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["javascript"]
  id = "APAE-gestao-escolar:javascript"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["Possible security concern"]
  id = "APAE-gestao-escolar:Possible security concern"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["prototype"]
  id = "APAE-gestao-escolar:prototype"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["QA"]
  id = "APAE-gestao-escolar:QA"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["refactor"]
  id = "APAE-gestao-escolar:refactor"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["responsivity"]
  id = "APAE-gestao-escolar:responsivity"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["Review effort 1/5"]
  id = "APAE-gestao-escolar:Review effort 1/5"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["Review effort 2/5"]
  id = "APAE-gestao-escolar:Review effort 2/5"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["Review effort 3/5"]
  id = "APAE-gestao-escolar:Review effort 3/5"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["Review effort 4/5"]
  id = "APAE-gestao-escolar:Review effort 4/5"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["security"]
  id = "APAE-gestao-escolar:security"
}

import {
  to = module.apae_gestao_escolar.github_issue_label.labels["test"]
  id = "APAE-gestao-escolar:test"
}

# ---------------------------------------------------------------- apae-site-comemorativo

import {
  to = module.apae_site_comemorativo.github_repository_environment.environments["gitops-dispatch"]
  id = "apae-site-comemorativo:gitops-dispatch"
}

import {
  to = module.apae_site_comemorativo.github_repository_environment_deployment_policy.branches["gitops-dispatch:main"]
  id = "apae-site-comemorativo:gitops-dispatch:69240957"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["3"]
  id = "apae-site-comemorativo:3"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["5"]
  id = "apae-site-comemorativo:5"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["8"]
  id = "apae-site-comemorativo:8"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["bug"]
  id = "apae-site-comemorativo:bug"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["DevOps"]
  id = "apae-site-comemorativo:DevOps"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["documentation"]
  id = "apae-site-comemorativo:documentation"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["duplicate"]
  id = "apae-site-comemorativo:duplicate"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["enhancement"]
  id = "apae-site-comemorativo:enhancement"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["good first issue"]
  id = "apae-site-comemorativo:good first issue"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["help wanted"]
  id = "apae-site-comemorativo:help wanted"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["invalid"]
  id = "apae-site-comemorativo:invalid"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["Possible security concern"]
  id = "apae-site-comemorativo:Possible security concern"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["QA"]
  id = "apae-site-comemorativo:QA"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["question"]
  id = "apae-site-comemorativo:question"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["Review effort 1/5"]
  id = "apae-site-comemorativo:Review effort 1/5"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["Review effort 2/5"]
  id = "apae-site-comemorativo:Review effort 2/5"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["Review effort 3/5"]
  id = "apae-site-comemorativo:Review effort 3/5"
}

import {
  to = module.apae_site_comemorativo.github_issue_label.labels["wontfix"]
  id = "apae-site-comemorativo:wontfix"
}
