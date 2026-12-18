# MinIO compartilhado no k3s

- [PoC de 29/10/2026](poc-minio-compartilhado.md)
- [Inventário da VPS de 03/12/2026](inventario.md)
- [Migração, reconciliação e rollback](migracao.md)

## Decisão de distribuição

A imagem `alpine/minio` da PoC é publicada por um terceiro. O repositório
comunitário upstream foi arquivado e passou a distribuir apenas código-fonte.
AIStor é a distribuição mantida pela MinIO, com licença ativa obrigatória;
o nível Free atende topologias de nó único, mas requer uma licença própria.
O candidato ensaiado é **PGSTY Silo**, fork comunitário AGPLv3 de MinIO com
releases de segurança e documentação de compatibilidade S3/IAM.
O Kustomize fixa a release corretiva `RELEASE.2026-11-12T00-00-00Z`
do Docker Hub pelo digest
`sha256:c20d112390b9a9ce8c11b8af95ad35bcaa62f4759663c09c936cd8d2b511f329`.
A imagem informa commit `44e848fedf8cec3d8c0da4b1aa8422390a2b7a8b` para
linux/amd64. A primeira validação ocorreu na release de setembro. O Trivy
registrou 20 achados altos nessa versão e um na versão de novembro. O
achado remanescente referencia `github.com/minio/minio` e a
CVE-2026-39414. A comparação de commits no upstream do fork confirmou
que o patch específico está na ancestralidade do commit implantado.

O aceite da distribuição para o corte depende das obrigações de
licenciamento e dos fluxos reais dos produtos. Atualizações exigem novo
digest, ensaio de recuperação e validação de compatibilidade antes da
promoção.

Fontes: [MinIO Community](https://github.com/minio/minio),
[licenças AIStor](https://docs.min.io/aistor/operations/licenses/),
[release corretiva do Silo](https://github.com/pgsty/silo/releases/tag/RELEASE.2026-11-12T00-00-00Z),
[patch de CVE-2026-39414](https://github.com/pgsty/silo/commit/3252d5b7f349e0ea41987761e4487972ea977e15),
[licenciamento Silo](https://github.com/pgsty/silo/blob/main/COMPLIANCE.md).

## Armazenamento e recursos

O Ansible cria `apae-storage`, o AppProject `apae-minio` e a
StorageClass `local-path-retain`. A raiz ArgoCD acompanha a `main`,
descobre a filha `minio` e a sincronização é manual. A filha só recebe
permissão sobre os tipos necessários no namespace `apae-storage`.
O PVC de 10 GiB tem proteção de prune/delete e o PV usa reclaim `Retain`.
A remoção de PVC/PV e de diretórios locais exige execução operacional
separada após restauração comprovada. Para recuperar um PV liberado, conferir
dados, afinidade e `claimRef` e religar ao PVC de forma controlada sem
criar um volume vazio homônimo.

A classe usa o provisionador local do k3s. Conferir o
`local-path-config` e o caminho e afinidade do PV recém-criado. Na VPS
a raiz do k3s e o Docker estavam no mesmo filesystem `/dev/sda3`, com
75 GiB livres no levantamento. A solicitação do PVC não limita o consumo
físico de `local-path`. Monitorar disco, inodes e eventos, e reservar espaço
para origem, destino, temporários e backup. O volume local não sobrevive à
perda do host sem restauração externa.

O processo Silo executa com UID/GID/FSGroup 1000. O init container restringe
a raiz do PVC a `1000:1000` e modo `0750` em cada inicialização. Ele só
ajusta a raiz do PVC novo, sem alteração recursiva dos objetos. Conferir
`id`, `stat /data`, criação de objetos e recuperação após substituição do
pod. Requests iniciais de 100m/128 MiB, limites de 500m/512 MiB e probes
HTTP de startup, disponibilidade e atividade precisam de confirmação sob
carga representativa com a #162. Medir concorrência, latência, memória, CPU,
I/O, reinícios e OOMs antes de aumentar tráfego.

## Credenciais e provisionamento

Usar Sealed Secrets da [#93](../adr/005-estrategia-gestao-secrets.md) no
escopo strict. Obter o certificado público do controller desse cluster e
confirmar identidade e recuperação da chave mestra. Selar cada conjunto
para o nome e namespace de destino. Inserir somente os manifestos cifrados
no overlay que os consome.

| Secret em `apae-storage` | Chaves | Consumidor |
| --- | --- | --- |
| `minio-admin` | `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD` | Servidor, Job |
| `minio-iam-apae-geral` | `ACCESS_KEY`, `SECRET_KEY` | Job |
| `minio-iam-apae-atendimento` | `ACCESS_KEY`, `SECRET_KEY` | Job |
| `minio-iam-apae-gestao-escolar` | `ACCESS_KEY`, `SECRET_KEY` | Job |

Gerar identidades diferentes e senhas aleatórias independentes, com
alfabeto `[A-Za-z0-9_-]` (por exemplo, 24 e 48 caracteres hexadecimais),
em memória ou arquivo protegido no cofre operacional. Entregar a cada
produto somente sua credencial, selada novamente para o Secret e as chaves
que seu Deployment consome em `apae-prod`. O Job PostSync cria somente
buckets ausentes, cria/atualiza as políticas e associa usuários individuais.
Job repetido converge sobre as mesmas identidades. Para troca de usuário,
ativar o novo, migrar e testar o consumidor e revogar o antigo. Para
revogação, conferir políticas, grupos e chaves de acesso adicionais.

Com o certificado público autenticado e o material administrativo vindo do
cofre para um arquivo temporário protegido, a cifragem strict pode ser feita
assim. Repetir com os nomes, chaves e namespaces de cada consumidor.

```bash
kubectl -n apae-storage create secret generic minio-admin \
  --from-env-file="$ARQUIVO_CREDENCIAIS_MINIO" --dry-run=client -o yaml |
  kubeseal --cert "$CERTIFICADO_SEALED_SECRETS" --scope strict -o yaml \
    > kubernetes/minio/production/minio-admin-sealedsecret.yaml
```

Referenciar cada SealedSecret de infraestrutura em
`kubernetes/minio/production/kustomization.yaml`. Os SealedSecrets que os
produtos consomem entram nos overlays de produção dos próprios produtos.
Verificar o manifest renderizado antes da promoção. Na janela, reaplicar o
bootstrap pelo playbook `ansible/playbooks/argocd.yml`, sincronizar
`apae-root` e depois a filha `minio`. Conferir o status do hook, as condições
dos SealedSecrets e do PVC, e a readiness do servidor. Consultar apenas
metadados de Secrets durante a verificação.

## Endpoints e operação

O endpoint interno é `http://minio.apae-storage.svc.cluster.local:9000`.
A NetworkPolicy permite TCP/9000 aos backends identificados de produção,
ao Job local e aos pods do data plane de `apae-gateway` no namespace
`nginx-gateway`. A Console escuta no loopback do pod, sem Service público; acesso
administrativo autenticado via port-forward ao pod, pela sessão SSH.

Antes de ativar um produto que devolve URLs pré-assinadas, o corte #169 deve
configurar o hostname HTTPS, o listener e a HTTPRoute de S3 com os métodos
GET e HEAD. Preservar Host, path e query assinados, evitar reescritas e
não registrar a query assinada em logs. Validar acesso externo, expiração e
negação anônima. Endereços internos continuam próprios para o SDK dentro do
cluster; o endpoint de assinatura externo precisa ser configurado
explicitamente nos produtos que o utilizam.

Monitorar disponibilidade, erros e latência S3, consumo, espaço e inodes,
OOMs e falha do provisionamento na #116. Executar backup/restauração na
issue #108, vincular a evidência ao inventário e validar o conjunto PostgreSQL/S3.

## Verificações

| Caso | Resultado exigido |
| --- | --- |
| Credencial de cada produto no próprio bucket | Listar, gravar, ler bytes idênticos e excluir |
| Credencial de cada produto nos outros dois buckets | `403 AccessDenied` em listar, gravar, ler objeto existente e excluir objeto existente |
| Controle administrativo | Cada produto falha ao criar buckets ou administrar IAM. A listagem global não revela buckets alheios |
| Multipart | Inicio/envio/conclusão e cancelamento no bucket próprio, negação em bucket alheio |
| Pré-assinada | Download externo com URL válida e negação após expiração e sem assinatura |
| Persistência | Objetos e políticas intactos após recriar pod e após reinício controlado |
| Retenção | PVC protegido no ArgoCD, PV `Retain`, reanexação e restauração em ambiente descartável |

### Evidências de 03/12/2026

O k3s descartável usou `v1.36.5+k3s1`. O Kustomize v5.8.1 renderizou
o overlay. A validação estrita no servidor aprovou os seis recursos da
Application. O pod executou como UID/GID 1000, com `/data` em
`1000:1000` e modo `0750`. O PV ficou em
`/var/lib/rancher/k3s/storage/` com política `Retain`.

As três credenciais listaram, gravaram, leram e excluíram no bucket próprio.
As seis combinações de acesso cruzado retornaram `403` ao listar, gravar,
ler, excluir e iniciar multipart. As credenciais também falharam ao criar
bucket. Multipart aceitou envio, listagem de partes, conclusão e cancelamento
no bucket próprio. O cliente baixou pelo endereço de teste pré-assinado e
recebeu `403` com URL expirada e com URL sem assinatura.
Um pod com o label de backend autorizado em `apae-prod` alcançou a API
interna. A NetworkPolicy bloqueou um label diferente em `apae-prod` e
o mesmo label de backend em `apae-dev`.

O Job foi repetido. A cópia sintética de MinIO Alpine para Silo transformou
`owner-one/arquivo.txt` no bucket de Geral conforme o mapeamento de ensaio.
Tamanho, SHA-256, tipo, metadados e tags foram conferidos na leitura de
destino. Objeto, metadados e as três identidades continuaram acessíveis após
recriação do pod, reinício do k3s e exclusão e reanexação do PVC descartável
ao mesmo PV retido.

Neste ensaio, os Secrets eram efêmeros e a API S3 foi acessada por
port-forward. Ficam pendentes a sincronização real no ArgoCD e o Sealed
Secrets da VPS, HTTPS externo, carga representativa, backup/restauração
coordenado e reconciliação dos dados reais. A VPS foi confirmada no modo
Compose, com os containers de dados e aplicações ativos.

A [implantação posterior na VPS](migracao.md#implantação-e-transferência-na-vps)
registra a ativação do k3s, a sincronização manual e a transferência
verificada das origens reais.
