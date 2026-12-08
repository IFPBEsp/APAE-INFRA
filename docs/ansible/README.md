# Estudo de Ansible para gerenciamento da VPS

Este diretório reúne o estudo arquitetural da adoção do **Ansible** no projeto APAE-INFRA.

O objetivo é definir como o Ansible participa do gerenciamento da VPS HostGator, quais responsabilidades pertencem ao Terraform, ao GitHub Actions e ao ArgoCD, e como evoluir para uma operação reproduzível, idempotente e segura.

## Implementação e operação

O repositório tem playbooks e roles para o host, o k3s, o bootstrap do ArgoCD
e a alternância Compose/k3s. Os [PRs #118](https://github.com/IFPBEsp/APAE-INFRA/pull/118)
e [#119](https://github.com/IFPBEsp/APAE-INFRA/pull/119) registram a validação
do k3s e do ArgoCD em janela operacional. O
[workflow de apply protegido](../workflows/ansible-apply.md) foi integrado
separadamente. Seu primeiro apply acompanhado depende das verificações
listadas no guia.

- [Playbooks e procedimentos operacionais](../../ansible/)
- [Acesso e verificação do k3s](../../ansible/docs/k3s-access.md)
- [Upgrade controlado do k3s](../../ansible/docs/k3s-upgrade.md)
- [Bootstrap e recuperação do ArgoCD](../../ansible/docs/argocd-bootstrap-recovery.md)
- [Alternância Compose/k3s](../../ansible/docs/runtime-mode.md) e [evidências](../../ansible/docs/runtime-mode-evidence.md)
- [Estado operacional e etapas do corte](../visao-geral-arquitetura.md#código-integrado-e-evidências-de-operação)

## Documentos

1. [Contexto e requisitos](./01-contexto-e-requisitos.md)
2. [Comparação das alternativas](./02-comparacao-das-alternativas.md)
3. [Divisão de responsabilidades](./03-divisao-de-responsabilidades.md)
4. [Bootstrap da VPS](./04-bootstrap-da-vps.md)
5. [Secrets, SSH e segurança](./05-secrets-ssh-e-seguranca.md)
6. [Fluxo GitHub Actions + Ansible](./06-fluxo-github-actions-e-ansible.md)
7. [Arquitetura proposta e próximos passos](./07-arquitetura-proposta-e-proximos-passos.md)

## Ordem recomendada de leitura

A leitura foi dividida em documentos curtos para separar contexto, alternativas, responsabilidades, bootstrap, segurança e operação:

```text
01 → 02 → 03 → 04 → 05 → 06 → 07
```

O documento **07** consolida a arquitetura proposta e as decisões que orientam a implementação.

A decisão está registrada no [ADR 004 — Adoção de Ansible com GitHub Actions](../adr/004-adocao-ansible-github-actions.md).

## Arquitetura consolidada

A topologia do modo cluster utiliza uma VPS HostGator com cluster **k3s single-node**. A entrada pública HTTP/HTTPS usa pelo **NGINX Gateway Fabric**, mediante recursos **Gateway API**, sem exigir um NGINX adicional instalado no host.

```text
Internet / DNS
      |
      | HTTPS :443 (e HTTP :80 para redirecionamento)
      v
VPS HostGator — k3s single-node
      |
      v
NGINX Gateway Fabric
      | TLS e processamento HTTP/HTTPS
      v
Gateway / HTTPRoute
      |
      v
Services ClusterIP
      |
      v
Aplicações APAE
```

A implantação do Gateway atende 80/443 no k3s. Os ensaios e as validações pendentes de entrada pública estão no [guia Gateway Fabric](../argocd/nginx-gateway-fabric.md) e no [runbook TLS](../argocd/tls-gateway.md). O modo Compose tem operação e renovação TLS próprias, descritas no [guia da alternância](../../ansible/docs/runtime-mode.md).

## Escopo do Ansible

O estudo considera principalmente:

- configuração e manutenção do sistema operacional da VPS;
- usuários administrativos, SSH, privilégios, pacotes, diretórios e serviços do host;
- firewall local e validação da conectividade do k3s, sem presumir que o UFW sozinho bloqueia NodePorts;
- instalação, configuração, versionamento e manutenção do **k3s single-node**, conforme a [issue #90](https://github.com/IFPBEsp/APAE-INFRA/issues/90);
- bootstrap inicial do **ArgoCD**, incluindo AppProject e Application raiz, enquanto esses objetos permanecerem fora do caminho reconciliado;
- agentes e serviços de observabilidade executados diretamente no host;
- automação e aprovação de mudanças com **GitHub Actions + Ansible**;
- procedimentos de recuperação, backups, validação e intervenções emergenciais controladas.

## Divisão de responsabilidades

| Ferramenta | Responsabilidade principal |
| --- | --- |
| **Terraform** | Recursos externos da infraestrutura, somente quando houver API/provider compatível com o plano HostGator; disponibilidade ainda a confirmar. |
| **cloud-init** | Acesso inicial em novas instâncias, apenas se o provedor oferecer suporte a user-data. |
| **Ansible** | Configuração do host, firewall local, instalação e manutenção do k3s e bootstrap do ArgoCD. |
| **GitHub Actions** | Validação, orquestração e aprovação de execuções Ansible; não gerencia diretamente o estado da VPS. |
| **ArgoCD** | Reconciliação das Applications filhas e dos componentes Kubernetes, incluindo Gateway API, NGINX Gateway Fabric, cert-manager e workloads, com permissões e ordem de implantação adequadas. |

O AppProject e a Application raiz permanecem sob responsabilidade do bootstrap Ansible enquanto estiverem excluídos da reconciliação do ArgoCD. A divisão de responsabilidades foi delimitada na [issue #86](https://github.com/IFPBEsp/APAE-INFRA/issues/86).

## Fluxo de aplicação em produção

As alterações passam por validações estáticas em Pull Requests para `dev`. Um merge em `dev` **não executa mudanças na VPS de produção**.

A aplicação em produção somente poderá utilizar código integrado à branch `main`, com restrição de branch no GitHub Environment `production`, aprovação de responsáveis autorizados e credenciais fornecidas exclusivamente ao job de apply. Execuções manuais por `workflow_dispatch` devem respeitar as mesmas restrições.

O mecanismo detalhado está no [documento 06](./06-fluxo-github-actions-e-ansible.md).

## Fora do escopo do Ansible

O Ansible **não** será responsável pela reconciliação contínua dos workloads Kubernetes nem pela configuração direta das rotas HTTPRoute. Esses recursos pertencem ao ArgoCD após o bootstrap.

Também não assumirá o gerenciamento contínuo de certificados TLS do Gateway: o modo cluster usa cert-manager dentro do Kubernetes.

O Terraform não deve ser considerado capaz de provisionar os recursos da HostGator sem confirmação de integração suportada. A criação manual de recursos não automatizáveis deverá ser registrada como exceção operacional.

## Referências relacionadas

- [Estudo de NGINX e Gateway API](../nginx/README.md)
- [Fluxo do ArgoCD](../argocd/fluxo-argocd.md)
- [Issue #59 — Estudo de Terraform e ArgoCD](https://github.com/IFPBEsp/APAE-INFRA/issues/59)
- [Issue #60 — Arquitetura NGINX e proxy reverso](https://github.com/IFPBEsp/APAE-INFRA/issues/60)
- [Issue #86 — Divisão de responsabilidades](https://github.com/IFPBEsp/APAE-INFRA/issues/86)
- [Issue #90 — k3s single-node](https://github.com/IFPBEsp/APAE-INFRA/issues/90)

## Resultado do estudo

> **Terraform gerencia recursos externos quando suportado; Ansible configura a VPS, instala o k3s e realiza o bootstrap do ArgoCD; GitHub Actions controla as execuções; ArgoCD reconcilia os componentes Kubernetes e o Gateway API.**
