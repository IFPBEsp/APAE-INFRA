# Visão Geral da Arquitetura de Infraestrutura — APAE

O APAE-INFRA mantém a configuração declarativa da VPS e do cluster, os workflows compartilhados e os manifests de implantação dos quatro produtos. A [documentação](README.md) reúne os guias e as evidências das entregas.

## Responsabilidades

| Componente | Escopo atual | Fonte |
| --- | --- | --- |
| Ansible | Configura o host, instala e verifica o k3s de nó único, instala o ArgoCD via Helm e aplica namespaces, AppProjects, raiz e demais objetos de bootstrap. A alternância Compose/k3s é controlada pelos playbooks de operação. | [#90](https://github.com/IFPBEsp/APAE-INFRA/issues/90), [#91](https://github.com/IFPBEsp/APAE-INFRA/issues/91), [#140](https://github.com/IFPBEsp/APAE-INFRA/issues/140) e [guias Ansible](ansible/README.md) |
| ArgoCD | Mantém as Applications gerenciadas pela raiz e os recursos Kubernetes descritos por elas. O k3s e o ArgoCD compartilham a VPS e os ambientes são separados por namespace. | [Bootstrap](../ansible/roles/argocd_bootstrap/tasks/bootstrap.yml) e [fluxo GitOps](argocd/fluxo-argocd.md) |
| GitHub Actions | Executa validações, build e publicação de imagens, PRs de homologação e promoção por digest. A aplicação Ansible usa um ambiente protegido. | [Publicação e proveniência](workflows/publicacao-main-produtos.md) e [apply Ansible](workflows/ansible-apply.md) |
| Terraform | Versiona proteções de branch, labels e environments do APAE-INFRA com o módulo `github-repo-config`. Usa workspaces HCP distintos para a base `dev` e a configuração do GitHub. O provisionamento HostGator permanece via portal ou suporte, conforme #86. | [#88](https://github.com/IFPBEsp/APAE-INFRA/issues/88), [#86](https://github.com/IFPBEsp/APAE-INFRA/issues/86) e [fluxo Terraform](fluxo-terraform.md) |
| Observabilidade | A #191 registra a decisão de hospedar Prometheus, Loki, Grafana e alertas no servidor do IDE.IA, mantendo na VPS somente coleta leve. A implantação é acompanhada na #116. | [#191](https://github.com/IFPBEsp/APAE-INFRA/issues/191) e [#116](https://github.com/IFPBEsp/APAE-INFRA/issues/116) |

Os quatro produtos têm repositórios de código e publicam imagens próprias no GHCR. A instalação de workloads permanece sob responsabilidade da infraestrutura. Dependências em execução entre produtos, bancos e objetos devem ser validadas no corte.

## Como uma mudança se propaga até o cluster

1. Mudanças na infraestrutura passam por revisão na `dev` do APAE-INFRA e são promovidas para a `main` por PR. Merge na `dev` integra código e configurações para revisão.
2. Em cada produto, a publicação aprovada é construída a partir da `main` do próprio repositório. A automação receptora executa pela branch padrão do APAE-INFRA, `dev`. Valida proveniência e abre PR para a `main` do APAE-INFRA com o registro candidato e os digests no overlay `dev`.
3. A homologação valida a combinação de imagens. Um pedido explícito de promoção abre outro PR para a `main` do APAE-INFRA, preservando a combinação de digests e alterando somente os caminhos de promoção previstos.
4. A raiz `apae-root` lê `main:argocd/` e descobre Applications de `apps/dev/`, `apps/prod/` e `apps/infra/`. Cada uma das oito Applications de produto também lê a `main` e seleciona seu overlay e namespace. As Applications de infraestrutura podem usar revisões de chart ou de fonte externa fixadas separadamente.

| Ambiente | Branch lida pelo ArgoCD | Overlay | Namespace |
| --- | --- | --- | --- |
| Homologação | `main` do APAE-INFRA | `dev` | `apae-dev` |
| Produção | `main` do APAE-INFRA | `prod` | `apae-prod` |

A política aprovada no [PR #133 da #106](https://github.com/IFPBEsp/APAE-INFRA/pull/133#pullrequestreview-6150918798) é **sincronização manual da raiz e das filhas dos produtos**. Um merge na `main` pode deixar a Application em `OutOfSync` até o sync autorizado. A revisão do PR, o sync e a ativação de réplicas são etapas distintas. A [#210](https://github.com/IFPBEsp/APAE-INFRA/issues/210) propõe automação futura, primeiro em homologação, após validação pela [#209](https://github.com/IFPBEsp/APAE-INFRA/issues/209).

A raiz e os oito manifests de produtos nas revisões conferidas seguem a decisão. O [controller de Sealed Secrets](../argocd/infra/sealed-secrets.yaml) é um objeto separado, aplicado pelo Ansible na implementação da [#93](https://github.com/IFPBEsp/APAE-INFRA/issues/93), com política automática própria. Fica fora da descoberta da raiz e da política dos produtos.

## Código integrado e evidências de operação

Referência desta revisão documental em 07/12/2026: [`dev` em `d0f2ace`](https://github.com/IFPBEsp/APAE-INFRA/tree/d0f2acea270df872e05057e60872d9dac830df3f) e [`main` em `de19e7a`](https://github.com/IFPBEsp/APAE-INFRA/tree/de19e7a1c5b3ea8cda70b306a1c15d1a0d7d3ee3).

| Entrega | Código / configuração | Evidência e pendência |
| --- | --- | --- |
| k3s e ArgoCD | Ansible integrado para instalação e bootstrap. | [#118](https://github.com/IFPBEsp/APAE-INFRA/pull/118) registra nó Ready, smoke test temporário e idempotência. [#119](https://github.com/IFPBEsp/APAE-INFRA/pull/119) registra RBAC, uma Application temporária e a saúde observada da raiz. |
| Alternância e apply Ansible | Playbooks de alternância e workflow de apply protegido integram o repositório. A alternância é uma operação independente do workflow. | As [evidências da #140](../ansible/docs/runtime-mode-evidence.md) registram ida ao cluster e retorno ao Compose, preservando serviços de dados. As pendências da primeira execução acompanhada do apply estão no [#177](https://github.com/IFPBEsp/APAE-INFRA/pull/177). |
| Applications e overlays | Quatro produtos, oito Applications e overlays `dev` e `prod` na `main`. Os Deployments dos produtos declaram zero réplicas nessa revisão. | O [ensaio da #92](argocd/validacao-applications-overlays.md) sincronizou quatro Applications com zero réplicas por override de commit e reverteu ao Compose, sob a política anterior. Ainda é preciso comprovar a sincronização da revisão permanente sem override e testar os produtos em execução. |
| Publicação e promoção | Fluxo #106 integrado, com PRs por digest e autorização manual. | A correção de publicação [#208](https://github.com/IFPBEsp/APAE-INFRA/issues/208) e a validação ponta a ponta com imagens reais na [#209](https://github.com/IFPBEsp/APAE-INFRA/issues/209) estão abertas. |
| Gateway e TLS | Gateway API, NGINX Gateway Fabric e TLS com cert-manager versionados. | O [#149](https://github.com/IFPBEsp/APAE-INFRA/pull/149) registrou testes de entrada e a [#112](argocd/tls-gateway.md#evidências-da-validação-de-28112026) registrou emissão e renovação no hostname temporário. [PR #180](https://github.com/IFPBEsp/APAE-INFRA/pull/180) de rotas e [PR #182](https://github.com/IFPBEsp/APAE-INFRA/pull/182) de políticas de tráfego estavam em revisão. |
| Dados e corte | [PR #199](https://github.com/IFPBEsp/APAE-INFRA/pull/199) de PostgreSQL e [PR #203](https://github.com/IFPBEsp/APAE-INFRA/pull/203) de MinIO no k3s estavam em revisão. | Os PRs registram restauração isolada e sincronização manual com manifests de trabalho. Esses ensaios devem ser avaliados na [#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169) junto com a migração final, integridade, aceite dos usuários e recuperação da [#108](https://github.com/IFPBEsp/APAE-INFRA/issues/108). |
| Terraform e GitHub | O [#157](https://github.com/IFPBEsp/APAE-INFRA/pull/157) integra o módulo e o ambiente do GitHub. Apply e detecção de drift foram integrados à `dev` no [#152](https://github.com/IFPBEsp/APAE-INFRA/pull/152). | O #157 registra o plan de importação. A execução do Terraform e a configuração efetiva do GitHub precisam de evidência própria. Consulte o [fluxo Terraform](fluxo-terraform.md). |

Os ensaios registram o modo da VPS e a revisão usados em cada janela. O modo ativo, as réplicas disponíveis e os digests em execução no momento do corte precisam ser confirmados pelos operadores. `Synced` e `Healthy` podem descrever workloads sem réplicas.

## Documentação por fluxo

- [Visão do repositório e diretórios](../README.md#estrutura-de-diretórios)
- [Comunicação entre repositórios](fluxo-comunicacao-repositorios.md) e [releases GitOps](workflows/releases-gitops.md)
- [Instalação do k3s](../ansible/docs/k3s-access.md) e [bootstrap e recuperação do ArgoCD](../ansible/docs/argocd-bootstrap-recovery.md)
- [Alternância Compose/k3s](../ansible/docs/runtime-mode.md) e [capacidade da VPS](capacidade/01-orcamento-e-capacidade-vps.md)
- [Estratégia de backup](backup/README.md) e [documentação de observabilidade](fluxo-observabilidade.md)

O [diagrama original da visão geral](diagramas/visao-geral-arquitetura.svg) registra o desenho anterior de CI, GitOps e observabilidade. A [#191](https://github.com/IFPBEsp/APAE-INFRA/issues/191) acompanha a atualização dos diagramas para a stack no IDE.IA. O [padrão visual](diagramas/padrao-visual.md) orienta essa revisão.
