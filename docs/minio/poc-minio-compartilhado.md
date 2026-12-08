# POC — Consolidação do MinIO em instância compartilhada

> Registro histórico da execução em Docker Compose. O estado atual está no
> [inventário da #168](inventario.md).

**Projeto:** APAE — Infraestrutura\
**Repositório de referência:** `IFPBEsp/APAE-INFRA`\
**Data da execução:** 29/10/2026\
**Ambiente:** VPS HostGator utilizada para os serviços de produção\
**Situação:** POC concluída para viabilidade inicial; migração e testes de isolamento pendentes

## 1. Resumo executivo

Foi conduzida uma prova de conceito para avaliar a substituição de **três instâncias independentes do MinIO**, uma por aplicação, por **uma única instância compartilhada** com três buckets distintos. A motivação é reduzir o consumo de memória e a complexidade operacional na VPS que também deverá receber um cluster Kubernetes **k3s single-node**, no escopo da issue [#90](https://github.com/IFPBEsp/APAE-INFRA/issues/90).

A POC demonstrou que a instância compartilhada inicia, responde à API S3, permite criar os três buckets previstos e aceita o cadastro de três políticas IAM distintas. O consumo observado da instância compartilhada, **sem carga de aplicações**, foi de **73 MiB**, contra aproximadamente **429 MiB somados** para as três instâncias anteriores (medição anterior, não simultânea nem sob carga equivalente). A diferença é de aproximadamente **356 MiB (83%)**; esse número representa uma **indicação preliminar de economia**, não um benchmark reproduzível.

**Conclusão:** o desenho é viável para prosseguir ao planejamento de implantação. A POC **não** validou ainda credenciais individuais de aplicação, aplicação das políticas aos usuários, isolamento efetivo entre buckets, persistência sob falhas, desempenho sob carga ou migração dos dados e backends.

## 2. Contexto e objetivo

### Situação anterior

- Três containers MinIO independentes, relacionados às aplicações APAE Geral, APAE Atendimento e APAE Gestão Escolar.
- Consumo de memória previamente observado: aproximadamente **222,6 MiB + 102,7 MiB + 103,6 MiB = 428,9 MiB**.
- Os três containers antigos foram **parados**, mas seus volumes não foram removidos.
- Outros serviços da VPS — APIs, frontends, PostgreSQL e proxy NGINX — não foram interrompidos para esta POC.

### Restrições relevantes

- VPS: **2 vCPU, aproximadamente 3,8 GiB de RAM física**, cerca de 98 GB no volume raiz no levantamento inicial, sem swap naquele momento.
- O armazenamento S3 e o PostgreSQL devem permanecer na mesma VPS nesta fase do projeto.
- A VPS atual destina-se à produção; um eventual ambiente de desenvolvimento/homologação deverá utilizar outra VPS.
- A POC é anterior à instalação do k3s e **não equivale à validação do MinIO dentro do Kubernetes**.

### Objetivo

Validar se uma instância S3 compartilhada pode atender aos três produtos com buckets separados e indicar potencial de economia de RAM, sem alterar prematuramente as aplicações existentes.

## 3. Arquitetura experimentada

```text
VPS HostGator
│
├── Docker network externa: apae-net
│   │
│   ├── MinIO compartilhado: apae-minio-shared
│   │   ├── S3 API: 9000/tcp (somente na rede Docker)
│   │   ├── Console: 9001/tcp (somente na rede Docker)
│   │   └── Volume Docker: apae-minio-shared_minio-shared-data
│   │       ├── Bucket: apae-geral
│   │       ├── Bucket: apae-atendimento
│   │       └── Bucket: apae-gestao-escolar
│   │
│   └── Aplicações existentes (não migradas durante a POC)
│
├── PostgreSQL existente (inalterado)
└── NGINX/proxy existente (inalterado)
```

**Endpoint planejado para containers conectados à `apae-net`:** `http://minio-shared:9000`. Esse endpoint não foi implantado nas configurações dos backends durante a POC.

**Observação:** a instância não possui portas publicadas via `ports:`. Os endereços `172.x.x.x` observados são IPs internos do Docker e não devem ser persistidos como endpoint estável.

## 4. Configuração do serviço

Diretório usado na VPS: `/opt/apae-minio-shared`.

Arquivo `compose.yaml` usado como referência na implantação:

```yaml
services:
  minio-shared:
    image: alpine/minio:RELEASE.2025-10-15T17-29-55Z
    container_name: apae-minio-shared
    restart: unless-stopped
    command: server /data --address ":9000" --console-address ":9001"
    environment:
      MINIO_ROOT_USER: ${MINIO_ROOT_USER}
      MINIO_ROOT_PASSWORD: ${MINIO_ROOT_PASSWORD}
    volumes:
      - minio-shared-data:/data
    expose:
      - "9000"
      - "9001"
    networks:
      apae-net:
        aliases:
          - minio-shared
    security_opt:
      - no-new-privileges:true

volumes:
  minio-shared-data:

networks:
  apae-net:
    external: true
```

> Este YAML registra a configuração proposta e utilizada como base da POC. Antes de adotá-lo como fonte de verdade, conferir o arquivo efetivo da VPS e incorporá-lo à automação de infraestrutura.

Credenciais administrativas foram guardadas no `.env` local, com permissões `0600`. **Valores não são reproduzidos aqui**; o arquivo não deve ser commitado.

## 5. Execução e problemas encontrados

### 5.1. Primeiro erro: credencial administrativa ausente

Após `docker compose up -d`, o container entrou em reinicialização contínua com:

```text
FATAL Unable to start MinIO: Missing credential environment variable, "MINIO_ROOT_USER"
```

Um diagnóstico que verificava apenas a presença dos nomes das variáveis mostrou as duas linhas no `.env`, mas uma inspeção dos valores resolvidos pelo Compose revelou:

```text
MINIO_ROOT_USER: AUSENTE
MINIO_ROOT_PASSWORD: CONFIGURADA
```

**Ação:** preencher `MINIO_ROOT_USER` e recriar apenas o serviço `minio-shared`.

**Resultado:** o erro de variável ausente deixou de impedir a inicialização, revelando a próxima falha.

### 5.2. Segundo erro: permissão do volume

O MinIO apresentou:

```text
Error: unable to create (/data/.minio.sys/tmp) file access denied
FATAL Unable to initialize backend: file access denied
```

O diagnóstico identificou:

```text
Usuário da imagem: minio
UID=100, GID=101
/data: proprietário UID=0, GID=0; permissões drwxr-xr-x
```

**Causa:** o usuário não privilegiado da imagem não conseguia gravar no volume inicialmente pertencente a `root`.

**Correção aplicada exclusivamente ao volume da POC:**

```bash
docker stop apae-minio-shared

docker run --rm \
  --user 0:0 \
  -v apae-minio-shared_minio-shared-data:/data \
  --entrypoint /bin/sh \
  alpine/minio:RELEASE.2025-10-15T17-29-55Z \
  -c 'chown -R 100:101 /data && ls -ldn /data'

docker start apae-minio-shared
```

**Resultado:** o MinIO passou a iniciar normalmente. As mensagens de erro anteriores permaneceram no histórico de logs, seguidas das mensagens de inicialização bem-sucedida. Nenhum volume foi apagado.

### 5.3. Obtenção do cliente `mc`

O cliente `mc` não estava instalado dentro da imagem do servidor. Foram testadas alternativas:

| Fonte | Resultado |
| --- | --- |
| `minio/mc:latest` (Docker Hub) | Falha de pull: repositório indisponível/acesso negado |
| `quay.io/minio/mc:RELEASE.2025-08-13T08-35-41Z` | `401 UNAUTHORIZED` |
| `https://dl.min.io/client/mc/release/linux-amd64/mc` | HTTP `410 Gone` |
| Release versionado do GitHub | Download e validação SHA-256 bem-sucedidos |

O binário foi obtido para o diretório da POC:

```bash
cd /opt/apae-minio-shared

curl -fL --retry 3 \
  'https://github.com/minio/mc/releases/download/RELEASE.2025-08-13T08-35-41Z/mc.linux-amd64.RELEASE.2025-08-13T08-35-41Z' \
  -o mc

echo '01f866e9c5f9b87c2b09116fa5d7c06695b106242d829a8bb32990c00312e891  mc' | sha256sum -c -

chmod 755 mc
./mc --version
```

Saída observada:

```text
mc: OK
mc version RELEASE.2025-08-13T08-35-41Z
```

**Nota para implantação definitiva:** avaliar o ciclo de manutenção, licenciamento e suporte da distribuição comunitária e da imagem `alpine/minio`; a POC não comprovou a adequação dessa imagem para uso produtivo prolongado.

## 6. Evidências verificadas

### 6.1. Serviço iniciado

```text
STATUS: Up
PORTS: 9000-9001/tcp
```

O registro sem mapeamento do tipo `0.0.0.0:PORTA->...` é compatível com o uso exclusivo de `expose:` no Compose.

### 6.2. Resposta da API S3

Teste de saúde interno no container retornou `MinIO OK`.

Teste a partir da VPS para o IP interno do container:

```bash
curl -sS -o /dev/null \
  -w 'HTTP Status: %{http_code}\n' \
  --max-time 5 \
  "http://${MINIO_IP}:9000/minio/health/live"
```

**Resultado:** `HTTP Status: 200`.

### 6.3. Consumo de RAM

`docker stats --no-stream apae-minio-shared` indicou:

```text
MEM USAGE / LIMIT: 73MiB / 3.824GiB
```

| Topologia | RAM observada |
| --- | ---: |
| Três containers MinIO anteriores (somados) | ~429 MiB |
| Uma instância compartilhada, sem carga | 73 MiB |
| Diferença indicativa | ~356 MiB (~83%) |

**Limitação metodológica:** as medições não constituem comparação padronizada com carga, aquecimento, dados, concorrência ou duração equivalentes. O valor de 73 MiB é uma amostra pontual.

### 6.4. Buckets criados

A autenticação administrativa via `mc` funcionou e os três buckets foram criados e listados:

```text
apae-atendimento/
apae-geral/
apae-gestao-escolar/
```

Todos estavam vazios na listagem apresentada (`0B`).

### 6.5. Políticas IAM criadas

Três arquivos foram preparados em `/opt/apae-minio-shared/policies/`:

```text
policies/apae-geral.json
policies/apae-atendimento.json
policies/apae-gestao-escolar.json
```

Cada política permite as seguintes ações apenas para o bucket próprio:

- Bucket: `s3:GetBucketLocation` e `s3:ListBucket`.
- Objetos: `s3:GetObject`, `s3:PutObject` e `s3:DeleteObject`.

As políticas foram registradas no servidor e consultadas com sucesso:

```text
OK: policy-apae-geral
OK: policy-apae-atendimento
OK: policy-apae-gestao-escolar
```

**Importante:** política cadastrada **não significa isolamento comprovado**. Até o encerramento da POC não há evidência de criação dos usuários das aplicações nem de anexação das políticas a esses usuários.

## 7. O que não foi validado

- **Identidades e permissões:** criação dos três usuários S3, associação das políticas e testes positivos/negativos de acesso cruzado.
- **Integração:** alteração das variáveis de ambiente dos três backends para o novo endpoint e credenciais individuais.
- **Dados:** migração de objetos, integridade de conteúdo e estratégias de rollback para os volumes antigos.
- **Resiliência e operação:** reinícios, persistência após recreação, backup/restauração, métricas, alertas e recuperação após falhas.
- **Capacidade:** benchmark com arquivos reais e requisições concorrentes, além de consumo de RAM ao longo do tempo.
- **Segurança:** revisão de políticas de acesso, rotação de credenciais, proteção dos arquivos locais, política de exposição da Console e endurecimento adicional da imagem.
- **Kubernetes:** implantação do MinIO no k3s, persistência via PVC, política de recursos, integração GitOps e estratégia de armazenamento no nó único.

## 8. Decisões tomadas ao encerrar a POC

1. Considerar **validada a viabilidade funcional inicial** de uma instância MinIO com três buckets.
2. **Não** interpretar a redução medida de RAM como garantia de economia sob carga de produção.
3. Manter os backends existentes **sem redirecionamento** para a instância compartilhada nesta etapa.
4. Preservar os volumes dos três MinIO antigos; nenhuma remoção destrutiva foi necessária.
5. Encerrar a POC antes da criação de usuários por aplicação; realizar testes de isolamento na implantação definitiva.
6. Usar o aprendizado para apoiar o planejamento de recursos e armazenamento da issue **#90**, sem confundir esta POC Docker Compose com uma migração concluída para k3s.

## 9. Recomendações para a implantação definitiva

1. Escolher e justificar uma distribuição S3 compatível que tenha manutenção, política de atualização e suporte adequados.
2. Versionar a configuração declarativa da infraestrutura no repositório apropriado, **sem incluir segredos**; automatizar pelo Ansible quando o escopo estiver definido.
3. Criar credenciais individuais para `apae-geral`, `apae-atendimento` e `apae-gestao-escolar`, associar as políticas IAM e testar acesso permitido e negado entre buckets.
4. Fazer testes S3 de escrita, leitura, listagem e exclusão com as credenciais de cada aplicação.
5. Planejar backup, restauração e rollback antes de migrar dados ou substituir os endpoints antigos.
6. Medir CPU, RAM, latência e operações S3 com carga representativa dos três produtos.
7. Definir como o MinIO persistirá dados na VPS/k3s e qual componente será responsável por sua configuração declarativa.
8. Retirar containers e volumes antigos **somente depois** de migração validada e aceite explícito.

## 10. Cuidados operacionais

- **Não executar** `docker compose down -v` no diretório da POC sem uma decisão explícita de descarte do volume.
- Não publicar o conteúdo de `.env`, chaves de API ou arquivos futuros em `credentials/`.
- Não utilizar IP interno do Docker como configuração permanente; usar descoberta por nome na rede adequada.
- Não assumir que uma VPS single-node fornece alta disponibilidade: falha do host afeta todos os buckets.
- Confirmar o estado atual dos containers antes de qualquer alteração; esta documentação descreve a **execução da POC em 29/10/2026**, não uma verificação contínua do ambiente.

## 11. Conclusão

A POC atingiu o objetivo de demonstrar que é possível executar **um MinIO compartilhado, acessível via S3, com três buckets distintos**, com consumo de memória pontual significativamente menor do que a soma das três instâncias anteriores. Os principais problemas enfrentados — variável administrativa vazia, permissões do volume e indisponibilidade das fontes habituais do cliente `mc` — foram diagnosticados e contornados.

O resultado **autoriza avançar no desenho arquitetural**, mas **não autoriza considerar concluída a migração de produção**. Credenciais isoladas, testes de segregação, carga, backups e integração com k3s permanecem como trabalhos posteriores.
