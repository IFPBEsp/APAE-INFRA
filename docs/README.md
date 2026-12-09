# Documentação do APAE-INFRA

## Pontos de entrada

- [Visão geral da arquitetura e evidências operacionais](visao-geral-arquitetura.md)
- [Manifests e sincronização das Applications](../argocd/README.md)
- [Fluxo Terraform e configuração do GitHub](fluxo-terraform.md)
- [Observabilidade no IDE.IA e escopo da atualização](visao-geral-arquitetura.md#responsabilidades)

## Operação e manutenção

- [Manutenção controlada e contingência da VPS](manutencao/README.md)
  - [Atualizações do Ubuntu e evolução do 22.04](manutencao/01-ubuntu.md)
  - [Manutenção coordenada do k3s e do ArgoCD](manutencao/02-k3s-e-argocd.md)
  - [Atualizações de Gateway API, NGINX Gateway Fabric e cert-manager](manutencao/03-gitops-gateway-e-tls.md)
  - [Falha parcial, reversão de configuração e restauração de dados](manutencao/04-falhas-e-contingencia.md)
  - [Retorno ao Git, drift e reaplicação controlada](manutencao/05-retorno-ao-git-e-drift.md)
  - [Rotação e revogação de credenciais em incidentes](manutencao/06-credenciais-em-incidentes.md)
  - [Checklist pós-manutenção e registro de intervenção](manutencao/07-checklist-e-registro.md)
- [Upgrade controlado do k3s](../ansible/docs/k3s-upgrade.md)
- [Evidências da issue #117](evidencias/issue-117/README.md)

## Guias e estudos

- [Plano, checklist e evidências do corte definitivo para o k3s](cutover/README.md)
- [Estratégia de backup e recuperação da VPS e aplicações](backup/README.md)
- [MinIO compartilhado no k3s](minio/README.md)
- [Validação de capacidade e orçamento da VPS](capacidade/01-orcamento-e-capacidade-vps.md)
- [Relatório de cenários e limitações de capacidade da VPS](capacidade/02-relatorio-cenarios-e-recomendacoes.md)
- [PostgreSQL compartilhado no k3s](postgresql/README.md)
- [Estudo de Ansible para gerenciamento da VPS](ansible/README.md)
- [Alternância operacional entre Compose e K3s](../ansible/docs/runtime-mode.md)
- [Evidências de validação da alternância](../ansible/docs/runtime-mode-evidence.md)
- [Acesso e verificação do k3s](../ansible/docs/k3s-access.md)
- [Bootstrap e recuperação do ArgoCD](../ansible/docs/argocd-bootstrap-recovery.md)
- [Evidências da validação das Applications e overlays](argocd/validacao-applications-overlays.md)
- [Terraform para configurações de repositório](../terraform/environments/github/README.md)
- [Renovação automática do TLS no modo Compose](../ansible/docs/runtime-tls.md)
- [Estudo de NGINX e Gateway API](nginx/README.md)
- [Estudo de Terraform e GitOps](terraform/README.md)
- [Fluxo do ArgoCD e GitOps](argocd/fluxo-argocd.md)
- [Matriz de rede e segurança do Gateway](seguranca-gateway/matriz-comunicacao-cluster.md)
- [Hostname temporário, operação TLS e migração de domínio](argocd/tls-gateway.md)
- [Publicação pela main dos produtos](workflows/publicacao-main-produtos.md)
- [Homologação, promoção e rollback de releases](workflows/releases-gitops.md)
- [Rotas dos produtos, matriz e validação no hostname compartilhado](argocd/rotas-produtos.md)
- [Políticas HTTP do Gateway e validação de tráfego](argocd/politicas-http-gateway.md)
- [Fluxo de comunicação entre repositórios](fluxo-comunicacao-repositorios.md)
- [Boas práticas do repositório](boas-praticas/README.md)
- [Workflows reutilizáveis de validação Kubernetes](workflows/reusable-k8s-lint.md)
- [Workflow de validação Ansible](workflows/ansible-ci.md)
- [Workflow reutilizável de SAST com Semgrep](workflows/reusable-sast-semgrep.md)
- [Workflows reutilizáveis de análise estática (SonarCloud / SonarQube)](workflows/reusable-sonarqube.md)
- [Configuração e governança do SonarCloud](sonarcloud.md)
- [Workflow reutilizável de lint e auditoria de segurança do GitHub Actions](workflows/reusable-workflow-lint.md)
- [Workflow de aplicação protegida do Ansible](workflows/ansible-apply.md)
- [Workflow reutilizável de testes E2E com Playwright](workflows/reusable-playwright.md)
- [Índice de workflows do GitHub Actions](workflows/README.md)
- [Evidências da issue #160 — checks e environments via Terraform](evidencias/issue-160/README.md)

## Decisões arquiteturais

[Índice, status e template](adr/README.md)

- [001 — Remoção de HEALTHCHECK das imagens Distroless](adr/001-remocao-healthchecks.md)
- [002 — Estratégia GitOps para Terraform e ArgoCD](adr/002-estrategia-gitops-terraform.md)
- [003 — NGINX Gateway Fabric e Gateway API](adr/003-nginx-gateway-fabric-e-gateway-api.md)
- [004 — Adoção de Ansible com GitHub Actions](adr/004-adocao-ansible-github-actions.md)
- [005 — Estratégia de gestão de Secrets no cluster](adr/005-estrategia-gestao-secrets.md)
- [006 — Ferramenta de SCA e política de exceções](adr/006-escolha-ferramenta-sca-e-politica-excecoes.md)
- [007 — Hospedagem da observabilidade no servidor do IDE.IA](adr/007-observabilidade-no-servidor-ideia.md)
- [008 — Publicação pela main e promoção por digest](adr/008-publicacao-main-e-promocao-por-digest.md)
- [009 — Backup e recuperação fora da VPS](adr/009-backup-e-recuperacao-fora-da-vps.md)
- [010 — Corte definitivo de Docker Compose para k3s](adr/010-corte-definitivo-para-k3s.md)
