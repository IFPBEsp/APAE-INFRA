# Ensaio, corte e rollback do PostgreSQL

Os comandos abaixo usam o k3s e o Docker da VPS. Execute as operações com um shell administrativo no nó e com o checkout da revisão implantada.

## Ensaio isolado

Crie o namespace abaixo e reutilize a StorageClass do destino principal.
Use uma credencial nova com o controller Sealed Secrets da VPS. Depois de
criar e rotular o namespace, provisione o Secret TLS conforme
[Preparar e validar TLS](#preparar-e-validar-tls), com um certificado que
cubra `postgresql.apae-data-rehearsal.svc.cluster.local`.

```bash
set -o pipefail
sudo k3s kubectl create namespace apae-data-rehearsal
sudo k3s kubectl label namespace apae-data-rehearsal pod-security.kubernetes.io/enforce=restricted
```

Com o Secret `postgresql-tls` disponível no namespace de ensaio, continue.

```bash
set -o pipefail
openssl rand -hex 48 | tr -d '\n' |
  sudo k3s kubectl -n apae-data-rehearsal create secret generic postgresql-admin \
    --from-file=password=/dev/stdin --dry-run=client -o json |
  sudo kubeseal --kubeconfig /etc/rancher/k3s/k3s.yaml \
    --controller-namespace kube-system --controller-name sealed-secrets-controller --format yaml |
  sudo k3s kubectl apply -f -
sudo k3s kubectl -n apae-data-rehearsal apply -k kubernetes/infra/postgresql/base
bash scripts/postgresql/rehearse.sh
```

O script verifica que a política de isolamento está presente e que o banco de negócio ainda não existe no destino de ensaio. Faz snapshots lógicos consistentes por banco e confere DDL, owners, ACLs, extensões, atributos de roles, contagens, conteúdo e valores das sequências. Use `--verify` para repetir a comparação antes de aplicar os grants. Dumps de ensaio são temporários na VPS, com acesso restrito ao dono e limpeza ao término. O artefato de recuperação retido fora da VPS é responsabilidade da [#108](https://github.com/IFPBEsp/APAE-INFRA/issues/108).

```bash
sudo k3s kubectl -n apae-data-rehearsal exec -i postgresql-0 -- \
  psql -X -v ON_ERROR_STOP=1 -U apae_cluster_admin -d apae < scripts/postgresql/product-grants.sql
sudo k3s kubectl -n apae-data-rehearsal exec -i postgresql-0 -- \
  psql -X -v ON_ERROR_STOP=1 -U apae_cluster_admin -d apae < scripts/postgresql/verify-products.sql
```

Recrie o Pod de ensaio e confira que o PVC, a identidade do cluster PostgreSQL e os dados continuam iguais. Repita depois de reiniciar o serviço k3s em uma janela controlada. Ao encerrar o ensaio, escale o StatefulSet de ensaio para zero. Para reutilizar o ensaio, volte a uma réplica ou use um PVC novo para uma restauração limpa. A limpeza definitiva do PV de ensaio é uma operação explícita.

## Preparar e validar TLS

Antes de sincronizar o StatefulSet, provisione o Secret `postgresql-tls`
no namespace do banco. Use certificado de servidor emitido por uma CA
confiável, com o DNS do Service no SAN. Para o corte, o DNS é
`postgresql.apae-data.svc.cluster.local`. Use o DNS de ensaio no
certificado correspondente. Forneça a cadeia em `tls.crt`, com o
certificado do servidor primeiro, e a chave privada em `tls.key`.
Mantenha a chave fora do Git e distribua aos clientes somente a CA.

No shell administrativo, indique em `PG_TLS_CERT_FILE` e `PG_TLS_KEY_FILE`
os arquivos protegidos aprovados. Use `apae-data-rehearsal` como namespace
para o ensaio.

```bash
set -o pipefail
pg_namespace=apae-data
sudo k3s kubectl -n "$pg_namespace" create secret tls postgresql-tls \
  --cert="$PG_TLS_CERT_FILE" --key="$PG_TLS_KEY_FILE" --dry-run=client -o yaml |
  sudo k3s kubectl apply --server-side -f -
```

Sincronize o StatefulSet com a NetworkPolicy de isolamento ainda ativa.
O StatefulSet configura `ssl=on` e lê o certificado e a chave do Secret.
O `pg_hba.conf` rejeita TCP sem TLS com `hostnossl ... reject` e exige
SCRAM nas conexões `hostssl`. A role `apae_cluster_admin` continua
restrita ao socket Unix. Confirme que o rollout concluiu, que `SHOW ssl`
retorna `on` e que `pg_hba_file_rules` não contém erros, consultando
pelo socket administrativo.

Com o destino principal ainda isolado, ensaie com as imagens e drivers dos
backends e dos Jobs de migration. No ambiente de ensaio, permita TCP/5432
somente para as identidades de teste correspondentes. Configure o DNS
presente no certificado e monte a CA em cada cliente. Use
`sslmode=verify-full` e `sslrootcert` no JDBC dos backends e do Flyway.
Para Prisma 6, use `sslmode=require`, `sslaccept=strict` e a CA em
`sslcert` quando ela não estiver na cadeia de confiança da imagem.
Preserve o schema e os demais parâmetros da URL de cada consumidor.
[Configuração TLS do pgJDBC](https://jdbc.postgresql.org/documentation/ssl/).
[Configuração TLS do Prisma 6](https://www.prisma.io/docs/orm/v6/overview/databases/postgresql#configuring-an-ssl-connection).

De uma origem autorizada no ensaio, use uma role e um banco válidos para
os dois testes. Forneça a senha via `PGPASSFILE` com modo 0600. Ajuste
`PGHOST`, `PGUSER`, `PGDATABASE` e `PGSSLROOTCERT` ao ambiente.

```bash
PGSSLMODE=verify-full PGGSSENCMODE=disable psql -X -v ON_ERROR_STOP=1 \
  -c 'SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid()'
PGSSLMODE=disable PGGSSENCMODE=disable psql -X -v ON_ERROR_STOP=1 -c 'SELECT 1'
```

O primeiro comando deve retornar `ssl = t`, versão e cifra. O segundo
deve falhar com rejeição explícita pelo `pg_hba.conf` por falta de
criptografia. Um timeout não comprova essa rejeição. Execute operações
de leitura nos backends e os Jobs Flyway ou Prisma no banco descartável.
Enquanto os clientes estiverem conectados, confirme `ssl = true` nas
sessões de backend e migrador, cruzando `pg_stat_activity` e
`pg_stat_ssl` pelo PID, a partir do socket administrativo.

```sql
SELECT a.usename, a.application_name, s.ssl, s.version, s.cipher
FROM pg_stat_activity AS a
JOIN pg_stat_ssl AS s USING (pid)
WHERE a.datname = 'apae' AND a.client_addr IS NOT NULL;
```

Registre identidade, versão TLS e resultado de cada cliente sem registrar
senhas ou URLs com credenciais.

Após o aceite no ensaio, autorize no destino apenas os namespaces e labels
previstos, primeiro para o Job necessário e depois para os backends
validados. Com os produtos ainda em manutenção, repita os testes positivo
e negativo no destino pelos mesmos caminhos, observe as sessões reais e
confirme que uma origem fora da allowlist continua sem conectividade.
Se algum requisito falhar, retire a regra de acesso aplicada e mantenha
o banco isolado. Na renovação, atualize o Secret, programe o rollout e
repita os testes antes de liberar os consumidores.

## Corte na janela da #169

1. Confirme o mapeamento de consumidores, o destino do corte e os backups recuperáveis com a [#108](https://github.com/IFPBEsp/APAE-INFRA/issues/108). Confirme que `apae-data` está saudável, que o banco `apae` ainda não existe no destino e que não há aplicações apontadas para ele. Prepare as imagens, flags de migration, credenciais e políticas de rede. Separe os ambientes que precisam de bancos distintos.
2. Coloque os produtos em manutenção. Pare deployments, containers, Jobs de migrations e demais escritores. Suspenda reconciliações que possam religá-los. Na origem, usando uma sessão administrativa, marque temporariamente cada role escritora como `NOLOGIN`, incluindo `apae_app`, encerre as sessões preexistentes e confira `pg_stat_activity` e `pg_prepared_xacts`. Preserve acesso administrativo para o dump. Registre os bloqueios para eventual rollback.
3. Em um diretório restrito provisionado para o backup, execute o bloco a seguir com a origem bloqueada. Confira os checksums e retenha a cópia cifrada fora da VPS. Os dumps separados têm snapshots independentes e o bloqueio de escrita os mantém coerentes entre bancos. Os dumps globais preservam atributos e grants das roles e omitem os verificadores de senhas legadas.

   ```bash
   set -euo pipefail
   umask 077
   source_pg() {
     sudo docker exec apae-postgres sh -ec '
       program=$1
       shift
       exec "$program" -U "${POSTGRES_USER:-postgres}" "$@"
     ' sh "$@"
   }
   source_pg pg_dumpall --globals-only --no-role-passwords > globals.sql
   source_pg pg_dump -Fc -d apae > apae.dump
   source_pg pg_dump -Fc -d postgres > postgres.dump
   sha256sum globals.sql apae.dump postgres.dump > SHA256SUMS
   sha256sum -c SHA256SUMS
   ```

4. Restaure no destino ainda isolado. Interrompa o corte em qualquer erro. Se precisar repetir, prepare um destino limpo e preserve o volume da tentativa até o diagnóstico.

   ```bash
   target_pg() {
     sudo k3s kubectl -n apae-data exec -i postgresql-0 -- "$@"
   }
   target_pg psql -X --single-transaction -v ON_ERROR_STOP=1 -U apae_cluster_admin \
     -d postgres < globals.sql
   target_pg pg_restore --exit-on-error -U apae_cluster_admin --create -d postgres < apae.dump
   target_pg pg_restore --exit-on-error --single-transaction -U apae_cluster_admin \
     -d postgres < postgres.dump
   ```

5. Compare origem e destino com `bash scripts/postgresql/rehearse.sh --verify-cut`. Registre contagens e históricos Flyway e Prisma, extensões, dependências, roles, ACLs, owners e a identificação do backup. Aplique [os grants](../../scripts/postgresql/product-grants.sql) via `target_pg psql -X -v ON_ERROR_STOP=1 -U apae_cluster_admin -d apae`. O roteiro mantém os owners restaurados, desativa o login das roles legadas no destino e cria grupos por produto sem login.
6. Crie uma role `LOGIN` por backend, dê a cada uma apenas o grupo `<schema>_runtime` correspondente e defina a senha SCRAM por canal restrito. Publique as credenciais como SealedSecrets estritos no namespace de cada consumidor, seguindo a [#93](https://github.com/IFPBEsp/APAE-INFRA/issues/93). Atualize as referências de configuração com o DNS interno, banco `apae` e schema do produto. Conclua o [aceite de TLS](#preparar-e-validar-tls) no ensaio e confira TLS ativo no destino isolado antes de autorizar o Job de migration identificado.
7. Faça migrations serializadas em uma identidade controlada. Desabilite o Flyway nos processos normais dos backends e execute Flyway ou `prisma migrate deploy` em um Job por produto. A role `apae_migrator` fica sem login fora da janela. Durante a execução, habilite um login temporário, configure a sessão de migration para `SET ROLE apae_app` e confirme `current_user` antes do DDL. Execute Geral primeiro devido às dependências de Atendimento e Gestão Escolar. Revogue o acesso temporário e reaplique os grants depois de alterações de schema. Valide que o runtime não tem DDL nem escrita no histórico de migrations.
8. Autorize os backends identificados e repita a validação de TLS no destino com os produtos ainda em manutenção. Libere os produtos um por vez e valide operações representativas via aplicação. Registre horários, revisão implantada, backup, resultados e decisão de aceite na [#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169). Preserve o container e o volume legados para a [#170](https://github.com/IFPBEsp/APAE-INFRA/issues/170).

## Rollback

Se o destino ainda estiver sem escritas de aplicação e sem alterações incompatíveis usadas pelos backends, volte os consumidores à revisão e às credenciais anteriores, reverta o bloqueio de login da origem e reative os escritores somente ali. Confirme que os consumidores foram removidos do destino antes de reabrir a origem.

Se houve escritas ou migrations relevantes no k3s, bloqueie escritores nos dois lados e preserve um novo dump do destino. Registre a diferença entre o schema anterior e o atual e decida com os responsáveis entre correção no k3s e reconciliação para o legado. Para retornar, ensaie numa cópia isolada a restauração lógica reversa ou a reaplicação dos dados alterados com o schema compatível. Compare contagens, referências e operações dos produtos antes de trocar novamente os endpoints. Preserve ambos os volumes e só reabra escrita em uma instância.
