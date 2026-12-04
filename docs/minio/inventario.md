# Inventário de armazenamento de objetos

Consulta de leitura na VPS em 03/12/2026, no modo Compose. O K3s estava
inativo e desabilitado. A [PoC de 29/10](poc-minio-compartilhado.md)
registra a implantação e as verificações históricas.
Mais tarde, no mesmo dia, a VPS passou ao modo cluster e o inventário foi
revalidado pela API S3. O resultado constará no
[registro da implantação](migracao.md#implantação-e-transferência-na-vps).

| Container | Estado | Armazenamento em `/data` | Ocupação física |
| --- | --- | --- | ---: |
| `apae-minio-shared` | Ativo | Volume `apae-minio-shared_minio-shared-data` | 8.065.024 B |
| `apae-geral-minio` | Parado | Bind `/opt/apae/minio/geral/data` | 4.702.208 B |
| `apae-atendimento-minio` | Parado | Bind `/opt/apae/minio/atendimento/data` | 135.168 B |
| `apae-gestao-minio` | Parado | Bind `/opt/apae/minio/gestao/data` | 167.936 B |

O bind legado de Geral tem três diretórios de bucket e nove entradas
`xl.meta`. Os outros dois não têm diretórios de bucket visíveis. Essas
contagens de filesystem não substituem uma listagem S3. Inventariar por API
em instâncias descartáveis a partir de cópias consistentes dos binds.
Preservar os binds, os containers e o volume.

O compartilhado tinha UID/GID 100/101 no volume, nenhum usuário IAM listado
e a imagem `alpine/minio:RELEASE.2025-10-15T17-29-55Z` com digest
`sha256:cf23643a6cf9ce159c57643ceb88279e431262282428c9e0bf3a7ef1a97e84b4`.
A consulta S3 com listagem de versões encontrou dez buckets, todos sem
versionamento habilitado e sem marcadores de exclusão observados.

| Buckets | Objetos | Bytes lógicos |
| --- | ---: | ---: |
| Sete buckets UUID | 36 (distribuição 2, 2, 11, 14, 1, 1, 5) | 6.159.525 |
| `apae-geral` | 0 | 0 |
| `apae-atendimento` | 0 | 0 |
| `apae-gestao-escolar` | 0 | 0 |

## Consumidores observados

| Produto | Configuração efetiva observada | Implicação para o corte |
| --- | --- | --- |
| Geral | `MINIO_URL=http://minio-shared:9000`; URL pública HTTPS na porta 9003; usuário administrativo em `MINIO_ACCESS_KEY` | O código usa o proprietário como bucket e tenta criá-lo ao gravar. O novo contrato precisa usar `apae-geral` e preservar a identidade do proprietário na chave. |
| Atendimento | Perfil `test`; `MINIO_ENDPOINT=http://minio-shared:9000`; `BUCKET_NAME=apae-atendimento`; credenciais administrativas configuradas | Validar a imagem/perfil pretendidos e o cliente S3 de produção, incluindo o endpoint externo de assinatura quando usado. A tabela `atendimento.anexo` não tinha referências S3 preenchidas na consulta. |
| Gestão Escolar | `MINIO_URL=http://minio-shared:9000`; `MINIO_BUCKET=apae-gestao-escolar`; usuário administrativo em `MINIO_ACCESS_KEY` | Confirmar o fluxo real de documentos e os metadados/referências exigidos pela revisão promovida. |
| Site Comemorativo | Nenhuma variável MinIO, S3 ou Blob no container consultado | Nenhuma dependência efetiva do MinIO compartilhado foi identificada. O uso de outro armazenamento na revisão promovida precisa ser confirmado com o produto. |

Os três endpoints estão configurados para a instância compartilhada Docker.
O levantamento identifica a configuração e o estado dos serviços. Uma
validação por produto ainda precisa gerar operações reais e observá-las no
destino. O PostgreSQL ativo usa o volume `apae_postgres_data`. A coluna
`apae_geral.falta.documento_justificativa_id` é candidata à reconciliação e não tinha valores preenchidos no levantamento.
Classificar anexos e outros documentos sem linha própria com base no contrato
do produto, nas chaves e nos metadados. Separar campos de identificação civil
de referências a objetos.

## Lacunas que impedem o corte

- Classificar os 36 objetos dos buckets UUID e as entradas dos binds legados.
  O código de Geral explica o formato UUID, mas a atribuição de cada objeto
  depende da reconciliação de dados.
- Acordar a adaptação do produto Geral, incluindo leitura, listagem, assinatura
  e exclusão no novo bucket sem acesso global.
- Validar destino PostgreSQL e captura coordenada na #167/#108, exposição e
  controles de S3 na #114, observabilidade na #116 e a janela da #169.
