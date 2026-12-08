# Recuperação do k3s, PostgreSQL e MinIO

[Plano de testes e evidências da #108](../../docs/backup/04-plano-de-testes.md)

## Configuração

O playbook `backup.yml` instala o executor no host k3s. Ele gera um conjunto a cada seis horas no fuso `America/Recife`, com SQL dos objetos globais, dumps dos bancos listados, cópia a frio de um PVC MinIO `local-path`, estado SQLite, token e configuração do k3s. A captura pressupõe um MinIO com um único PVC em um único nó e usa o formato de armazenamento local do MinIO. Recupere primeiro com as mesmas imagens e versões. Para MinIO distribuído ou volumes adicionais, revise o método e faça novo ensaio.

### Levantamento das origens

Quando PostgreSQL e MinIO estiverem implantados no k3s, consulte com um kubeconfig autorizado. Confira se `KUBE_CONTEXT` aponta para o cluster que será homologado. As consultas listam nomes, imagens e volumes, sem ler objetos `Secret` nem alterar workloads.

```bash
kubectl config get-contexts
kubectl --context "$KUBE_CONTEXT" get nodes \
  -o 'custom-columns=NODE:.metadata.name,K3S:.status.nodeInfo.kubeletVersion'
kubectl --context "$KUBE_CONTEXT" get deployments,statefulsets -A \
  -o 'custom-columns=NAMESPACE:.metadata.namespace,KIND:.kind,NAME:.metadata.name,CONTAINERS:.spec.template.spec.containers[*].name,IMAGES:.spec.template.spec.containers[*].image'
kubectl --context "$KUBE_CONTEXT" get pvc -A \
  -o 'custom-columns=NAMESPACE:.metadata.namespace,CLAIM:.metadata.name,CLASS:.spec.storageClassName,STATUS:.status.phase,VOLUME:.spec.volumeName'
kubectl --context "$KUBE_CONTEXT" get cronjobs -A
```

No namespace do MinIO, confirme qual Pod usa o PVC que aparecerá em `backup_minio.pvc`:

```bash
kubectl --context "$KUBE_CONTEXT" -n "$MINIO_NAMESPACE" get pods \
  -o 'custom-columns=POD:.metadata.name,NODE:.spec.nodeName,CLAIMS:.spec.volumes[*].persistentVolumeClaim.claimName'
```

Confirme com os squads o usuário de dump, os bancos de aplicação, quais APIs e workers gravam no PostgreSQL e no MinIO, e os CronJobs que precisam ser suspensos. Confirme também se o ArgoCD reconcilia réplicas durante a pausa. Esse mapa define os hooks de quiescência e retomada. Guarde o levantamento no inventário privado.

Na topologia da #169, a política do PostgreSQL permite os Deployments `api`, `atendimento`, `gestao-escolar-backend` e `site-comemorativo` em `apae-prod`, além de Pods de migração. A política do MinIO permite `api`, `atendimento`, `gestao-escolar-backend`, o Job de provisionamento e o Gateway. Confirme no host quais réplicas estão ativas e se há Jobs ou controladores de escala que possam iniciar novas escritas durante a captura:

```bash
sudo k3s kubectl -n apae-prod get deploy api atendimento gestao-escolar-backend site-comemorativo
sudo k3s kubectl -n apae-prod get cronjob,job,hpa
sudo k3s kubectl -n apae-storage get deploy minio
sudo k3s kubectl -n apae-storage get cronjob,job,hpa
```

Antes de homologar a pausa, confira que o executor drena os backends, reativa o MinIO e restabelece as réplicas originais. Inclua no ensaio os Jobs de migração e provisionamento, se houver, e confira o efeito de uma sincronização do ArgoCD na janela.

### Inventário Ansible

Aponte o playbook para o grupo `production` do inventário escolhido. A topologia integrada pela #169 está no inventário de produção. O PostgreSQL é o StatefulSet `apae-data/postgresql`, com o banco `apae` e acesso administrativo via socket Unix como `apae_cluster_admin`. O MinIO é o Deployment `apae-storage/minio`, com o claim `minio-data` na classe `local-path-retain`. Confirme `backup_node` com a afinidade do PV do MinIO no host, usando o valor do label `kubernetes.io/hostname` do nó. Exemplo de variáveis para um laboratório:

```yaml
backup_identity: apae-laboratorio
backup_node: k3s-laboratorio
backup_postgres:
  namespace: data
  target: statefulset/postgres
  container: postgres
  user: postgres
  image: postgres:18-alpine
  databases:
    - exemplo
backup_minio:
  namespace: data
  target: deployment/minio
  container: minio
  pvc: data-minio-0
  storage_class: local-path
  image: apae-exemplo/minio:homologada
backup_enable_timer: false
backup_enable_maintenance: false
```

Use um binário PostgreSQL compatível dentro do Pod e acesso local de dump compatível com a configuração efetiva do servidor. Liste os bancos de aplicação e confirme que operações que criam schemas, atualizam tabelas ou alteram objetos trabalham sob a mesma pausa de escrita. Fixe imagens por digest no inventário de homologação.

Antes da primeira captura, monte um filesystem cifrado dedicado em `backup_staging_mount`. Em produção o caminho configurado é `/var/lib/apae-backup-staging`. Ajuste `backup_min_staging_free_bytes` para os dumps, a cópia inteira do MinIO, o SQLite e a folga operacional. O executor exige um dispositivo cifrado montado nesse caminho e verifica o espaço mínimo antes da pausa. O marcador de retomada fica em `backup_state_dir`, fora do volume temporário, para ser lido após reinicialização mesmo antes de desbloquear o volume. Se for usado um arquivo de tamanho fixo como suporte ao LUKS, contabilize todo esse espaço no disco raiz antes de provisionar. Defina como o volume será desbloqueado após reinicializações antes de habilitar os timers.

Na VPS, levante primeiro os dispositivos, os filesystems e o espaço disponível. Estes comandos fazem apenas consultas:

```bash
lsblk -e 7 -o NAME,TYPE,FSTYPE,SIZE,MOUNTPOINTS
findmnt -T /var/lib -o TARGET,SOURCE,FSTYPE
df -h /var/lib
if [ -d /var/lib/apae-backup ]; then
  findmnt -T /var/lib/apae-backup -o TARGET,SOURCE,FSTYPE
fi
```

Meça também o uso do PostgreSQL, do SQLite e do volume efetivo do MinIO para dimensionar o staging. `pg_database_size` informa uma referência do banco em disco. O tamanho real do dump será verificado na primeira captura.

```bash
sudo k3s kubectl -n apae-data exec statefulset/postgresql -c postgres -- \
  psql -X -w -h /var/run/postgresql -U apae_cluster_admin -d postgres \
  -Atc "SELECT pg_size_pretty(pg_database_size('apae'))"
sudo du -sh /var/lib/rancher/k3s/server/db
PV=$(sudo k3s kubectl -n apae-storage get pvc minio-data -o jsonpath='{.spec.volumeName}')
if [ -n "$PV" ]; then
  MINIO_PATH=$(sudo k3s kubectl get pv "$PV" -o json | jq -r '.spec.local.path // .spec.hostPath.path // empty')
  if [ -n "$MINIO_PATH" ]; then sudo du -sh -- "$MINIO_PATH"; fi
fi
```

### Primeiro staging cifrado na VPS

Em 07/12/2026 a VPS tinha 73 GiB livres no filesystem raiz. A consulta retornou `9743 kB` para o banco `apae`, `53M` para o SQLite e `12M` para o volume MinIO. Foi dimensionado inicialmente um arquivo LUKS2 de 2 GiB, com o mínimo operacional de 1 GiB livre definido pelo executor. O tamanho final do conjunto será confirmado na primeira captura.

Instale `cryptsetup` se necessário. Guarde no cofre uma senha própria para o LUKS. Para provisionar pela primeira vez, rode o bloco abaixo na VPS. Ele formata somente a imagem nova e recusa um caminho, mapeamento ou ponto de montagem já em uso. O `cryptsetup` solicita a senha no terminal. [Manual do cryptsetup no Ubuntu](https://manpages.ubuntu.com/manpages/jammy/man8/cryptsetup.8.html)

```bash
(
  set -euo pipefail
  image_dir=/var/lib/apae-backup-images
  image="$image_dir/staging.luks"
  target=/var/lib/apae-backup-staging
  mapper=apae-backup-staging
  if sudo test -e "$image" || sudo test -L "$image" || sudo test -e "/dev/mapper/$mapper" \
     || sudo test -L "$image_dir" || sudo test -L "$target" || mountpoint -q "$target"; then
    printf 'Já existe uma imagem, um mapeamento ou um ponto de montagem em uso.\n' >&2
    exit 1
  fi
  sudo install -d -o root -g root -m 0700 -- "$image_dir" "$target"
  if [[ -n $(sudo find "$target" -mindepth 1 -maxdepth 1 -print -quit) ]]; then
    printf 'O ponto de montagem precisa estar vazio.\n' >&2
    exit 1
  fi
  sudo fallocate -l 2G -- "$image"
  sudo chmod 0600 -- "$image"
  sudo cryptsetup luksFormat --type luks2 --pbkdf argon2id --pbkdf-memory 65536 "$image"
  sudo cryptsetup open "$image" "$mapper"
  sudo mkfs.ext4 -L apae-staging "/dev/mapper/$mapper"
  sudo mount -o nodev,nosuid,noexec "/dev/mapper/$mapper" "$target"
  sudo chmod 0700 -- "$target"
  findmnt -M "$target" -o TARGET,SOURCE,FSTYPE
  lsblk -dno TYPE "/dev/mapper/$mapper"
  df -h "$target"
)
```

Esta configuração inicial deixa o volume montado até o desligamento. Em uma reinicialização, abra e monte a imagem existente:

```bash
sudo cryptsetup open /var/lib/apae-backup-images/staging.luks apae-backup-staging
sudo mount -o nodev,nosuid,noexec /dev/mapper/apae-backup-staging /var/lib/apae-backup-staging
findmnt -M /var/lib/apae-backup-staging -o TARGET,SOURCE,FSTYPE
```

O plantão de Infra coordena o desbloqueio manual após reinicializações.
Registre o titular, o suplente, a cobertura e o caminho de acesso ao cofre
em um registro institucional restrito. O [registro de decisões](../../docs/backup/05-aprovacoes-e-pendencias.md)
deve apontar para a designação aprovada. A designação nominal e o ensaio
de desbloqueio ainda estão pendentes.

Após abrir e montar o volume, confira com `findmnt` que o staging usa o
mapeamento cifrado esperado, verifique o espaço livre e execute o preflight.
Consulte o timer e a idade do `data_point` no último recibo confirmado.
Se uma captura foi perdida, informe o plantão e coordene uma execução
manual na janela de pausa dos produtos, conforme o procedimento de
captura. Confirme a retomada dos workloads, o novo recibo e o heartbeat.

Com `backup_pause_writers` e `backup_pause_argo_apps`, o executor gerencia a pausa. Ele recusa captura se as Applications têm sincronização automática ou em curso, ou se há Job inacabado, CronJob ativo ou HPA nos namespaces dos workloads. Antes de alterar réplicas, grava os valores originais e os UIDs no marcador persistente. Drena os quatro backends configurados, pausa o MinIO, confirma o PVC livre e verifica que o PostgreSQL ficou sem sessões de clientes nos bancos de aplicação. Na retomada, espera o MinIO ficar disponível antes de devolver as réplicas dos backends. Uma falha isolada ao retomar um backend mantém o marcador para ele e permite a tentativa dos demais.

Combine uma janela sem sincronizações manuais, migrations ou provisionamento com a equipe. O backup a frio interrompe APIs que gravam nos dados e pode interromper downloads pelo MinIO. Faça a primeira captura por demanda nessa janela e confirme a retomada dos serviços antes de habilitar o timer. Em um inventário sem `backup_pause_writers`, forneça os hooks root e idempotentes em `/usr/local/sbin/apae-quiesce-writes` e `/usr/local/sbin/apae-resume-writes` para cumprir a mesma sequência.

### Repositório R2 de produção

O bucket `apae-backup-prod` foi criado em 07/12/2026 em Eastern North America (`ENAM`), separado de `apae-backup-piloto`. Confirme a aprovação dessa localização para dados de produção e a classe R2 Standard antes do primeiro envio real. Em `Settings`, verifique que a URL `r2.dev` está desativada, que não há domínios personalizados e que o prefixo `restic/cluster` está livre de regras de expiração. A retenção dos snapshots será aplicada pelo restic. [Configuração do R2](https://developers.cloudflare.com/r2/buckets/create-buckets/) · [Acesso público](https://developers.cloudflare.com/r2/buckets/public-buckets/)

Crie dois tokens S3 de conta, cada um restrito a `apae-backup-prod`. Use `Object Read & Write` para o job e `Object Read Only` para a recuperação. Guarde as duas credenciais e a senha própria do restic no cofre. Provisione apenas o token do job no ambiente de execução `/etc/apae-backup/credentials`, arquivo root `0600` no formato `EnvironmentFile` do systemd. Provisione a senha restic em arquivo root `0600`, também recuperável sem a VPS. [Permissões dos tokens R2](https://developers.cloudflare.com/r2/api/tokens/)

Campos operacionais:

```ini
RESTIC_REPOSITORY=s3:https://ACCOUNT_ID.r2.cloudflarestorage.com/BUCKET/PREFIX
RESTIC_PASSWORD_FILE=/etc/apae-backup/restic-password
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
BACKUP_HEARTBEAT_URL=
BACKUP_MAINTENANCE_URL=
BACKUP_DISCORD_SUCCESS_URL=
```

Crie os dois arquivos privados e edite na VPS. O comando `touch` preserva o conteúdo se os arquivos já existirem. Use a mesma senha com que o prefixo `restic/cluster` foi inicializado. Copie a URL S3 do bucket exibida em `Settings`, acrescente `/restic/cluster` e anteponha `s3:`. Deixe a URL de manutenção vazia enquanto o timer correspondente estiver desabilitado.

```bash
sudo install -d -o root -g root -m 0700 /etc/apae-backup
sudo sh -c '
  set -e
  umask 077
  for file in /etc/apae-backup/credentials /etc/apae-backup/restic-password; do
    test ! -L "$file"
    touch "$file"
    chown root:root "$file"
    chmod 0600 "$file"
  done
'
sudoedit /etc/apae-backup/restic-password
sudoedit /etc/apae-backup/credentials
sudo stat -c '%a %U:%G %n' /etc/apae-backup/credentials /etc/apae-backup/restic-password
```

Preencha `restic-password` com uma única linha. Use apenas as chaves `Object Read & Write` em `credentials`. Complete `BACKUP_HEARTBEAT_URL` antes da primeira captura, pois o executor usa a URL para confirmar o sucesso ao monitor e concluir o recibo.

### Monitor de produção e Discord

No projeto institucional do Healthchecks.io, crie o check `APAE Produção — Backup do cluster` com slug `apae-prod-backup-cluster`, tags `apae producao backup`, agenda `Simple`, período de seis horas e tolerância de uma hora. Guarde a Ping URL com UUID no cofre e coloque-a em `BACKUP_HEARTBEAT_URL` no host autorizado. O job usa `POST` na URL base em caso de sucesso e `POST` no sufixo `/fail` em caso de falha. [Configuração das checagens](https://healthchecks.io/docs/configuring_checks/)

Crie um webhook de entrada no canal de Discord da Infra. Em `Integrations` no Healthchecks.io, adicione uma integração `Webhook`, com método `POST`, cabeçalho `Content-Type: application/json` e corpo JSON com o campo `content` para cada transição que vai notificar. Cole a URL do webhook do Discord nesses campos do Healthchecks.io e vincule a integração ao check de produção. A URL do Discord fica no Healthchecks.io. A URL usada na VPS é a Ping URL do check. Use `Send Test Notification` na integração e confira a mensagem no canal antes do primeiro backup. [Integrações do Healthchecks.io](https://healthchecks.io/docs/configuring_notifications/) · [Envio de webhooks](https://blog.healthchecks.io/2024/10/how-healthchecks-io-sends-webhook-notifications/) · [Webhooks do Discord](https://support.discord.com/hc/en-us/articles/228383668-Intro-to-Webhooks)

Após o primeiro backup real confirmado, verifique o recibo no host e o horário do primeiro ping no painel. A integração envia um alerta quando o check entra em `Down` e uma notificação de recuperação quando volta de `Down` a `Up`. Os pings de sucesso de rotina ficam no histórico do check. O check alerta após sete horas sem ping de sucesso. Para avaliar o RPO e escalar ao atingir oito horas, use a idade do `data_point` do último recibo confirmado e siga a escala da Infra. A checagem de seis horas com tolerância de uma hora gera o alerta inicial, e a escala trata o prazo de oito horas. [Comportamento dos alertas](https://healthchecks.io/docs/) · [Confirmação da equipe do Healthchecks.io](https://github.com/healthchecks/healthchecks/issues/1294)

Para receber uma confirmação do executor a cada backup, guarde a URL do webhook do Discord em `BACKUP_DISCORD_SUCCESS_URL` no arquivo privado da VPS. Essa confirmação é opcional e ocorre após o snapshot confirmado no R2, o registro do recibo e a limpeza do staging. A mensagem mostra o ID abreviado do snapshot e o ponto dos dados em Recife. Se o Discord recusar a chamada, o executor registra um aviso no journal e conserva o resultado do backup e o heartbeat. O Healthchecks.io continua responsável pelos alertas de falha e ausência. [API de webhook do Discord](https://docs.discord.com/developers/resources/webhook#execute-webhook)

Após instalar o executor atualizado, valide o novo envio pelo mesmo arquivo de ambiente do serviço. O teste envia uma mensagem identificada como teste, sem iniciar uma captura ou alterar o estado no Healthchecks.io.

```bash
sudo systemd-run --wait --collect --pipe \
  -p EnvironmentFile=/etc/apae-backup/credentials \
  /usr/local/sbin/apae-backup discord-success-test
```

Se o Discord responder com HTTP 403, confirme que o executor instalado está atualizado e repita o teste uma vez. Ao registrar o resultado, inclua apenas o status HTTP e, se houver, o código numérico do Discord. O executor envia o `User-Agent` exigido pela API. [Requisitos do cliente HTTP do Discord](https://docs.discord.com/developers/reference#user-agent)

Registre quem acompanha o canal como titular e suplente. Na homologação do roteamento, registre o horário do evento no monitor e o horário da mensagem no canal, com confirmação dos responsáveis. Para ativar a manutenção semanal, configure um check separado e guarde sua URL em `BACKUP_MAINTENANCE_URL`.

Inicialize o restic em um prefixo novo a partir de uma estação autorizada e confirme a leitura com a credencial de recuperação. A partir de `ansible/`, instale o executor com os timers explicitamente desativados:

```bash
ansible-playbook -i inventories/production/hosts.yml playbooks/backup.yml \
  --limit apae-prod -e '{"backup_enable_timer":false,"backup_enable_maintenance":false}'
```

O playbook consulta os pacotes instalados antes de atualizar o cache APT. Se faltar uma dependência e o mirror Ubuntu retornar `File has unexpected size`, espere a sincronização do espelho e execute novamente. A validação de integridade dos índices APT permanece ativa.

Na VPS, confirme as origens e consulte o R2 com a mesma credencial que o serviço usará:

```bash
sudo /usr/local/sbin/apae-backup preflight
sudo systemd-run --wait --collect --pipe \
  -p EnvironmentFile=/etc/apae-backup/credentials \
  /usr/local/bin/apae-restic --no-cache --no-lock snapshots
```

O `preflight` verifica a versão e a API do k3s, o staging cifrado, a afinidade e o provisionador do volume MinIO, as imagens, os controladores de pausa e a lista efetiva de bancos pelo socket do PostgreSQL. Ele consulta as origens com os serviços ativos. A listagem do restic comprova o acesso da VPS ao repositório. Uma listagem sem snapshots é esperada antes da primeira captura.

Com essas duas consultas bem-sucedidas, execute a primeira captura por demanda na janela combinada com a equipe:

```bash
sudo systemctl start apae-backup.service
sudo journalctl -u apae-backup.service -n 30
sudo cat /var/lib/apae-backup/last-success.json
```

O backup repete as checagens das origens antes de pausar as escritas e só arquiva o PVC após ficar livre de Pods ativos.

O recibo registra o ID confirmado no destino e o ponto consistente. A URL de sucesso recebe o mesmo recibo. Em falha, o serviço tenta retomar k3s e aplicações, o timer de manutenção fica bloqueado e `OnFailure` aciona o endpoint de falha. Um marcador persistente permite retomar após reinicialização. Confira a saúde real dos workloads antes de liberar acesso. O serviço de recuperação é ativado junto ao timer de backup.

Depois de uma captura, execute o dry-run no host com o mesmo ambiente de credenciais, usando uma unidade transitória para carregar o arquivo:

```bash
sudo systemd-run --wait --collect --pipe \
  -p EnvironmentFile=/etc/apae-backup/credentials \
  /usr/local/sbin/apae-backup maintenance-dry-run
```

### Ativação do agendamento

Com o staging cifrado montado, aplique o playbook na janela operacional combinada. O timer persistente pode iniciar uma execução em atraso. A partir de `ansible/`, habilite a captura e mantenha a manutenção desativada:

```bash
ansible-playbook -i inventories/production/hosts.yml playbooks/backup.yml \
  --limit apae-prod -e '{"backup_enable_timer":true,"backup_enable_maintenance":false}'
```

As capturas ficam agendadas para 00h, 06h, 12h e 18h em Recife. Após atualizar o inventário privado para uso nas próximas aplicações, habilite `backup_enable_maintenance` separadamente com `BACKUP_MAINTENANCE_URL` configurada. A manutenção seleciona conjuntos completos, mantém todas as capturas da janela de 48h e uma diária na janela de sete dias, e preserva conjuntos completos marcados com `preservar`. A aplicação exige `check --read-data` antes de excluir e executa novo `check` após `prune`. Inspecione snapshots incompletos pelo identificador de captura e remova-os explicitamente apenas depois de confirmar um conjunto completo recuperável. Mantenha o repositório livre de regras de expiração de objetos.

## Backup complementar da HostGator

No Portal da HostGator, configure o backup de arquivos com uma conta SFTP dedicada, sem `sudo`, e limite a raiz a um diretório específico. Comece com um arquivo sentinela e arquivos operacionais estáveis selecionados. Mantenha fora dessa raiz o staging do restic, dumps em texto claro, a senha e demais credenciais, os diretórios ativos do SQLite, PostgreSQL e MinIO e as chaves do cluster. A cópia a frio e os dumps da #108 continuam no R2.

Em **Gerenciar backup → Configurações de Backup**, selecione **SFTP (SSH)** ou **SSH-KEY**, confirme a porta `22022`, configure a raiz, habilite a rotina e teste a conexão. Após a primeira execução, confira horário, arquivos incluídos, espaço usado e histórico. Baixe o arquivo sentinela pelo painel e compare seu SHA-256 em ambiente isolado. A restauração automática da HostGator sobrescreve arquivos na VPS de origem. [Configuração da coleta](https://suporte.hostgator.com.br/hc/pt-br/articles/55044710784275-Como-configurar-o-site-e-banco-de-dados-no-backup-da-VPS) · [Download e restauração](https://suporte.hostgator.com.br/hc/pt-br/articles/55515350701075-Como-restaurar-arquivos-no-servi%C3%A7o-de-backup-para-VPS)

## Recuperar em uma VPS limpa e isolada

1. Obtenha a credencial S3 de recuperação somente leitura, a senha restic e outras chaves pelo cofre. Prepare a VPS isolada e desative entradas públicas, saída para integrações reais e reconciliação externa. Registre o início da interrupção simulada. Escolha o ID de um recibo confirmado e monte a configuração de acesso ao restic no host isolado.
2. Baixe pelo ID e confira os checksums. A opção `--no-lock` permite leitura com a credencial restrita. Coordene a janela com o operador para suspender `forget` e `prune` durante a restauração.

   ```bash
   umask 077
   mkdir -p /srv/apae-restore
   restic --no-lock restore "$SNAPSHOT_ID" --target /srv/apae-restore --verify
   cd /srv/apae-restore
   sha256sum -c SHA256SUMS
   jq . manifest.json
   tar -tf k3s.tar
   ```

3. Instale a versão k3s indicada no manifesto. Com o serviço parado, preserve à parte os diretórios formados pelo bootstrap novo. Extraia o arquivo somente na VPS de recuperação e use o token antigo ao iniciar pela primeira vez com o SQLite restaurado. Revise o hostname, os caminhos, IPs e argumentos locais do serviço. Use o [runbook SQLite do k3s](k3s-backup-restore.md) para preparar a substituição. Uma inicialização em que a unidade ou `K3S_TOKEN` fornece um token novo falhará. Preserve a senha do nó original quando retomar sua identidade. Com os produtos ainda pausados, confira a API:

   ```bash
   sudo systemctl stop k3s
   sudo tar --numeric-owner --xattrs --acls -xpf k3s.tar -C /
   sudo systemctl start k3s
   sudo k3s kubectl get --raw=/readyz
   sudo k3s kubectl get nodes,pvc,pv -A
   ```

4. Controle as réplicas antes de permitir reconciliação ou escrita. Recrie os PVCs locais em disco novo e confirme que apontam para diretórios novos. Para o MinIO, mantenha o Pod parado e extraia a cópia no diretório da nova PV com propriedade e atributos preservados. Se o provisionamento depende do primeiro consumidor, vincule o PVC usando um Pod temporário inerte ou um PV estático equivalente. Remova o Pod temporário antes da extração. Em seguida, inicie a mesma imagem do MinIO e valide buckets, políticas e versões usadas pelos produtos.

   ```bash
   sudo tar --numeric-owner --xattrs --acls -xpf minio.tar -C "$MINIO_PV_PATH"
   ```

5. Inicie um PostgreSQL limpo na versão do conjunto. Para restaurar os objetos globais sem conflito de `CREATE ROLE`, use na inicialização isolada um superusuário temporário cujo nome não exista no backup. No overlay isolado, ajuste o `POSTGRES_USER` e adicione uma regra `peer` local em `pg_hba.conf` com o mapeamento em `pg_ident.conf` do usuário de sistema `postgres` para esse superusuário. A credencial de inicialização vem do cofre. Aplique os objetos globais antes dos dumps. Restaure todos os arquivos listados no manifesto e volte ao mapa de autenticação de produção depois de validar o acesso de `apae_cluster_admin`. Para cada banco, use o nome de arquivo do manifesto:

   ```bash
   sudo k3s kubectl -n "$PG_NAMESPACE" exec -i "$PG_TARGET" -c "$PG_CONTAINER" -- \
     psql -X -h /var/run/postgresql -v ON_ERROR_STOP=1 -U "$PG_RESTORE_USER" -d postgres < postgres-globals.sql
   sudo k3s kubectl -n "$PG_NAMESPACE" exec -i "$PG_TARGET" -c "$PG_CONTAINER" -- \
     pg_restore -h /var/run/postgresql --exit-on-error --create -U "$PG_RESTORE_USER" -d postgres < "$DUMP_FILE"
   ```

6. Confira tabelas esperadas, contagens, permissões e a leitura de objetos pelos identificadores gravados no banco. As réplicas podem estar zeradas no SQLite porque a captura ocorre durante a pausa. Use `workload_replicas` do manifesto para restaurar as réplicas originais na ordem MinIO e backends, após confirmar que os dados estão disponíveis. Compare hashes de amostras e verifique os fluxos dos produtos antes de liberar escritas. Registre o ponto do manifesto, os tempos e as exclusões da medição. Remova o ambiente de ensaio e os dados sintéticos após a coleta das evidências.
