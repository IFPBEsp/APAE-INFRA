# Migração e rollback do armazenamento

## Ensaio e manifesto de integridade

1. Inventariar com credenciais de leitura os objetos atuais e legados.
   Para binds de containers parados, preservar a origem e usar uma cópia
   consistente em instância isolada. Listar versões, marcadores de exclusão,
   versionamento, retenção, legal hold, tags e políticas do bucket. Inventariar
   metadados S3 e atributos exigidos pelo produto antes de escolher a cópia.
2. Preparar destino isolado e confirmar o pareamento origem/destino.
   Para Geral, testar no produto a convenção `<bucket-UUID>/<chave original>`
   como chave em `apae-geral`, com captura de colisões. Preservar bytes e
   metadados, inclusive tipo, disposição, encoding, controle de cache,
   metadados de usuário e tags quando presentes. Manter um mapeamento
   reversível de chaves antigas e novas. Para Gestão e Atendimento, manter
   chaves quando o contrato já usa bucket fixo.
3. Para objetos sem versões, fazer cópia por S3 com leitura da origem e
   escrita da chave de destino. Guardar manifesto restrito com bucket, chave,
   bytes, SHA-256 calculado no conteúdo lido e metadados relevantes. Gerar
   manifesto independente a partir de leitura integral no destino. Comparar
   todos os pares, contagens, bytes, SHA-256 e metadados, além de chaves
   inesperadas e ausentes. ETag é registrado para diagnóstico, sem servir como
   checksum de conteúdo. Para cada divergência, guardar causa e repetir a
   leitura antes do aceite.
4. Caso existam versões exigidas, escolher replicação/importação que
   preserve versão, ordem, exclusões e atributos necessários. `mc mirror`
   não é mecanismo de preservação de histórico. Para versões reidentificadas,
   validar mapeamento de `versionId` com os consumidores. Bloquear o corte se
   o produto exigir identificadores originais e houver perda.
5. Restaurar dump da mesma captura em PostgreSQL isolado (#167/#108).
   Extrair as referências de cada revisão funcional em transação somente
   leitura. Para Atendimento partir de `atendimento.anexo.object_name`.
   Para Geral verificar `apae_geral.falta.documento_justificativa_id`,
   relacionar proprietário/chave e identificar referências nos metadados do
   bucket. Conferir a implementação de Gestão antes de classificar os dados.
   Cruzar o conjunto de referências com os manifestos; contabilizar ausentes,
   órfãos, divergências e exceções aprovadas sem incluir nomes de documentos
   ou chaves pessoais nas evidências públicas.
6. Testar restauração independente do volume e do banco. Registrar revisão,
   horário, conjuntos, volumes, tempos, hashes e resultado agregado. Testar
   upload, download, exclusão, multipart, URLs externas e persistência com
   os produtos antes de programar o corte.

O utilitário [migrate.py](../../scripts/minio/migrate.py) implementa a
cópia e a conferência de S3 sem versionamento. Executá-lo com Python 3.10+
e boto3. Disponibilizar ao processo, via fonte protegida, as variáveis
`SOURCE_ENDPOINT`, `SOURCE_ACCESS_KEY` e `SOURCE_SECRET_KEY`, e as
equivalentes com prefixo `DESTINATION_`. As variáveis `SOURCE_REGION` e
`DESTINATION_REGION` são opcionais. O modo padrão só verifica. Passar
`--apply` para copiar chaves ausentes, `--manifest` com um novo arquivo em
diretório protegido e, para arquivamento, `--archive-bucket` para incluir o
nome do bucket original no prefixo das chaves.

O modo padrão exige igualdade entre os conjuntos e `--apply` somente
copia chaves ausentes. Os horários originais e os atribuídos pelo destino
ficam no manifesto restrito. Políticas IAM e identidade dos buckets são
definidas pelo provisionamento e pelo mapa de migração do operador.

### Repetir a cópia com reconciliação

Use credenciais somente leitura na origem. Congele as escritas nas duas
instâncias e drene os uploads multipart antes de gerar o plano. Reserve
um bucket privado de quarentena já existente no destino, separado dos
buckets migrados e inacessível às aplicações. A credencial do migrador
precisa ler e gravar na quarentena e alterar os objetos nos buckets de
destino. Os buckets envolvidos devem estar sem versionamento e Object Lock.

```bash
python3 scripts/minio/migrate.py --plan --quarantine-bucket "$QUARENTENA" \
  --manifest "$DIRETORIO_RESTRITO/plano.json"
```

Revise as chaves ausentes (`missing`), diferentes (`different`) e extras
(`extra`). O plano inclui SHA-256, tamanho, metadados e tags e registra
a chave de quarentena das cópias anteriores. Para o legado do Geral,
passe o mesmo `--archive-bucket apae-geral` nas duas etapas. Revise todos
os extras no bucket compartilhado antes de autorizar a execução.

```bash
python3 scripts/minio/migrate.py --reconcile "$DIRETORIO_RESTRITO/plano.json" \
  --quarantine-bucket "$QUARENTENA" --manifest "$DIRETORIO_RESTRITO/resultado.json"
```

A aplicação recalcula o plano antes de escrever. Para extras e divergentes,
copia e verifica o objeto anterior na quarentena antes de remover ou
substituir a chave no destino. Ao final, verifica o conjunto inteiro e
grava o manifesto de integridade. Use o plano para localizar na quarentena
a versão anterior e conserve as cópias até o aceite. Se a execução for
interrompida, mantenha o congelamento, preserve o plano anterior e gere e
revise um novo plano para as operações restantes.

## Janela da #169

1. Confirmar a revisão integrada à `main`, dependências #108/#114/#116/#167,
   aceites de destino e restauração, mapa por produto, horário, operadores,
   tempos máximos e critérios de abortar. Coordenar com a trava operacional
   de alternância/backup. Registrar configuração e saúde dos endpoints.
2. Interromper ingressos de escrita, APIs Compose, jobs e rotinas de
   integração; drenar multipart em andamento. Provar que cessaram as
   escritas no S3 e no PostgreSQL. Registrar ponto de captura e manifestos
   finais, incluindo o conjunto de chaves excluídas desde o ensaio.
3. Ativar o k3s pelo playbook `activate-cluster.yml` na janela. Aplicar
   bootstrap Ansible, sincronizar a raiz e a Application MinIO, confirmar
   que o Job PostSync completou, e validar usuário, PVC, PV, endpoint e
   política. Manter os backends de destino bloqueados para escritas até a
   conclusão da restauração, cópia final e reconciliação.
4. Transferir o conjunto congelado de objetos e restaurar o PostgreSQL
   coordenadamente. Para repetir a cópia, reconciliar o conjunto completo no
   destino pelo [plano de reconciliação](#repetir-a-cópia-com-reconciliação).
   Conservar o plano e o manifesto final junto às evidências do corte.
5. Conferir integridade e referências antes de promover tráfego. Configurar
   credenciais individuais/URLs. Validar fluxos reais por produto, com
   registro de objetos sintéticos de teste. Liberar escritas e observar
   erros e latência conforme a #169. Registrar horário e responsáveis.
6. Preservar containers, volumes e binds originais para reversão controlada
   até a desativação do legado (#170).

## Reversão

Antes de liberar escritas ao destino, abortar se houver referência ausente,
falha de restauração, incompatibilidade de políticas, falha de rotas ou
estouro de janela. Verificar que o legado continua no ponto congelado,
restaurar o tráfego apenas para o legado e verificar as aplicações.

Depois de liberar escritas, congelar os dois ambientes e obter novas cópias
consistentes antes de mudar rotas. Comparar manifestos do ponto de corte e
do congelamento de rollback. Reconciliar objetos **criados, alterados e
excluídos** com a chave inversa; conservar versões e tombstones quando
exigidos, validar e aplicar exclusões explícitas somente sobre cópia de
recuperação aprovada. Reconciliar PostgreSQL com o mesmo ponto S3, testando
compatibilidade de esquema e recuperando os registros do período. Restaurar
em origem recuperada, validar conteúdo e referências, e somente então
redirecionar consumidores. Se a reversão consistente não couber na janela,
manter o congelamento ou recuperar adiante no k3s com os responsáveis.

## Registro do corte

Pendente na #169. Anexar revisão Git e digests, horário e responsáveis,
evidência do backup, totais e divergências antes/depois, validações por
produto, decisão de liberar escritas e resultado do período de observação.

## Implantação e transferência na VPS

Em 03/12/2026, o playbook `activate-cluster.yml` concluiu com 109 tarefas OK
e zero falhas. As aplicações Compose e seu proxy foram parados. Os containers
PostgreSQL e MinIO de origem permaneceram ativos com os mesmos IDs, horários
de início e volumes. Não havia workloads em `apae-prod` no momento da
transferência. O PostgreSQL de origem permaneceu como referência de dados.

A Application `minio` concluiu a sincronização ArgoCD usando os manifests
locais da issue em uma operação manual sem prune. O `targetRevision` da
Application continua `main`. A sincronização normal pelo Git depende da
integração dos manifests que estão no workspace. O controller da #93 abriu
os quatro Sealed Secrets strict. O pod ficou Ready e o PVC de 10 GiB ficou
Bound a um PV de classe `local-path-retain`, com `/data` em
`1000:1000` e modo `0750`. O Service S3 é interno e a Console escuta
apenas no loopback do pod.

| Origem | Buckets | Objetos | Bytes | Destino |
| --- | ---: | ---: | ---: | --- |
| MinIO compartilhado Docker | 10 | 36 | 6.159.525 | Mesmos nomes de buckets e chaves |
| Bind legado de Geral | 3 | 9 | 4.233.084 | `legacy-apae-geral`, com bucket de origem no prefixo |
| Bind legado de Atendimento | 0 | 0 | 0 | Sem objetos a transferir |
| Bind legado de Gestão Escolar | 0 | 0 | 0 | Sem objetos a transferir |

Os binds legados foram consultados por S3 a partir de cópias temporárias.
As duas passagens na VPS verificaram 45 objetos e 10.392.609 bytes por
SHA-256, metadados e tags. Os manifestos com chaves e resultados ficaram
em diretório acessível somente a root na VPS,
`/var/lib/apae/minio-migration/`, em arquivos com prefixo
`20261203T203905Z-`. As origens foram preservadas.

No PostgreSQL do Docker, as consultas de leitura encontraram zero
referências preenchidas em `atendimento.anexo.object_name` e
`apae_geral.falta.documento_justificativa_id`. O metadado `owner` coincide
com o UUID do bucket nos 45 objetos. Entre os 36 objetos do compartilhado,
27 têm proprietário localizado nas tabelas de donos consultadas. Nenhum
dos nove do legado correspondeu a essas tabelas. Quatro objetos legados
têm o mesmo SHA-256 que objetos do compartilhado. A consolidação no
bucket da aplicação depende da revisão das referências restantes e da
adaptação do código de Geral.

O PostgreSQL do k3s foi consultado separadamente. Apenas o banco
`postgres`, sem as tabelas das aplicações, estava presente. O banco
`apae` continua no container Docker. Esta transferência S3 não altera
PostgreSQL nem redireciona consumidores.

No destino, as três identidades foram testadas com CRUD, acesso cruzado
negado, multipart concorrente de 10, 50 e 10 MiB, checksum e expiração de
URL pré-assinada via port-forward. Em três lotes de carga sintética na
release de setembro, o pico foi de 363,1 MiB sobre o limite de 512 MiB,
sem OOM ou reinício. Em seguida, o pod do MinIO foi recriado
e remontou o mesmo PV. Uma restauração S3 isolada na VPS recuperou os 45
objetos, cujas chaves, hashes, metadados e tags coincidiram com a captura.
O teste deixa pendente o backup externo e a recuperação coordenada com
PostgreSQL da #108.

Para atualizar à release corretiva de novembro, o MinIO foi pausado, o
diretório do PV foi copiado a frio e o digest novo foi sincronizado pelo
ArgoCD. O arquivo protegido `pre-upgrade-september.9bfxIhIQ.tar.gz` e
seu SHA-256 estão no diretório de evidências na VPS. Para reverter o
binário, usar a cópia fria em outro volume e validar o conjunto antes de
reapontar o serviço. O mantenedor desaconselha trocar para binário anterior
sobre o mesmo armazenamento já atualizado.

Na release de novembro, o Job IAM e as três credenciais voltaram a passar e
o novo pod permaneceu no mesmo PV, Ready e sem reinícios ou OOMs. O pico
medido nesse ciclo foi de 342,2 MiB. Uma segunda restauração isolada leu
45 objetos e reproduziu chaves, tamanho, SHA-256, metadados e tags da
captura de origem.

O namespace `apae-prod` foi criado conforme o bootstrap declarado,
depois de verificar que as Applications de produto estavam em
sincronização manual. Um probe com label de backend nesse namespace
alcançou o S3 interno. Probes com outro label em `apae-prod` ou com
label de backend em `apae-dev` tiveram a conexão negada. Os probes
foram removidos após os testes.

### Piloto da APAE Geral

Em 03/12/2026, o módulo real de documentos da APAE Geral foi compilado
a partir da revisão `0090d79c4444a20cd59fe3a69c34dc1270d53bd2` com uma
adaptação local. Com `MINIO_BUCKET=apae-geral`, o adapter Java usa
`<UUID do proprietário>/<nome vigente do documento>` como chave.
Mantém o identificador e o nome retornados pelo contrato do backend.
No startup, a aplicação verifica o bucket configurado. A infraestrutura
continua responsável por provisioná-lo.

O módulo executou na VPS em um contêiner Java efêmero, sem iniciar o
backend completo, usando a credencial restrita de Geral e o serviço S3
real do k3s por port-forward local. O ensaio comprovou upload, leitura
de uma chave sintética com o formato previsto para migração, listagem
filtrada, isolamento entre proprietários, URL pré-assinada, exclusão e
negação de acesso a outro bucket de produto. Os objetos sintéticos foram
removidos no encerramento.

A integração do patch no repositório de Geral, a reconciliação dos
documentos reais, o fluxo completo da API com PostgreSQL e o HTTPS
externo permanecem pendentes para a revisão e o corte.
