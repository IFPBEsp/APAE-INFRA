# Workflows do GitHub Actions

Índice dos workflows documentados em [`docs/workflows/`](./). Cada página segue o padrão de seções: **Objetivo**, **Gatilhos**, **Inputs**, **Secrets**, **Permissões** e **Exemplo de uso**.

## Validação e CI

| Workflow | Descrição |
| --- | --- |
| [terraform-validate.yml](terraform-validate.md) | Validação de Terraform em PRs (fmt, TFLint, Trivy, plan). |
| [markdown-lint.yml](markdown-lint.md) | Lint de arquivos Markdown com `markdownlint-cli2`. |
| [ansible-ci.yml](ansible-ci.md) | Validação de playbooks, roles e inventários Ansible. |
| [java-backend-ci.yml](java-backend-ci.md) | CI reutilizável para backends Java/Maven. |
| [frontend-ci.yml](frontend-ci.md) | CI reutilizável para frontends Node.js/Next.js. |
| [reusable-playwright.yml](reusable-playwright.md) | Testes E2E reutilizáveis com Playwright, com cache de navegadores e sharding. |

## GitOps e releases

| Workflow | Descrição |
| --- | --- |
| [gitops-workflows-test.yml](gitops-workflows-test.md) | Suíte de testes dos workflows e ferramentas GitOps. |
| [update-image-overlay.yml](update-image-overlay.md) | Atualização de overlays Kubernetes com imagens promovidas. |
| [publicacao-main-produtos.md](publicacao-main-produtos.md) | Publicação pela main e promoção de imagens entre ambientes. |
| [releases-gitops.md](releases-gitops.md) | Homologação, promoção e rollback de releases. |

## Imagens Docker

| Workflow | Descrição |
| --- | --- |
| [docker-build-publish-image.yml](docker-build-publish-image.md) | Build, scan, assinatura e publicação de imagens no GHCR. |

## Segurança e tooling

| Workflow | Descrição |
| --- | --- |
| [renovate-config-test.yml](renovate-config-test.md) | Validação da configuração do Renovate. |
| [renovate.md](renovate.md) | Padronização de dependências com Renovate. |
| [reusable-sast-semgrep.md](reusable-sast-semgrep.md) | SAST reutilizável com Semgrep. |
| [reusable-sca.md](reusable-sca.md) | Análise de dependências (SCA). |
| [reusable-workflow-lint.md](reusable-workflow-lint.md) | Lint e auditoria de segurança dos workflows GitHub Actions. |
| [reusable-commitlint.md](reusable-commitlint.md) | Validação de mensagens de commit (commitlint). |
| [reusable-k8s-lint.md](reusable-k8s-lint.md) | Validação de manifests Kubernetes. |
| [reusable-hadolint.md](reusable-hadolint.md) | Lint de Dockerfiles (hadolint). |
| [reusable-flyway-validate.md](reusable-flyway-validate.md) | Validação de migrations Flyway. |
| [reusable-pr-agent.md](reusable-pr-agent.md) | Agente de revisão de PRs. |

## Outros

| Documento | Descrição |
| --- | --- |
| [prisma-migrations.md](prisma-migrations.md) | Validação de migrations do Prisma. |
| [validacao-local-issue106.md](validacao-local-issue106.md) | Validação local relacionada à issue #106. |
