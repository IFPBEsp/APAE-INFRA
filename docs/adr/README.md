# Registros de decisões arquiteturais (ADRs)

[Voltar à documentação](../README.md) · [Guia de boas práticas](../boas-praticas/12-decisoes-arquiteturais.md) · [Template](template.md)

| ADR | Status |
| --- | --- |
| [001 — Remoção de HEALTHCHECK das imagens Distroless](001-remocao-healthchecks.md) | Aceito |
| [002 — Estratégia GitOps para Terraform e ArgoCD](002-estrategia-gitops-terraform.md) | Proposto |
| [003 — NGINX Gateway Fabric e Gateway API](003-nginx-gateway-fabric-e-gateway-api.md) | Aceito |
| [004 — Adoção de Ansible com GitHub Actions](004-adocao-ansible-github-actions.md) | Aceito |
| [005 — Estratégia de gestão de Secrets no cluster](005-estrategia-gestao-secrets.md) | Aceito |
| [006 — Ferramenta de SCA e política de exceções](006-escolha-ferramenta-sca-e-politica-excecoes.md) | Aceito |
| [007 — Hospedagem da observabilidade no servidor do IDE.IA](007-observabilidade-no-servidor-ideia.md) | Aceito |
| [008 — Publicação pela main e promoção por digest](008-publicacao-main-e-promocao-por-digest.md) | Aceito |
| [009 — Backup e recuperação fora da VPS](009-backup-e-recuperacao-fora-da-vps.md) | Proposto |
| [010 — Corte definitivo de Docker Compose para k3s](010-corte-definitivo-para-k3s.md) | Proposto |

## Decisões acompanhadas nas sprints

| Issue | Registro e execução |
| --- | --- |
| [#93](https://github.com/IFPBEsp/APAE-INFRA/issues/93) | ADR 005 registra a escolha de Sealed Secrets. A #93 documenta a implantação inicial. |
| [#106](https://github.com/IFPBEsp/APAE-INFRA/issues/106) | ADR 008 registra origem na main e promoção por digest. A validação ponta a ponta exige evidência nos produtos. |
| [#107](https://github.com/IFPBEsp/APAE-INFRA/issues/107) | ADR 009 aponta as escolhas operacionais pendentes. A #108 acompanha automação e restauração. |
| [#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169) | ADR 010 registra a topologia de destino, a estratégia de transição e seu aceite pendente. A #169 acompanha o corte. |
| [#191](https://github.com/IFPBEsp/APAE-INFRA/issues/191) | ADR 007 registra a localização da stack. A #191 acompanha a atualização dos documentos e a #116, a implantação. |
