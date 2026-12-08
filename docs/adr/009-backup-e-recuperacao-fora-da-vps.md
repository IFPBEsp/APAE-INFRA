# ADR 009 — Backup e recuperação fora da VPS

## Status

- **Status** — Proposto
- **Data do registro** — 2026-11-17
- **Aprovação** — escolhas operacionais e responsáveis aguardam registro no [quadro de aprovações](../backup/05-aprovacoes-e-pendencias.md).
- **Evidência** — [henriquetomazzz aprovou a inclusão do estudo](https://github.com/IFPBEsp/APAE-INFRA/pull/139#pullrequestreview-5947263459) em 2026-11-17. A [#107](https://github.com/IFPBEsp/APAE-INFRA/issues/107) foi encerrada com a estratégia documentada. Implantação e validação são escopo da [#108](https://github.com/IFPBEsp/APAE-INFRA/issues/108).

## Contexto

A perda da VPS pode afetar ao mesmo tempo o host, o datastore do k3s, PostgreSQL, armazenamento de objetos e volumes locais. Git permite reconstruir configurações. A recuperação dos dados exige capturas consistentes e material de recuperação disponível fora da VPS.

## Alternativas consideradas

- Guardar cópias apenas na VPS ou depender de snapshots do provedor. A primeira opção compartilha o domínio de falha do host. Disponibilidade, consistência e exportação de snapshots ainda precisam de confirmação.
- Manter backups externos e cifrados. O estudo propõe restic em bucket privado Cloudflare R2 Standard, com Backblaze B2 avaliado como alternativa.
- Adicionar uma segunda cópia sob administração independente. O estudo compara B2 diário e GCP Coldline para retenção longa. A escolha está pendente.

## Decisão

Propor cópias consistentes dos componentes, com backup cifrado fora da VPS, manifesto de integridade e custódia independente das chaves de recuperação. Incluir a chave do controller de Sealed Secrets, conforme o [ADR 005](005-estrategia-gestao-secrets.md). Usar snapshots, se disponíveis e homologados, como complemento.

O plano prevê restaurar a plataforma em ambiente isolado, validar os dados e os fluxos dos produtos e medir a perda máxima de dados (RPO) e o tempo de recuperação (RTO). Os detalhes estão na [estratégia de backup](../backup/README.md).

## Motivação

Uma cópia em outro domínio protege contra a perda do host. Testar a restauração completa verifica se dados, chaves e procedimentos permitem retomar o serviço.

## Consequências

- Destino, cópia adicional, orçamento, localização, retenção, frequência, metas, custodiante e canais de alerta exigem aprovação e evidência registradas.
- A #108 deve implementar a automação, testar alertas e comprovar a recuperação isolada antes do aceite operacional.
