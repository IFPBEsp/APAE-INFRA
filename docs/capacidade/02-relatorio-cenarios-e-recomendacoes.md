# Relatório de Validação de Capacidade, Cenários e Recomendações

[← Voltar ao Orçamento de Capacidade](01-orcamento-e-capacidade-vps.md) | [Índice Geral](../README.md)

Este relatório consolida os cenários de teste, resultados observados, limitações encontradas e os encaminhamentos necessários para a operação estável dos produtos e componentes da plataforma na VPS HostGator NVMe 4 (2 vCPUs, 4 GB RAM, 100 GB NVMe), finalizando as entregas da [issue #162](https://github.com/IFPBEsp/APAE-INFRA/issues/162).

---

## 1. Critérios de Aceite e Status de Atendimento

| Critério de Aceite | Status | Evidência / Referência |
| :--- | :---: | :--- |
| **Inventário dos serviços no host e no cluster** | Concluído | Mapeado em [01-orcamento-e-capacidade-vps.md](01-orcamento-e-capacidade-vps.md#2-inventário-de-componentes-por-modo-de-operação). |
| **Capacidade disponível na VPS verificada** | Concluído | 2 vCPUs (2.000m), 3.915 MiB RAM totais, 98 GB disco (77 GB livres em 26/11/2026). |
| **Consumo dos serviços de dados e plataforma medido** | Concluído | Dados Docker (~147–190 MiB) e plataforma K8s (~493–595 MiB) medidos em repouso e durante teste. |
| **Requests e limits revisados com base nas necessidades** | Concluído (Proposta) | Revisão baseada nas medições reais (`apae` frontend consumiu 3m/45 MiB contra 100m/128 MiB declarados); aplicação nos manifests pendente de PR específico. |
| **Orçamento considera SO, serviços fora do K8s e margem** | Concluído | `system-reserved=512Mi`, `kube-reserved=512Mi`. |
| **Cenários representativos de execução registrados** | Parcial (Cenários 2 e 3 medidos) | Cenário 2 (plataforma) e Cenário 3 parcial (`apae-geral`: `apae` 30/30 OK, `api` em `Error`) medidos na VPS; Cenário 1 (Compose) pendente. |
| **Comportamento durante rollout e backup avaliado** | Parcial (Pendente ensaio) | Análise teórica de `maxSurge`/`Recreate` concluída; ensaio prático conjunto com rollout e backup (#108) pendente de execução. |
| **Verificação de OOM, reinícios e saturação de CPU/disco** | Concluído (Baseline e Cenário 3) | Zero OOM no kernel; disco detalhado (76–77 GB livres); `apae` com 0 reinícios e `api` com 5 reinícios (`Error` de inicialização). |
| **Definição de produtos/componentes simultâneos** | Parcial (Estimativa) | Plataforma + `apae` frontend medidos; demais combinações com produtos permanecem como estimativa até validação completa dos backends. |
| **Limitações e encaminhamentos documentados** | Concluído | Formalizados na Seção 5 (incluindo condicionantes de `failSwapOn`, `Recreate` e upgrade para 8 GB). |

---

## 2. Cenários de Teste e Validação Operacional

Para validar a capacidade sem colocar em risco os bancos de dados compartilhados (`apae-postgres` e `apae-minio-shared`), foram estruturados quatro cenários controlados:

### Cenário 1: Baseline e Modo Compose Ativo *(Pendente de coleta na VPS)*

* **Status:** **Pendente** — ainda sem evidência coletada nesta revisão.
* **Objetivo:** Medir o consumo real do host executando os serviços de dados permanentes e a stack legada Compose (`/opt/apae/*`).
* **Condições previstas:** K3s parado via `activate-compose.yml`. Containers do Docker em execução.
* **Estimativa de referência:**
  * Uso de Memória no Host: ~1.800 MiB a ~2.200 MiB.
  * CPU em Repouso: Load average < 0.3.
  * OOMKill / Saturação: Ausente.

### Cenário 2: Modo Cluster Base (Plataforma sem Produtos) *(Medido)*

* **Status:** **Concluído / Medido em 26/11/2026 03:04 UTC** (`replicas: 0` nos produtos).
* **Objetivo:** Medir o custo inegociável da infraestrutura K3s + ArgoCD + NGINX Gateway Fabric + Sealed Secrets.
* **Condições:** `activate-cluster.yml` aplicado. Produtos com `replicas: 0`.
* **Métricas Reais Obtidas na VPS (26/11/2026 03:04 UTC):**
  * **Uptime e Carga:** Load average `0.10, 0.13, 0.09` (sistema totalmente ocioso, sem gargalo de CPU).
  * **Memória RAM Host:** Total: `3.915 MiB` | Usada: `1.708 MiB` | Buff/Cache: `1.826 MiB` | **Disponível: 1.907 MiB**.
  * **Swap:** `0 B` (desativada no host).
  * **Disco (`/dev/sda3`):** 98 GB total, 17 GB usados (19%), **77 GB disponíveis**.
  * **Docker Permanente:**
    * `apae-minio-shared`: CPU 0.00% / Memória **161.7 MiB** (4.13%).
    * `apae-postgres`: CPU 0.00% / Memória **27.85 MiB** (0.71%).
    * *Total Docker Dados:* **~190 MiB**.
  * **Kubernetes (k3s):**
    * Recursos alocados pelo Kubelet (Requests): `525m CPU (35%)` e `780Mi RAM (26%)`.
    * Consumo Real do Nó (`kubectl top node`): **82m CPU (5%)** e **1.924 MiB RAM (66%)**.
    * Consumo dos Pods da Plataforma: apenas **24m CPU** e **493 MiB RAM real**.
  * **OOM-Killer:** Zero ocorrências registradas no kernel (`dmesg`).

### Cenário 3: Ativação de Produto (`apae-geral`: `apae` + `api`) *(Medido parcialmente em 02/12/2026)*

* **Status:** **Executado em 02/12/2026 (00:21:12Z – 00:25:34Z, duração total de 4m22s)** com `apae-geral` (`apae` e `api` escalados para `1` réplica no namespace `apae-dev`, após pausa temporária do auto-sync do ArgoCD).
* **Carga aplicada:** 30 requisições HTTP sequenciais em intervalos de 2s (~60s de carga contínua) contra os Services internos `api` (`10.43.41.118:8080/apae-geral/actuator/health`) e `apae` (`10.43.195.108:3000/apae-geral`).
* **Resultados observados por workload:**
  * **`apae` (Frontend):** `1/1 Running`, **0 reinícios**, **`30/30` requisições bem-sucedidas**. Consumo real medido pós-carga: **`3m` de CPU** e **`45 MiB` de RAM** (contra `100m / 128 MiB` de request declarado).
  * **`api` (Backend):** `0/1 Error` (**5 reinícios**, `0/30` requisições), expirando o timeout de rollout por falha de inicialização da aplicação (a conexão interna restrita dos pods k3s com o PostgreSQL/MinIO do host ainda depende de implementação/configuração específica).
* **Métricas do Nó e Host durante o cenário:**
  * **Requests alocados no nó (`Allocated resources`):** `725m` CPU (48%) e `1.164 MiB` RAM (40%); Limits em `2.700m` (180%) e `2.922 MiB` (101%).
  * **Consumo real do nó (`kubectl top node`):** **`124m` CPU (8%)** e **`2.432 MiB` RAM (84%)**.
  * **Memória RAM do host (`free -m`):** Total `3.915 MiB` | Usada `2.092 MiB` | Buff/Cache `1.508 MiB` | **Disponível `1.511 MiB`** | Swap `0 B`.
  * **Disco (`df -hT /`):** `98 GB` total, `18 GB` usados (19%), **`76 GB` disponíveis**.
  * **CPU / I/O (`vmstat 1 5`):** `92–96%` CPU ociosa (`id`), `0` swap (`si=0, so=0`), `0–1%` I/O wait (`wa`).
  * **Docker permanente:** `apae-minio-shared` = `125,2 MiB` (`0,04%` CPU); `apae-postgres` = `21,61 MiB` (`0,00%` CPU).
  * **OOM-Killer (`dmesg`):** Nenhuma ocorrência de OOM registrada pelo kernel.
* **Pendência remanescente do Cenário 3:** repetir a medição com backends saudáveis (`api`, `gestao-escolar-backend`, `atendimento`) assim que a conectividade interna com PostgreSQL/MinIO no host estiver habilitada para os pods do k3s.

### Cenário 4: Pico Operacional Concorrente (Rollout + Backup) *(Pendente de execução)*

* **Status:** **Pendente** — análise teórica registrada; ensaio prático ainda não executado em conjunto com a [#108](https://github.com/IFPBEsp/APAE-INFRA/issues/108).
* **Objetivo:** Avaliar o comportamento da VPS durante atualização de aplicação simultânea à rotina de backup.
* **Condições a testar e registrar:**
  * Disparo de sincronização/rollout no ArgoCD para um produto ativo (registrando se houve uso de `RollingUpdate` com `maxSurge=1` ou `Recreate` e o tempo de indisponibilidade observado).
  * Execução concorrente do backup (#108): `pg_dump` dos bancos + empacotamento `restic`, registrando pico de CPU, tempo de execução, variação temporária de disco e eventuais reinícios/OOM.

---

## 3. Roteiro de Execução de Coleta na VPS

Para registrar os logs e evidências sem depender da stack pesada de observabilidade (#116), a coleta pode ser executada diretamente no host via script temporário ou comandos nativos (`free -m`, `vmstat 1 5`, `dmesg`, `docker stats` e `kubectl top`).

### Comandos de diagnóstico executados na VPS

```bash
# 1. Host e memória
free -m && free -h && df -hT /

# 2. Atividade de CPU e I/O
vmstat 1 5

# 3. Verificação de OOM
sudo dmesg -T | grep -i -E "oom[-_]killer|out of memory|killed process"

# 4. Containers de dados no Docker
docker stats --no-stream

# 5. Pods e nó no Kubernetes (k3s)
sudo k3s kubectl describe node | sed -n '/Capacity:/,/Allocated resources:/p;/Allocated resources:/,$p'
sudo k3s kubectl top nodes
sudo k3s kubectl top pods -A --sort-by=memory
sudo k3s kubectl get pods -A

# 6. Uso detalhado de disco (volumes, Docker, k3s e logs)
sudo du -sh /var/lib/docker /var/lib/docker/volumes/apae_postgres_data /var/lib/docker/volumes/apae-minio-shared_minio-shared-data /var/lib/rancher/k3s /var/log
sudo docker system df
```

Os resultados são consolidados neste relatório para fins de auditoria e dimensionamento.

### 3.1. Crescimento de Disco e Limites Operacionais de Armazenamento

Na coleta inicial (26/11/2026), o filesystem raiz (`/dev/sda3`, 98 GB) apresentava **17 GB usados (19%)** e **77 GB disponíveis**. Na medição detalhada por componente executada em **01/12/2026**, observou-se a seguinte distribuição:

| Componente / Diretório | Uso Medido (01/12/2026) | Observações |
| :--- | :---: | :--- |
| **k3s (`/var/lib/rancher/k3s`)** | **2,8 GB** | Runtime `containerd`, imagens do cluster e datastore SQLite |
| **Docker (`/var/lib/docker`)** | **678 MB** *(diretório)* / **8,801 GB** *(imagens `docker system df`)* | 33 imagens registradas (10 ativas); **5,745 GB (65%) recuperáveis** via prune |
| **Volumes Docker (`apae_postgres_data` + `apae-minio-shared`)** | **68 MB** *(2 volumes ativos)* | Dados atuais de desenvolvimento/homologação inicial |
| **Logs do Sistema (`/var/log`)** | **223 MB** | `journald` e logs do host |
| **Pico temporário de backup (#108)** | *(Pendente de medição em ensaio)* | Espaço transitório para `pg_dump` e cache local do `restic` |

**Limiares operacionais recomendados para disco:**

* **Piso mínimo técnico do Ansible (`runtime_mode_minimum_free_disk_mb`):** `1.024 MiB` (1 GiB) — trava de segurança apenas para impedir corrupção imediata durante alternância de modo.
* **Folga mínima operacional recomendada:** manter pelo menos **15 GB livres** (ou uso abaixo de **80%**) para absorver novas imagens de container, crescimento orgânico de anexos/bancos e área temporária de dumps/backup.
* **Limite de bloqueio (adiar ativação ou rollout):** se o espaço livre cair abaixo de **10 GB** (ou uso >= **85%**), **adiar novos rollouts ou ativação de produtos** e executar limpeza controlada (`docker image prune` / retenção de logs) antes de prosseguir. Atualmente, há **5,745 GB** em imagens Docker ociosas que podem ser recuperados se necessário.

---

## 4. Matriz de Convivência Simultânea na Capacidade Atual (4 GB)

Com base no orçamento consolidado e no baseline medido (com `~1.907 MiB` de RAM disponíveis no host antes da ativação dos produtos), estabelece-se a seguinte matriz. Todas as combinações envolvendo produtos são **estimativas** até a execução e medição do Cenário 3:

| Grupo de Serviços | Pode Rodar Simultâneo? | Status da Validação | Condição / Restrição |
| :--- | :---: | :---: | :--- |
| **PostgreSQL + MinIO + K3s + ArgoCD + Gateway + Sealed Secrets** | **SIM** | **Medido** | Sempre ativos no modo cluster. Consumo real medido em repouso: `~1.708 MiB` no host (`1.907 MiB` disponíveis). |
| **Site Comemorativo + APAE Geral (Frontend `apae`)** | **SIM** | **Parcial (`apae` medido / restante estimativa)** | Frontend `apae` medido em `45 MiB / 3m` sob carga (`30/30` OK). Demais frontends e backend seguem como estimativa (~350–450 MiB). |
| **APAE Atendimento** | **SIM** | **Estimativa** | Pode ser ativado em conjunto com APAE Geral e Site (consumo adicional estimado de ~300–400 MiB). |
| **Gestão Escolar (Backend Java + Frontend)** | **CONDICIONAL** | **Estimativa** | O backend Java requer heap controlada (ex.: `-Xmx256m -Xms128m` / `MaxRAMPercentage`) e `Recreate`. Evitar rollouts simultâneos com outros produtos. |
| **Todos os 4 Produtos + Backup Concorrente** | **NÃO RECOMENDADO** | **Estimativa** | Margem estimada reduzida sob picos de `pg_dump`/`restic` e startup de JVM. Risco de OOMKill sem amortecimento de memória ou ampliação da VPS. |

---

## 5. Limitações e Encaminhamentos Técnicos

1. **Valores iniciais para validação de Requests nos Manifests:**
   * Adotar como referência inicial para testes: `25m` CPU / `64 MiB` RAM para os 5 frontends e `50m–100m` CPU / `256 MiB` RAM para os 3 backends/APIs (reduzindo a projeção dos 8 pods de produtos para `325m` CPU e `1.088 MiB` RAM, conforme [01-orcamento-e-capacidade-vps.md](01-orcamento-e-capacidade-vps.md#6-recomendações-e-plano-de-ajuste)).
   * **Condição para alteração definitiva dos manifests:** como a única evidência empírica de produto disponível até o momento é do frontend `apae` após carga leve (e a `api` não chegou a ficar saudável), a aplicação definitiva desses valores nos manifests de `kubernetes/*/base/*/deployment.yaml` fica condicionada às medições individuais de **inicialização** (ex.: pico de boot/JVM), **uso representativo** e **rollout por workload**.
2. **Estratégia de Implantação (`Recreate`) e Janela de Indisponibilidade:**
   * Para evitar o pod extra (`maxSurge = 1`) do `RollingUpdate` padrão em Deployments com `replicas: 1`, configurar `strategy: type: Recreate` nos Deployments de produtos em `kubernetes/*/base/*/deployment.yaml` conforme a necessidade de memória de cada serviço.
   * **Impacto documentado:** em Deployments de réplica única, `Recreate` provoca indisponibilidade temporária durante cada deploy (tempo de encerramento do pod antigo + inicialização e `readinessProbe` do novo pod).
3. **Configuração de Swap de Proteção no Host *(Condicionada à validação no k3s)*:**
   * Avaliar a criação de um arquivo de Swap de 2 GB no NVMe com `vm.swappiness=10` **exclusivamente após validar o comportamento da versão do k3s em uso (`v1.36.5+k3s1`)**.
   * **Atenção ao Kubelet (`failSwapOn`):** o template Ansible atual (`ansible/roles/k3s/templates/config.yaml.j2`) **não configura `failSwapOn: false`**. Na configuração padrão do Kubernetes/kubelet, ativar swap no host pode **impedir a inicialização do kubelet**.
   * **Escopo da proposta:** o objetivo inicial é dar margem apenas aos processos fora do Kubernetes (`apae-postgres`, `apae-minio-shared`, Docker e SO) ou avaliar `failSwapOn: false` (e política `memorySwap` do kubelet) caso se deseje permitir swap controlado também para os pods.
4. **Critério para Ampliação de Recursos (Upgrade da VPS):**
   * Caso a validação empírica com produtos ativos (Cenário 3) confirme pressão de memória contínua ou inviabilize a inclusão da stack completa de observabilidade da [#116](https://github.com/IFPBEsp/APAE-INFRA/issues/116), solicitar formalmente o upgrade da VPS para **4 vCPUs e 8 GB de RAM**.
