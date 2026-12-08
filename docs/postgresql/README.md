# PostgreSQL compartilhado no k3s

O PostgreSQL 16.16 roda com uma réplica no namespace `apae-data`. O endpoint interno é `postgresql.apae-data.svc.cluster.local:5432`. A política de rede bloqueia conexões de aplicações até o corte da [issue #169](https://github.com/IFPBEsp/APAE-INFRA/issues/169). O acesso administrativo ocorre pelo socket Unix dentro do Pod e exige autorização Kubernetes para `pods/exec`.

## Inventário sanitizado de 2 de dezembro de 2026

| Item | Origem Docker |
| --- | --- |
| Instância e versão | `apae-postgres`, imagem `postgres:16`, servidor 16.15 Debian |
| Digest observado | `sha256:65b16a8b326e0cfbdf33fa7e783f2a0cb352a61448616ccccfd616ef42aa0f65` |
| Volume | `apae_postgres_data`, montado em `/var/lib/postgresql/data`, aproximadamente 65 MiB na VPS |
| Bancos | `apae` (9.985.047 bytes, owner `apae_app`) e `postgres` (7.699.479 bytes, manutenção sem tabelas de produto) |
| Extensões | `pgcrypto` 1.3 em `apae.public` e `plpgsql` 1.0 em `pg_catalog` |
| Roles legadas | `apae_admin` superusuário e `apae_app` com login, sem superusuário, CREATE ROLE, CREATE DATABASE ou memberships |
| Grants legados | `apae_app` é dono do banco, dos schemas de produto e das tabelas. Em `public`, `PUBLIC` tem USAGE e `pg_database_owner` tem USAGE e CREATE. |
| Acesso | Porta 5432 sem publicação Docker. Nenhuma conexão de aplicação foi observada na coleta e os deployments de desenvolvimento estavam com zero réplicas. |

| Consumidor | Schema | Tabelas | Histórico aplicado |
| --- | --- | --- | --- |
| APAE Geral | `apae_geral` | 19 | Flyway V12 |
| Atendimento | `atendimento` | 6 | Flyway V10 |
| Gestão Escolar | `gestao_escolar` | 8 | Flyway V6 |
| Site Comemorativo | `site_comemorativo` | 5 | Prisma `20260123002033_init` |

Atendimento e Gestão Escolar referenciam pacientes do Geral. Atendimento também referencia profissionais de saúde, consulta dados de usuários e agendas e usa a função `definir_senha_primeiro_acesso`. Gestão Escolar referencia usuários e grava em `apae_geral.usuarios` e `apae_geral.enderecos` para cadastro de professores e redefinição de senha. Foram encontradas 11 chaves estrangeiras entre os schemas. O Site Comemorativo usa o mesmo banco com schema próprio.

## Implantação e armazenamento

- O StatefulSet usa a imagem oficial Debian de PostgreSQL 16.16 fixada pelo digest. Mantém a versão principal e as extensões observadas na origem. [Política de versões do PostgreSQL](https://www.postgresql.org/support/versioning/)
- O nó tinha 1.500 millicores e cerca de 2,82 GiB alocáveis. Antes da instalação, a leitura do Metrics Server indicou 179m e 2.310 MiB em uso no nó, com 76 GiB livres no filesystem. O PostgreSQL solicita 100m e 128 MiB, com limites de 500m e 384 MiB, `shared_buffers=64MB` e até 40 conexões. Reavaliar memória e conexões com os produtos ativos na [#162](https://github.com/IFPBEsp/APAE-INFRA/issues/162).
- O PVC separado do StatefulSet solicita 5 GiB RWO na classe `postgresql-local-retain`. O volume fica em `/var/lib/rancher/k3s/storage` no disco da VPS e tem afinidade com o nó. A capacidade do claim não impõe quota no disco. A classe usa `Retain`, sem expansão automática. A pasta `PGDATA` tem UID/GID 999 e modo 0700. [Local Path Provisioner](https://github.com/rancher/local-path-provisioner#volume-types)
- O bootstrap Ansible provisiona o namespace com Pod Security `restricted`, a StorageClass e o AppProject. O Argo CD gerencia as cargas do namespace pelo projeto `apae-postgresql`. O projeto permite apenas os tipos de recursos necessários e tem sync manual.
- Instale o controller Sealed Secrets antes do primeiro sync em um cluster novo. A credencial administrativa de bootstrap usa o escopo estrito da [#93](https://github.com/IFPBEsp/APAE-INFRA/issues/93). Para rotacionar, atualizar a senha também no PostgreSQL via `psql` e resealar a credencial. O entrypoint usa a senha quando inicializa um volume vazio.
- O Service é ClusterIP. A NetworkPolicy mantém ingress e egress fechados.
  O overlay `cluster` usa o SealedSecret estrito `postgresql-server-tls`
  da #169 e monta o Secret homônimo no StatefulSet. A CA pública do corte
  permanece no overlay `client-trust`. O `pg_hba.conf` do cluster
  exige TLS e SCRAM para conexões TCP e
  mantém o acesso administrativo pelo socket Unix. Siga o
  [aceite de TLS](migracao.md#preparar-e-validar-tls) antes de autorizar
  backends e Jobs de migration no corte.

A remoção do StatefulSet preserva o PVC externo. O Argo CD tem `Prune=false,Delete=false` no PVC e no SealedSecret administrativo. A exclusão manual do PVC ou do namespace libera o PV, mas `Retain` preserva os arquivos. Nesse caso, antes de sincronizar o StatefulSet, identifique o PV anterior, confirme sua afinidade, classe e caminho e faça o vínculo explícito do claim com `spec.volumeName`. Limpe a referência ao UID antigo somente depois de confirmar que o claim anterior foi removido. Um claim recriado sem esse vínculo pode inicializar outro banco. Em perda do nó ou do disco, restaure por dump em um volume novo seguindo a [#108](https://github.com/IFPBEsp/APAE-INFRA/issues/108).

## Acesso, operação e recuperação

```bash
sudo k3s kubectl -n apae-data get pod,sts,pvc,svc,netpol
sudo k3s kubectl -n apae-data logs postgresql-0
sudo k3s kubectl -n apae-data exec -it postgresql-0 -- psql -X -U apae_cluster_admin -d postgres
```

Para incidentes, confira eventos, condição do PVC, espaço e inodes do filesystem, memória e reinícios do Pod. Recupere a chave do Sealed Secrets antes de sincronizar em um cluster novo. Restaure primeiro os objetos globais e depois os bancos. Confira roles, grants, extensões, histórico de migrations e dados antes de liberar consumidores.

Para [#108](https://github.com/IFPBEsp/APAE-INFRA/issues/108), use `pg_dump` por banco, os objetos globais e a chave de recuperação independente da VPS. Qualquer Job de backup por rede deverá ter role própria e ingress específico. Para [#116](https://github.com/IFPBEsp/APAE-INFRA/issues/116), monitore readiness, reinícios, memória, conexões, ocupação do volume e do disco do nó e idade do último backup recuperável. Dê ao coletor acesso específico somente após definir a identidade e o método de coleta.

- [Procedimentos de ensaio, corte e rollback](migracao.md)
- [Evidências da instalação e do ensaio](evidencias.md)
