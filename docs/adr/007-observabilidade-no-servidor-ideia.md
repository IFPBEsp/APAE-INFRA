# ADR 007 — Hospedagem da observabilidade no servidor do IDE.IA

## Status

- **Status** — Aceito
- **Data do registro** — 2026-12-02
- **Aprovação** — decisão registrada por [henriquetomazzz na #191](https://github.com/IFPBEsp/APAE-INFRA/issues/191).
- **Implantação** — acompanhada na [#116](https://github.com/IFPBEsp/APAE-INFRA/issues/116). A atualização do fluxo, diagramas e guias operacionais fica na #191.

## Contexto

A proposta inicial hospedava a stack de observabilidade no mesmo k3s que atende os produtos. Com aplicações, serviços de dados, Gateway e componentes de plataforma disputando CPU e memória, a VPS não tem capacidade suficiente para a stack completa. O [orçamento de capacidade](../capacidade/01-orcamento-e-capacidade-vps.md) e o [relatório da #162](../capacidade/02-relatorio-cenarios-e-recomendacoes.md) registram as limitações.

## Alternativas consideradas

| Alternativa | Avaliação |
| --- | --- |
| Stack completa na VPS | Descartada por competir por recursos com a plataforma e compartilhar seu domínio de falha. |
| Dividir serviços da stack entre VPS e IDE.IA | Manter armazenamento ou serviços centrais na VPS consumiria parte da margem que motivou a mudança e adicionaria dependências entre os dois hosts. |
| Stack completa no servidor do IDE.IA | Escolhida. Mantém apenas coleta leve na VPS e permite observar falhas dessa VPS a partir de outro host. |

## Decisão

Hospedar **Prometheus, Loki, Grafana e o processamento e envio de alertas** no servidor do IDE.IA. A VPS e o k3s executam apenas agentes leves de coleta e exportadores necessários ao host, cluster, Gateway e aplicações. Os agentes iniciam conexões de saída para enviar métricas e logs aos endpoints de ingestão do IDE.IA, com autenticação e transporte cifrado.

A raiz ArgoCD da VPS e seus AppProjects gerenciam apenas os recursos de coleta que pertençam ao cluster local. A gestão da stack central pertence ao ambiente do IDE.IA. A #191 detalhará ownership, namespaces e fluxo de dados. A #116 definirá e validará os controles de ingestão, permissões e alertas.

## Motivação

Reservar capacidade na VPS para aplicações, bancos de dados e componentes de plataforma. Separar a coleta do armazenamento e da avaliação de alertas permite que a observabilidade central continue disponível durante uma falha da VPS.

## Consequências

- A visibilidade depende do enlace e do servidor do IDE.IA. Interrupções de ingestão podem gerar lacunas nas séries e logs. Validar reconexão e os limites de eventual buffer dos coletores.
- A indisponibilidade da própria stack central exige um sinal de saúde independente. Definir responsáveis e testar a entrega desse alerta na #116.
- O envio de telemetria entre hosts exige autenticação, TLS, controle de acesso e minimização de dados sensíveis. Dimensionar retenção e armazenamento no IDE.IA.
