# Registro da issue #169

## Pré-corte em 3 de dezembro de 2026

| Item | Resultado observado |
| --- | --- |
| Cluster | Nó Ready em k3s `v1.36.5+k3s1`. PostgreSQL e MinIO com uma réplica pronta cada, e PVCs Bound. |
| PostgreSQL Compose | `apae-postgres` saudável. Bancos `postgres` (7.699.479 bytes) e `apae` (10.198.039 bytes). Zero transações preparadas e zero sessões adicionais no instante da consulta. |
| PostgreSQL k3s | Apenas o banco de manutenção `postgres`. Application aponta para a branch da #167. |
| MinIO | Container legado compartilhado ativo. No k3s, Application aponta para `main`, com sincronização anterior a partir de manifests locais. A #168 registra 45 objetos e 10.392.609 bytes verificados antes da captura final. |
| Workloads | Containers de produto e proxy Compose parados. Quatro Applications de produção em sync manual, nunca sincronizadas e sem pods em `apae-prod`. |
| GitOps | Raiz na revisão `de19e7a1c5b3ea8cda70b306a1c15d1a0d7d3ee3`. A mesma revisão da INFRA mantém os overlays de produção em `unpublished` e zero réplicas. |
| Backups operacionais | #108 aberta. O inventário de timers não encontrou a rotina de backup da nova topologia. A recuperação coordenada e externa ainda requer evidência. |

### Versões nas branches `main` dos produtos

| Produto | Commit observado | PR de publicação e promoção | Evidência de release |
| --- | --- | --- | --- |
| APAE Geral | `0c038160a2b008d49766fa288d05a9f161054ac0` | [APAE #1097](https://github.com/IFPBEsp/APAE/pull/1097) | Sem execução bem-sucedida comprovada para esse SHA. |
| APAE Atendimento | `08cac6cc9eb552836c4af9dcc3c5bddbf97a0a36` | [Atendimento #488](https://github.com/IFPBEsp/APAE-atendimento/pull/488) | Sem execução bem-sucedida comprovada para esse SHA. |
| APAE Gestão Escolar | `9c665bf6a2848d8f995ec89171d9d5c8eabb2434` | [Gestão Escolar #496](https://github.com/IFPBEsp/APAE-gestao-escolar/pull/496) | Sem execução bem-sucedida comprovada para esse SHA. |
| Site Comemorativo | `e371e9c03593f757d470219b58e37000138aa6e0` | [Site #72](https://github.com/IFPBEsp/apae-site-comemorativo/pull/72) | [Publicação terminou em startup_failure](https://github.com/IFPBEsp/apae-site-comemorativo/actions/runs/47187687412). |

Os quatro callers de publicação consultados em `main` referenciam o
workflow reutilizável da INFRA em `@dev`. Os quatro PRs de integração
tinham mudanças solicitadas, com SonarCloud falhando em Gestão e Site.
Nenhum registro candidato ou aprovado nem digest promovido para os
quatro commits foi encontrado na revisão da INFRA consultada.

### PRs da infraestrutura na coleta

| Dependência | Resultado observado |
| --- | --- |
| [PostgreSQL #199](https://github.com/IFPBEsp/APAE-INFRA/pull/199) | Conflito com `dev` e revisão requerida. |
| [MinIO #203](https://github.com/IFPBEsp/APAE-INFRA/pull/203) | Merge bloqueado pelo GitHub. |
| [Rotas #180](https://github.com/IFPBEsp/APAE-INFRA/pull/180) | Conflito com `dev` e mudanças solicitadas. |
| [Acesso interno #190](https://github.com/IFPBEsp/APAE-INFRA/pull/190) e [políticas HTTP #182](https://github.com/IFPBEsp/APAE-INFRA/pull/182) | PRs empilhados sobre a branch de rotas; mudanças solicitadas no #182. |
| [Contingência #181](https://github.com/IFPBEsp/APAE-INFRA/pull/181) | Revisão requerida. |
| [Recuperação #108](https://github.com/IFPBEsp/APAE-INFRA/issues/108), [alertas #116](https://github.com/IFPBEsp/APAE-INFRA/issues/116) e [sondas #164](https://github.com/IFPBEsp/APAE-INFRA/issues/164) | Issues abertas na coleta. |

## Integração candidata da #169

O PR do corte integra os heads `725abc5` (PostgreSQL #199),
`65dc3d7` (MinIO #203) e `e72bac6` (políticas #182, incluindo #180 e
#190). As resoluções de conflito preservam o bootstrap de PostgreSQL,
MinIO e SealedSecrets, a sincronização manual e os
overlays de release. As rotas e políticas de entrada dos produtos
foram reutilizadas em `apae-prod`. O acesso ao PostgreSQL tem
sincronização separada da restauração.

A adaptação do bucket fixo do Geral foi publicada no
[APAE #1256](https://github.com/IFPBEsp/APAE/pull/1256).
A alteração compilou sobre a `main` observada e passou nos 16 testes
selecionados da API sobre a base `dev`. A imagem a promover terá
de incluir a adaptação para usar `MINIO_BUCKET=apae-geral`.

O PostgreSQL de origem foi restaurado novamente na VPS em um
namespace descartável protegido por NetworkPolicy e armazenamento
`emptyDir`. A comparação confirmou DDL, owners, ACLs, extensões,
atributos das roles, contagens, conteúdo das tabelas e sequências.
O namespace e os dumps do ensaio foram removidos. O banco `apae`
ainda estava ausente no destino de produção após o ensaio.

A conferência S3 releu 36 objetos (6.159.525 bytes) em 10 buckets
do MinIO compartilhado e comparou conteúdo, metadados e tags com
o k3s. Nenhum objeto foi copiado nessa conferência. O manifesto
restrito ficou na VPS com prefixo `20261204T004907Z-`. Os nove
objetos dos binds legados permanecem cobertos pelo ensaio anterior
da #168. A conferência S3 e o restore descartável ocorreram em
momentos distintos. A captura final ainda precisa congelar as duas
origens e reconciliar as referências no mesmo ponto.

O servidor Kubernetes da VPS aceitou em dry-run os overlays de
produção, o Gateway e suas políticas, PostgreSQL, a política de
acesso aos produtos e MinIO. Os 115 testes locais passaram com
Kustomize v5.8.1.


A consulta de leitura anônima das sete imagens no GHCR retornou
HTTP 401. A conta usada no GitHub não tinha o escopo `read:packages`.
O histórico de Actions continuava sem um build bem-sucedido para os
SHAs registrados. A VPS também não tinha os arquivos de credenciais e
os hooks de pausa e retomada do backup definidos na #108.

## Execução em 4 de dezembro de 2026

As imagens foram construídas localmente e importadas no containerd do nó
`linux/amd64`. Os overlays `cutover` fixam os sete digests e exigem que
as imagens já estejam no nó. Os overlays `prod` continuam sendo usados
pelo fluxo de promoção pelo GHCR. Na janela, as Applications de produto
usam o overlay `cutover` por override registrado no ArgoCD.

| Produto | Commit da main | Componentes |
| --- | --- | --- |
| APAE Geral | `0c038160a2b008d49766fa288d05a9f161054ac0` | Backend e frontend |
| APAE Atendimento | `5718171cea9d530791ecc4deee342a0fc298a91c` | Backend e frontend |
| APAE Gestão Escolar | `5f8175acff84c3ba9286d268e8c8d5ceb4cc513f` | Backend e frontend |
| Site Comemorativo | `e371e9c03593f757d470219b58e37000138aa6e0` | Site |

O build do frontend da Gestão Escolar incluiu o `jest.setup.ts` da
própria main no contexto Docker. O `.dockerignore` da revisão excluía
esse arquivo e o Next.js falhava ao validar os tipos de Jest. A
checagem TypeScript foi mantida. O backend do Geral usa o contrato
de buckets UUID da main. O IAM reserva nomes com quatro hífens
para os buckets por proprietário do Geral e mantém separados os
buckets fixos dos demais produtos.

O conjunto `20261204T204351Z-huBLM5` capturou PostgreSQL e MinIO no mesmo
período sem escrita. A restauração do PostgreSQL em `apae-data` conferiu
DDL, owners, ACLs, extensões, roles, conteúdo e sequências. No MinIO,
36 objetos do compartilhado e nove do arquivo legado do Geral
coincidiram em SHA-256, metadados e tags com as cópias frias. Os sete
checksums foram conferidos após leitura da cópia cifrada na estação
autorizada. A cópia da janela tem custódia local. O backup agendado
e a recuperação institucional continuam na #108.

O Flyway da imagem de Atendimento validou a versão anterior do schema
e aplicou a migration V11 no k3s. As verificações SQL de privilégios
e operações representativas passaram com rollback das escritas de
teste.

## Registro da janela

| Campo | Valor |
| --- | --- |
| Janela, duração da indisponibilidade e prazo de rollback | A definir com os responsáveis. |
| Operador, responsáveis por dados e validadores | A designar. |
| SHA da INFRA, configuração, réplicas, PR de promoção, SHA e digests por produto | A registrar após as promoções. |
| Bloqueio dos escritores, captura coordenada e artefatos de backup | Pendente. |
| Resultado de restore, reconciliação de referências e migrations | Pendente. |
| Validação funcional e tráfego exclusivo no k3s | Pendente. |
| Reinicialização, recuperação e alertas | Pendente. |
| Observação, métricas e incidentes | Pendente. |
| Aceite da infraestrutura e dos quatro produtos | Pendente. |
| Pendências formalmente aceitas e responsáveis | Pendente. |

Manter evidências públicas agregadas. Guardar dumps, manifestos com chaves
de objetos e detalhes de configuração sensíveis no armazenamento restrito
de operação.

## Correção do registro anual em 7 de dezembro de 2026

A imagem do frontend continuava usando `NEXT_PUBLIC_API_URL` em dois
handlers do Next.js. O valor relativo `/apae-geral/api` causava
`ERR_INVALID_URL` no servidor durante a criação e a listagem de anos.
A imagem local foi reconstruída sobre o commit
`0c038160a2b008d49766fa288d05a9f161054ac0` com
[o patch de registro anual](../../scripts/cutover/patches/apae-geral-annual-registry-url.patch).
Os handlers agora leem a variável de runtime `API_URL`, com o endereço
interno já configurado para o Service Java.

A simulação local do Postman confirmou POST e GET com status 500 na
imagem anterior e 201 e 200 na reconstrução. A simulação usou dados
sintéticos.
