# Terraform — arquitetura GitOps e escopo na HostGator

Este diretório contém o estudo arquitetural da issue #59 e sua atualização para a VPS HostGator na issue #86.

O [fluxo Terraform](../fluxo-terraform.md) descreve o estado integrado. Inclui backend remoto no HCP Terraform, configuração do GitHub pela #88 e workflows de apply protegido e drift pela #89. A #86 delimita o uso do Terraform a recursos externos com integração suportada e deixa a configuração da VPS, o k3s e o bootstrap do ArgoCD com o Ansible.

Os documentos 01, 02, 03 e 04 preservam a análise conceitual da issue #59. Menções a provedores e infraestrutura fundacional nesses textos não confirmam contratação nem suporte da HostGator.

A decisão sobre o backend remoto é o HCP Terraform Free, conforme a issue #87. Referências históricas do [documento 03](03-bootstrap-state-locking-e-drift.md) a Contabo e à escolha de backend não substituem essa decisão nem a delimitação atual da HostGator.

## Pergunta central

> **Como aplicar GitOps ao ciclo de vida da infraestrutura Terraform da APAE e qual deve ser o papel do ArgoCD nesse fluxo?**

O objetivo desta documentação é sustentar uma decisão arquitetural. Ela não descreve toda a implementação futura do Terraform nem substitui runbooks, documentação operacional ou issues específicas de execução.

## Escopo do estudo

O estudo cobre:

- GitOps aplicado ao Terraform;
- responsabilidades de Git, Terraform, GitHub Actions, ArgoCD e Kubernetes;
- alternativas arquiteturais;
- problema de bootstrap;
- separação entre infraestrutura fundacional e complementar;
- Terraform State remoto;
- locking e concorrência;
- drift detection;
- segurança necessária para avaliar as alternativas;
- separação entre ambientes;
- ciclo `plan` / `review` / `apply`;
- falhas parciais e rollback em nível conceitual;
- decisão arquitetural;
- um ADR consolidando a decisão;
- próximos passos que deverão virar issues próprias.

## Fora do escopo

O estudo original #59 não definiu os itens abaixo. A issue #86 delimita o papel do Ansible e do k3s. A lista abaixo preserva o escopo do estudo original. Para saber quais entregas foram integradas e validadas, consulte o [estado operacional](../visao-geral-arquitetura.md#código-integrado-e-evidências-de-operação).

- implementação do `terraform apply`;
- implementação do backend remoto HCP Terraform (issue #87);
- configuração do bucket/state;
- implementação de módulos Terraform;
- provisionamento real da VPS ou de outros provedores;
- implementação do k3s e homologação de capacidade (issue #90);
- playbooks Ansible para o host e sua validação e aplicação protegida (issues #90, #109 e #110, conforme ADR 004);
- instalação do ArgoCD e bootstrap com AppProjects e Application raiz pelo Ansible (issue #91);
- implementação de Gateway, DNS/TLS e rotas HTTP/HTTPS (issues #111, #112 e #113, conforme ADR 003);
- TFLint, Checkov, OPA ou outra estratégia de Policy as Code;
- `terraform test` ou framework de testes;
- Vault, External Secrets ou secret manager;
- disaster recovery detalhado;
- RTO/RPO;
- runbooks operacionais;
- upgrades de Kubernetes, ArgoCD ou VPS;
- política completa de backup;
- implementação de Terraform Operator ou Crossplane.

Esses assuntos podem ser derivados da decisão arquitetural, mas devem ser tratados em issues próprias.

## Documentos

1. [`01-contexto-e-principios.md`](./01-contexto-e-principios.md)
2. [`02-alternativas-arquiteturais.md`](./02-alternativas-arquiteturais.md)
3. [`03-bootstrap-state-locking-e-drift.md`](./03-bootstrap-state-locking-e-drift.md)
4. [`04-seguranca-ambientes-e-ciclo-terraform.md`](./04-seguranca-ambientes-e-ciclo-terraform.md)
5. [`05-decisao-arquitetural.md`](./05-decisao-arquitetural.md)
6. [`06-conclusao-e-proximos-passos.md`](./06-conclusao-e-proximos-passos.md) — capacidades da VPS, escopo da issue #86, responsabilidades e pendências de validação

### Documentos complementares

Fora do estudo da issue #59:

- [`07-analise-estatica-e-excecoes.md`](./07-analise-estatica-e-excecoes.md): TFLint e Trivy nos PRs e como tratar exceções (issue #85).
- [`08-repositorios-de-aplicacao.md`](./08-repositorios-de-aplicacao.md): labels, proteções e environments dos repositórios de aplicação no módulo `github-repo-config` (issue #161).

## Operação

- [Ambiente e módulo de configuração do GitHub](../../terraform/environments/github/README.md)
- [Validação Terraform em PRs](../workflows/terraform-validate.md)
- [Apply protegido e detecção de drift](04-seguranca-ambientes-e-ciclo-terraform.md#13-pipeline-de-apply-com-aprovação-manual)
