# Corte definitivo para o k3s

A [issue #169](https://github.com/IFPBEsp/APAE-INFRA/issues/169) coordena a
transferência do PostgreSQL e do MinIO, a primeira ativação dos produtos em
`apae-prod` e o aceite. O PostgreSQL `apae` do Compose é a origem dos dados
de produção. A captura final precisa representar o mesmo intervalo sem
escritas no banco e no armazenamento de objetos.

## Preparação e autorização da janela

- [ ] Nomear um operador de infraestrutura, responsáveis por PostgreSQL e
  armazenamento e um validador por produto. Registrar quem pode interromper
  o corte e quem libera escritas.
- [ ] Registrar início e término da janela, indisponibilidade estimada,
  prazo para decidir sobre rollback, duração da observação e contato de
  plantão. Estimar o tempo com ensaios de cópia, restore, migrations e
  recuperação já cronometrados. Avisar os usuários afetados.
- [ ] Integrar na `main` da INFRA PostgreSQL (#167), MinIO (#168), rotas
  (#113), proteção de tráfego interno (#114) e políticas do Gateway (#115).
  Conferir a adoção dos SealedSecrets (#93), Gateway (#111) e TLS (#112).
  Reconciliar os recursos aplicados a partir de branches ou manifests locais.
- [ ] Confirmar backup externo recuperável (#108), alertas exercitados
  (#116), manutenção e acesso de contingência (#117), sondas (#164) e
  capacidade real de execução simultânea (#162). Dimensionar e medir os
  rollouts serializados com os dois serviços de dados ativos.
- [ ] Para cada produto, capturar o SHA completo da `main`, publicar pelo
  fluxo da #106, homologar com dados isolados e aprovar e promover todos os
  digests da revisão. Registrar o commit da INFRA, o PR de promoção,
  o run de publicação, a evidência de homologação, configuração e réplicas.
  Reconsultar as quatro branches na data da janela e renovar a homologação
  se a versão escolhida mudar.
- [ ] Versionar no overlay de produção Services, rotas, configurações,
  recursos, sondas e referências aos SealedSecrets. Usar credenciais
  individuais com acesso restrito e os DNS internos dos Services de dados.
  Validar TLS, políticas de rede, origem das requisições e contrato para
  URLs de download. Conferir que homologação usa outro banco/buckets.
- [ ] Identificar escritores e dependências por revisão. Incluir containers,
  pods e Jobs, migrations no startup, CronJobs, rotinas do host, integrações,
  usuários externos, URLs pré-assinadas e uploads multipart.
- [ ] Ensaiar Geral com o bucket fixo e conferir o mapeamento de chaves para
  documentos existentes, inclusive itens legados que precisam continuar
  acessíveis. Obter aprovação do responsável para cada exceção.
- [ ] Executar o preflight abaixo. Registrar a saída agregada e revisar
  também os itens manuais deste checklist.

Na VPS, antes do congelamento e com os deployments de produção fora de
execução, usar a revisão da `main` escolhida para a etapa. O script consulta
Docker, ArgoCD, Kubernetes e PostgreSQL em modo de leitura. O retorno 0
confirma as verificações do script. A listagem de sessões é um instantâneo e
precisa ser repetida depois de bloquear os escritores.

```bash
sudo bash scripts/cutover/preflight.sh <sha-completo-da-main-da-infra>
```

Referências dos procedimentos de dados e publicação:

- [Migração PostgreSQL na #167](https://github.com/IFPBEsp/APAE-INFRA/pull/199)
- [Migração e verificação S3 na #168](https://github.com/IFPBEsp/APAE-INFRA/pull/203)
- [Backup e recuperação na #108](https://github.com/IFPBEsp/APAE-INFRA/issues/108)
- [Pull privado no GHCR e transição das imagens locais em `cutover`](ghcr-pull.md)
- [Homologação, promoção e rollback de imagens](../workflows/releases-gitops.md)

## Sequência de sincronização e configuração

Para ensaiar os PRs em conjunto, fixe o SHA da revisão candidata nas
sincronizações manuais do ArgoCD e registre-o no [registro](registro.md).
A revisão final deve entrar na `main` da INFRA para reconciliação regular.
A raiz registra as Applications. Sincronize `postgresql` e `minio` antes
do restore. Mantenha `postgresql-access` fora da sincronização até concluir
a comparação do banco restaurado com a origem, aplicar as permissões e
validar SCRAM e TLS. Essa Application permite TCP/5432 em `apae-data`
somente a partir dos quatro runtimes de `apae-prod` e dos Jobs de migration
identificados pelo label `app.kubernetes.io/component: database-migration`.

Os overlays de produção referenciam os seguintes Secrets. Gere os
SealedSecrets estritos no namespace `apae-prod` com os mesmos nomes.
Use as roles de runtime do PostgreSQL, as credenciais IAM restritas de
cada bucket e as chaves de sessão correspondentes. As variáveis de
endereço interno dos backends Java vêm de seus ConfigMaps.

| Secret | Chaves de configuração do produto |
| --- | --- |
| `api-secrets` | `DB_USERNAME`, `DB_PASSWORD`, `JWT_SECRET`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY` |
| `atendimento-secrets` | `DB_USER`, `DB_PASSWORD`, `JWT_SECRET`, `JWT_EXPIRATION`, `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD` |
| `gestao-escolar-backend-secrets` | `DATASOURCE_USERNAME`, `DATASOURCE_PASSWORD`, `JWT_SECRET`, `JWT_EXPIRATION`, `ADMIN_EMAIL`, `ADMIN_PASS`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY` |
| `site-comemorativo-secrets` | `DATABASE_URL`, `JWT_SECRET` |

Para o Site, `DATABASE_URL` deve usar o Service PostgreSQL do cluster,
banco `apae` e schema `site_comemorativo`. No Atendimento, preencha
`MINIO_ROOT_USER` e `MINIO_ROOT_PASSWORD` com a identidade IAM restrita
como campos internos do Secret. O Deployment projeta os valores nas
variáveis `S3_ACCESS_KEY` e `S3_SECRET_KEY` da revisão em produção.
As URLs assinadas usam o listener HTTPS S3, com operações públicas
limitadas a GET e HEAD. O certificado interno do PostgreSQL deve
ser rotacionado antes de expirar, com nova CA de cliente se necessário.

Sincronize os produtos e as políticas `nginx-http-policies-prod` e
`nginx-http-policies-atendimento-prod` sob manutenção. Valide Services,
EndpointSlices e permissões antes de sincronizar `nginx-gateway`. A
sincronização do Gateway muda o listener HTTPS compartilhado para
`apae-prod`. Valide então `Accepted` e `ResolvedRefs` das quatro rotas
com a geração corrente e execute as verificações externas da matriz.
Mantenha as réplicas em zero até registrar as imagens, credenciais e
migrations da primeira ativação.

## Execução e decisões

| Ordem | Ação | Evidência e decisão |
| --- | --- | --- |
| 1 | Infra abre a janela, ativa a manutenção no Gateway e mantém produtos Compose e destinos fora do tráfego. Suspende rotinas e reconciliações capazes de reativar escritores, inclusive restaurações automáticas. | Horário, confirmação de manutenção externa, inventário e estado dos agendamentos. Coordenar a operação com a trava usada pela alternância e pelo backup. |
| 2 | Responsáveis pelos dados drenam requisições e multipart. Bloqueiam o login das roles escritoras legadas, encerram as sessões existentes e impedem operações de escrita na origem S3. Consideram credenciais já emitidas, URLs assinadas e acesso direto. | Confirmar escritores parados, sessões drenadas, zero transações preparadas e ausência de operações de escrita S3. Registrar o horário do último bloqueio como início da captura coordenada. |
| 3 | Com ambos congelados, equipe de dados executa os dumps do PostgreSQL e o inventário final S3. Confere checksums e valida a cópia externa cifrada. Restaura o PostgreSQL em destino isolado e transfere e verifica objetos conforme #167/#168. | ID do backup, SHA-256 dos artefatos, totais por ambiente, tempo por etapa e revisão dos utilitários. Manter origens congeladas durante todas as verificações. |
| 4 | Comparam DDL, extensões, owners, grants, contagens, conteúdo, sequências e históricos antes das migrations. Comparam por S3 chaves, bytes, SHA-256, metadados e tags. Cruzam todas as referências do banco restaurado com as chaves finais, considerando o mapeamento do Geral. | Registrar contagens e hashes agregados. Resolver referências ausentes, chaves extras, órfãos, colisões e diferenças antes de seguir. |
| 5 | Aplicam grants e executam migrations serializadas com credenciais temporárias. Ordem inicial de ensaio: Geral, Atendimento, Gestão Escolar, Site. Confirmar no ensaio dependências e comandos de cada revisão, incluindo Flyway e Prisma. Desabilitar migrations automáticas em pods de runtime. | Resultado e histórico por Job, revisão e digest. Revogar credenciais temporárias, reaplicar grants e validar permissões após alterações de schema. |
| 6 | Infra e responsáveis sincronizam as Applications explicitamente pelo ArgoCD na revisão acordada. Sob manutenção, verificam réplicas, digests, recursos, acesso aos dados e a matriz funcional. Exercitam login, logout, permissões e fluxos que escrevem com dados sintéticos aprovados. | Este é o primeiro ponto em que pode haver escritas de aplicação no destino. Registrar o horário real. Se um teste exigir operação de negócio, aplicar o procedimento pós-escrita em caso de rollback. |
| 7 | Infra libera tráfego público exclusivamente para o cluster, com aceite dos responsáveis. Habilita Jobs e integrações aprovados. Confere ausência de consumidores nos endpoints antigos. | Evidência externa de DNS/TLS/rotas e verificação de conexões e acessos nas origens. Monitorar os quatro produtos e os serviços de dados. |
| 8 | Infra verifica backup da nova topologia e restauração isolada (#108), testa alertas (#116) e conduz reinicialização controlada da VPS com acesso de contingência. Repete a verificação de dados, volumes, endpoints e fluxos após o reboot. | Confirmar persistência, sucesso dos Jobs, permanência dos containers legados parados e recuperação dentro do tempo aprovado. Concluir a observação e formalizar o aceite. |

Interromper a janela se houver escrita em mais de uma origem, falha de
backup ou restore, divergência de dados ou referências, erro de migration,
perda de conectividade ou de controle de acesso, esgotamento de recursos,
falha de fluxo crítico ou tempo restante insuficiente para recuperação.
Registrar o último ponto concluído, manter a manutenção e acionar o
procedimento correspondente ao estado das escritas.

## Matriz de validação funcional

Executar na revisão promovida e com papéis autorizados e restritos. Usar
registros sintéticos identificáveis e removê-los conforme aprovado pelo
responsável. Registrar executor, horário, cenário, resultado e evidência
sanitizada por linha.

| Produto e validador | Sessão e navegação | Operação de negócio e API | Documentos e rotinas |
| --- | --- | --- | --- |
| APAE Geral — responsável a designar | Login, logout, navegação sob `/apae-geral` e acesso negado a perfil restrito | Consultar paciente sintético, registrar alteração autorizada e consultar pela API | Ler documento migrado, subir e baixar novo documento, conferir proprietário, chave, acesso negado e eventual URL assinada |
| APAE Atendimento — responsável a designar | Login, logout, navegação sob `/atendimento` e acesso por perfil | Consultar profissionais do Geral, registrar atendimento sintético e consultar pela API | Anexar, baixar e conferir referência a objeto; validar endpoint externo de assinatura se utilizado |
| APAE Gestão Escolar — responsável a designar | Login, logout, navegação sob `/gestao-escolar` e acesso por perfil | Consultar professor do Geral, cadastrar ou alterar registro escolar sintético e consultar pela API | Validar documentos do fluxo implementado na revisão e permissões de bucket; exercitar integrações identificadas |
| Site Comemorativo — responsável a designar | Navegação pública sob `/site-comemorativo` e login/logout administrativo quando disponível | Consultar publicação, validar criação e edição administrativa e refletir a mudança na rota pública | Confirmar na revisão a origem das mídias, o fluxo de publicação e as rotinas agendadas quando existentes |

## Recuperação e encerramento

**Antes de escritas de aplicação no destino.** Manter o tráfego em
manutenção. Desativar workloads e integrações no cluster e verificar o
isolamento do destino. Avaliar se o legado preserva a captura e se os
backends anteriores são compatíveis. Com autorização do responsável pelo
corte, reverter bloqueios de origem, reativar apenas os escritores legados e
validar o tráfego antes de retirar a manutenção. Preservar os artefatos e
volumes da tentativa.

**Após escritas no destino.** Manter os dois lados congelados. Capturar
PostgreSQL e MinIO do k3s novamente no mesmo ponto. Preferir recuperar o
cluster pela revisão ou pelo backup aprovado. Para retorno excepcional,
restaurar numa origem isolada e ensaiar a transformação de schema e a
reconciliação reversa de objetos novos, alterados e excluídos. Conferir
referências e fluxos antes de reabrir exatamente um ambiente. Rollback do
digest de uma aplicação exige também compatibilidade com as migrations já
aplicadas.

**Observação e aceite.** Registrar o intervalo acordado, erros HTTP,
latência, disponibilidade, OOMs/restarts, capacidade, falhas de Jobs,
backup, tráfego legado e incidentes. Os responsáveis devem definir limites
numéricos de erros e latência antes da janela e registrar os valores
observados. Ao final, requerer fluxos críticos aprovados, nenhuma
divergência inexplicada, nenhum consumidor legado e nenhuma falha crítica
aberta. Registrar pendências aceitas, dono e prazo. Com a aprovação
nominal de cada produto e da infraestrutura, declarar o k3s como único
ambiente operacional, desabilitar o retorno rotineiro ao Compose e
preservar seus volumes e containers parados para a #170.

O [registro do corte](registro.md) reúne versões, evidências, observação e
aceite.
