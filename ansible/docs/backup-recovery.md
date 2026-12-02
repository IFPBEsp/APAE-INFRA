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

### Inventário Ansible

Aponte o playbook para o grupo `production` do inventário escolhido. Cadastre apenas os valores efetivos no inventário privado. Exemplo de variáveis para um laboratório:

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
  pvc: data-minio-0
  image: apae-exemplo/minio:homologada
backup_enable_timer: false
backup_enable_maintenance: false
```

Use um binário PostgreSQL compatível dentro do Pod e acesso local de dump compatível com a configuração efetiva do servidor. Liste os bancos de aplicação e confirme que operações que criam schemas, atualizam tabelas ou alteram objetos trabalham sob a mesma pausa de escrita. Fixe imagens por digest no inventário de homologação.

Antes de habilitar os timers, monte `backup_state_dir` em um filesystem cifrado e dedicado ao staging e ao estado da automação. Dimensione `backup_min_staging_free_bytes` para os dumps, a cópia inteira do MinIO, o SQLite e a folga operacional. O executor verifica o espaço mínimo antes da pausa. O filesystem separado protege o disco do k3s durante uma captura maior que a estimativa.

Forneça dois executáveis de operação root, idempotentes, em `/usr/local/sbin/apae-quiesce-writes` e `/usr/local/sbin/apae-resume-writes`. O primeiro precisa bloquear novas escritas dos produtos, drenar filas e operações em andamento, parar todos os Pods que usam o PVC MinIO e aguardar sua remoção. Mantenha o PostgreSQL disponível para os dumps. O segundo precisa reativar o MinIO e as aplicações, esperar a saúde do MinIO e liberar escritas ao final. Se o ArgoCD gerencia réplicas, combine a pausa com sua política de reconciliação. O executor verifica que o PVC ficou livre e só prossegue com o SQLite após o k3s parar. Os hooks precisam ser homologados junto com os workloads e o GitOps reais.

Após recuperar do cofre, provisione o ambiente de execução em `/etc/apae-backup/credentials`, arquivo root `0600` no formato `EnvironmentFile` do systemd. Provisione a senha restic em arquivo root `0600`, também recuperável sem a VPS. Use um repositório dedicado a este conjunto e credenciais S3 restritas ao bucket. Campos operacionais:

```ini
RESTIC_REPOSITORY=s3:https://ACCOUNT_ID.r2.cloudflarestorage.com/BUCKET/PREFIX
RESTIC_PASSWORD_FILE=/etc/apae-backup/restic-password
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
BACKUP_HEARTBEAT_URL=
BACKUP_MAINTENANCE_URL=
```

### Monitor de produção e Discord

No projeto institucional do Healthchecks.io, crie o check `APAE Produção — Backup do cluster` com slug `apae-prod-backup-cluster`, tags `apae producao backup`, agenda `Simple`, período de seis horas e tolerância de uma hora. Em `Integrations`, autorize o canal de Discord da Infra e associe a integração ao check. Guarde a Ping URL com UUID no cofre e coloque-a em `BACKUP_HEARTBEAT_URL` no host autorizado. O job usa `POST` na URL base em caso de sucesso e `POST` no sufixo `/fail` em caso de falha. [Configuração das checagens](https://healthchecks.io/docs/configuring_checks/) · [Configuração das notificações](https://healthchecks.io/docs/configuring_notifications/)

Após o primeiro backup real confirmado, verifique o recibo no host e o horário do primeiro ping no painel. O check alerta após sete horas sem ping de sucesso. Para avaliar o RPO e escalar ao atingir oito horas, use a idade do `data_point` do último recibo confirmado e siga a escala da Infra. A checagem de seis horas com tolerância de uma hora gera o alerta inicial, e a escala trata o prazo de oito horas.

Registre quem acompanha o canal como titular e suplente. Na homologação do roteamento, registre o horário do evento no monitor e o horário da mensagem no canal, com confirmação dos responsáveis. Para ativar a manutenção semanal, configure um check separado e guarde sua URL em `BACKUP_MAINTENANCE_URL`.

Inicialize o restic em um prefixo novo a partir de uma estação autorizada. Confirme a leitura com a credencial de recuperação antes de ativar a execução no host. Os seguintes comandos, a partir de `ansible/`, instalam sem ativar os timers e executam a primeira captura por demanda:

```bash
ansible-playbook -i INVENTARIO_ISOLADO playbooks/backup.yml
sudo systemctl start apae-backup.service
sudo journalctl -u apae-backup.service -n 30
sudo cat /var/lib/apae-backup/last-success.json
```

O recibo registra o ID confirmado no destino e o ponto consistente. A URL de sucesso recebe o mesmo recibo. Em falha, o serviço tenta retomar k3s e aplicações, o timer de manutenção fica bloqueado e `OnFailure` aciona o endpoint de falha. Um marcador persistente permite retomar após reinicialização. Confira a saúde real dos workloads antes de liberar acesso. O serviço de recuperação é ativado junto ao timer de backup.

Depois de uma captura, execute o dry-run no host com o mesmo ambiente de credenciais, usando uma unidade transitória para carregar o arquivo:

```bash
sudo systemd-run --wait --collect --pipe \
  -p EnvironmentFile=/etc/apae-backup/credentials \
  /usr/local/sbin/apae-backup maintenance-dry-run
```

Após homologar o resultado no destino descartável, habilite `backup_enable_timer` e, separadamente, `backup_enable_maintenance` no inventário escolhido. A manutenção seleciona conjuntos completos, mantém todas as capturas da janela de 48h e uma diária na janela de sete dias, e preserva conjuntos completos marcados com `preservar`. A aplicação exige `check --read-data` antes de excluir e executa novo `check` após `prune`. Inspecione snapshots incompletos pelo identificador de captura e remova-os explicitamente apenas depois de confirmar um conjunto completo recuperável. Mantenha o repositório livre de regras de expiração de objetos.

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

5. Inicie um PostgreSQL limpo na versão do conjunto. Para restaurar os objetos globais sem conflito de `CREATE ROLE`, use na inicialização isolada um superusuário temporário cujo nome não exista no backup. A credencial vem do cofre. Aplique os objetos globais antes dos dumps. Restaure todos os arquivos listados no manifesto. Para cada banco, use o nome de arquivo do manifesto:

   ```bash
   sudo k3s kubectl -n "$PG_NAMESPACE" exec -i "$PG_TARGET" -c "$PG_CONTAINER" -- \
     psql -X -v ON_ERROR_STOP=1 -U "$PG_RESTORE_USER" -d postgres < postgres-globals.sql
   sudo k3s kubectl -n "$PG_NAMESPACE" exec -i "$PG_TARGET" -c "$PG_CONTAINER" -- \
     pg_restore --exit-on-error --create -U "$PG_RESTORE_USER" -d postgres < "$DUMP_FILE"
   ```

6. Confira tabelas esperadas, contagens, permissões e a leitura de objetos pelos identificadores gravados no banco. Compare hashes de amostras e verifique os fluxos dos produtos antes de liberar escritas. Registre o ponto do manifesto, os tempos e as exclusões da medição. Remova o ambiente de ensaio e os dados sintéticos após a coleta das evidências.
