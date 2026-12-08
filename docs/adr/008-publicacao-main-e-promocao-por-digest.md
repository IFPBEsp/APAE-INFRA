# ADR 008 — Publicação pela main e promoção por digest

## Status

- **Status** — Aceito
- **Data do registro** — 2026-12-02
- **Aprovação** — [henriquetomazzz](https://github.com/IFPBEsp/APAE-INFRA/pull/133#pullrequestreview-6150918798), revisão do PR #133 em 2026-12-02.
- **Implantação** — o PR #133 integrou a automação de infraestrutura à `dev`. A [#106](https://github.com/IFPBEsp/APAE-INFRA/issues/106) registra a entrega. A ativação nos produtos, a homologação, a promoção e o rollback com imagens reais exigem evidência operacional específica.

## Contexto

Os quatro produtos publicavam imagens a partir de branches diferentes. Homologação e produção precisam usar os mesmos binários. Para produtos com frontend e backend, a combinação aprovada também precisa ser preservada.

## Alternativas consideradas

- Publicar por branch ou reconstruir em produção. Um novo build pode gerar um artefato diferente do homologado.
- Promover por tag. Uma tag pode mudar de alvo e não comprova a origem de uma imagem.
- Construir pela `main`, verificar proveniência e promover os digests registrados. O fluxo preserva os artefatos homologados e permite reconstruir o histórico de uma release.

## Decisão

Publicar no GHCR imagens validadas e construídas a partir da `main` de cada produto. Antes de abrir o PR de homologação, verificar a proveniência, o workflow, o repositório, o commit e o digest. Versionar o candidato no APAE-INFRA com os digests da release, incluindo frontend e backend da mesma execução quando aplicável.

Promover por solicitação explícita e PR revisado, com a mesma combinação aprovada em homologação. O overlay `dev` representa o ambiente de homologação. Os manifests de implantação seguem a `main` da infraestrutura e a sincronização no ArgoCD é manual. O rollback reaplica uma combinação aprovada anteriormente.

## Motivação

O digest identifica o conteúdo publicado. Vincular origem, validação e aprovação ao registro versionado torna rastreáveis tanto a promoção quanto a reversão.

## Consequências

- Frontends devem funcionar com a mesma imagem nos dois ambientes, usando configuração compatível com essa restrição.
- Cada release precisa de evidência de aprovação de homologação. Publicação comum só atualiza o candidato para homologação.
- Ordem de ativação, permissões, aprovação de release e rollback estão nos guias de [publicação](../workflows/publicacao-main-produtos.md) e [releases GitOps](../workflows/releases-gitops.md).
