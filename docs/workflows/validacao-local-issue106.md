# Revisao local da issue #106

## Revisoes utilizadas

Validacao realizada em 10/11/2026, sem commit, push, alteracao de configuracoes
do GitHub ou operacao no cluster nesta etapa.

- Branch de trabalho: `106-ci-padronizar-publicacao-pela-main-e-promocao-de-imagens-entre-homologacao-e-producao`.
- HEAD do #133: `06ab3c4b32cba31720b68dd8537133d573f3850e`.
- `dev` consultada: `27ac3cc578de3227cf2888cb94c97647c1c72ce3`.
- Workflow do #147: `6427ad688fe30d993b18db48e7e5bde3dc5d6b1f`.

As alteracoes locais foram verificadas no checkout e em uma copia temporaria
da `dev`, preservando os arquivos da base que nao pertencem a esta issue.
Uma segunda copia combinou o publisher com as alteracoes do #147. Essas copias
verificam o conteudo pretendido da integracao; nao representam merge publicado.

## Resultado dos checks

| Verificacao | Resultado |
| --- | --- |
| Suite no checkout local | 61 testes aprovados |
| Suite na previa baseada na `dev` | 61 testes aprovados |
| Suite na previa combinada com o publisher do #147 | 61 testes aprovados |
| actionlint dos workflows alterados e publisher combinado | Sem erros |
| markdownlint dos nove guias revisados | Sem erros |
| Renderizacao Kustomize v5.8.1 | Oito overlays renderizados |
| KubeLinter dos overlays renderizados | Sem erros |
| Kubeconform Kubernetes e ArgoCD | 57 recursos validos, sem erros ou schemas ignorados |
| `git diff --check` | Sem erros |

Os testes usam os scripts reais dos workflows e os manifests versionados em
copias descartaveis. As consultas ao GHCR, verificacoes externas e o envio de
eventos sao simulados. A execucao local nao substitui a verificacao de imagens
reais, os PRs produzidos pela automacao ou o sync e os testes funcionais no
cluster. Os Deployments dos overlays continuam com zero replicas.

## Compatibilidade com o #147

O publisher usa a mesma versao fixada de `actions/attest` e a mesma identidade
Cosign do workflow reutilizavel do #147. As restricoes de repositorio, ref e
commit do produto continuam obrigatorias. A verificacao de proveniencia
seleciona explicitamente o predicado SLSA v1.

A combinacao de texto gera um conflito no ponto em que o #147 acrescenta o
SBOM, imediatamente depois da verificacao de proveniencia. Na previa, foi
preservado o bloco completo do #147: geracao, validacao, atestacao e verificacao
do SBOM antes da assinatura e das tags finais. Nenhum passo de SBOM foi
incorporado ao checkout da #106 por esta verificacao.

Ao integrar os PRs, manter esse bloco e as verificacoes de identidade corrigidas
e executar novamente a suite no resultado efetivo do merge. O #147 continua
sujeito a sua propria revisao e aos checks da branch dele.

## Configuracoes pendentes para a ativacao

Consulta somente de leitura realizada no GitHub; valores de secrets nao foram
obtidos nem copiados.

| Local | Estado observado | Ajuste necessario |
| --- | --- | --- |
| INFRA: `gitops-image-updater` | Permite apenas `dev` | Manter na branch padrao `dev` |
| INFRA: `release-approval` | Permite apenas `dev`; possui revisor | Manter na branch padrao `dev`, preservando revisao |
| INFRA: `production-promotion` | Permite apenas `dev`; possui revisor | Manter na branch padrao `dev`, preservando revisao |
| Geral: `gitops-dispatch` | `main` permitida; App ID e chave presentes | Conferir a instalacao e as permissoes do App na execucao real |
| Atendimento: `gitops-dispatch` | App ID e chave presentes; branches irrestritas | Restringir o environment a `main` |
| Gestao Escolar: `gitops-dispatch` | Environment ausente | Criar para `main` e configurar App ID e chave do dispatcher |
| Site: `gitops-dispatch` | App ID e chave presentes; branches irrestritas | Restringir o environment a `main` |

O receptor executa na branch padrao da INFRA, atualmente `dev`, e abre PRs
para manifests e registros na `main`. As restricoes dos environments da INFRA
devem permitir a branch padrao da automacao. Os jobs locais de recebimento, aprovacao, promocao e
rollback tambem verificam a branch da INFRA antes de utilizar os environments.

## Sequencia para a validacao real

1. Revisar e integrar o #133 e conciliar o publisher com o #147; promover as
   alteracoes da INFRA de `dev` para `main` antes dos callers dos produtos.
2. Aplicar os ajustes de environments, conferir as permissoes dos Apps e definir
   os checks obrigatorios nas protecoes das branches.
3. Integrar as correcoes de vulnerabilidades da #137 e os callers na `main` dos
   produtos. Confirmar o scan das imagens finais, nao apenas dos lockfiles.
4. Aplicar o bootstrap atualizado para namespaces, AppProjects e raiz; solicitar
   o sync da raiz para adotar as filhas com sincronizacao manual.
5. Configurar Secrets, bancos, endpoints e rotas, aprovar a ativacao das replicas
   e validar cada produto em homologacao com as imagens reais verificadas.
6. Registrar a aprovacao, promover os mesmos digests para producao e executar
   rollback, incluindo evidencias dos bloqueios de origem invalida e versao
   incompleta.

Seguir [Releases GitOps](releases-gitops.md) para os inputs dos workflows e as
evidencias exigidas antes de encerrar a issue.

## Atualizacao apos o push

O commit `47e38b7` foi publicado no #133. A atualizacao com a `dev` exigiu
resolver conflitos nas Applications, namespaces, lint e documentacao.
A revisao confirmou que `repository_dispatch` executa na branch padrao `dev`.
A condicao anterior, restrita a `main`, foi corrigida para acompanhar a branch
padrao. Os manifests e registros continuam sendo lidos e atualizados na `main`.

## Revisao dos comentarios do PR em 18/11/2026

A branch foi atualizada localmente com a `dev` em
`6da801c71a234963f716692f452aaa6b051b0906`. Os conflitos do publisher, do workflow
de testes e de `test_update_image_overlay.py` foram resolvidos preservando o
bloco completo de SBOM da base e a uniao dos filtros de testes. Esta revisao
nao representa commit ou push do merge nem execucao real no GitHub Actions.

- Publisher e dois receptores exigem a identidade Cosign exata do reutilizavel
  em `refs/heads/main`; identidades por SHA ou outras branches sao rejeitadas.
  As verificacoes de repositorio, ref e commit do produto foram preservadas.
- Os oito overlays foram normalizados no formato `yaml.safe_dump`, sem mudar
  seu conteudo YAML. As instrucoes de bootstrap ficam em `releases-gitops.md`.
- A aprovacao exporta o commit validado e usa esse output e `approved_path` nos
  campos do PR, evitando falhas quando o input contem espacos nas extremidades.
- Suite integrada: 83 testes aprovados com Kustomize v5.8.1. Inclui diff textual
  restrito a imagens em homologacao, promocao e rollback dos quatro produtos,
  rejeicao de identidades Cosign por SHA e aprovacao com commit cercado de espacos.
- Kubeconform: 57 recursos validos, sem erros ou schemas ignorados; KubeLinter
  dos oito overlays sem erros. actionlint, yamllint e markdownlint dos arquivos
  revisados passaram.
- O diff da branch contra `origin/dev` passou em `git diff --check`. A base
  recebida possui avisos de whitespace em arquivos fora do escopo desta correcao.

A issue #106 permanece aberta: callers na `main` dos produtos, environments,
configuracao de frontend e validacao com imagens reais, homologacao, promocao e
rollback continuam dependentes das evidencias listadas acima. O PR esta aberto
para revisao, sem depender do estado Draft para representar essas pendencias.

## Auditoria de integracao das issues #208 e #209 em 08/12/2026

Esta atualizacao foi feita em uma worktree local baseada em `dev`, sem editar
worktrees de produto, acessar o cluster, executar dispatch/build de release,
alterar ambientes ou Apps, abrir PR, comentar, aprovar, fazer merge ou push.
Valores de secrets nao foram consultados.

### Repositorios e refs consultadas

| Repositorio | `main` | `dev` | Branch padrao |
| --- | --- | --- | --- |
| `IFPBEsp/APAE` | `0c03816` | `c8d508f` | `dev` |
| `IFPBEsp/APAE-atendimento` | `5718171` | `bb2cad6` | `dev` |
| `IFPBEsp/APAE-gestao-escolar` | `5f8175a` | `a366f49` | `dev` |
| `IFPBEsp/apae-site-comemorativo` | `e371e9c` | inexistente | `main` |
| `IFPBEsp/APAE-INFRA` | `de19e7a` | `6d41132` | `dev` |

As branches `main` e `dev` da INFRA contem as mesmas versoes dos workflows
publisher, receptor, aprovacao, promocao e rollback; nao ha arquivos em
`releases/` em nenhuma delas. A issue #208 continua aberta. A issue #209 exige
publicacoes reais e evidencias externas; nao pode ser concluida pela suite
local.

### Falhas e pull requests de publicacao

Os workflows vigentes nos produtos ainda nao integram a publicacao GitOps:
Geral, Atendimento e Gestao Escolar disparam em `dev`, chamam o publisher da
INFRA por `@dev` e omitem `attestations: write`; o Site dispara em `main` e
`dev`, usa `@dev` e tambem omite essa permissao. O publisher reutilizavel exige
`attestations: write` no job que cria as atestacoes. Como o token nao pode
ganhar permissoes na chamada, os callers precisam declara-la. Os runs recentes
de publicacao observados terminam como `startup_failure` e nao criam jobs; a
API de Actions nao forneceu detalhe interno suficiente para atribuir uma
mensagem de erro especifica. Referencias: Geral run
[47842165626](https://github.com/IFPBEsp/APAE/actions/runs/47842165626),
Atendimento run [47684931690](https://github.com/IFPBEsp/APAE-atendimento/actions/runs/47684931690),
Gestao Escolar run [47671129694](https://github.com/IFPBEsp/APAE-gestao-escolar/actions/runs/47671129694)
e Site run [47187687412](https://github.com/IFPBEsp/apae-site-comemorativo/actions/runs/47187687412).
Essa limitacao de permissoes de workflows reutilizaveis esta descrita na
[documentacao do GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations).

Os PRs completos ja implementam a correcao necessaria; nao foi criada uma
segunda serie de callers. Todos usam `@main`, concedem `contents: read`,
`packages: write`, `id-token: write` e `attestations: write` aos jobs de
publicacao, ligam a publicacao as validacoes e somente notificam depois da
combinacao de imagens estar pronta:

| Produto | PR de integracao | Estado atual |
| --- | --- | --- |
| Geral | [APAE #1097](https://github.com/IFPBEsp/APAE/pull/1097) | Aberto, `CHANGES_REQUESTED`; checks de validacao passaram; build/publicacao/notify foram pulados porque o head e branch de PR, nao `main` |
| Atendimento | [Atendimento #488](https://github.com/IFPBEsp/APAE-atendimento/pull/488) | Aberto, `CHANGES_REQUESTED`; validacoes passaram; publicacao/notify foram pulados |
| Gestao Escolar | [Gestao #496](https://github.com/IFPBEsp/APAE-gestao-escolar/pull/496) | Aberto, `CHANGES_REQUESTED`; validacoes passaram; publicacao/notify foram pulados |
| Site | [Site #72](https://github.com/IFPBEsp/apae-site-comemorativo/pull/72) | Aberto, `CHANGES_REQUESTED`; validacoes passaram; publicacao/notify foram pulados |

Os PRs menores #1092, #483, #491 e #67 sobrepoem parte da troca de ref, mas
nao substituem os PRs completos de integracao. Os merges da INFRA #133 e #147
ja estao presentes em `main`, atendendo a dependencia apontada nas revisoes.
Os quatro PRs estao sem conflitos e com sucesso nos checks executados, mas
ainda registram pedidos de mudanca anteriores aos commits mais recentes:

- Geral #1097 (`dd35064`): as rotas de registro anual agora usam
  `createBaseApi` e os testes das duas rotas verificam o cliente compartilhado.
- Atendimento #488 (`f21e0d9`): o Dockerfile de teste do MinIO ficou fora do
  diff atual do PR.
- Gestao Escolar #496 (`1b3cef5`): o diff ainda inclui mudancas de lint,
  tipagem, testes e codigo do aplicativo. A revisao ainda precisa decidir
  se essas mudancas ficam junto do workflow.
- Site #72 (`8342bce`): o autor justificou manter lint, tipos e testes para
  a publicacao passar pelas validacoes obrigatorias. O PR de dependencias
  [#75](https://github.com/IFPBEsp/apae-site-comemorativo/pull/75) foi integrado.

A verificacao de origem, o acesso ao GHCR e o dispatch dependem das execucoes
em `main`. O sucesso dos checks de PR nao cobre essas etapas.

A tabela acima fica como registro da auditoria. O estado posterior esta na
atualizacao abaixo.

#### Atualizacao em 08/12/2026, depois dos merges

Consulta somente de leitura as APIs de PRs e de Actions, feita no fim do dia.
Os quatro PRs de integracao foram mesclados em 08/12/2026.

| Produto | Merge | Publicacao na `main` | Notificacao e INFRA | Comprovado | Falta |
| --- | --- | --- | --- | --- | --- |
| Site | #72 na `main` | Run [48084397141](https://github.com/IFPBEsp/apae-site-comemorativo/actions/runs/48084397141) no commit `daac20e`: validacao, build/scan e promocao da imagem com sucesso. Runs anteriores no mesmo dia falharam, por exemplo [48075513090](https://github.com/IFPBEsp/apae-site-comemorativo/actions/runs/48075513090) | Notify com sucesso. Receptor [48090133943](https://github.com/IFPBEsp/APAE-INFRA/actions/runs/48090133943) com sucesso, depois de duas falhas em `Generate GitHub App token` ([48076378568](https://github.com/IFPBEsp/APAE-INFRA/actions/runs/48076378568), [48085676714](https://github.com/IFPBEsp/APAE-INFRA/actions/runs/48085676714)). Candidato integrado na `main` pelo [#223](https://github.com/IFPBEsp/APAE-INFRA/pull/223) (`abd5fe9`): `releases/candidates/site-comemorativo/daac20e43939ea2efd7b2c0e7fe78d783477ed0d.json` | Publicacao, dispatch, verificacao de origem e PR de candidato | Ensaio de rejeicao, homologacao com replicas ativas, aprovacao, promocao e comparacao com a producao |
| Gestao Escolar | #496 em `dev`, promovido a `main` (`49321f2`) | Run [48074279208](https://github.com/IFPBEsp/APAE-gestao-escolar/actions/runs/48074279208): validacoes de backend e frontend com sucesso; backend construido, escaneado e promovido; frontend falhou em `Build and push by digest` (`npm run build` com codigo 1) | `Prepare complete release candidate` e `Notify APAE-INFRA - complete release` pulados; sem dispatch nem candidato na INFRA | Publicacao do backend | Corrigir o build do frontend, publicar os dois componentes do mesmo commit e repetir dispatch e candidato |
| Geral | #1097 em `dev` | Sem run de publicacao na `main`; HEAD da `main` ainda em `0c03816` (03/12/2026) | Sem dispatch | Checks do PR | Promover `dev` para `main` e registrar a primeira publicacao conjunta |
| Atendimento | #488 em `dev` | Sem run de publicacao na `main`; HEAD da `main` ainda em `5718171` (04/12/2026) | Sem dispatch | Checks do PR | Promover `dev` para `main` e registrar a primeira publicacao conjunta |

Somente o Site tem candidato real na INFRA. Os passos 3 a 6 abaixo continuam
pendentes para os quatro produtos; no Site, comecam pelo ensaio de rejeicao.

### Environments e credenciais

Os nomes e policies foram lidos sem revelar valores:

| Local | Environment | Branch de deploy | Material configurado |
| --- | --- | --- | --- |
| Geral | `gitops-dispatch` | `main` | variavel `GITOPS_DISPATCH_APP_ID`, secret `GITOPS_DISPATCH_APP_PRIVATE_KEY` |
| Atendimento | `gitops-dispatch` | `main` | mesmos nomes |
| Gestao Escolar | `apae-gitops-dispatcher` | `main` | mesmos nomes; manter este nome que ja existe |
| Site | `gitops-dispatch` | `main` | mesmos nomes |
| INFRA | `gitops-image-updater` | `dev` | `IMAGE_UPDATER_APP_ID`, `IMAGE_UPDATER_APP_PRIVATE_KEY` |
| INFRA | `release-approval` | `dev` | App de PRs; um revisor, auto-revisao proibida |
| INFRA | `production-promotion` | `dev` | App de PRs; um revisor, auto-revisao proibida |

Os dois environments protegidos tambem permitem bypass por administradores.
Os nomes presentes nao comprovam validade do App, permissao de instalacao nem
que o App de dispatch tem `contents: write` na INFRA.

A listagem da API de pacotes da organizacao retornou HTTP 403 por falta de
`read:packages`; a consulta anonima ao GHCR retornou HTTP 401 para as sete
imagens esperadas. O environment `gitops-image-updater` nao tem os secrets
opcionais `GHCR_READ_USERNAME` e `GHCR_READ_TOKEN`, portanto o receptor depende
do `GITHUB_TOKEN` da INFRA. O acesso real desse token aos pacotes nao
pode ser confirmado daqui.

### Receptor, stale, aprovacao e promocao

O receptor em `update-image-overlay-dispatch.yml` aceita os tipos de evento
documentados. `update-image-overlay-reusable.yml` verifica commit atual da
`main`, origem autenticada, digest/tag e integridade da versao; rejeita release
incompleta, evita substituir candidato do mesmo commit por digests diferentes
e abre PR apenas para `main`, com overlay `dev` e registro candidato. Os testes
de `test_update_image_overlay.py` e `test_main_image_policy.py` cobrem casos
stale, imagem/digest, proveniencia e falhas fechadas.

`approve-release.yml` exige candidato integrado, overlay correspondente,
digests e evidencia de homologacao; seu workflow depende do environment com
revisor. `promote-release.yml` exige registro de aprovacao integrado e
consistente e altera apenas os digests do overlay `prod`; nao faz build nem
publicacao. Rollback tambem usa registro aprovado e exige o conjunto de
digests anterior no historico de `main`. Nenhuma execucao `repository_dispatch`
foi encontrada na API de Actions da INFRA (0 runs), e nao ha candidatos ou
aprovacoes em `releases/`.

### Validacao local e bloqueios de aceite

Na worktree de `origin/dev`,
`python3 -m unittest discover -s tests -v` passou: 148 testes, 21 skips
previstos. `actionlint` nao esta instalado neste ambiente e nao foi executado.
Os testes locais simulam GHCR, Actions e API; nao comprovam permissao de leitura
do pacote, atestacao real, GitHub App, abertura de PR ou implantacao.

Para fechar a #208/#209 ainda e necessario, nesta ordem:

1. Revisar os diffs atuais dos quatro callers e integrar as mudancas aprovadas.
   Geral, Atendimento e Gestao Escolar ainda precisam chegar de `dev` a `main`
   pelo fluxo de promocao de cada repositorio. O PR do Site ja tem base `main`.
2. Confirmar com a equipe administradora o acesso real dos Apps e do
   `GITHUB_TOKEN` da INFRA aos pacotes; se necessario, provisionar a
   leitura de GHCR pelo mecanismo aprovado, sem compartilhar a chave do App de
   PRs com os produtos.
3. Depois das aprovacoes, fazer push normal na `main` de cada produto e
   registrar execucao bem-sucedida de validacao, scan, publicacao, assinatura,
   SBOM e proveniencia; conferir tag `sha-<commit>` e digests. Geral, Atendimento
   e Gestao devem registrar frontend/backend do mesmo commit e run.
4. Conferir o dispatch, a verificacao de origem e o PR de candidato. Revisar
   o overlay `dev`, integrar o PR aprovado e executar o ensaio de rejeicao
   descrito abaixo com o candidato atual como referencia.
5. Ativar as replicas acordadas para o ensaio e coletar as evidencias de
   homologacao descritas abaixo. Para a #210, registrar se o Argo CD aplicou
   automaticamente a revisao esperada.
6. Integrar o registro de aprovacao, revisar e integrar o PR de promocao.
   Conferir o `targetRevision` e o `path` da Application de producao e
   comparar os digests na `main` com os homologados antes do sync manual de
   producao. Registrar rollback validado em trabalho futuro.

### Ensaio de rejeicao de uma notificacao obsoleta

1. Escolher um produto com duas publicacoes reais e validas na `main`. Usar
   o evento original da publicacao anterior e verificar que o commit de origem
   e ancestral do HEAD atual da `main` do produto e diferente dele. Guardar
   o corpo do evento da publicacao anterior, com os digests e os metadados
   originais. O Site usa
   `gitops-image-published`; os demais usam `gitops-release-published`.
2. Antes do reenvio, registrar os dois commits do produto, o link da publicacao
   anterior, o link do PR de homologacao vigente, o commit da `main` da Infra
   e o arquivo `releases/candidates/<produto>/<commit-atual>.json` com seus
   digests. Registrar o estado dos PRs de atualizacao desse produto, incluindo
   o SHA da branch do PR vigente, se houver um aberto. Fazer a verificacao em
   uma janela sem outro dispatch para o mesmo produto.
3. Reenviar uma vez o evento anterior usando o App de dispatch do produto na
   janela acordada. Registrar o link da execucao receptora na Infra. Confirmar
   que a execucao chegou a verificacao do commit da `main` e rejeitou o SHA
   antigo antes da etapa de criar ou atualizar PR. O log deve indicar que
   o commit da imagem deixou de ser o commit atual da `main`. Falha de
   permissao ou de formato nao comprova a rejeicao por commit obsoleto.
4. Comparar o antes e o depois: sem PR novo, sem alteracao de SHA em PR aberto,
   sem registro para o commit obsoleto criado pelo ensaio e sem alteracao no
   candidato vigente ou no overlay `dev`. Anexar a comparacao e o link da
   execucao a #209. Se o evento abrir um PR ou alterar o candidato, interromper
   a promocao e registrar a falha.

### Evidencias de homologacao e promocao por digest

1. Os quatro overlays `dev` declaravam zero replicas na revisao auditada.
   Antes do ensaio, combinar com os responsaveis quais Deployments de cada
   produto serao ativados em `apae-dev` e quantas replicas de cada um devem
   ficar prontas. Registrar o contexto do cluster, o namespace, os nomes dos
   Deployments, a quantidade acordada e o commit da Infra aplicado pelo
   Argo CD. Usar o overlay versionado da janela de homologacao, incluindo a
   revisao aprovada que define essas replicas. Um Deployment com zero replicas
   nao comprova a execucao de uma imagem.
2. Depois do sync, confirmar que cada Deployment entrou em operacao com a
   quantidade acordada de replicas prontas. Para cada Pod da revisao atual,
   coletar o nome, o no, o container, a imagem declarada no Pod, o `imageID`
   informado pelo runtime e o estado de prontidao. Consultar apenas os Pods
   do Deployment e da revisao que entraram no ensaio. Exemplo de coleta com
   o seletor da ReplicaSet atual:

   ```bash
   set -euo pipefail
   kubectl --context "$contexto" -n apae-dev rollout status \
     "deployment/$deployment" --timeout=180s
   kubectl --context "$contexto" -n apae-dev get "deployment/$deployment" -o json |
     jq '{desejadas: .spec.replicas, prontas: (.status.readyReplicas // 0)}'
   kubectl --context "$contexto" -n apae-dev get pods -l "$seletor" -o json |
     jq -er '.items[] | . as $pod | (.status.containerStatuses // [])[] |
       . as $container |
       [$pod.metadata.name, $pod.spec.nodeName, .name,
        ($pod.spec.containers[] | select(.name == $container.name) | .image),
        .imageID, .ready] | @tsv'
   ```

3. Conferir cada imagem declarada com o digest do candidato e comprovar pelo
   `imageID` que a imagem foi executada. Se o digest do candidato apontar
   para um indice OCI e o runtime informar o digest da imagem da plataforma,
   anexar a resolucao do indice para o sistema e a arquitetura do no. Se o
   runtime informar apenas o ID de configuracao, conferir esse ID no
   manifesto da plataforma. Registrar o vinculo entre os identificadores
   antes de aceitar a evidencia. Anexar os resultados funcionais e a coleta
   de todos os componentes previstos, incluindo o par frontend/backend
   quando aplicavel.
4. Antes de qualquer sync de producao, conferir para onde a Application do
   produto aponta. Durante o corte (#169), as Applications de producao leem
   `deploy/k3s-cutover-169` e `kubernetes/<diretorio-do-produto>/overlays/cutover`,
   e nao a `main` com `overlays/prod`. Nesse estado, o sync manual nao aplica a
   promocao registrada na `main`.

   ```bash
   set -euo pipefail
   for app in apae-geral-prod apae-atendimento-prod gestao-escolar-prod site-comemorativo-prod; do
     kubectl --context "$contexto" -n argocd get "application/$app" -o json |
       jq -r '[.metadata.name, .spec.source.repoURL, .spec.source.targetRevision,
               .spec.source.path, .status.sync.revision] | @tsv'
   done
   ```

   Registrar a saida. So seguir para a comparacao e o sync se a Application
   apontar para `main` e `kubernetes/<diretorio-do-produto>/overlays/prod`.
   Se ainda apontar para a branch do corte, a evidencia de producao e o digest
   gravado em `overlays/cutover` nessa branch, comparado da mesma forma no
   passo seguinte; registrar qual das duas fontes foi usada.
5. Apos o merge do PR de promocao, registrar o SHA integrado na `main` da
   Infra e renderizar `kubernetes/<diretorio-do-produto>/overlays/prod` nesse
   SHA com `kustomize build`. Comparar, por container, os digests renderizados
   com o registro aprovado e os digests comprovados nos Pods de homologacao.
   Os quatro produtos ja rodam em producao no k3s. Essa comparacao deve
   anteceder o sync manual, que segue a janela de producao acordada. Anexar
   a #209 os links da homologacao, da aprovacao e do merge de promocao, com
   a comparacao por componente. Se os digests divergirem, nao sincronizar.

Nao foi feita publicacao real nem alteracao de codigo de produto/infra nesta
auditoria; a unica alteracao local e este registro de evidencias.
