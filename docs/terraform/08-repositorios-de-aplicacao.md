# Configurações do GitHub dos repositórios de aplicação

Issue #161. Estende o gerenciamento do módulo `github-repo-config` (#88/#157) do APAE-INFRA para os quatro repositórios de aplicação:

| Produto | Repositório | Módulo em `terraform/environments/github` |
| --- | --- | --- |
| Geral | `IFPBEsp/APAE` | `module.apae_geral` |
| Atendimento | `IFPBEsp/APAE-atendimento` | `module.apae_atendimento` |
| Gestão Escolar | `IFPBEsp/APAE-gestao-escolar` | `module.apae_gestao_escolar` |
| Site comemorativo | `IFPBEsp/apae-site-comemorativo` | `module.apae_site_comemorativo` |

A criação e a exclusão de repositórios ficam fora do escopo. O módulo lê o repositório com o data source `github_repository` e só gerencia configurações.

## Princípio: importar antes de mudar

A primeira entrega reproduz no código o estado atual de cada repositório e importa os recursos existentes (`imports_produtos.tf`). O primeiro plan deve conter **somente imports**, com `0 to add`, `0 to change` e `0 to destroy`.

Mudanças de política (seção [Propostas](#propostas-pendentes-de-validação)) entram depois, um produto por PR, com aprovação do responsável pelo produto.

## O que é gerenciado

| Recurso | O que entra no Terraform | O que fica de fora |
| --- | --- | --- |
| Labels | Todas as labels existentes, com a cor e a descrição atuais (`labels_produtos.tf`) | Catálogo padrão do APAE-INFRA (`manage_default_labels = false`) |
| Proteção clássica de branch | `dev` e `main` de Geral, Atendimento e Gestão Escolar | `main` do Site (não tem proteção); `releases/horizontal` do Geral (protegida só por ruleset) |
| Checks obrigatórios | `Build do projeto back-end` em `dev` e `main` do Geral | Demais produtos (ver [Checks obrigatórios](#checks-obrigatórios)) |
| Environments | O environment de notificação GitOps de cada produto, com a restrição à `main` | `copilot`, `github-pages` e os environments `Preview`/`Production` da Vercel, criados por integrações e não usados pelos workflows |
| Rulesets | Nenhum. Estão inventariados abaixo e continuam valendo | O módulo não tem recurso de ruleset; incluir `github_repository_ruleset` é trabalho futuro |
| Secrets e variáveis | Nenhum, para não gravar valores no state | Cadastrados na interface do GitHub |

### Por que importar todas as labels

Remover uma label a retira de todas as issues e PRs que a usam. Como só são importadas as labels que já existem, com os mesmos valores, nenhuma é recriada nem removida. Labels criadas depois pela interface ou por bots, como as `Review effort N/5` do PR-Agent, não entram no state e o Terraform não as remove. Elas só passam a ser gerenciadas quando forem adicionadas ao código.

## Inventário (2026-12-04)

O inventário bruto da API está em [`docs/evidencias/issue-161/inventario-antes.txt`](../evidencias/issue-161/inventario-antes.txt).

### Branches e proteções

| Produto | Branch padrão | Proteção clássica | Rulesets ativos |
| --- | --- | --- | --- |
| Geral | `dev` | `dev` e `main`: `enforce_admins`, check `Build do projeto back-end`, **sem** bloco de revisão, sem force push e sem exclusão | `Review obrigatório` (branch padrão, `dev`, `releases/**`): 1 aprovação, aprovação do último push, sem exclusão e sem force push. Bypass: admins da org e papel Admin do repositório |
| Atendimento | `dev` | `dev` e `main`: `enforce_admins`, 1 aprovação, `dismiss_stale_reviews`, resolução de discussões, sem checks | `regra dev` (`dev`): 1 aprovação, bypass de admins da org. `regra main` (branch padrão): PR sem aprovação mínima, sem bypass |
| Gestão Escolar | `dev` | `dev` e `main`: 1 aprovação, **sem** `enforce_admins` e sem `dismiss_stale_reviews`, sem checks | Nenhum |
| Site | `main` | Nenhuma | Nenhum |

### Environments usados pelos workflows

Todos são do fluxo de notificação GitOps ([Publicação a partir da main](../workflows/publicacao-main-produtos.md)): sem revisores, `can_admins_bypass = true` e deploy só da `main`.

| Produto | Environment | Usado em |
| --- | --- | --- |
| Geral | `gitops-dispatch` | `ghcr-publish.yml` (branch `106-…` do produto) |
| Atendimento | `gitops-dispatch` | `docker-publish.yml` (branch `106-…`) |
| Gestão Escolar | `apae-gitops-dispatcher` | `docker-publish.yml` (branch `106-…`) |
| Site | `gitops-dispatch` | `docker-publish.yml` (branch `106-…`) |

Nas branches padrão dos produtos, nenhum workflow declara `environment:` ainda. Os nomes acima são os dos callers em integração (#106).

### Labels

| Produto | Quantidade | Observações |
| --- | --- | --- |
| Geral | 47 | Fibonacci `1` a `13`, com cores e descrições próprias ("Complexidade N"); labels de sprint, entrega e squad |
| Atendimento | 29 | Fibonacci sem `13`; contém `dependecies` (com erro de grafia), usada pelo Dependabot |
| Gestão Escolar | 30 | Fibonacci sem `13`; `dependencies` e `security` |
| Site | 18 | Só `3`, `5` e `8` de Fibonacci; labels padrão do GitHub (`duplicate`, `wontfix`, …) |

### Checks obrigatórios

Um check obrigatório precisa reportar resultado em **todo** PR para a branch protegida. Workflows com `paths` no gatilho deixam o PR esperando indefinidamente quando o caminho não muda.

| Produto | Workflows de PR sem filtro de caminhos | Workflows com filtro (não podem ser obrigatórios) |
| --- | --- | --- |
| Geral | `CI Back-end` → `Build do projeto back-end` (`dev`, `main`) | `CI Front-end`, SCA, Semgrep, Hadolint |
| Atendimento | `CI Pipeline` → `Frontend Check`, `Backend Check` (só `dev`) | SCA, Semgrep, Hadolint |
| Gestão Escolar | Nenhum de build/teste | SCA, Semgrep, Hadolint |
| Site | Nenhum de build/teste | SCA, Semgrep, Hadolint, Prisma Migrations |

O PR-Agent roda em todo PR, mas é revisão automatizada e não deve bloquear o merge.

## Propostas pendentes de validação

Nenhuma destas mudanças está no código. Cada uma precisa do aceite do responsável pelo produto antes de virar PR.

| Produto | Proposta | Efeito |
| --- | --- | --- |
| Atendimento | Exigir `Frontend Check` e `Backend Check` em `dev` | Bloqueia merge com CI quebrada. Em `main` só depois de o `CI Pipeline` rodar também em PRs para `main` |
| Gestão Escolar | Ativar `enforce_admins` e `dismiss_stale_reviews` em `dev` e `main` | Alinha com Geral e Atendimento; admins deixam de fazer merge sem revisão |
| Gestão Escolar | Criar um workflow de CI sem filtro de caminhos e exigi-lo | Hoje não há check que possa ser obrigatório |
| Gestão Escolar | Renomear `apae-gitops-dispatcher` para `gitops-dispatch` | Padroniza com os demais e com a documentação; exige alterar o workflow e recadastrar o secret do App |
| Site | Proteger `main` com 1 aprovação, sem force push e sem exclusão | A branch padrão hoje aceita push direto |
| Todos | Padronizar a escala Fibonacci (incluir `13` onde falta) | Cria labels; não altera as existentes |
| Geral, Atendimento | Migrar os rulesets para o Terraform (`github_repository_ruleset`) | Revisões passam a ter histórico versionado |

Reduções de proteção (remover check, aprovação, `enforce_admins` ou restrição de branch) não são aceitas sem aprovação explícita no PR.

## GitHub App

A mesma App do APAE-INFRA autentica o provider. Permissões mínimas, todas de repositório:

| Permissão | Nível | Uso |
| --- | --- | --- |
| Administration | Read and write | Proteções de branch e deployment branch policies dos environments |
| Issues | Read and write | Labels |
| Environments | Read and write | Environments |
| Metadata | Read-only | Obrigatória; leitura do repositório pelo data source |

A instalação deve usar **Only select repositories**, com `APAE-INFRA`, `APAE`, `APAE-atendimento`, `APAE-gestao-escolar` e `apae-site-comemorativo`. Não deve usar All repositories.

Pendência: conferir a instalação em *Organization settings → GitHub Apps* com um admin da organização. A conferência via API (`GET /orgs/IFPBEsp/installations`) exige o escopo `admin:org`, indisponível no inventário.

## Procedimento de aplicação gradual

O workspace `apae-infra-github` é o mesmo do APAE-INFRA. Os passos abaixo usam o CLI autenticado no HCP Terraform (`terraform login`).

### Plano completo esperado

O plano completo do workspace, como o do job `Terraform github` no PR, soma as 138 importações dos produtos com as pendências do `module.apae_infra`:

| Módulo | Operações esperadas |
| --- | --- |
| `module.apae_geral` | 51 imports (47 labels, 2 proteções, 1 environment, 1 deployment policy) |
| `module.apae_atendimento` | 33 imports (29 labels, 2 proteções, 1 environment, 1 deployment policy) |
| `module.apae_gestao_escolar` | 34 imports (30 labels, 2 proteções, 1 environment, 1 deployment policy) |
| `module.apae_site_comemorativo` | 20 imports (18 labels, 1 environment, 1 deployment policy) |
| `module.apae_infra` | Pendências da #160, fora do escopo deste trabalho: criar as labels `blocked` e `docs` e alterar `infra`, operações que não foram concluídas no apply da #160 por causa do 403 da integração |

Nenhuma operação de criação, alteração ou remoção pode aparecer em `module.apae_geral`, `module.apae_atendimento`, `module.apae_gestao_escolar` ou `module.apae_site_comemorativo`. As pendências do `module.apae_infra` não são aplicadas aqui: por isso o apply gradual usa sempre `-target` nos módulos de produto.

### Passos

1. **Plan por produto**, na ordem Site, Gestão Escolar, Atendimento e Geral (do menor para o maior número de recursos protegidos):

   ```bash
   cd terraform/environments/github
   terraform init
   terraform plan -target=module.apae_site_comemorativo
   ```

2. **Revisar o plan.** Aceitar somente imports. Qualquer `~ update`, `+ create` ou `- destroy` indica divergência entre o código e o GitHub. Nesse caso, corrigir o código para refletir o GitHub, a menos que a mudança esteja aprovada.
3. **Apply do produto** com o mesmo `-target`, depois da revisão de outra pessoa do time.
4. **Validar no GitHub** que proteções, environments e labels continuam iguais ao inventário.
5. **Repetir** para o próximo produto.
6. **Plan completo** sem `-target` no final. Os módulos de produto não devem ter mudanças; restam apenas as pendências do `module.apae_infra`, até serem tratadas na #160.
7. Remover os blocos de `imports_produtos.tf` já aplicados em um PR seguinte (opcional; imports já aplicados são ignorados).

Registrar os planos e as evidências em `docs/evidencias/issue-161/`.

O `-target` aqui serve apenas para a adoção gradual. Depois dela, os planos voltam a ser completos.

## Como incluir um novo repositório

1. Inventariar labels, proteções, rulesets e environments com a API:

   ```bash
   R=IFPBEsp/NOME-DO-REPOSITORIO
   gh api "repos/$R/labels" --paginate --jq '.[] | {name, color, description}'
   gh api "repos/$R/branches/dev/protection"   # repetir para cada branch protegida
   gh api "repos/$R/rulesets" --jq '.[].id' | xargs -I{} gh api "repos/$R/rulesets/{}"
   gh api "repos/$R/environments" --jq '.environments[] | {name, can_admins_bypass, protection_rules, deployment_branch_policy}'
   gh api "repos/$R/environments/NOME-DO-ENV/deployment-branch-policies"
   ```

2. Instalar a GitHub App no repositório (seleção explícita).
3. Adicionar as labels como `local` e o bloco `module` em `produtos.tf`, com `manage_default_labels = false`, reproduzindo o estado atual.
4. Adicionar os blocos `import` (formatos: label `repo:nome`; proteção `repo:padrão`; environment `repo:env`; deployment policy `repo:env:id`).
5. Seguir o procedimento de aplicação gradual. Mudanças de política vêm em PR separado.
