# Registro da issue #169

## Pré-corte em 3 de dezembro de 2026

| Item | Resultado observado |
| --- | --- |
| Cluster | Nó Ready em k3s `v1.36.5+k3s1`. PostgreSQL e MinIO com uma réplica pronta cada, e PVCs Bound. |
| PostgreSQL Compose | `apae-postgres` saudável. Bancos `postgres` (7.699.479 bytes) e `apae` (10.198.039 bytes). Zero transações preparadas e zero sessões adicionais no instante da consulta. |
| PostgreSQL k3s | Apenas o banco de manutenção `postgres`. Application aponta para a branch da #167. |
| MinIO | Container legado compartilhado ativo. No k3s, Application aponta para `main`, com sincronização anterior a partir de manifests locais. A #168 registra 45 objetos e 10.392.609 bytes verificados antes da captura final. |
| Workloads | Containers de produto e proxy Compose parados. Quatro Applications de produção em sync manual, nunca sincronizadas e sem pods em `apae-prod`. |
| GitOps | Raiz na revisão `de19e7a1c5b3ea8cda70b306a1c15d1a0d7d3ee3`. A mesma revisão da INFRA mantém os overlays de produção em `unpublished` e zero réplicas. |
| Backups operacionais | #108 aberta. O inventário de timers não encontrou a rotina de backup da nova topologia. A recuperação coordenada e externa ainda requer evidência. |

### Versões nas branches `main` dos produtos

| Produto | Commit observado | PR de publicação e promoção | Evidência de release |
| --- | --- | --- | --- |
| APAE Geral | `0c038160a2b008d49766fa288d05a9f161054ac0` | [APAE #1097](https://github.com/IFPBEsp/APAE/pull/1097) | Sem execução bem-sucedida comprovada para esse SHA. |
| APAE Atendimento | `08cac6cc9eb552836c4af9dcc3c5bddbf97a0a36` | [Atendimento #488](https://github.com/IFPBEsp/APAE-atendimento/pull/488) | Sem execução bem-sucedida comprovada para esse SHA. |
| APAE Gestão Escolar | `9c665bf6a2848d8f995ec89171d9d5c8eabb2434` | [Gestão Escolar #496](https://github.com/IFPBEsp/APAE-gestao-escolar/pull/496) | Sem execução bem-sucedida comprovada para esse SHA. |
| Site Comemorativo | `e371e9c03593f757d470219b58e37000138aa6e0` | [Site #72](https://github.com/IFPBEsp/apae-site-comemorativo/pull/72) | [Publicação terminou em startup_failure](https://github.com/IFPBEsp/apae-site-comemorativo/actions/runs/47187687412). |

Os quatro callers de publicação consultados em `main` referenciam o
workflow reutilizável da INFRA em `@dev`. Os quatro PRs de integração
tinham mudanças solicitadas, com SonarCloud falhando em Gestão e Site.
Nenhum registro candidato ou aprovado nem digest promovido para os
quatro commits foi encontrado na revisão da INFRA consultada.

### PRs da infraestrutura na coleta

| Dependência | Resultado observado |
| --- | --- |
| [PostgreSQL #199](https://github.com/IFPBEsp/APAE-INFRA/pull/199) | Conflito com `dev` e revisão requerida. |
| [MinIO #203](https://github.com/IFPBEsp/APAE-INFRA/pull/203) | Merge bloqueado pelo GitHub. |
| [Rotas #180](https://github.com/IFPBEsp/APAE-INFRA/pull/180) | Conflito com `dev` e mudanças solicitadas. |
| [Acesso interno #190](https://github.com/IFPBEsp/APAE-INFRA/pull/190) e [políticas HTTP #182](https://github.com/IFPBEsp/APAE-INFRA/pull/182) | PRs empilhados sobre a branch de rotas; mudanças solicitadas no #182. |
| [Contingência #181](https://github.com/IFPBEsp/APAE-INFRA/pull/181) | Revisão requerida. |
| [Recuperação #108](https://github.com/IFPBEsp/APAE-INFRA/issues/108), [alertas #116](https://github.com/IFPBEsp/APAE-INFRA/issues/116) e [sondas #164](https://github.com/IFPBEsp/APAE-INFRA/issues/164) | Issues abertas na coleta. |

## Registro da janela

| Campo | Valor |
| --- | --- |
| Janela, duração da indisponibilidade e prazo de rollback | A definir com os responsáveis. |
| Operador, responsáveis por dados e validadores | A designar. |
| SHA da INFRA, configuração, réplicas, PR de promoção, SHA e digests por produto | A registrar após as promoções. |
| Bloqueio dos escritores, captura coordenada e artefatos de backup | Pendente. |
| Resultado de restore, reconciliação de referências e migrations | Pendente. |
| Validação funcional e tráfego exclusivo no k3s | Pendente. |
| Reinicialização, recuperação e alertas | Pendente. |
| Observação, métricas e incidentes | Pendente. |
| Aceite da infraestrutura e dos quatro produtos | Pendente. |
| Pendências formalmente aceitas e responsáveis | Pendente. |

Manter evidências públicas agregadas. Guardar dumps, manifestos com chaves
de objetos e detalhes de configuração sensíveis no armazenamento restrito
de operação.
