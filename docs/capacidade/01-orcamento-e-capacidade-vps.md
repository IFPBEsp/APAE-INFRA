# Orçamento de Recursos e Validação de Capacidade da VPS

[← Voltar à documentação](../README.md)

Este documento consolida a validação teórica e o orçamento de capacidade de CPU, memória e disco da VPS da infraestrutura APAE-INFRA, atendendo à [issue #162](https://github.com/IFPBEsp/APAE-INFRA/issues/162).

---

## 1. Contexto e Especificações da VPS

A infraestrutura utiliza o plano contratado **HostGator VPS NVMe 4** com as seguintes especificações de hardware e medições reais obtidas no host:

| Recurso | Especificação Teórica | Medição Efetiva na VPS (`free -m`, `df`) | Observações |
| :--- | :--- | :--- | :--- |
| **vCPU** | 2 vCPUs | 2.000m (milicores) | Host com Load Average ~0.10 em repouso. |
| **Memória RAM** | 4 GB DDR5 | **3.915 MiB totais** (`MemTotal`) | ~1.907 MiB disponíveis no modo baseline atual. |
| **Swap** | - | **0 B (desativado)** | (Ponto de atenção) Sem swap configurado; OOMKill encerra processos imediatamente sob pressão. |
| **Disco** | 100 GB NVMe | **98 GB total / 17 GB usado (19%)** | **77 GB livres** em `/` (`/dev/sda3`). |
| **Sistema Operacional** | Ubuntu 22.04 LTS | Kernel Linux 5.15+ | Hostname: `vpsbr-16164680.vpshostgator.com.br`. |

---

## 2. Inventário de Componentes por Modo de Operação

O repositório opera sob dois modos mutuamente exclusivos para as aplicações ([issue #140](https://github.com/IFPBEsp/APAE-INFRA/issues/140)), preservando os serviços de dados compartilhados no Docker host:

```mermaid
flowchart TD
    subgraph Host["VPS Host (Ubuntu 22.04 - 2 vCPU / 4 GB RAM)"]
        subgraph Dados["Dados Permanentes (Docker Host)"]
            PG["apae-postgres (Volume: apae_postgres_data)"]
            MIN["apae-minio-shared (Volume: minio-shared-data)"]
        end

        subgraph ModoCompose["Modo Compose (Ativação manual)"]
            CP["Containers Docker Compose (Geral, Gestão, Atendimento, Site, Proxy)"]
        end

        subgraph ModoCluster["Modo Cluster (k3s + GitOps)"]
            K3S["k3s Server / SQLite embarcado"]
            KSYS["kube-system (CoreDNS, metrics-server, local-path)"]
            ARGO["argocd (server, repo-server, redis, controller)"]
            NGF["nginx-gateway (Gateway Fabric + Data Plane)"]
            PROD["Produtos APAE (Pods em kubernetes/)"]
        end
    end
```

### Tabela Comparativa de Componentes

| Componente | Tipo de Execução | Modo Compose | Modo Cluster | Persistência / Volume |
| :--- | :--- | :---: | :---: | :--- |
| **Kernel / daemons SO** | Nativo (Host) | Sim | Sim | Filesystem raiz (`/`) |
| **`apae-postgres`** | Docker Host | Sim | Sim | Volume nomeado `apae_postgres_data` |
| **`apae-minio-shared`** | Docker Host | Sim | Sim | Volume nomeado `apae-minio-shared_minio-shared-data` |
| **Docker daemon** | Systemd | Sim | Sim | `/var/lib/docker` |
| **k3s runtime / containerd** | Systemd | Não | Sim | `/var/lib/rancher/k3s` |
| **CoreDNS, metrics-server** | Pods `kube-system` | Não | Sim | Efêmero |
| **ArgoCD (4 workloads)** | Pods `argocd` | Não | Sim | Redis ephem / repo-server cache |
| **NGINX Gateway Fabric** | Pods `nginx-gateway` | Não | Sim | Efêmero |
| **Workloads Produtos (8 pods)** | Pods `kubernetes/` | Não | Sim | Stateless (consumo via Postgres/MinIO) |
| **Aplicações legadas Compose** | Docker Compose | Sim | Não | Volumes Compose |

---

## 3. Orçamento Teórico de Recursos no Modo Cluster

### 3.1. Reservas de Recursos no Kubelet

Conforme implementado no template Ansible `ansible/roles/k3s/templates/config.yaml.j2`:

| Parâmetro Kubelet | CPU | Memória | Finalidade |
| :--- | :---: | :---: | :--- |
| `system-reserved` | 250m | 512 MiB | Sistema operacional, SSH, Docker, `apae-postgres`, `apae-minio-shared` |
| `kube-reserved` | 250m | 512 MiB | Processos `k3s server`, `containerd`, `kubelet` |
| **Subtotal Reservas** | **500m** | **1.024 MiB** | **Reserva obrigatória do nó** |

> **Capacidade Efetiva Alocável para Pods (`kubectl describe node` real em 01/12/2026):**
>
> * **Capacity Real:** `2` vCPUs (`2.000m`) e `4.009.244 KiB` (`~3.915 MiB`) de RAM.
> * **CPU Alocável (`Allocatable.cpu`):** **`1.500m`** ($2.000\text{m} - 500\text{m}$ de reservas).
> * **Memória Alocável (`Allocatable.memory`):** **`2.960.668 KiB` (`~2.891 MiB`)** ($3.915\text{ MiB} - 1.024\text{ MiB}$ de reservas; o valor real é ~291 MiB maior que a estimativa conservadora inicial de `2.600 MiB`).

---

### 3.2. Plataforma Base do Cluster (`kube-system`, `argocd`, `nginx-gateway`, `cert-manager`)

Comparativo entre os **requests/limits efetivos registrados no nó (`kubectl describe node` em 01/12/2026)** e o **consumo real medido via `kubectl top` (em 26/11/2026)**:

| Namespace | Pod / Workload | Request CPU (Nó) | Request RAM (Nó) | Consumo Real CPU | Consumo Real RAM | Limit CPU (Nó) | Limit RAM (Nó) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `kube-system` | `coredns` | 100m | 70 MiB | 2m | 22 MiB | 0 *(sem limit)* | 170 MiB |
| `kube-system` | `metrics-server` | 100m | 70 MiB | 3m | 33 MiB | 0 *(sem limit)* | 0 *(sem limit)* |
| `kube-system` | `local-path-provisioner` | 0 *(BestEffort)* | 0 *(BestEffort)* | 1m | 13 MiB | 0 *(sem limit)* | 0 *(sem limit)* |
| `kube-system` | `sealed-secrets-controller` | 50m | 64 MiB | 1m | 8 MiB | 200m | 128 MiB |
| `argocd` | `argocd-application-controller-0` | 100m | 256 MiB | 2m | 243 MiB | 500m | 768 MiB |
| `argocd` | `argocd-server` | 50m | 128 MiB | 1m | 39 MiB | 300m | 384 MiB |
| `argocd` | `argocd-repo-server` | 100m | 128 MiB | 1m | 45 MiB | 500m | 512 MiB |
| `argocd` | `argocd-redis` | 25m | 64 MiB | 3m | 8 MiB | 200m | 192 MiB |
| `nginx-gateway` | `ngf-nginx-gateway-fabric` | 0 *(BestEffort)* | 0 *(BestEffort)* | 3m | 37 MiB | 0 *(sem limit)* | 0 *(sem limit)* |
| `nginx-gateway` | `apae-gateway-nginx` | 0 *(BestEffort)* | 0 *(BestEffort)* | 7m | 45 MiB | 0 *(sem limit)* | 0 *(sem limit)* |
| `cert-manager` | `cert-manager` *(3 pods)* | 0 *(BestEffort)* | 0 *(BestEffort)* | *(a medir)* | *(a medir)* | 0 *(sem limit)* | 0 *(sem limit)* |
| **Total Efetivo no Nó** | *(13 pods no baseline)* | **525m (35%)** | **780 MiB (26%)** | **24m (1,2%)** | **493 MiB** | **1.700m (113%)** | **2.154 MiB (74%)** |

> **Explicação da divergência entre a estimativa inicial (`775m / 1.116 MiB`) e os `525m / 780 MiB` reais no nó:**
> O `kubectl describe node` comprovou que apenas 7 dos 13 pods da plataforma possuem `requests` configurados (`argocd` = `275m / 576 MiB`, `coredns` = `100m / 70 MiB`, `metrics-server` = `100m / 70 MiB` e `sealed-secrets-controller` = `50m / 64 MiB`), somando exatamente **`525m` de CPU** e **`780 MiB` de RAM**. Os pods de `local-path-provisioner`, `nginx-gateway` (2 pods) e `cert-manager` (3 pods, adicionados posteriormente) estão rodando sem `requests`/`limits` (`0 / 0`, classe QoS `BestEffort`), o que explica a diferença de `-250m` de CPU e `-336 MiB` de RAM em relação à estimativa teórica anterior.
>
> **Descoberta da Medição Real:** Em repouso, os 10 pods medidos em 26/11 consomem apenas **24m de CPU** e **493 MiB de RAM real**, comprovando que os requests declarados superam com folga o consumo em ociosidade. Contudo, os pods em `BestEffort` (`nginx-gateway`, `local-path-provisioner` e `cert-manager`) ficam sujeitos a serem encerrados primeiro em caso de pressão de memória.

---

### 3.3. Produtos e Aplicações da Plataforma (Manifests Declarados)

Valores declarados nos manifests em `kubernetes/*/base/`:

| Produto | Workload | Runtime / Stack | Request CPU | Request RAM | Limit CPU | Limit RAM |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **APAE Geral** | `api` | Node / Nest / Python | 100m | 256 MiB | 500m | 512 MiB |
| **APAE Geral** | `apae` | Frontend Web | 100m | 128 MiB | 500m | 256 MiB |
| **APAE Geral** | `management-app` | Frontend Web | 100m | 128 MiB | 500m | 256 MiB |
| **Gestão Escolar** | `backend` | Java / Spring Boot | 250m | 256 MiB | 1.000m | 512 MiB |
| **Gestão Escolar** | `frontend` | Next.js / Node | 100m | 128 MiB | 500m | 256 MiB |
| **Atendimento** | `atendimento` | Backend | 100m | 256 MiB | 500m | 512 MiB |
| **Atendimento** | `atendimento-app` | Frontend Next.js | 100m | 128 MiB | 500m | 256 MiB |
| **Site Comemorativo** | `site-comemorativo` | Next.js / Node | 100m | 128 MiB | 500m | 256 MiB |
| **Subtotal Produtos** | *(8 pods)* | | **950m** | **1.408 MiB** | **4.500m** | **2.816 MiB** |

---

## 4. Balanço Geral de Capacidade

Comparativo entre o **`Allocatable` real do nó (`1.500m` CPU e `2.891 MiB` RAM)** obtido via `kubectl describe node` e a demanda consolidada ao somar os 8 pods dos produtos (`950m` CPU / `1.408 MiB` RAM):

| Métrica | CPU (`Allocatable` Real) | Memória (`Allocatable` Real) | Observações |
| :--- | :---: | :---: | :--- |
| **Capacidade Disponível para Pods (`Allocatable`)** | **1.500m** | **2.891 MiB** | `2.960.668 KiB` reais após reservas de SO e k3s |
| Demandas Plataforma Efetiva (13 pods atuais) | 525m | 780 MiB | Soma real no nó (6 pods em `BestEffort` com `0/0`) |
| Demandas Produtos (8 pods declarados) | 950m | 1.408 MiB | Manifests atuais em `kubernetes/*/base/` |
| **Soma Total dos Requests** | **1.475m** | **2.188 MiB** | Concorrência de todos os 21 pods |
| **Saldo / Folga de Agendamento** | **+25m** *(~1,7%)* | **+703 MiB** *(~24,3%)* | **Folga de CPU crítica; bloqueia rollouts e novos componentes** |
| **Soma Total dos Limits** | **6.200m** *(310%)* | **4.970 MiB** *(172%)* | Considerando limits efetivos da plataforma (`1.700m / 2.154 MiB`) + produtos |

> **Alerta de Saturação no Agendamento:**
>
> 1. Usando os **requests efetivos atuais da plataforma (`525m / 780 MiB`)**, a ativação simultânea de todos os 8 pods dos produtos deixaria apenas **+25m de CPU** alocável. Como qualquer frontend ou API pede `100m` a `250m` de CPU, não haveria margem para `RollingUpdate` (`maxSurge=1`), nem para definir requests nos 6 pods que hoje estão em `BestEffort` (`nginx-gateway`, `local-path-provisioner` e `cert-manager`) ou adicionar a observabilidade da [#116](https://github.com/IFPBEsp/APAE-INFRA/issues/116).
> 2. Caso todos os pods da plataforma recebessem requests mínimos explícitos (ex.: adicionando ~`250m / 336 MiB` para `nginx-gateway`, `local-path` e `cert-manager`), a demanda total subiria para ~`1.725m` de CPU, gerando **déficit de `-225m`** e impedindo o agendamento de pods.

---

## 5. Análise de Picos Operacionais e Riscos

### 5.1. Risco no `system-reserved` (512 MiB)

O `system-reserved` reserva apenas 512 MiB para o sistema host. Nele rodam:

* PostgreSQL (`apae-postgres`)
* MinIO (`apae-minio-shared`)
* Docker Daemon e SSH

Se o PostgreSQL executar queries complexas ou o MinIO realizar uploads concorrentes (teto técnico de 50 MB por upload), o consumo excederá 512 MiB, competindo com a memória do nó e podendo induzir o Linux OOM-Killer a encerrar containers vitais.

### 5.2. Picos de Rollout / Deploy Concorrente

Nenhum Deployment de produto em `kubernetes/*/base/*/deployment.yaml` declara campo `strategy`, assumindo o padrão do Kubernetes: `RollingUpdate` com `maxSurge: 25%` e `maxUnavailable: 25%`. Em Deployments com `replicas: 1` (estado ativo de cada produto), o arredondamento do Kubernetes resulta em **`maxSurge = 1`** e **`maxUnavailable = 0`** — ou seja, durante uma atualização, o cluster tenta agendar **+1 pod temporário** com os mesmos requests antes de encerrar o pod antigo:

* **Frontends (`apae`, `management-app`, `gestao-escolar-frontend`, `atendimento-app`, `site-comemorativo`):** exigem `+100m` CPU e `+128 MiB` RAM adicionais por rollout.
* **APIs (`api`, `atendimento`):** exigem `+100m` CPU e `+256 MiB` RAM adicionais por rollout.
* **Backend Java (`gestao-escolar-backend`):** exige `+250m` CPU e `+256 MiB` RAM adicionais por rollout.

**Impacto conforme a folga disponível:**

* No cenário com todos os 8 pods ativos e **requests atuais**, a folga na base efetiva do nó (`+25m` CPU / `+703 MiB` RAM) já não comporta o request de CPU (`100m` a `250m`) de **nenhum** pod extra, deixando o novo pod em `Pending` durante o `RollingUpdate`.
* Mesmo após o ajuste de requests, rollouts **simultâneos** de múltiplos produtos podem esgotar a margem de RAM e CPU.
* **Mitigação e custo operacional (`Recreate`):** A adoção de `strategy.type: Recreate` nos Deployments de réplica única (`replicas: 1`) evita a duplicação temporária de recursos ao encerrar o pod antigo antes de criar o novo. Em contrapartida, **impõe uma janela de indisponibilidade esperada** em cada deploy equivalente à soma do encerramento gracioso (*terminationGracePeriod*), eventual pull de imagem, inicialização do processo e aprovação da `readinessProbe` (alguns segundos em frontends Next.js/estáticos e dezenas de segundos em APIs JVM/Spring Boot).

### 5.3. Pico de Backup (#108)

A execução de dumps (`pg_dump`) combinada com a compressão e criptografia do `restic` causa picos temporários de CPU (podendo saturar 1 vCPU inteira) e alocação de buffers em disco e RAM.

---

## 6. Recomendações e Plano de Ajuste

1. **Valores iniciais para validação de Requests nos Manifests dos Produtos *(condicionados às medições por workload)*:**
   * **5 Frontends Web** (`apae`, `management-app`, `gestao-escolar-frontend`, `atendimento-app`, `site-comemorativo`): avaliar redução inicial de `100m / 128 MiB` para **`25m / 64 MiB`** (total de `125m` CPU e `320 MiB` RAM).
   * **3 Backends / APIs** (`api`, `atendimento`, `gestao-escolar-backend`): avaliar redução inicial de CPU de `100m / 100m / 250m` para **`50m / 50m / 100m`**, mantendo `256 MiB` de request de memória (total de `200m` CPU e `768 MiB` RAM).
   * **Condição de aplicação:** esses valores servem como base inicial de projeção e validação; a alteração definitiva dos manifests depende de medições de **inicialização**, **uso representativo** e **rollout por workload** (especialmente nos backends/APIs, ainda sem medição saudável).
   * **Projeção consolidada após ajustes (8 pods de produtos = `325m` CPU / `1.088 MiB` RAM):**
     * **Somado à plataforma efetiva observada no nó (`525m / 780 MiB`):** totaliza **`850m` CPU** e **`1.868 MiB` RAM** (deixando saldo de **`+650m` CPU** e **`+1.023 MiB` RAM**, ~35% de folga no `Allocatable` real de `1.500m / 2.891 MiB`).
     * **Somado à plataforma com requests completos estimados (`~775m / 1.116 MiB`, tirando `nginx-gateway`, `local-path` e `cert-manager` de `BestEffort`):** totaliza **`1.100m` CPU** e **`2.204 MiB` RAM** (deixando saldo de **`+400m` CPU** e **`+687 MiB` RAM**, ~24% de folga).
2. **Ativação Escalonada:**
   * Não ativar todos os produtos de uma só vez. Iniciar com APAE Geral e Site Comemorativo, medindo o consumo real antes de ativar Gestão Escolar e Atendimento.
3. **Plano de Contingência (Upgrade de VPS):**
   * Caso a validação empírica com produtos ativos confirme pressão de memória contínua ou inviabilize a inclusão da observabilidade da [#116](https://github.com/IFPBEsp/APAE-INFRA/issues/116), formalizar o pedido de ampliação da VPS para 4 vCPUs / 8 GB de RAM.
