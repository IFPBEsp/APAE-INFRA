# ADR 010 — Corte definitivo de Docker Compose para k3s

## Status

- **Status** — Proposto
- **Data do registro** — 2026-11-19
- **Aprovação** — aceite operacional pendente dos responsáveis de infraestrutura e dos produtos na [#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169).
- **Evidência** — a #169 registra o k3s como destino, as condições de execução e os critérios de aceite. A janela, a migração final e o período de observação continuam acompanhados naquela issue.

## Contexto

O Compose opera como ambiente legado durante a transição. Manter os dois ambientes atendendo tráfego ou aceitando escritas pode separar registros do PostgreSQL e documentos do MinIO em origens divergentes.

## Alternativas consideradas

- Manter a alternância Compose/k3s como operação rotineira. Prolonga a manutenção de duas topologias.
- Ativar os produtos com escritas simultâneas durante a transição. Exigiria uma estratégia de replicação e resolução de conflitos entre bancos e objetos.
- Executar janela de corte controlada com congelamento de escritas. Permite validar a consistência no destino antes de ativar os produtos.

## Decisão

Adotar o k3s como único ambiente operacional dos produtos após o aceite da #169. Durante a janela, interromper os escritores antigos, migrar PostgreSQL e MinIO em conjunto, verificar dados e referências e redirecionar os produtos e o tráfego ao k3s. Liberar escritas após validar integridade e condições de rollback.

Manter containers e volumes do Compose parados e preservados para recuperação controlada. A desativação definitiva do legado pertence à [#170](https://github.com/IFPBEsp/APAE-INFRA/issues/170), após o aceite e a observação.

## Motivação

O congelamento estabelece um ponto consistente entre registros e objetos. A validação integrada e a preservação temporária da origem reduzem o risco de perder dados na migração e permitem recuperar o serviço se o corte falhar.

## Consequências

- A janela exige os ensaios de PostgreSQL e MinIO das [#167](https://github.com/IFPBEsp/APAE-INFRA/issues/167) e [#168](https://github.com/IFPBEsp/APAE-INFRA/issues/168), recuperação comprovada na #108 e controles de entrada, capacidade e alertas previstos na #169.
- A indisponibilidade planejada e os critérios de abortar devem constar no plano da janela.
- Se a nova origem já tiver recebido escritas ou mudanças de schema, a reversão exige congelar os dois lados e reconciliar diferenças antes de reabrir o legado.
- Os procedimentos podem reaproveitar a [alternância operacional atual](../../ansible/docs/runtime-mode.md), preservando suas travas e verificações. A #169 registra a execução real e a decisão de aceite.
