# Homologação, promoção e rollback de releases

O resultado da revisão local e as configurações pendentes de ativação estão em
[Validação local da issue #106](validacao-local-issue106.md).

## Branches, ambientes e aprovação

A `main` do APAE-INFRA contém os manifests reconciliados pelo ArgoCD e os
registros de releases. As mudanças de implementação continuam passando por
`dev` e pela promoção da infraestrutura para `main` antes da ativação.
O nome do overlay `dev` identifica homologação, não uma branch de origem.

| Produto no payload | Diretório Kubernetes | Imagens da release |
| --- | --- | --- |
| `apae-geral` | `apae-geral` | frontend + backend |
| `apae-atendimento` | `apae-atendimento` | frontend + backend |
| `apae-gestao-escolar` | `gestao-escolar` | frontend + backend |
| `site-comemorativo` | `site-comemorativo` | imagem única |

Todos os PRs de atualização de homologação, registro de aprovação, promoção e
rollback têm como destino `main`. Uma notificação comum altera `overlays/dev` e
o registro candidato por PR; não altera `overlays/prod`. Durante o corte, a
mesma execução grava os digests verificados em `overlays/cutover` na branch
`deploy/k3s-cutover-169`, sem PR (veja
[Produção automática durante o corte](#produção-automática-durante-o-corte)).
As tags `sha-<7 primeiros caracteres do commit>` servem para consulta. Os
overlays e a promoção usam os digests completos.

Os manifests de referência usam `targetRevision: main`. A raiz e as
Applications de produção mantêm sync manual. As quatro Applications de
homologação usam auto-sync após
[adoção da política da #210](../argocd/fluxo-argocd.md#adoção-e-ensaio-do-auto-sync-em-homologação).
Os workflows de release abrem PRs para revisão humana e o ArgoCD acompanha a
revisão aprovada no Git. A revisão efetiva de produção durante o corte está no
procedimento de adoção.

## Configuração dos GitHub Apps e environments

| Local | Environment | Credenciais |
| --- | --- | --- |
| Cada produto | `gitops-dispatch` | variável `GITOPS_DISPATCH_APP_ID`; secret `GITOPS_DISPATCH_APP_PRIVATE_KEY` |
| INFRA | `gitops-image-updater` | secrets `IMAGE_UPDATER_APP_ID` e `IMAGE_UPDATER_APP_PRIVATE_KEY` |
| INFRA | `release-approval` | os mesmos secrets do App de PRs |
| INFRA | `production-promotion` | os mesmos secrets do App de PRs |

O App de notificação tem `contents: write` no APAE-INFRA, necessário ao dispatch.
O App de PRs tem `contents: write` e `pull_requests: write` somente na INFRA.
Não compartilhar a chave do App de PRs com os produtos.

Restringir `gitops-dispatch` dos produtos à `main`. Na INFRA, restringir os
três environments à branch padrão do repositório, atualmente `dev`.
`release-approval` e `production-promotion` exigem um revisor humano, com
autoaprovação pelo solicitante desabilitada. As branches protegidas exigem
aprovação de PR e resolução de discussões. Os workflows também restringem a
execução à branch padrão da INFRA antes do uso das credenciais dos environments.

A consulta de imagens privadas pode usar `GHCR_READ_USERNAME` e
`GHCR_READ_TOKEN` no receptor. Essas credenciais não autorizam abertura de PRs.
O job de publicação do produto concede `contents: read`, `packages: write`,
`id-token: write` e `attestations: write` ao workflow reutilizável.

## Publicação e candidato

1. As validações do produto devem passar antes da publicação. Ao compor os
   callers, ligar os jobs de publicação às validações com `needs`; apenas ter
   um workflow de testes separado não cria essa dependência.
2. Publicar a partir da `main`, chamando o reutilizável em `@main`. Remover referências à branch de desenvolvimento
   da #106. Conciliar os PRs antigos que apenas trocam `@dev` por `@main`.
3. Build e Trivy precisam terminar antes das tags finais. O publisher verifica
   a assinatura Cosign e as atestações de proveniência SLSA e SBOM SPDX 2.3.
   As publicações da mesma imagem no repositório de origem são serializadas.
   Antes de publicar, o workflow consulta a tag `sha-<7>` no GHCR. Se ela já
   aponta para o mesmo digest, a tag é preservada. Se aponta para outro digest
   ou a consulta falha, a publicação das tags finais é bloqueada.
4. O caller notifica somente após todas as imagens da versão serem publicadas.
   Frontend e backend devem usar o mesmo commit, execução e tentativa.
5. Para cada digest, o receptor confere a tag no GHCR, as atestações de
   proveniência SLSA e SBOM SPDX 2.3, e a assinatura Cosign. A verificação do
   SBOM exige o repositório e commit da `main` do produto e o reutilizável da
   INFRA em `refs/heads/main`. O resumo da execução registra o digest de cada
   SBOM verificado. O PR de homologação referencia essa execução.
   A identidade Cosign é a do reutilizável da INFRA, exclusivamente em
   `refs/heads/main`; o repositório, ref e commit do produto também são obrigatórios.
6. O PR inclui o overlay de homologação e
   `releases/candidates/<produto>/<commit completo>.json`. Conferir os digests,
   a origem, os checks e a revisão humana antes do merge.

O registro conjunto contém `application`, `source_repository`, `source_commit`,
`workflow_run` e `images` com `backend` e `frontend`. Cada imagem contém
`image`, `tag`, `digest` e `workflow_run`. O registro do Site contém esses
metadados de imagem diretamente e acrescenta `verification_run` da INFRA;
seu `workflow_run` de publicação é extraído da atestação autenticada.
Um payload com uma metade da versão não autoriza o fluxo conjunto.

Registros existentes não são substituídos por uma nova publicação do mesmo
commit com conteúdo diferente. Em caso de conflito, investigar a diferença e
publicar uma nova revisão do produto. Não editar o candidato para forçar uma
promoção. Uma nova publicação pode atualizar a homologação, mas a promoção
continua selecionando explicitamente um commit aprovado.

## Frontends e a mesma imagem nos dois ambientes

`NEXT_PUBLIC_*` e os rewrites de `next.config.*` são avaliados no build.
Configurar uma variável no Deployment não altera automaticamente esses valores
no bundle ou no rewrite já compilado.

Os callers devem usar caminhos públicos relativos e nomes de Service iguais
nos dois namespaces. O DNS curto resolve o backend no namespace do frontend:

| Produto | `NEXT_PUBLIC_API_URL` | Backend interno estável |
| --- | --- | --- |
| Geral | `/apae-geral/api` | `http://api:8080/apae-geral/api` para `API_URL` em runtime |
| Atendimento | `/atendimento/api` | `BACKEND_URL=http://atendimento:8080` |
| Gestão Escolar | `/gestao-escolar/api` | `BACKEND_URL=http://gestao-escolar-backend:8080` |

Esses nomes correspondem aos Services versionados. Não usar o nome da imagem
Docker como se fosse o nome do Service. Evitar `vars.NEXT_PUBLIC_API_URL` ou
`vars.BACKEND_URL` específicos de ambiente no build de uma imagem promovível.
Se uma configuração precisar variar entre os ambientes, o produto deve ler
essa configuração no servidor em runtime, sem incorporá-la ao bundle.

Antes do aceite, revisar também as rotas de servidor do Geral que ainda usam
`NEXT_PUBLIC_API_URL` para fazer chamadas do servidor: uma URL relativa do
navegador não substitui `API_URL` absoluto no servidor. O Site exige a revisão
dos seus próprios valores públicos e Secrets de runtime.

## Homologação e registro de aprovação

Depois do merge do candidato, aguardar a sincronização automática da
Application `*-dev` onde a #210 estiver aplicada. Nos ambientes ainda manuais,
seguir a autorização de sync vigente. Validar as funcionalidades, a saúde dos
workloads e os digests realmente executados. Anexar a evidência a uma issue, PR ou execução do GitHub sob IFPBEsp.
Um overlay coincidente no Git comprova intenção; não comprova saúde do cluster.

Executar o workflow **Approve homologated release** na branch padrão da INFRA (`dev`), informando
`application`, `candidate_commit` completo, `evidence_url` e `approval_reason`.
O environment exige revisão antes do job. O workflow compara o candidato com
o overlay e abre outro PR com `releases/approved/<produto>/<commit>.json`.

O registro aprovado inclui o hash SHA-256 dos bytes do candidato, os digests e
a evidência de homologação. A aprovação torna-se efetiva após revisão e merge
desse PR. Se uma nova candidata já substituiu os digests no overlay, a aprovação
da candidata anterior é recusada: homologar a versão selecionada novamente.

## Formato dos overlays

Os oito arquivos `kustomization.yaml` de `dev` e `prod` ficam versionados no
formato gerado por `yaml.safe_dump`, sem comentários ou linhas em branco e com
listas sem indentação extra. Assim, as atualizações automáticas alteram somente
as referências de imagem, preservando um diff restrito para revisão humana.

## Promoção, bootstrap de produção e rollback

Executar **Promote approved release to production** na branch padrão da INFRA (`dev`), com o produto,
commit aprovado e motivo. O workflow lê o registro aprovado já integrado,
valida seu hash e abre um PR alterando exclusivamente as imagens de
`overlays/prod`. O corpo referencia o registro aprovado. Não executa build,
assinatura nem publicação de imagens. Revisar, mesclar e sincronizar a
Application `*-prod` manualmente somente se ela acompanhar a revisão
que contém a promoção aprovada. Durante o corte, um merge na `main` registra
a promoção nessa branch, e a reconciliação da revisão operacional segue na #169.
Comparar os digests implantados com os de homologação.

Os overlays iniciais de produção usam `unpublished` e zero réplicas. Não existe
digest real de produção antes da primeira promoção. O workflow substitui essa
referência pelos digests aprovados e preserva a quantidade de réplicas.
Não aumentar réplicas antes de preparar Secrets, bancos, endpoints de runtime,
rotas, TLS e a primeira promoção. O `management-app` permanece desativado e
fora da combinação frontend/backend, pois não possui imagem publicada.

Para rollback, executar **Roll back production to previously deployed release**
na branch padrão da INFRA (`dev`), informando um commit aprovado anteriormente, produto e motivo do
incidente. Os digests precisam aparecer juntos numa mesma revisão do histórico
da `main` para aquele overlay de produção. O workflow altera somente
`overlays/prod` na `main`.

Antes de sincronizar, conferir a `targetRevision` e o `path` da Application
`*-prod` no cluster:

- Se ela acompanhar a `main` com `overlays/prod`, revisar e mesclar o PR de
  rollback, sincronizar manualmente e confirmar os digests em execução.
- Durante o corte, ela lê `deploy/k3s-cutover-169` com `overlays/cutover`.
  O merge na `main` apenas registra o rollback, e sincronizar a Application
  não restaura a versão anterior. Abrir também um PR para a branch do corte que
  defina em `overlays/cutover/kustomization.yaml` o `newName` e o `digest` da
  combinação anterior, com backend e frontend juntos quando houver os dois.
  O `local-images.yaml` usa `imagePullPolicy: Never`: antes do sync, confirmar
  que essas imagens, pela mesma referência e digest, estão no nó
  (`sudo k3s ctr -n k8s.io images ls`). Após a revisão e o merge, conferir o
  diff no Argo CD e sincronizar manualmente. Manter a `targetRevision` e o
  `path` da Application.

Nos dois casos, registrar a revisão sincronizada e comparar o `imageID` dos
Pods com os digests esperados:

```bash
sudo k3s kubectl -n apae-prod get pods -o \
  'custom-columns=POD:.metadata.name,IMAGEM:.status.containerStatuses[*].imageID'
```

O histórico do Git demonstra a configuração anterior, não uma implantação
bem-sucedida: manter também a evidência da sincronização e da saúde do cluster.

## Produção automática durante o corte

Decisão da squad (#226): um merge na `main` de um produto atualiza a produção
do corte sem aprovação humana. O Argo CD de produção lê
`deploy/k3s-cutover-169` com `kubernetes/<produto>/overlays/cutover`.

### Ativação por produto (desligada por padrão)

A variável `PRODUCTION_PROMOTION_APPLICATIONS` do APAE-INFRA (repositório ou
environment `gitops-image-updater`) lista, separados por vírgula, os produtos
com produção automática: `apae-geral`, `apae-atendimento`,
`apae-gestao-escolar` ou `site-comemorativo`. Vazia ou ausente, nenhum produto
é promovido. Um nome desconhecido falha a execução.

A variável controla somente o checkout de `deploy/k3s-cutover-169` e o push de
produção. A homologação (verificações, overlay `dev` e PR para a `main`) segue
igual. Para um rollback de um produto, retire o nome dele da lista: o bot para
de gravar digests na branch do corte, e a homologação continua.

Ative um produto somente depois de:

1. Validar no k3s o pull da imagem privada do GHCR com o `ghcr-pull` do PR #229
   (Pod em `Running` com o digest do GHCR).
2. Trocar `imagePullPolicy: Never` por `IfNotPresent` no patch
   `local-images.yaml` do produto, num PR próprio. O patch continua no overlay.
   O Site migra primeiro. O Geral só migra quando a `main` do produto tiver o
   patch de `annual-registry-url`.
3. Resolver a incompatibilidade do sync automático (#225) com o backup da #108.
4. Registrar as migrations já aplicadas em produção (ver abaixo).

### Fluxo

Na mesma execução do receptor, depois de todas as verificações (HEAD da `main`
do produto, tag e digest no GHCR, proveniência, SBOM, Cosign e nova conferência
do HEAD) e da abertura do PR de homologação, se o produto estiver ativado:

1. O checkout de `deploy/k3s-cutover-169` é feito com o token do App de PRs,
   sem persistir credenciais.
2. `scripts/ci/promote_cutover.py` lista as migrations do commit de origem pela
   API do GitHub e compara com `migrations-confirmed.txt` no overlay `cutover`.
   Se alguma não estiver confirmada, a promoção fica retida: sem commit, com
   aviso no run e `held=true`. A homologação não é afetada.
3. O script grava `newName: ghcr.io/ifpbesp/<imagem>` e o digest verificado nas
   regras `images` do overlay `cutover`. Releases conjuntas gravam frontend e
   backend no mesmo commit.
4. O `kustomize build` é executado antes e depois. A edição falha e restaura o
   arquivo se faltar a regra da imagem, se outra imagem mudar, se algum
   container do produto continuar com `imagePullPolicy: Never` ou se o Pod não
   referenciar `imagePullSecrets: ghcr-pull`, no próprio spec ou no
   ServiceAccount renderizado pelo overlay. `IfNotPresent` e `Always` são
   aceitos.
5. Imediatamente antes do push, o HEAD da `main` do produto é conferido de novo.
6. O push é feito sem força. Se outra execução avançou a branch, o script busca
   o novo HEAD, reaplica a edição e tenta outra vez (até três tentativas).
   Uma nova entrega com os mesmos digests não gera commit.

O commit é autorado pelo bot do App e registra o repositório, o commit de
origem, os digests e a execução do receptor. Com o sync automático das
Applications de produto (PR #225), esse commit chega ao cluster sem ação manual.

### Migrations confirmadas

No corte, o Flyway fica desligado nos backends (`SPRING_FLYWAY_ENABLED: false`)
e as migrations rodam em Jobs com credencial própria. Por isso o receptor não
publica uma imagem cujo schema ainda não existe em produção.

| Produto | Diretório no repositório do produto | Item registrado |
| --- | --- | --- |
| Geral | `apps/api/src/main/resources/db/migration` | arquivo `.sql` |
| Atendimento | `backend/atendimento/src/main/resources/db/migration` | arquivo `.sql` |
| Gestão Escolar | `api/src/main/resources/db/migration` | arquivo `.sql` |
| Site | `prisma/migrations` | pasta da migration |

Depois que o Job de migration terminar e o schema for conferido, quem operou o
Job acrescenta os itens em
`kubernetes/<produto>/overlays/cutover/migrations-confirmed.txt` (um por
linha; `#` inicia comentário) na `deploy/k3s-cutover-169`. A próxima entrega da
`main`, ou um novo disparo do mesmo commit, promove a imagem. Sem o arquivo, uma
release com qualquer migration fica retida. Se o diretório de migrations sumir
do produto, a promoção falha, para a regra ser revisada.

Para listar as migrations de um commit (exemplo com o Geral):

```bash
gh api "repos/IFPBEsp/APAE/git/trees/<commit>?recursive=1" \
  --jq '.tree[].path | select(startswith("apps/api/src/main/resources/db/migration/") and endswith(".sql"))
        | ltrimstr("apps/api/src/main/resources/db/migration/")'
```

### Pré-requisitos do App

- Secrets `IMAGE_UPDATER_APP_ID` e `IMAGE_UPDATER_APP_PRIVATE_KEY` válidos no
  environment `gitops-image-updater` e App instalado no APAE-INFRA com
  `Contents: write`. A branch do corte não é protegida; se ganhar regras, o App
  precisa de bypass para push direto.
- Callers dos produtos chamando o reutilizável em `@main` e notificando a INFRA.

### Interrupção e rollback

Para parar a produção de um produto, retire-o de
`PRODUCTION_PROMOTION_APPLICATIONS`. Desabilitar o workflow **Dispatch Update
Image Overlay** também interromperia a homologação, e desligar só o sync
automático deixaria o bot gravando digests na branch do corte. Para rollback
durante o corte, desative o produto e depois reverta o commit do bot na
`deploy/k3s-cutover-169`. Os registros `releases/approved` e a promoção para
`overlays/prod` na `main` continuam valendo para o desenho final, depois do
corte.

## Evidências para encerrar a #106

Para cada produto, registrar na issue:

- Publicação real da `main`, commit completo, execução, tag e digests.
- Scan da imagem final, assinatura e atestações verificadas.
- Evento recebido, execução da INFRA e PR com o registro candidato.
- Revisão Git sincronizada, saúde, validação funcional e digests em execução em homologação.
- PR do registro aprovado e sua evidência de homologação.
- PR de promoção e confirmação dos mesmos digests em produção, sem rebuild.
- Versão posterior e rollback para uma combinação anterior aprovada.
- Falhas controladas: origem inválida, frontend/backend incompletos e tentativa
  de atualização direta de produção, todas sem PR de atualização aceito.

Os testes locais cobrem scripts, manifests e cenários de falha com serviços
simulados. Não substituem as execuções no GHCR, Actions e cluster.

```bash
python3 -m unittest discover -s tests -v
```

Usar Kustomize v5.8.1, como fixado em `.github/actions/setup-kustomize`.
