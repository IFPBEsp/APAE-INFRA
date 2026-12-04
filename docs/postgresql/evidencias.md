# Evidências do PostgreSQL no k3s

Validação realizada em 2 de dezembro de 2026 na VPS APAE, no k3s `v1.36.5+k3s1`.

| Verificação | Resultado |
| --- | --- |
| Admissão e workload | Dry-run no servidor aceito. StatefulSet `postgresql` com 1/1 réplica disponível em `apae-data`, PostgreSQL 16.16, UID/GID 999 e `PGDATA` 0700. |
| Armazenamento | PVC de 5 GiB em estado `Bound`. PV local com `Retain`, afinidade com o nó e arquivos em `/var/lib/rancher/k3s/storage`. O ensaio usou outro PV. |
| Rede | O Service ClusterIP e o IP do Pod recusaram conexões de um Pod de teste em `apae-dev`. Endpoint pronto e conexão TCP do próprio nó confirmados. A VPS não escutava na porta 5432. |
| Duração e recursos | Sondas de startup, readiness e liveness ativas. Logs registraram encerramento do banco e inicialização limpa. A amostra ociosa do destino foi de 16m e 12 MiB. |
| Backup e restauração | Checksums dos três artefatos conferidos. Objetos globais, banco `apae` e banco de manutenção restaurados em `apae-data-rehearsal`. Os verificadores de senhas legadas foram omitidos para evitar reaproveitamento de credenciais. |
| Integridade | DDL, owners, ACLs, extensões, roles legadas, contagens, conteúdo das 38 tabelas e valores das sequências conferidos antes dos grants. A comparação desconsiderou cabeçalhos de versão e a representação equivalente de casts em três constraints. |
| Contratos SQL | Geral leu pacientes e atualizou um usuário. Atendimento leu profissionais do Geral e inseriu um tipo de arquivo. Gestão Escolar leu professores e atualizou um endereço do Geral. Site Comemorativo leu e inseriu uma publicação. O migrador assumiu o owner e criou uma tabela de teste. Todas as escritas dos testes sofreram rollback. |
| Privilégios | Asserções SQL confirmaram restrições de DDL, escrita no histórico e acesso entre schemas. Foram exercitadas roles de grupo via `SET ROLE` no ensaio. |
| Recriação do Pod | Pods recriados no destino principal e no ensaio. Nos dois casos, preservados o PV e a identidade PostgreSQL. |
| Reinício controlado | O serviço k3s reiniciou, o nó voltou a `Ready` e os dados restaurados foram consultados novamente. |
| Origem | Container `apae-postgres` continuou `running/healthy` com o volume de origem. |

Os testes funcionais foram executados via SQL. Os deploys reais e seus Jobs de migration terão validação com credenciais de aplicação durante a [#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169). Nesse momento será registrado o corte definitivo. Os arquivos temporários do ensaio foram removidos e o StatefulSet de ensaio ficou com zero réplicas e o PVC retido. A estratégia de backups recuperáveis fora da VPS é acompanhada pela [#108](https://github.com/IFPBEsp/APAE-INFRA/issues/108).
