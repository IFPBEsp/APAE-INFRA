# APAE-INFRA

Infraestrutura como código, automação de CI/CD e configuração GitOps dos sistemas da APAE.

## Como a infraestrutura funciona

- **Ansible** configura a VPS HostGator, instala o k3s de nó único, faz o bootstrap do ArgoCD e opera a alternância controlada entre Compose e k3s.
- **ArgoCD** lê a `main` do APAE-INFRA. A raiz registra Applications filhas e cada filha aplica seu overlay mediante sincronização manual. Os overlays `dev` e `prod` representam homologação e produção.
- **GitHub Actions** valida mudanças, publica imagens no GHCR e abre PRs GitOps. O fluxo de promoção reutiliza os digests homologados.
- **Terraform** versiona configurações do repositório GitHub e mantém o state no HCP Terraform. A VPS atual é administrada com Ansible.

A [visão geral da arquitetura](docs/visao-geral-arquitetura.md) reúne as decisões vigentes, a revisão integrada em cada branch e as evidências de operação. Os manifests de produto ainda declaram zero réplicas. O corte definitivo para k3s é acompanhado na [#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169).

## Repositórios orquestrados

- [APAE](https://github.com/IFPBEsp/APAE)
- [APAE-atendimento](https://github.com/IFPBEsp/APAE-atendimento)
- [APAE-gestao-escolar](https://github.com/IFPBEsp/APAE-gestao-escolar)
- [apae-site-comemorativo](https://github.com/IFPBEsp/apae-site-comemorativo)

## Estrutura de diretórios

| Caminho | Conteúdo |
| --- | --- |
| [`.github/workflows/`](.github/workflows/) | Validação, build, publicação, promoção e aplicação protegida |
| [`ansible/`](ansible/) | Playbooks, roles, inventários e procedimentos da VPS |
| [`argocd/`](argocd/) | Bootstrap declarativo, AppProjects e Applications por ambiente e infraestrutura |
| [`docker/`](docker/) | Dockerfiles e configuração de containers |
| [`kubernetes/`](kubernetes/) | Bases e overlays Kustomize dos produtos e componentes de infraestrutura |
| [`monitoring/`](monitoring/) | Guias e referências de observabilidade |
| [`terraform/`](terraform/) | Configurações do GitHub, módulos e backends do HCP Terraform |
| [`tests/`](tests/) | Testes locais da automação e dos manifests |
| [`docs/`](docs/README.md) | Índice de guias operacionais, estudos, workflows e decisões |

O padrão Kustomize mantém configurações comuns em `kubernetes/{produto}/base/` e diferenças por ambiente em `overlays/dev/` e `overlays/prod/`. Cada Application seleciona o caminho do overlay e o namespace de destino.

## Como contribuir

Consulte [CONTRIBUTING.md](CONTRIBUTING.md) para branches, commits e Pull Requests.
