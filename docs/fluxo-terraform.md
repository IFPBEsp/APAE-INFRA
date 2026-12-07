# Fluxo e Arquitetura do Terraform — APAE-INFRA

## Visão Geral

O Terraform gerencia recursos externos ao host com integração suportada. A [#88](https://github.com/IFPBEsp/APAE-INFRA/issues/88) integrou a configuração do repositório APAE-INFRA no GitHub. O Ansible configura a VPS HostGator existente, o k3s e o bootstrap do ArgoCD. O provisionamento pelo portal ou suporte do provedor permanece fora do Terraform, conforme a [#86](https://github.com/IFPBEsp/APAE-INFRA/issues/86).

O [diagrama do estudo](diagramas/fluxo-terraform.svg) registra a divisão conceitual. A estrutura e o fluxo vigentes estão descritos abaixo.

## Organização de Módulos

O módulo [`github-repo-config`](../terraform/modules/github-repo-config/README.md), adicionado no [PR #157](https://github.com/IFPBEsp/APAE-INFRA/pull/157), declara proteções de branch, labels e environments para repositórios existentes. O ambiente [`github`](../terraform/environments/github/README.md) o instancia para o APAE-INFRA usando o provider GitHub, autenticação via GitHub App e imports declarativos. O PR registra um plan sem exclusões. A adoção efetiva pelo state e as configurações ativas devem ser conferidas no HCP Terraform e no GitHub.

O [PR #177](https://github.com/IFPBEsp/APAE-INFRA/pull/177) acrescenta as proteções desejadas do environment `production` para o apply Ansible. O [guia de apply Ansible](workflows/ansible-apply.md) descreve a verificação das proteções e a primeira execução acompanhada.

## Separação por Ambiente

| Caminho | Workspace HCP Terraform | Escopo |
| --- | --- | --- |
| [`terraform/environments/dev/`](../terraform/environments/dev/) | `apae-infra-dev` | Configuração do backend remoto da #87. A raiz contém o backend e é o alvo fixo do workflow de apply da #89. |
| [`terraform/environments/github/`](../terraform/environments/github/) | `apae-infra-github` | Configuração declarativa do repositório GitHub, com execução remota documentada no HCP Terraform. |

Os ambientes Terraform têm escopo próprio. No k3s, homologação e produção são selecionadas pelos overlays `dev` e `prod`, conforme o [fluxo do ArgoCD](argocd/fluxo-argocd.md).

## Terraform State

O [PR #101](https://github.com/IFPBEsp/APAE-INFRA/pull/101) registra a configuração e a validação do backend `dev` no HCP Terraform, com state remoto e locking. Em operações que alteram state, conferir o workspace, manter o locking habilitado e tratar falhas de obtenção do lock antes de repetir a execução.

## Fluxo de plan/apply

1. O [workflow de validação](workflows/terraform-validate.md) verifica mudanças em Terraform nos PRs, incluindo formatação, validação, análise estática e plan quando aplicável.
2. O [PR #152 da #89](https://github.com/IFPBEsp/APAE-INFRA/pull/152) integrou à `dev` [apply protegido](../.github/workflows/terraform-apply.yml) e [detecção de drift](../.github/workflows/terraform-drift.yml). Na revisão analisada, esses workflows ainda aguardavam promoção para a `main`.
3. O workflow de apply aceita somente `main`, trabalha em `terraform/environments/dev`, separa plan e apply, aplica o plano cifrado após aprovação e serializa execuções. O ambiente `github` segue o procedimento do seu workspace.
4. A rotina de drift verifica estados com plan de atualização, gera apontamento quando encontra divergência e exige análise antes de qualquer correção. Os requisitos de configuração e execução estão no [guia da #89](terraform/04-seguranca-ambientes-e-ciclo-terraform.md#13-pipeline-de-apply-com-aprovação-manual).

A presença de código ou environments no GitHub e a aprovação de um plan são evidências de etapas distintas. Para confirmar mudanças aplicadas, verifique o resultado da execução e o estado resultante.
