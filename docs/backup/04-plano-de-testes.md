# 04 — Plano de teste de restauração

[← Índice](README.md)

## Objetivo e preparação

Demonstrar recuperação sem acesso à VPS original e medir as metas da matriz. O piloto local foi concluído. O [balanço da entrega](#balanço-da-entrega-da-108) registra a cobertura atual. O [aceite operacional da #108](#aceite-operacional-pendente-da-108) depende dos ensaios e aprovações pendentes.

A #108 deve preparar uma VPS/VM separada, com recursos comparáveis e rede isolada. Namespace diferente no cluster de produção não é isolamento de desastre. Usar dados sintéticos inicialmente; dados reais exigem acesso restrito, cifragem, autorização institucional e descarte registrado. Bloquear saída por padrão, permitindo apenas destinos indispensáveis; usar DNS privado, mail sink e mocks de integrações. Não publicar rotas ou emitir mensagens reais. Credencial de teste deve ter leitura dos backups, sem poder apagar produção.

Registrar volume, banda, hardware, versões, commit, snapshot, custos previstos e teto de duração. Obter acesso ao cofre com o suplente antes de iniciar. Congelar prune durante o ensaio e nunca interromper a VPS de produção para simular sua perda.

## Casos e resultados esperados

| ID | Cenário | Execução e evidência exigida |
| --- | --- | --- |
| T01 | Perda completa da VPS | Recuperar pelo documento 03, sem ler o host original; demonstrar cluster, Secrets, bancos, arquivos e fluxos funcionais |
| T02 | SQLite embarcado definido na #90 / PR #118 | Restaurar `server/db/`, token e configuração do k3s `v1.36.5+k3s1`; validar API, nós, recursos e acesso administrativo em modo cluster. Embedded etcd e datastore externo: não aplicáveis |
| T03 | Consistência de negócio | Criar registros/anexos sentinela antes e depois do ponto de captura; validar vínculo banco/arquivo, contagens e checksums no conjunto recuperado |
| T04 | Exclusão/corrupção recente | Recuperar um conjunto mais antigo em ambiente vazio e demonstrar ausência da corrupção; medir perda adicional |
| T05 | Falha de backup | Simular credencial inválida e erro de dump em ambiente de teste; nenhum conjunto parcial pode ser declarado sucesso; alerta chega ao canal correto |
| T06 | Ausência de execução | Parar apenas o timer de teste e simular VPS ausente; detector externo alerta sem depender do cluster |
| T07 | Custódia e rotação | Suplente recupera senha, token e chaves sem o titular; restaurar backup anterior à rotação com o material correto |
| T08 | Retenção e permissões | Em bucket descartável, ensaiar dry-run, prune/check, bloqueio de acesso público e limites reais de cada credencial; não apagar objetos de produção |
| T09 | Corrupção no repositório | Em cópia descartável, alterar/remover objeto de teste e comprovar detecção de integridade e escalonamento |
| T10 | Coldline, se aprovado | Recuperar conjunto autossuficiente sem R2; medir retrieval, transferência, tempo e custo; validar retenção de 100 dias |
| T11 | Reconstrução por GitOps | Cluster vazio, sem datastore antigo; restaurar chaves, bootstrap, volumes e dados, validando que Git sozinho não é tratado como backup |
| T12 | Controle de recursos | Medir pausa de escrita, CPU/RAM/disco e duração de backup/restauração sob volume representativo; comprovar margem no host |
| T13 | B2, se aprovado | Recuperar snapshots sem R2 nem VPS original; validar manifesto, retenção, permissões, alerta de cópia ausente, meta de 26h e custo de download/checks |
| T14 | Backup e alternância Compose/k3s | Retirado do escopo da #108. A topologia alvo usa k3s com PostgreSQL e MinIO no cluster |

Para serviços ainda não implantados, registrar `não executado — dependência pendente`, sem declarar aprovação. Não testar motores hipotéticos como se fossem usados em produção.

## Medição e aceite

Registrar `t0` como início simulado da interrupção, `tp` como ponto consistente recuperado e `tf` como liberação funcional. `RPO observado = t0 - tp`; `RTO observado = tf - t0`. Cronometrar também detecção, obtenção do host, download, datastore, bancos, volumes e validação. Se a obtenção do host for simulada, informar tempo excluído e não declarar o RTO global comprovado.

Aceitar somente se os componentes obrigatórios do manifesto forem recuperados, checksums e validações de negócio passarem, acesso público e integrações reais permanecerem bloqueados durante o teste, alertas chegarem ao titular/suplente e as metas aprovadas forem atendidas. Falhas geram correção e novo ensaio do cenário afetado; não transformar meta em aprovação retroativa.

## Frequência e relatório

Executar ensaio completo antes da produção e trimestralmente; mensalmente, restaurar amostra de banco e arquivo. Repetir cenários afetados após troca de datastore, versão principal, storage, ferramenta de Secrets, chaves ou procedimento de backup. Check semanal e leitura mensal seguem documento 03.

Modelo de relatório, sem dados pessoais ou segredos:

| Campo | Preenchimento na execução |
| --- | --- |
| Data, executor e revisor | Pendente |
| Cenários e componentes | Pendente |
| Ambiente isolado e controles de rede | Pendente |
| Commit, versões, snapshot e manifesto | Pendente |
| Volume e banda medidos | Pendente |
| t0, tp, tf e tempos por etapa | Pendente |
| RPO/RTO alvo e observado | Pendente |
| Checksums, contagens e fluxos validados | Pendente |
| Alertas recebidos e confirmação | Pendente |
| Custo previsto/real e limites | Pendente |
| Resultado, desvios e ações com responsável/prazo | Pendente |
| Descarte dos dados e ambiente, revogação das credenciais | Pendente |

Guardar evidências sensíveis em local institucional restrito, referenciando no PR apenas relatório sanitizado. Remover ambiente e dados de teste, revogar credenciais temporárias e verificar que timers de produção continuam ativos após o ensaio.

## Relatório do piloto local — 01/12/2026

O piloto usou k3s `v1.36.5+k3s1` em k3d, PostgreSQL 18, MinIO e restic `0.18.1`, com dados sintéticos e dois PVCs `local-path`. O conjunto continha o SQLite e o token do k3s, o dump do PostgreSQL com objetos globais, um objeto MinIO com seu tipo de conteúdo e um manifesto de checksums. O restic gravou o conjunto em um bucket MinIO compatível com S3, separado do cluster e executado na mesma máquina. A API do laboratório e o destino do backup foram expostos somente em loopback.

| Medida | Resultado |
| --- | --- |
| Captura, envio e verificação de 7,9 MiB | 10 s |
| RPO observado dos dados de negócio | 20 s entre o ponto de captura e a perda simulada |
| RPO observado do estado do k3s | 14 s entre o k3s parado para a captura e a perda simulada |
| RTO observado | 2 min 27 s entre a perda simulada e a validação final, incluindo a repetição do bootstrap |

- **T01 e T02, simulação local.** O nó Docker original e seu volume do k3s foram removidos. Um novo nó, com outro volume, recuperou o marcador Kubernetes do SQLite. Os dois PVCs dos serviços foram recriados e ficaram `Bound` com `local-path`.
- **T03, cenário sintético.** A função PostgreSQL de teste leu o registro restaurado com a permissão esperada. A referência apontou para o objeto MinIO restaurado com o mesmo SHA-256 e tipo de conteúdo. O registro inserido depois da captura ficou ausente, conforme esperado.
- **T08, verificações parciais.** O bucket descartável recusou acesso anônimo e o restic recusou a senha incorreta. A leitura completa do repositório e os checksums dos arquivos restaurados passaram. Retenção, `prune` e permissões granulares ficaram para o ensaio no destino externo.
- **Desvio corrigido.** O primeiro nó de recuperação recebeu um token novo do k3d, e o k3s recusou o bootstrap cifrado do SQLite. O novo bootstrap com o token original recuperado do conjunto funcionou. O runbook deve exigir que o mesmo token seja fornecido antes da primeira inicialização com o datastore restaurado.
- **Descarte.** Cluster, bucket e credenciais temporárias foram removidos após a validação. A produção ficou fora do ensaio.

## Teste de armazenamento externo no R2 — 01/12/2026

A equipe executou o restic `0.18.1` com uma credencial de leitura e escrita restrita ao bucket de teste `apae-backup-piloto`. O restic inicializou o repositório cifrado no R2, gravou um arquivo sintético, executou `check --read-data` e restaurou o snapshot com `--verify`. O SHA-256 original coincidiu com o do arquivo restaurado.

| Evidência | Resultado |
| --- | --- |
| Prefixo no bucket | `restic-piloto-20261201T142932Z-7t3z13O4` |
| Snapshot | `de78bf211d0ecea35021de871ffea831abbd495ff96139f8b9af9d78b1a9eac2` |
| SHA-256 do arquivo | `35d07e745cb51ab41457f47bd594163a285bb0ba295891114fe4c222b6ecfd72` |
| Inicialização e backup | 12 s |
| Restauração e verificação do arquivo | 5 s |
| Restauração com token `Object Read Only` | 3 s, com o mesmo SHA-256 |
| Tentativa de gravar com token `Object Read Only` | HTTP `403 AccessDenied` |

A restauração com `Object Read Only`, restrito ao bucket de teste, usou o mesmo snapshot e a opção `--no-lock` do restic. A tentativa de gravar um objeto sintético em uma chave separada foi recusada. A retenção e o `prune` no R2 e a validação de acesso em outro host seguem pendentes. As medições deste teste com um arquivo sintético correspondem às operações do restic.

## Retenção e detecção de falhas — 01/12/2026

Foram usados repositórios locais descartáveis com restic `0.18.1`, snapshots sintéticos e fuso `America/Recife`. O teste de retenção selecionou os componentes por tag e agrupou os snapshots por `host,paths`. Os testes deixaram intacto o snapshot do R2.

| Cenário | Resultado |
| --- | --- |
| Retenção de negócio em `--dry-run` | `--keep-within 48h --keep-within-daily 7d` selecionou 13 de 31 snapshots regulares. `--keep-tag preservar` manteve mais um snapshot, de 8 dias |
| Retenção de plataforma em `--dry-run` | `--keep-within-daily 7d` selecionou 7 de 16 snapshots |
| Repositório sem backup recente | A janela usou o snapshot mais recente do grupo como referência. Snapshots com 20 e 25 dias em relação à data de referência do teste foram mantidos |
| Aplicação local de `forget` e `prune` | O `dry-run` manteve os 53 snapshots intactos. A aplicação removeu os 27 previstos, preservou os casos fora do filtro e reduziu os packs de 25.877 para 10.891 bytes |
| Verificação após manutenção | `check --read-data` passou. Quatro restaurações tiveram SHA-256 correspondente, incluindo o conjunto de oito dias marcado para preservação |
| Origem ausente | O backup retornou erro e deixou o repositório sem snapshots |
| Arquivo ilegível em uma origem válida | O backup retornou código 3 e gravou um snapshot parcial. A presença de um snapshot por si só é insuficiente para emitir um recibo de sucesso |
| Corrupção de um byte em um pack | `check --read-data` identificou o pack danificado e retornou código 1 |

O ensaio de retenção durou 51 s. A captura usou caminho relativo na área de preparação. A primeira tentativa com caminho absoluto também trouxe metadados de diretórios ancestrais do host e falhou ao aplicar a propriedade de `/tmp` no ambiente local. A entrega de alertas e a manutenção com `forget` e `prune` no R2 seguem para a homologação.

## Verificação local da automação

O [playbook de backup](../../ansible/playbooks/backup.yml) instala o executor, a recuperação de capturas interrompidas e os timers desabilitados por padrão. O [runbook](../../ansible/docs/backup-recovery.md) registra o inventário e os procedimentos exigidos para ativar o primeiro ambiente.

| Verificação | Resultado local |
| --- | --- |
| Executor com restic real em repositório descartável | Publicou o ID final confirmado, recuperou o arquivo e manteve o snapshot incompleto fora da seleção de retenção |
| Falha de captura e retomada | Os testes verificaram a manutenção bloqueada e a preservação do marcador quando a retomada falha |
| Cópia a frio do volume MinIO | Dois processos locais em diretórios distintos. A restauração preservou os IDs e os SHA-256 de duas versões do mesmo objeto e o tipo de conteúdo |
| Transporte de alertas | Um receptor HTTPS local recebeu três requisições, com sucesso da captura, falha de captura e falha de manutenção. O monitor externo ainda precisa comprovar entrega e ausência de heartbeat |
| Configuração | Sintaxe Ansible, lint do papel de backup e validação das unidades systemd renderizadas passaram |

### Balanço da entrega da #108

| Área | Resultado registrado | Acompanhamento por função |
| --- | --- | --- |
| Captura do cluster | Automação instalada, primeira captura manual do k3s, PostgreSQL e MinIO confirmada no R2 e timer de captura ativo na VPS | Infra acompanha as próximas capturas e define o procedimento de desbloqueio do staging após reinício |
| Armazenamento e retenção | Repositório restic cifrado e externo provisionado. Acesso de recuperação confirmado no repositório de produção. Retenção com remoção validada em prefixo descartável no R2 | Infra e administração do R2 habilitam a manutenção separadamente e acompanham a política de produção |
| Monitoramento | Primeiro heartbeat de produção aceito. Mensagem de confirmação enviada pelo comando de teste da VPS recebida no Discord | Observabilidade e Infra acompanham a primeira confirmação automática e os alertas reais de falha e ausência. A substituição da Ping URL exposta permanece sem confirmação |
| Recuperação e integridade | Perda simulada do nó e restauração do k3s, PostgreSQL e MinIO em laboratório local com dados sintéticos. Restauração de arquivo sintético do R2 validada por SHA-256 | Homologação do conjunto de produção em host independente e verificação funcional dos produtos não executadas. Acompanhamento por Infra, custodiantes e squads |
| RPO/RTO | Medições disponíveis para o piloto local | Infra e squads medem na restauração independente e comparam com as metas registradas na #107 |
| Procedimento de recuperação | [Runbook operacional](../../ansible/docs/backup-recovery.md) documenta a recuperação e o acesso ao material mantido no cofre | Infra e custodiantes mantêm os acessos e o procedimento |

### Inicialização do repositório de produção — 07/12/2026

O restic inicializou `restic/cluster` no bucket `apae-backup-prod` em Eastern North America (`ENAM`). A credencial de recuperação `Object Read Only` abriu o mesmo repositório e listou zero snapshots. A execução validou acesso e descriptografia da configuração do repositório antes do primeiro backup.

O staging da VPS foi montado em `/var/lib/apae-backup-staging`. A checagem confirmou `ext4` em `/dev/mapper/apae-backup-staging`, dispositivo do tipo `crypt`, com 2 GiB de capacidade e 1,9 GiB livres. A montagem usa desbloqueio manual nesta etapa. O procedimento operacional após reinicialização permanece pendente.

A equipe configurou a integração Healthchecks.io → Discord e preencheu a Ping URL do check de produção na VPS. A mensagem de teste apareceu no Discord às 16h36, no horário de Recife. Isso confirma a entrega de teste pelo webhook. Os alertas automáticos de falha e ausência de execução ainda precisam ser verificados.

A confirmação de sucesso enviada diretamente pelo executor foi testada em um webhook simulado localmente. O executor aceitou HTTP 200 e, em HTTP 404, informou o erro sem expor a URL. Um ensaio com restic descartável confirmou que HTTP 503 no Discord preserva o recibo e o resultado do backup.

Em 7 de dezembro de 2026, o teste de entrega iniciado na VPS com `discord-success-test` apareceu no canal do Discord às 17h23 (Recife), conforme captura de tela compartilhada pela equipe. A validação da confirmação automática após um snapshot real no R2 segue pendente.

O playbook foi aplicado à VPS com os dois timers desabilitados. O `preflight` retornou sucesso sem modificar workloads. Com o `EnvironmentFile` do serviço, a consulta do restic abriu a versão 2 do repositório `29d31806`, no prefixo `restic/cluster`, e terminou com código zero. O aviso sobre cache veio da unidade transitória sem `HOME` ou `XDG_CACHE_HOME`. A consulta do runbook usa `--no-cache`.

### Primeira captura de produção — 07/12/2026

| Evidência | Resultado |
| --- | --- |
| Snapshot confirmado no R2 | `474630ce7acd19a47ceb675fa441295634a7056dc809323172c40797e332afce` |
| ID de captura | `capture-7e683ed6128b45a5b366a4138dff2416` |
| Ponto dos dados | 16h51min59s em Recife (`19:51:59Z`) |
| Conclusão | 16h54min32s em Recife, 2 min 51 s após o início manual |
| Primeiro sinal no monitor | POST recebido às 16h54, horário de Recife. O painel mostrou a transição de `Paused` para `Up` |

O systemd confirmou a conclusão do serviço. O executor gravou o recibo após a retomada dos Deployments, a confirmação do snapshot e a resposta de sucesso do endpoint de monitoramento. O recebimento de alertas no Discord, os fluxos dos produtos e a restauração em host independente têm evidências próprias. O tempo do job mede a captura, não o RTO de recuperação.

### Ativação do agendamento — 07/12/2026

O playbook terminou sem falhas. O systemd confirmou `apae-backup.timer` ativo e habilitado, com próxima captura em 08/12/2026 às 00h, horário de Recife. O serviço de recuperação no boot foi habilitado. O timer de manutenção permaneceu desativado. A ativação terminou com o serviço de captura inativo, sem disparar um backup imediato.

### Compatibilidade com a topologia integrada — 06/12/2026

O inventário Ansible foi conferido com os manifests da #169 no commit `a08a4ac`, renderizados com Kustomize. O PostgreSQL aponta para `apae-data/statefulset/postgresql`, com acesso administrativo via socket. O MinIO aponta para `apae-storage/deployment/minio` e para o PVC `minio-data`, na classe `local-path-retain`. O executor aceita essa classe quando o provisionador é `rancher.io/local-path`, o PV pertence ao claim e o volume está no nó configurado. Os testes locais verificaram a recusa de PV de outro claim, de PVC usado durante a captura e de banco presente no servidor mas ausente do inventário.

A imagem PostgreSQL 16.16 fixada na #169 foi executada em um container descartável sem rede, com as regras `pg_hba.conf` e `pg_ident.conf` dos manifests. A consulta encontrou o banco sintético `apae`, o dump incluiu a tabela sentinela e a cópia de objetos globais incluiu a role `apae_cluster_admin`. A suíte local completou 86 testes com sucesso.

Na consulta de leitura na VPS, o nó apareceu `Ready` com k3s `v1.36.5+k3s1` e o PV do MinIO apareceu `Bound`, na classe `local-path-retain` e com afinidade para o mesmo nó. O hostname foi preenchido apenas no inventário privado.

O inventário consultado na VPS mostrou `api`, `atendimento`, `gestao-escolar-backend`, `site-comemorativo` e `minio` com uma réplica disponível cada. As consultas não retornaram Jobs, CronJobs ou HPAs em `apae-prod` e `apae-storage`.

O executor drenou e retomou cinco Deployments sintéticos em um k3s `v1.36.5+k3s1` descartável, preservando as réplicas originais `2/0/1/1/1`. A retomada ocorreu após uma pausa bem-sucedida e após simular uma sessão PostgreSQL restante, que fez a captura abortar. Os 89 testes locais e o lint Ansible passaram. A medição da duração da pausa do backup foi dispensada em 07/12/2026. A retomada dos workloads reais na primeira captura e as medições de RPO/RTO no ensaio de recuperação seguem no aceite.

## Aceite operacional pendente da #108

- [ ] **Recuperação independente, T01–T03.** Infra e custodiantes restauram
  um snapshot confirmado do R2 em uma VPS ou VM de recuperação independente
  com a credencial somente leitura. Usar o
  [runbook](../../ansible/docs/backup-recovery.md#recuperar-em-uma-vps-limpa-e-isolada).
  Registrar versão, ID do snapshot, checksums, saúde do k3s, consultas no
  PostgreSQL e leitura no MinIO. As squads validam os fluxos essenciais dos
  produtos em rede isolada.
- [ ] **RPO e RTO.** Registrar `t0`, `tp` e `tf`, duração por etapa,
  volume, banda e qualquer tempo excluído. Comparar os resultados por
  componente e o tempo total de retomada com as
  [metas da matriz](02-matriz-de-protecao.md) após aprovação na #107.
- [ ] **Alerta de falha, T05.** Usar um check externo e um timer exclusivos
  do ensaio. Forçar falha de captura no ambiente isolado, conferir a
  ausência de recibo de sucesso e registrar o alerta recebido no canal de
  teste, horário e confirmação por titular e suplente.
- [ ] **Alerta de ausência, T06.** Após um heartbeat bem-sucedido no check
  de teste, interromper apenas o timer de ensaio. Registrar se o alerta
  chegou depois do período e da tolerância configurados, e a notificação
  de recuperação após a retomada. Preservar o timer de produção.
- [ ] **Custódia e desbloqueio, T07.** A Infra registra o titular, o suplente
  e a cobertura no registro restrito. Após reinicializar o host de ensaio,
  o suplente recupera o acesso pelo cofre, desbloqueia e monta o staging e
  valida o preflight. Registrar o resultado e a reação a uma captura perdida.
- [ ] **Aprovação da estratégia.** Registrar a decisão da #107, incluindo
  aprovadores, data, responsáveis e metas aprovadas.
  [Registro de decisões](05-aprovacoes-e-pendencias.md)

Usar o [modelo de relatório](#frequência-e-relatório) para registrar as
evidências. T08 deve continuar em um destino descartável quando o ensaio
exigir gravação, retenção ou exclusão.

### Retenção no bucket descartável

O ensaio usou dez snapshots sintéticos, incluindo uma cópia de oito dias marcada com `preservar`. O `dry-run` selecionou exatamente oito snapshots a manter e dois a retirar. Os dois previstos foram removidos, a verificação dos dados passou antes e depois de `prune`, e três restaurações recuperaram o conteúdo esperado, incluindo a cópia preservada.

| Destino | Tempo | Resultado |
| --- | --- | --- |
| Disco local descartável | 12 s | 10 snapshots antes, 8 mantidos, 2 removidos e 3 restaurações verificadas |
| R2, prefixo `restic-retencao-20261201T192637Z-XIQXHcQK` | 126 s | 10 snapshots antes, 8 mantidos, 2 removidos e 3 restaurações verificadas |

O prefixo do teste é independente do snapshot do primeiro piloto. O R2 foi validado para a política descartável; a aprovação da política institucional de produção permanece na #107.
