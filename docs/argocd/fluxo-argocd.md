# Fluxo do ArgoCD (GitOps)

## Visão geral

O **APAE-INFRA** centraliza a configuração declarativa da infraestrutura e dos workloads Kubernetes da APAE. Os repositórios de produto (`APAE`, `APAE-atendimento`, `APAE-gestao-escolar` e `apae-site-comemorativo`) são responsáveis pelo código, testes, construção e publicação de imagens no **GitHub Container Registry (GHCR)**. Eles **não aplicam manifestos diretamente nos clusters**.

As alterações persistentes nos workloads são propostas e revisadas no APAE-INFRA. Após o merge na branch acompanhada por cada `Application`, o ArgoCD detecta diferenças e reconcilia somente os recursos sob sua responsabilidade, de acordo com a política de sincronização do ambiente.

**Exceção deliberada:** a instalação e atualização do próprio ArgoCD e os objetos de bootstrap (`AppProject`s e `Application` raiz) são administrados pelo **Ansible**, não pelo ArgoCD. O Git permanece como fonte de configuração versionada desses objetos, mas a aplicação deles é realizada pelo playbook de bootstrap. O Terraform gerencia recursos externos com integração suportada, incluindo a configuração do repositório GitHub.

O [diagrama anterior](../diagramas/fluxo-argocd.svg) ilustra o App of Apps no estudo original. As referências vigentes estão na matriz abaixo.

> A #91 entregou o bootstrap e a #92 entregou os overlays e o ensaio inicial. A #106 integrou homologação, produção e sync manual. Consulte o [estado operacional e suas evidências](../visao-geral-arquitetura.md#código-integrado-e-evidências-de-operação).

## Divisão de responsabilidades

| Componente | Responsabilidade | Não deve gerenciar |
| --- | --- | --- |
| Terraform | Configuração do GitHub e recursos externos com integração suportada | Instalação/objetos internos do ArgoCD |
| Ansible | Instalação do k3s (issue #90); instalação, bootstrap, atualização e recuperação dos objetos de bootstrap do ArgoCD (issue #91) | Deployments, Services e Applications filhas atribuídos ao ArgoCD |
| ArgoCD | Descoberta e reconciliação das Applications filhas; recursos Kubernetes declarados por elas | Release Helm do próprio ArgoCD, `project.yaml`, `project-infra.yaml`, `project-gateway.yaml` e `app-of-apps.yaml` |
| GitHub Actions | CI dos produtos, publicação no GHCR e automações de PRs GitOps | Aplicação direta de manifests no cluster |

Nenhum recurso deve ter dois controladores concorrentes. Alterações em componentes administrados pelo Ansible exigem execução controlada do playbook; alterações em workloads administrados pelo ArgoCD devem passar pelo fluxo GitOps.

## Branch de referência e ambientes

### Decisão da issue #91: raiz do cluster único na `main`

O bootstrap do ArgoCD usa o **cluster k3s único da VPS**, compartilhado pelos ambientes com separação por namespace. O manifesto de bootstrap define a **`main` do APAE-INFRA** como referência da Application raiz `apae-root`. O [procedimento de adoção](#adoção-e-ensaio-do-auto-sync-em-homologação) trata da raiz operacional na branch do corte.

É importante distinguir três configurações:

1. **`targetRevision` da raiz:** a `main` do APAE-INFRA, onde ficam as definições das Applications filhas.
2. **`targetRevision` da filha:** branch ou revisão que contém os manifests de workload dessa Application.
3. **`source.path` da filha:** caminho do overlay Kustomize de destino, seguindo a estrutura `kubernetes/{produto}/overlays/{ambiente}` (por exemplo, `kubernetes/apae-geral/overlays/dev`).

A branch da raiz **não seleciona automaticamente** o overlay `prod`. Isso depende de cada Application filha. Da mesma forma, um commit na `main` não significa, por si só, deploy automático em produção: uma filha com sincronização manual pode detectar `OutOfSync` sem aplicar a mudança.

O ArgoCD faz reconciliação periódica e pode ser notificado por webhook, caso configurado. Push no Git não deve ser descrito como implantação imediata nem como autorização para sincronizar workloads de produção.

### Matriz de referência dos ambientes

| Ambiente | Branch GitOps de referência | Overlay Kustomize | Política esperada para workloads |
| --- | --- | --- | --- |
| Homologação | `main` | `dev` | Automática após adoção da #210 |
| Produção | `main` | `prod` | Manual, conforme #106 |

A #106 utiliza `dev` para homologação e acrescenta `prod`. Os overlays iniciais têm zero réplicas. A ativação exige definir réplicas no Git e confirmar as dependências do ambiente. A automação executa pela branch padrão da INFRA, atualmente `dev`, enquanto os manifests e registros são lidos da `main`.

## AppProjects: governança e isolamento

O [bootstrap Ansible](../../ansible/roles/argocd_bootstrap/tasks/bootstrap.yml) aplica os AppProjects no namespace `argocd`. Entre eles:

- **`apae`** (`argocd/project.yaml`): projeto das Applications dos produtos. Restringe os repositórios à origem APAE-INFRA e os destinos aos namespaces `apae-*`. As permissões versionadas estão no manifesto do AppProject.
- **`apae-infra`** (`argocd/project-infra.yaml`): projeto de infraestrutura ao qual pertence a Application raiz `apae-root`, restrito à origem APAE-INFRA, ao namespace `argocd` e ao recurso `Application`. Workloads de infraestrutura usam projetos separados para que suas permissões não se estendam ao namespace do ArgoCD.
- **`apae-gateway`** (`argocd/project-gateway.yaml`): projeto das três Applications do Gateway, com as origens APAE-INFRA e NGINX, destino somente em `nginx-gateway` e tipos explícitos de recursos. Não permite `Application`.

Os `AppProject`s limitam o que o ArgoCD pode reconciliar, mas **não substituem** o RBAC nativo do Kubernetes, as permissões de serviço ou os controles de acesso administrativo.

Exemplo de permissões iniciais dos produtos, alinhadas ao manifesto da #91:

```yaml
# argocd/project.yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: apae
  namespace: argocd
spec:
  description: Projeto GitOps dos produtos da APAE
  sourceRepos:
    - https://github.com/IFPBEsp/APAE-INFRA.git
  destinations:
    - server: https://kubernetes.default.svc
      namespace: 'apae-*'
  clusterResourceWhitelist: []
  orphanedResources:
    warn: true
```

A configuração da raiz encontra-se em `argocd/project-infra.yaml`; a do Gateway, em `argocd/project-gateway.yaml`. Alterações de permissões devem ser revisadas e aplicadas pelo Ansible.

## Padrão adotado: App of Apps

Adotamos o padrão **[App of Apps](https://argo-cd.readthedocs.io/en/stable/operator-manual/cluster-bootstrapping/)**. O Ansible cria `apae-root`, que monitora os manifests das Applications filhas no APAE-INFRA. As filhas, por sua vez, monitoram os overlays Kustomize dos produtos.

Os **dois ciclos independentes** são:

1. **Raiz:** observa as definições de Applications filhas de todos os ambientes em `argocd/apps/*/*.yaml` e mantém esses objetos registrados no cluster único. A política de sincronização dos workloads é definida em cada filha.
2. **Filhas:** observam os overlays apontados em seus respectivos `spec.source.path` e sinalizam ou aplicam diferenças conforme sua política de sincronização.

Alterar a imagem ou o digest em um overlay, sem mudar as definições das filhas, normalmente afeta apenas a reconciliação da Application filha correspondente; não altera a definição gerenciada pela raiz.

### Estrutura inicial e responsabilidades

```text
argocd/
├── app-of-apps.yaml       # Application raiz, gerenciada pelo Ansible
├── project.yaml           # AppProject dos produtos, gerenciado pelo Ansible
├── project-infra.yaml     # AppProject da raiz, gerenciado pelo Ansible
├── project-gateway.yaml   # AppProject do Gateway, gerenciado pelo Ansible
├── README.md
└── apps/
    ├── dev/              # Applications de homologação
    │   ├── apae-geral-dev.yaml
    │   ├── apae-atendimento-dev.yaml
    │   ├── gestao-escolar-dev.yaml
    │   └── site-comemorativo-dev.yaml
    ├── infra/            # Applications de infraestrutura
    └── prod/             # Applications de produção
```

A issue #92 define as Applications de desenvolvimento em `argocd/apps/dev/`. A #91 **não implanta os produtos nem cria seus overlays**. A #106 acrescenta as quatro Applications de produção em `apps/prod/`.

As [evidências da validação da issue #92](validacao-applications-overlays.md) distinguem o
teste temporário pelo commit do PR da sincronização definitiva pela `main`.

### Application raiz do cluster único

O arquivo `argocd/app-of-apps.yaml`, administrado pelo Ansible, contém a seguinte configuração de origem:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: apae-root
  namespace: argocd
spec:
  project: apae-infra
  source:
    repoURL: https://github.com/IFPBEsp/APAE-INFRA.git
    targetRevision: main
    path: argocd
    directory:
      recurse: true
      include: 'apps/*/*.yaml'
  destination:
    server: https://kubernetes.default.svc
    namespace: argocd
  syncPolicy:
    syncOptions:
      - CreateNamespace=false
```

O filtro `include: 'apps/*/*.yaml'` permite descobrir as Applications de todos os ambientes sob `argocd/apps/`, incluindo `dev` da #92 e `prod` da #106. Os objetos de bootstrap administrados pelo Ansible (`app-of-apps.yaml`, `project.yaml`, `project-infra.yaml` e `project-gateway.yaml`) ficam na raiz de `argocd/` e não correspondem ao filtro. Os manifests de instalação Helm do próprio ArgoCD também devem permanecer **fora de qualquer Application** reconciliada pelo ArgoCD.

A raiz mantém as Applications filhas registradas, enquanto cada filha define seu namespace, revisão Git, overlay e política de sincronização: automática em homologação (`dev`) após adoção da #210 e manual em produção (`prod`). As definições das filhas precisam estar na revisão acompanhada pela raiz, mesmo quando seus workloads acompanham outra revisão. Enquanto não houver arquivos correspondentes ao filtro nessa revisão, a raiz não terá filhas a descobrir. A separação lógica por namespace não substitui RBAC e políticas de rede.

**Atenção antes de aplicar o filtro em uma raiz já ativa:** com `prune: true`, Applications filhas anteriormente gerenciadas pela raiz e agora excluídas podem ser removidas da reconciliação. É necessário inspecionar os recursos atualmente gerenciados e validar o efeito da mudança antes de sincronizar.

### Application filha de produção

Exemplo do [manifesto do APAE Geral](../../argocd/apps/prod/apae-geral-prod.yaml), com sync manual.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: apae-geral-prod
  namespace: argocd
spec:
  project: apae

  source:
    repoURL: https://github.com/IFPBEsp/APAE-INFRA.git
    targetRevision: main
    path: kubernetes/apae-geral/overlays/prod

  destination:
    server: https://kubernetes.default.svc
    namespace: apae-prod

  syncPolicy:
    syncOptions:
      - CreateNamespace=false
```

### Evolução futura: ApplicationSet

Caso a quantidade de serviços e ambientes torne a manutenção manual repetitiva, poderá ser avaliado o uso de `ApplicationSet`, com geradores Git e templates versionados. A migração exige revisão de ownership, política de exclusão e identificação dos ambientes; não faz parte da #91.

## De onde cada Application lê os manifests

Os manifests comuns residem em diretórios base e as diferenças são definidas por overlays Kustomize:

```text
kubernetes/
├── apae-geral/
│   ├── base/
│   └── overlays/
│       └── dev/
├── apae-atendimento/
│   ├── base/
│   └── overlays/
│       └── dev/
└── site-comemorativo/
    ├── base/
    └── overlays/
        └── dev/

# Cada um dos quatro produtos também possui overlays/prod/ na #106.
# Gestão Escolar utiliza kubernetes/gestao-escolar/.
```

O overlay define características específicas do ambiente, como namespace, réplicas, referências de imagem por digest e configurações não sensíveis. A estratégia de Sealed Secrets foi integrada na [#93](https://github.com/IFPBEsp/APAE-INFRA/issues/93).

Não é necessário duplicar todos os manifests base entre ambientes. Cada Application deve apontar para **um overlay compatível com o cluster onde está instalada**.

## Política de sincronização

| Recurso/ambiente | Política | Justificativa |
| --- | --- | --- |
| Application raiz (`apae-root`) | Manual | Mantém as **definições** das Applications filhas; exige revisão do conjunto descoberto antes de habilitar o fluxo |
| Applications filhas de homologação (`dev`) | Automático após adoção da #210 | PR revisado e integrado à `main` antes do deploy. Validação e aprovação antes da promoção |
| Applications filhas de produção | Manual, conforme #106 | Revisão humana obrigatória antes do deploy |
| Application de bootstrap Sealed Secrets | Automático, conforme #93 | Controller de infraestrutura administrado pelo Ansible fora da raiz |

`prune` automático na raiz pode **remover uma Application filha** quando seu manifesto sair do Git ou deixar de corresponder ao filtro de descoberta. Isso pode ter efeitos nos workloads dependendo das finalizers e configurações de deleção. Exclusões de filhas devem ser revisadas como mudanças potencialmente destrutivas.

O [PR #133](https://github.com/IFPBEsp/APAE-INFRA/pull/133#pullrequestreview-6150918798) adotou inicialmente sync manual nos dois ambientes. A [#210](https://github.com/IFPBEsp/APAE-INFRA/issues/210) versiona primeiro a automação nas quatro filhas de homologação, com `prune: false`, `allowEmpty: false` e `selfHeal: false`. Isso mantém a remoção de recursos fora do auto-sync e evita reaplicação motivada somente por alterações no cluster. Uma nova revisão Git pode reaplicar os manifests. A proteção dos volumes de dados segue na [#184](https://github.com/IFPBEsp/APAE-INFRA/issues/184).

## Adoção e ensaio do auto-sync em homologação

### Adotar a política com a raiz na branch do corte

No corte da [#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169), a raiz
operacional e as filhas de produção acompanham `deploy/k3s-cutover-169`.
As quatro filhas de homologação já leem a `main`. A promoção da #210 para
`main` disponibiliza a política versionada, mas a raiz ainda precisa aplicá-la
às quatro filhas que gerencia. O manifesto de bootstrap ainda declara
`main`; reaplicá-lo nesse ponto pode desfazer a revisão da raiz usada no corte.

1. Antes da janela autorizada, registrar o modo k3s, nó `Ready`, saúde do Argo CD,
   revisão da raiz, revisão e caminho das filhas e digests de produção. Conferir
   que as quatro filhas de homologação leem `main`, usam `overlays/dev` e
   destinam os recursos a `apae-dev`.
2. Depois da revisão e da promoção do patch para a `main`, abrir um PR para
   `deploy/k3s-cutover-169` com os mesmos blocos de política nos quatro arquivos
   de `argocd/apps/dev/`. Conferir que o diff de toda a revisão a adotar altera
   somente essas políticas. Preservar o destino da raiz, as revisões e os caminhos
   de produção, os recursos de dados e o Gateway. Efetuar a adoção após a
   preparação do ambiente de homologação descrita abaixo.
3. Na raiz `apae-root`, conferir o diff da revisão aprovada e sincronizar
   manualmente somente os quatro recursos `Application` de homologação, com
   prune desmarcado. Conferir a política resultante nas quatro filhas e comparar
   as revisões, paths e digests de produção com o registro do passo 1.
   Os próximos PRs de workload em homologação exigem apenas revisão e merge no Git.
4. A mudança da raiz e das filhas de produção para a `main` depende da
   reconciliação do corte na #169. Antes dessa troca, integrar os manifests
   operacionais de dados, Gateway, TLS, rotas e produtos, comparar o conjunto
   renderizado com a revisão operacional e revisar separadamente a mudança do
   bootstrap Ansible. A ativação do auto-sync de produção exige um PR posterior
   ao ensaio da #210 e o aceite operacional do corte.

### Preparar e comprovar o rollout

Em 8 de dezembro de 2026, um ensaio isolado com k3s v1.31.5+k3s1 e o
controlador Argo CD v3.5.5 verificou as quatro políticas com overlays e
imagens NGINX de teste. Para cada aplicação, o Argo CD aplicou automaticamente
a revisão inicial (`15ecd16`), a atualização (`e01f7b4`) e o revert
(`c960214`). As 12 sincronizações concluíram com sucesso, as aplicações
ficaram `Synced` e `Healthy` em todas as fases e os `imageID` dos pods
confirmaram o retorno ao digest inicial. A raiz recebeu um sync inicial para
adotar as filhas. O ensaio com as imagens reais dos produtos, as verificações
funcionais e a adoção em produção seguem os passos abaixo.

- Os overlays `dev` começam com zero réplicas. Um teste nessas condições
  demonstra reconciliação de manifests, sem evidência de rollout. Os sete
  Deployments com imagem prevista no fluxo pedem, juntos, 1.280 MiB de memória
  para uma réplica cada, antes de bancos, Argo CD e réplicas extras do rollout.
  A checagem operacional de referência encontrou cerca de 452 MiB disponíveis
  sem swap. Priorizar um cluster de homologação isolado ou comprovar capacidade
  de CPU, memória e disco para ensaiar sem afetar produção.
- Revisar a renderização e preparar credenciais GHCR, Secrets de runtime,
  banco e armazenamento exclusivos de homologação com dados de teste,
  permissões e conectividade restritas. Aprovar migrations e tarefas de
  fundo no ambiente de teste. Usar hostnames, TLS e rotas próprios de
  homologação quando o teste exigir tráfego externo. Um namespace separado
  por si só não impede acesso a PostgreSQL, MinIO ou integrações de produção.
  Manter `management-app` em zero enquanto não houver imagem publicada.
- Depois dos pré-requisitos da [#208](https://github.com/IFPBEsp/APAE-INFRA/issues/208),
  usar o PR de candidato da [#209](https://github.com/IFPBEsp/APAE-INFRA/issues/209)
  para fixar digests reais no overlay `dev`. Por PR revisado, habilitar as
  réplicas necessárias no ambiente de teste e estabelecer uma versão inicial
  saudável, com a combinação de digests registrada. Manter essa versão no
  registry durante o ensaio de reversão.
- Mesclar o PR do próximo candidato na `main` da INFRA. Aguardar auto-sync
  sem sincronizar a filha manualmente. Registrar, por produto, PR e SHA
  efetivamente aplicado (`status.operationState.syncResult.revision`),
  a origem automática da operação
  (`status.operationState.operation.initiatedBy.automated`), `Synced`, `Healthy`,
  resultado do rollout e imagens desejadas e em execução. Conferir
  `Deployment.spec.template.spec.containers[].image` e
  `Pod.status.containerStatuses[].imageID` de todas as réplicas novas e fazer
  validação funcional. Se o digest fixado identificar um índice OCI, conferir
  se o digest de runtime corresponde ao manifesto da plataforma desse índice.
- Abrir e revisar um PR com o revert da mudança de imagem para a versão
  inicial conhecida. Repetir a coleta após o merge e confirmar o retorno da
  combinação anterior, sem sync manual da filha. Usar dados de teste e
  versões compatíveis com o schema, pois reverter a imagem não reverte dados
  nem migrations.
- Para retornar ao sync manual, reverter a política por PR nas revisões que
  a receberam e repetir a sincronização seletiva da raiz, sem prune. Conferir
  que a política foi removida das quatro filhas. Esse revert altera a política;
  para recuperar uma versão de workload, reverter também o PR de imagem.

## Publicação de imagens, homologação e promoção — issue #106

A automação de imagens usa **GitHub Actions e PRs no APAE-INFRA**, e não o ArgoCD Image Updater dentro do cluster. O fluxo integrado na #106 é:

1. Um merge na `main` do **repositório do produto** aciona testes, build e scan.
2. As imagens aprovadas são publicadas no GHCR com tag `sha-<commit>` e digest.
3. O processo registra produto, commit, workflow e digests da combinação publicada, inclusive frontend/backend quando aplicável.
4. Uma automação verifica a proveniência da imagem e abre um **PR** atualizando o overlay de homologação no APAE-INFRA; não altera diretamente produção.
5. Após revisão e merge na `main` da INFRA, a Application de homologação sincroniza automaticamente quando a política da #210 estiver aplicada. A validação funcional e a aprovação da promoção continuam explícitas.
6. Uma promoção explícita gera outro PR com **os mesmos digests validados**, sem novo build.
7. Após aprovação e merge do PR de promoção, o ArgoCD de produção identifica a alteração no overlay `prod`. O deploy ocorre apenas após **sync manual**.
8. O registro versionado da combinação aprovada permite auditoria e rollback para uma versão previamente validada.

Publicações de outras branches podem continuar existindo para desenvolvimento, mas **não participam automaticamente do fluxo de promoção para produção**. É essencial distinguir a `main` dos repositórios dos produtos (origem dos builds) da `main` do APAE-INFRA (origem dos manifests aprovados).

### Mudanças em configurações e manifests

Mudanças diretas no APAE-INFRA seguem o mesmo princípio: PR, revisão, merge e detecção de `OutOfSync` nas Applications afetadas. Após a adoção da #210, o merge na `main` da INFRA aciona o deploy de mudanças em homologação. Em produção, o sync segue manual na revisão operacional.

### Como o ArgoCD atualiza workloads

Quando uma Application filha é sincronizada, o ArgoCD aplica os manifests renderizados do overlay. Uma atualização de imagem em um Deployment normalmente produz um rolling update, respeitando a estratégia de rollout configurada. No primeiro deploy, os recursos são criados; nos seguintes, podem ser atualizados, mantidos ou removidos conforme as diferenças aprovadas.

## Bootstrap, operação e recuperação do ArgoCD — issue #91

O playbook `ansible/playbooks/argocd.yml` utiliza a role `ansible/roles/argocd_bootstrap/`, executada por SSH na VPS. As operações Kubernetes usam o **kubeconfig local do k3s** (`/etc/rancher/k3s/k3s.yaml`) e a API local (`https://127.0.0.1:6443`), sem copiar o kubeconfig para runners nem exigir exposição pública da API Kubernetes.

O bootstrap segue esta sequência:

1. Verificar a disponibilidade do cluster e do kubeconfig.
2. Instalar/verificar o Helm com versão fixada e verificação de integridade.
3. Instalar/atualizar o chart oficial do ArgoCD com versões fixadas e recursos adequados à VPS.
4. Aguardar o estado de saúde dos componentes e o estabelecimento dos CRDs `Application`, `AppProject` e `ApplicationSet`.
5. Configurar as senhas do administrador e da conta `apae-leitura` via Ansible Vault, associar explicitamente a conta ao papel `apae-readonly` e manter a política padrão vazia. Proteger os valores sensíveis e remover a senha administrativa inicial após a substituição.
6. Aplicar pelo Ansible os namespaces, AppProjects, a Application raiz e objetos de infraestrutura do bootstrap.
7. Validar acesso por port-forward, sincronização de uma Application de teste e idempotência.

O acesso ao ArgoCD é interno ao cluster (`ClusterIP`), disponibilizado por port-forward para administradores autorizados. Credenciais nunca devem ser versionadas, expostas em logs ou artefatos. Como o repositório APAE-INFRA é público, o ArgoCD pode consumi-lo via HTTPS anônimo de **somente leitura**, sem token Git desnecessário. A política de Secrets dos workloads é a da #93.

Antes de executar um upgrade, confirmar compatibilidade de versões, backup do estado do cluster e dos objetos de bootstrap, configuração de rollback e saúde do cluster. Em caso de recuperação, o Ansible reaplica os componentes sob sua responsabilidade; o ArgoCD retoma a reconciliação dos workloads atribuídos a ele. Consulte o [guia de recuperação](../../ansible/docs/argocd-bootstrap-recovery.md) e a manutenção controlada da #117.

> O [PR #119](https://github.com/IFPBEsp/APAE-INFRA/pull/119) registra uma validação real do bootstrap e uma Application temporária. A sincronização permanente sem override e o funcionamento dos produtos devem ser confirmados conforme [as evidências da #92](validacao-applications-overlays.md) e o corte na [#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169).

## Evolução futura: VPS e clusters separados

O escopo atual da #90 e da #91 utiliza **uma VPS e um cluster k3s**, com ambientes separados por namespace e uma raiz que descobre todas as Applications em `apps/`. Clusters separados são uma possibilidade futura, dependente de decisão arquitetural específica.

Se essa separação for aprovada, será necessário definir inventários e bootstrap por cluster, distribuição das Applications entre as raízes, filtros de descoberta próprios, AppProjects, credenciais e conectividade administrativa. O filtro atual `apps/*/*.yaml` atende ao cluster compartilhado; não deve ser replicado em clusters separados sem revisar os destinos e o conjunto de Applications gerenciadas por cada raiz.

## Observabilidade

A [#191](https://github.com/IFPBEsp/APAE-INFRA/issues/191) registra a stack central de métricas, logs, painéis e alertas no servidor do IDE.IA. A VPS executará somente agentes leves de coleta. A implantação é acompanhada na [#116](https://github.com/IFPBEsp/APAE-INFRA/issues/116).

## Referências

- [Issue #91 — Instalar e configurar o ArgoCD com Ansible](https://github.com/IFPBEsp/APAE-INFRA/issues/91)
- [Issue #92 — Applications e overlays por ambiente](https://github.com/IFPBEsp/APAE-INFRA/issues/92)
- [Issue #93 — Gestão de Secrets](https://github.com/IFPBEsp/APAE-INFRA/issues/93)
- [Issue #106 — Homologação e promoção de imagens](https://github.com/IFPBEsp/APAE-INFRA/issues/106)
- [Issue #117 — Manutenção controlada e contingência](https://github.com/IFPBEsp/APAE-INFRA/issues/117)
- [Documentação oficial — App of Apps](https://argo-cd.readthedocs.io/en/stable/operator-manual/cluster-bootstrapping/)
- [Diagrama do Fluxo do ArgoCD (SVG)](../diagramas/fluxo-argocd.svg)
- [Diagrama editável no Excalidraw](../diagramas/fluxo-argocd.excalidraw)

O procedimento de aprovação, promoção e rollback está em [Releases GitOps](../workflows/releases-gitops.md).
