# Testes automatizados da alternância Compose/k3s

Estratégia e matriz de cenários da [issue #163](https://github.com/IFPBEsp/APAE-INFRA/issues/163).
Complementa o [procedimento operacional](runtime-mode.md) da issue #140.

## O que estes testes são e o que não são

| | Testes automatizados (esta página) | Ensaio operacional na VPS |
| --- | --- | --- |
| Onde roda | Máquina local ou runner do GitHub Actions | VPS de produção da APAE |
| O que executa | Playbooks e role reais contra `localhost` | Playbooks reais contra a VPS |
| Docker, systemd, K3s | Dublês que registram cada comando | Serviços reais |
| Dados | Nenhum: PostgreSQL e MinIO são simulados | Containers e volumes reais |
| Quando | Em todo PR que altera a alternância | Em janela combinada, pelo administrador |
| O que comprova | Ordem, decisões, travas e mensagens da role | Que os produtos funcionam de fato |
| Registro | Logs sanitizados do CI | [runtime-mode-evidence.md](runtime-mode-evidence.md) |

Os testes não substituem o ensaio na VPS. Eles não comprovam que as imagens
sobem, que o K3s fica saudável, que o certificado real é válido nem que os
produtos atendem no navegador. Comprovam que, diante de cada resposta do host,
a role toma a decisão prevista e não executa comandos proibidos.

## Estratégia

`tests/test_runtime_mode.py` executa `ansible-playbook` com os playbooks reais
`activate-compose.yml` e `activate-cluster.yml`, a role `runtime_mode` sem
alterações e as variáveis de `inventories/production/group_vars/`. O host do
inventário de teste é `localhost` com conexão local, sem SSH e sem sudo.

### Executado de verdade

- Todas as tarefas da role, na ordem real: condições, laços, `include_tasks`,
  `block/rescue/always` e as mensagens de falha.
- Trava por `mkdir` atômico em `/run/lock/apae-test-<id>`, respeitando a
  validação de caminho da role, e sua liberação por `rmdir`.
- `wait_for` nas portas locais: um listener real em uma porta do Compose ou do cluster
  simula um processo fora do Docker. A porta 6443 da API é aberta por um
  simulador no próprio teste somente enquanto o K3s simulado está ativo, como
  aconteceria na VPS; o `/readyz` do dublê só responde com a porta aberta.
- `openssl x509` sobre um certificado gerado para o teste.
- Coleta real de memória e disco (`setup`), com limites mínimos reduzidos.
- Escrita do arquivo de modo e criação do seu diretório.
- Requisições HTTP das verificações de disponibilidade, contra um servidor
  local que responde 200 ou o código definido pelo cenário.

### Simulado

| Componente | Simulação |
| --- | --- |
| `docker`, `docker compose` | `tests/runtime_mode/driver.py`, com estado fictício dos containers. |
| `systemctl` (inclusive o módulo `systemd_service`) | Mesmo dublê; mantém `ActiveState` e habilitação das unidades. |
| `pgrep`, `ss`, `iptables`, `ip6tables` | Mesmo dublê. |
| `k3s kubectl`, `k3s-killall.sh` | Mesmo dublê, nos caminhos definidos no inventário. |
| API do K3s na porta 6443 | Listener real, aberto e fechado pelo teste conforme o estado do serviço `k3s` simulado. |
| Núcleo de renovação TLS | Mesmo dublê; responde `TLS_UNCHANGED`. O script real tem testes próprios em `tests/test_runtime_tls.py`. |
| Caminhos do host | Diretórios temporários para projetos Compose, binários e registro do modo. |
| Portas 80, 443 e 9003 | Portas livres sorteadas, sobrescritas no inventário de teste. |
| Dono `root` do registro de modo | `tests/runtime_mode/sitecustomize.py` registra e ignora o `chown` para root quando o teste não roda como root. |

O dublê encerra com código 97 qualquer comando fora do contrato conhecido.
Se a role passar a chamar uma operação nova, o teste falha até o dublê e os
cenários serem atualizados conscientemente.

### Proteção dos serviços de dados

Depois de cada execução, o teste percorre todos os comandos Docker registrados
e falha se:

- algum `docker compose` que altera estado (`up`, `stop`, `down`, `rm`,
  `restart`, `kill`, `create` etc.) não informar explicitamente os serviços;
- a seleção incluir `postgres`, `minio`, `minio-shared` ou os containers
  `apae-postgres` e `apae-minio-shared`;
- surgir um comando Docker fora de `inspect`, `ps`, `image`, `version`,
  `exec` no proxy e `compose`;
- PostgreSQL ou MinIO, ativos antes da execução, terminarem parados.

Os arquivos Compose simulados declaram `postgres`, `minio-shared` e `migrate`
em todos os projetos, como os arquivos reais, para que um comando sem
seleção de serviços seja detectado.

## Matriz de cenários

| Cenário | Sentido | Resultado esperado | Teste |
| --- | --- | --- | --- |
| Ativação completa | cluster → Compose | Sucesso; K3s parado e desabilitado; aplicações ativas; modo `compose` registrado por último | `test_compose_activation_from_cluster` |
| Ativação completa | Compose → cluster | Sucesso; aplicações paradas; firewall e K3s ativos e habilitados; modo `cluster` | `test_cluster_activation_from_compose` |
| Ida e volta | ambos | Dois sucessos seguidos; dados ativos; registro acompanha cada troca | `test_round_trip_keeps_data_services_and_records_each_mode` |
| Trava existente | Compose | Falha antes de qualquer comando; trava preservada (mesmo inode); modo inalterado | `test_existing_lock_blocks_operation_and_is_preserved` |
| Operação concorrente | ambos | Segunda falha sem executar comandos e sem remover a trava da primeira; a primeira conclui e libera | `test_concurrent_operation_is_rejected_while_first_holds_lock` |
| `--check` | Compose | Rejeitado antes de criar a trava | `test_check_mode_is_rejected_before_lock` |
| Porta publicada por outro container | Compose | Falha explícita antes do TLS e do `up` | `test_compose_port_published_by_other_container_aborts` |
| Porta ocupada fora do Docker | Compose | Falha explícita antes do `up` | `test_compose_port_with_foreign_listener_aborts` |
| Porta ainda publicada no Docker | cluster | Falha explícita antes de iniciar firewall e K3s | `test_cluster_port_still_published_aborts_before_starting_k3s` |
| Porta ocupada fora do Docker | cluster | Falha explícita antes de iniciar firewall e K3s; aplicações Compose continuam paradas | `test_cluster_port_with_foreign_listener_aborts_before_starting_k3s` |
| Falha no `up` de um projeto | Compose | Projetos seguintes não iniciam; proxy não recarrega; sem reversão; modo inalterado | `test_compose_start_failure_reports_partial_state` |
| Verificação HTTPS falha | Compose | Modo inalterado; estado parcial informado | `test_compose_http_check_failure_does_not_record_mode` |
| Rollout obrigatório falha | cluster | Modo inalterado; aplicações Compose continuam paradas | `test_cluster_rollout_failure_does_not_record_mode` |
| K3s não inicia | cluster | Modo inalterado; estado parcial informado | `test_k3s_start_failure_does_not_record_mode` |
| K3s inicia, mas a porta 6443 não abre | cluster | Falha na espera da porta, antes de `/readyz`; modo inalterado | `test_k3s_api_port_closed_does_not_record_mode` |
| MinIO cai depois que o K3s sobe | cluster | Rollouts concluídos, verificação final dos dados falha; modo inalterado | `test_cluster_data_service_failure_after_start_does_not_record_mode` |
| MinIO cai durante a troca | Compose | Verificação final falha; modo inalterado | `test_data_service_failure_after_switch_does_not_record_mode` |
| PostgreSQL parado antes | ambos | Falha no pré-check sem nenhuma alteração | `test_stopped_data_service_aborts_without_changes` |
| Volume de dados incorreto | cluster | Falha no pré-check sem nenhuma alteração | `test_wrong_data_volume_aborts_without_changes` |
| Serviço de dados na seleção | cluster | Falha no pré-check sem nenhuma alteração | `test_data_service_selected_for_switch_is_rejected` |
| `restart: always` efetivo | cluster | Falha no pré-check sem nenhuma alteração | `test_restart_always_is_rejected_before_changes` |

Em todos os cenários com trava adquirida, o teste confirma que ela foi
liberada, inclusive nas falhas tratadas pelo `rescue`. Nos cenários de falha
após a trava, a saída deve conter a etapa com falha e o aviso de que
"Pode haver alterações parciais; não foi executada reversão automática".
Os cenários de falha intermediária conferem que nenhuma reversão foi feita:
o modo anterior continua parado e o que já iniciou continua ativo.

### Ordem validada

Compose: parar e desabilitar o K3s → `k3s-killall.sh` → conferir portas →
renovação TLS → `up` de cada projeto na ordem do inventário → `nginx -t` →
`nginx -s reload` → verificações HTTP → verificação final dos dados →
registro do modo.

Cluster: `stop` de cada projeto na ordem inversa → conferir portas → iniciar
`k3s-api-firewall` → conferir regras IPv4 e IPv6 → iniciar K3s → porta 6443 → `/readyz` →
nós `Ready` → rollout de cada componente na ordem do inventário →
verificação final dos dados → registro do modo.

## Execução local

Requer Linux, Python 3.12+, `openssl`, `/run/lock` gravável pelo usuário e a
porta 6443 livre. A versão do `ansible-core` é a de `ansible/requirements.txt`.

```bash
python3 -m venv /tmp/runtime-mode-tests
/tmp/runtime-mode-tests/bin/pip install "$(grep -E '^ansible-core==' ansible/requirements.txt)" 'PyYAML==6.0.3'
RUNTIME_MODE_TESTS_REQUIRED=1 /tmp/runtime-mode-tests/bin/python -m unittest tests.test_runtime_mode -v
```

Para guardar os logs sanitizados de cada execução do playbook:

```bash
RUNTIME_MODE_TEST_LOG_DIR=/tmp/runtime-mode-logs RUNTIME_MODE_TESTS_REQUIRED=1 \
  /tmp/runtime-mode-tests/bin/python -m unittest tests.test_runtime_mode -v
```

A suíte leva cerca de 8 minutos: cada cenário executa o playbook completo, a
falha HTTP espera as 12 tentativas da role e os conflitos de porta esperam o
`timeout` do `wait_for`. Um cenário isolado pode ser executado pelo nome, por
exemplo `tests.test_runtime_mode.RuntimeModeBehaviourTest.test_cluster_activation_from_compose`.

Sem `ansible-playbook`, a suíte é pulada; com `RUNTIME_MODE_TESTS_REQUIRED=1`,
a ausência de pré-requisitos vira erro. O teste nunca usa o inventário
`hosts.yml` de produção, apenas as variáveis de `group_vars`.

## CI

O workflow `.github/workflows/runtime-mode-test.yml` executa a suíte em PRs e
pushes para `dev` e `main` que alterem:

- `ansible/roles/runtime_mode/**` (tarefas e templates);
- `ansible/playbooks/activate-compose.yml` e `activate-cluster.yml`;
- `ansible/inventories/production/group_vars/**` (variáveis);
- `ansible/ansible.cfg` e `ansible/requirements.txt`;
- `tests/test_runtime_mode.py`, `tests/runtime_mode/**` e o próprio workflow.

Os logs sanitizados de cada cenário são publicados como artefato
`runtime-mode-test-logs` por 14 dias. A sanitização troca caminhos
temporários, diretório do usuário, nome de usuário, grupo, hostname e portas
sorteadas por marcadores.

## Manutenção

- Nova etapa na role que chama um comando do host: incluir o comando no
  dublê e, se mudar a ordem, atualizar as asserções de ordem.
- Novo projeto, porta ou componente obrigatório no inventário: os testes leem
  as listas reais e passam a cobri-lo sem alteração.
- A disponibilidade específica do Gateway Fabric fica na issue #159.
