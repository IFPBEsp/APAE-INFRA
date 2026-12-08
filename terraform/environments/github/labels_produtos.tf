# Gerado a partir do inventário da API em 2026-12-04 (issue #161).
# Reproduz cor e descrição atuais de cada label para que o import não
# altere nada. Mudanças de padronização devem ser propostas em PR próprio.
locals {
  labels_apae_geral = {
    "1"                             = { color = "000000", description = "Complexidade 1" }
    "13"                            = { color = "d71018", description = "" }
    "2"                             = { color = "000000", description = "Complexidade 2" }
    "3"                             = { color = "000000", description = "Complexidade 3" }
    "5"                             = { color = "000000", description = "Complexidade 5" }
    "8"                             = { color = "000000", description = "Complexidade 8" }
    "agendamentos"                  = { color = "7d6473", description = "Refatorar e evoluir o módulo de agendamentos para garantir maior aderência às necessidades da APAE." }
    "Alta"                          = { color = "8a325c", description = "" }
    "backend"                       = { color = "99D8D0", description = "Lista de tarefas para backend" }
    "Baixa"                         = { color = "a1adb0", description = "" }
    "bug"                           = { color = "D93F0B", description = "Para correções de erros." }
    "build"                         = { color = "46FCD1", description = "" }
    "chore"                         = { color = "161636", description = "Tarefas gerais que não se encaixam como um bug ou feature, como ajustes de infraestrutura, etc." }
    "database"                      = { color = "357312", description = "Lista de tarefas para banco de dados" }
    "DevOps"                        = { color = "8af068", description = "" }
    "documentation"                 = { color = "0075ca", description = "Lista de tarefas para documentação do projeto" }
    "enhancement"                   = { color = "CF30B9", description = "Melhoria de funcionalidades existentes." }
    "Entrega 1"                     = { color = "f3d08e", description = "" }
    "Entrega 2"                     = { color = "0f29c6", description = "" }
    "feature"                       = { color = "0E8A16", description = "Para novas funcionalidades que estão sendo desenvolvidas." }
    "frontend"                      = { color = "19249B", description = "Lista de tarefas para frontend" }
    "horizontal"                    = { color = "ecef31", description = "" }
    "hotfix"                        = { color = "B60205", description = "Correções urgentes diretamente na produção" }
    "issue-pai"                     = { color = "28db6e", description = "" }
    "migration-destrutiva-aprovada" = { color = "1a3072", description = "" }
    "mobile"                        = { color = "56E6DA", description = "Tarefa ligada ao sistema mobile" }
    "mvp"                           = { color = "12770F", description = "" }
    "pacientes"                     = { color = "3B82F6", description = "Refatorar e evoluir o módulo de paciente para garantir maior aderência às necessidades da APAE." }
    "poc"                           = { color = "0e8a16", description = "Para elaboração de POCs para avaliação de ferramentas" }
    "Possible security concern"     = { color = "ededed", description = "" }
    "produto-cadastramento"         = { color = "ee4469", description = "" }
    "profissionais"                 = { color = "2ddee6", description = "Refatorar e evoluir o módulo de profissionais para garantir maior aderência às necessidades da APAE." }
    "QA"                            = { color = "AFA8F8", description = "Lista de tarefas para análise de qualidade" }
    "rebote"                        = { color = "cce0b6", description = "" }
    "Refatoração"                   = { color = "c8b933", description = "Squad de refatoração" }
    "release"                       = { color = "B689A6", description = "Preparação para lançar uma nova versão do sistema." }
    "Review effort 1/5"             = { color = "ededed", description = "" }
    "Review effort 2/5"             = { color = "d1bcf9", description = "" }
    "Review effort 3/5"             = { color = "ededed", description = "" }
    "Sprint - 1"                    = { color = "59b109", description = "10/out - 16/out" }
    "Sprint - 2"                    = { color = "f04fc2", description = "17/out - 23/out" }
    "Sprint - 3"                    = { color = "276b90", description = "24/out - 30/out" }
    "Sprint - 4 (buffer)"           = { color = "7e341c", description = "31/out - 04/nov" }
    "Test"                          = { color = "19121c", description = "" }
    "Treinamento"                   = { color = "a3ad16", description = "" }
    "Tríade"                        = { color = "28fca7", description = "" }
    "web"                           = { color = "006B75", description = "Tarefa ligada ao sistema web" }
  }

  labels_apae_atendimento = {
    "1"                 = { color = "510173", description = "" }
    "2"                 = { color = "e151e9", description = "" }
    "3"                 = { color = "9d6514", description = "" }
    "5"                 = { color = "153e37", description = "" }
    "8"                 = { color = "e174d5", description = "" }
    "backend"           = { color = "52c316", description = "" }
    "bug"               = { color = "d73a4a", description = "Something isn't working" }
    "build"             = { color = "CE962B", description = "" }
    "cd"                = { color = "2608af", description = "" }
    "ci"                = { color = "a5be45", description = "" }
    "database"          = { color = "9c32d5", description = "Database schema, migrations, or queries" }
    "dependecies"       = { color = "0366d6", description = "Pull requests that update a dependency file" }
    "deploy"            = { color = "191DB7", description = "" }
    "DevOps"            = { color = "4c635b", description = "" }
    "documentation"     = { color = "0075ca", description = "Improvements or additions to documentation" }
    "enhancement"       = { color = "a2eeef", description = "New feature or request" }
    "feature"           = { color = "9b44b4", description = "New functional requirement" }
    "fix"               = { color = "aaaaaa", description = "" }
    "frontend"          = { color = "36e79e", description = "" }
    "integration"       = { color = "3b1938", description = "" }
    "prototype"         = { color = "332afa", description = "" }
    "QA"                = { color = "A2B5E7", description = "" }
    "refactor"          = { color = "c73f4f", description = "Code change that neither fixes a bug nor adds a feature" }
    "responsivity"      = { color = "40635E", description = "" }
    "Review effort 1/5" = { color = "ededed", description = "" }
    "Review effort 2/5" = { color = "ededed", description = "" }
    "Review effort 3/5" = { color = "ededed", description = "" }
    "Review effort 4/5" = { color = "ededed", description = "" }
    "test"              = { color = "83d276", description = "Quality assurance: New tests, bug reproduction, or coverage improvements." }
  }

  labels_apae_gestao_escolar = {
    "1"                         = { color = "510173", description = "" }
    "2"                         = { color = "e151e9", description = "" }
    "3"                         = { color = "9d6514", description = "" }
    "5"                         = { color = "153e37", description = "" }
    "8"                         = { color = "e174d5", description = "" }
    "backend"                   = { color = "52c316", description = "" }
    "bug"                       = { color = "d73a4a", description = "Something isn't working" }
    "build"                     = { color = "CE962B", description = "" }
    "database"                  = { color = "9c32d5", description = "Database schema, migrations, or queries" }
    "dependencies"              = { color = "0366d6", description = "Pull requests that update a dependency file" }
    "deploy"                    = { color = "191DB7", description = "" }
    "DevOps"                    = { color = "4c635b", description = "" }
    "documentation"             = { color = "0075ca", description = "Improvements or additions to documentation" }
    "enhancement"               = { color = "a2eeef", description = "New feature or request" }
    "feature"                   = { color = "9b44b4", description = "New functional requirement" }
    "fix"                       = { color = "aaaaaa", description = "" }
    "frontend"                  = { color = "36e79e", description = "" }
    "integration"               = { color = "3b1938", description = "" }
    "javascript"                = { color = "168700", description = "Pull requests that update javascript code" }
    "Possible security concern" = { color = "ededed", description = "" }
    "prototype"                 = { color = "332afa", description = "" }
    "QA"                        = { color = "7E01BA", description = "" }
    "refactor"                  = { color = "c73f4f", description = "Code change that neither fixes a bug nor adds a feature" }
    "responsivity"              = { color = "40635E", description = "" }
    "Review effort 1/5"         = { color = "ededed", description = "" }
    "Review effort 2/5"         = { color = "ededed", description = "" }
    "Review effort 3/5"         = { color = "ededed", description = "" }
    "Review effort 4/5"         = { color = "ededed", description = "" }
    "security"                  = { color = "284b1d", description = "" }
    "test"                      = { color = "83d276", description = "Quality assurance: New tests, bug reproduction, or coverage improvements." }
  }

  labels_apae_site_comemorativo = {
    "3"                         = { color = "FAD6E6", description = "" }
    "5"                         = { color = "6F4D4C", description = "" }
    "8"                         = { color = "B73E14", description = "" }
    "bug"                       = { color = "d73a4a", description = "Something isn't working" }
    "DevOps"                    = { color = "31362f", description = "" }
    "documentation"             = { color = "0075ca", description = "Improvements or additions to documentation" }
    "duplicate"                 = { color = "cfd3d7", description = "This issue or pull request already exists" }
    "enhancement"               = { color = "a2eeef", description = "New feature or request" }
    "good first issue"          = { color = "7057ff", description = "Good for newcomers" }
    "help wanted"               = { color = "008672", description = "Extra attention is needed" }
    "invalid"                   = { color = "e4e669", description = "This doesn't seem right" }
    "Possible security concern" = { color = "ededed", description = "" }
    "QA"                        = { color = "4CFC68", description = "" }
    "question"                  = { color = "d876e3", description = "Further information is requested" }
    "Review effort 1/5"         = { color = "ededed", description = "" }
    "Review effort 2/5"         = { color = "ededed", description = "" }
    "Review effort 3/5"         = { color = "ededed", description = "" }
    "wontfix"                   = { color = "ffffff", description = "This will not be worked on" }
  }
}
