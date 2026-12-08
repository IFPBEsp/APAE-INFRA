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
4. Conferir dispatch, verificacao de origem e PR de candidato; revisar os
   digests do overlay `dev`, fazer merge aprovado e guardar evidencias
   funcionais com os digests realmente executados em homologacao. Para o
   ensaio da #210, comprovar que o Argo CD aplicou a revisao automaticamente.
5. Executar aprovacao humana e integrar o registro aprovado; pedir a promocao
   explicita, revisar e integrar o PR de `prod`, sincronizar manualmente e
   conferir os mesmos digests. Registrar rollback validado em trabalho futuro.

Nao foi feita publicacao real nem alteracao de codigo de produto/infra nesta
auditoria; a unica alteracao local e este registro de evidencias.
