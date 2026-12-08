# Evidências — Issue #117

Manutenção controlada e contingência da VPS.

Este documento registra o que foi entregue no repositório, as validações
estáticas executadas e o que permanece pendente de teste dinâmico. Ele não
declara prontidão para produção: a issue #117 só deve ser encerrada após a
execução controlada ou o aceite explícito dos revisores.

## Escopo entregue

- Política de manutenção, janelas, aprovação e pré-requisitos em
  [`docs/manutencao/README.md`](../../manutencao/README.md).
- Política de atualização do Ubuntu e opções para a evolução do 22.04 em
  [`docs/manutencao/01-ubuntu.md`](../../manutencao/01-ubuntu.md).
- Coordenação de k3s e ArgoCD em
  [`docs/manutencao/02-k3s-e-argocd.md`](../../manutencao/02-k3s-e-argocd.md).
- Atualizações de Gateway API, NGINX Gateway Fabric e cert-manager por GitOps
  em
  [`docs/manutencao/03-gitops-gateway-e-tls.md`](../../manutencao/03-gitops-gateway-e-tls.md).
- Tratamento distinto de falha parcial, reversão de configuração e restauração
  de dados em
  [`docs/manutencao/04-falhas-e-contingencia.md`](../../manutencao/04-falhas-e-contingencia.md).
- Drift e retorno ao Git em
  [`docs/manutencao/05-retorno-ao-git-e-drift.md`](../../manutencao/05-retorno-ao-git-e-drift.md).
- Rotação e revogação de credenciais em
  [`docs/manutencao/06-credenciais-em-incidentes.md`](../../manutencao/06-credenciais-em-incidentes.md).
- Checklist pós-manutenção e modelo de registro em
  [`docs/manutencao/07-checklist-e-registro.md`](../../manutencao/07-checklist-e-registro.md).
- Upgrade controlado do k3s em
  [`ansible/playbooks/k3s-upgrade.yml`](../../../ansible/playbooks/k3s-upgrade.yml)
  e runbook em
  [`ansible/docs/k3s-upgrade.md`](../../../ansible/docs/k3s-upgrade.md).

## Versões de referência verificadas

| Componente | Versão declarada | Verificação |
| --- | --- | --- |
| k3s | `v1.36.5+k3s1` | `ansible/inventories/production/group_vars/all.yml` |
| ArgoCD (chart) | `10.10.3` | `ansible/roles/argocd_bootstrap/defaults/main.yml` |
| ArgoCD (aplicação) | `v3.5.5` | `ansible/roles/argocd_bootstrap/defaults/main.yml` |
| Gateway API | `1.6.3` | `kubernetes/infra/gateway-api/standard-install.yaml` |
| NGINX Gateway Fabric | `2.8.1` no commit `ed383f6aaa256a3e0b75c89f6d6e9f75fbe5faa3` | `argocd/apps/infra/nginx-gateway-fabric.yaml` |
| cert-manager | `v1.21.3` | `argocd/apps/infra/cert-manager.yaml` |

## Validações executadas

Executadas em 2026-12-08, sem acesso à VPS e sem executar o upgrade em cluster.

| Validação | Resultado |
| --- | --- |
| `markdownlint-cli2` nos arquivos Markdown versionados | Sem ocorrências |
| `ansible/scripts/validate.sh all` — `yamllint` | OK |
| `ansible/scripts/validate.sh all` — `ansible-lint` | `Passed: 0 failure(s), 0 warning(s) in 70 files processed` |
| `ansible/scripts/validate.sh all` — `ansible-playbook --syntax-check` | Todos os playbooks do inventário passaram, incluindo `k3s-upgrade.yml` |
| Teste local isolado da inicialização do estado do upgrade | Passou após separar a geração do timestamp da definição do caminho temporário |
| Links relativos dos documentos novos e alterados | Sem links quebrados |
| Conferência das versões declaradas | Coincide com os arquivos versionados |

Observações:

- O ambiente de validação usou o Python 3.12 e as versões fixadas em
  `ansible/requirements.txt`, em diretório temporário.
- O `ansible-lint` consultou as collections locais e não acessou a VPS.
- A execução não substitui `--check`, teste em ambiente descartável ou
  validação em produção.

## Matriz dos critérios de aceite

| # | Critério | Estado | Evidência |
| --- | --- | --- | --- |
| 1 | Política, responsáveis, janela e reboot do Ubuntu | Atendido estaticamente | `01-ubuntu.md`, `07-checklist-e-registro.md` |
| 2 | Evolução do Ubuntu 22.04 planejada conforme o ciclo do estudo | Pendente de decisão | Opções e critérios em `01-ubuntu.md`; decisão cabe ao Tomaz |
| 3 | Upgrades de k3s e ArgoCD com versões fixadas, compatibilidade e verificações | Atendido estaticamente; dinâmico pendente | `02-k3s-e-argocd.md`, `k3s-upgrade.md`, playbook e guia da #91 |
| 4 | ArgoCD sem duplicar o mecanismo da #91 | Atendido | `02-k3s-e-argocd.md` referencia o guia existente |
| 5 | Gateway API, Gateway Fabric e cert-manager por GitOps | Atendido estaticamente | `03-gitops-gateway-e-tls.md` |
| 6 | Mudanças críticas exigem backup e recuperação validados na #108 | Dependência registrada | `README.md`, `04-falhas-e-contingencia.md`; execução pertence à #108 |
| 7 | Falha parcial, reversão e restauração de dados distintas | Atendido | `04-falhas-e-contingencia.md` |
| 8 | Acesso emergencial cobre Actions e caminho de rede | Atendido | `04-falhas-e-contingencia.md`, `k3s-access.md`, `ansible-apply.md` |
| 9 | Intervenções registram responsável, motivo, alterações e verificações | Atendido | `07-checklist-e-registro.md` |
| 10 | Mudanças permanentes retornam ao Git por PR | Atendido | `05-retorno-ao-git-e-drift.md` |
| 11 | Identificação de drift e reaplicação controlada do Ansible | Atendido | `05-retorno-ao-git-e-drift.md` |
| 12 | Rotação e revogação de credenciais em incidentes | Atendido | `06-credenciais-em-incidentes.md` |
| 13 | Verificações pós-manutenção de SSH, rede, cluster, ArgoCD, TLS e rotas | Atendido | `07-checklist-e-registro.md` |
| 14 | Guias atualizados e evidências de prontidão para produção | Parcial | Guias e links atualizados; prontidão depende dos testes dinâmicos |

## Testes dinâmicos pendentes

Nenhum item abaixo foi executado. A máquina disponível para esta entrega não
tem ambiente descartável, Docker ou VM, e não é seguro executar o upgrade na
produção sem janela e backup validados.

| Teste | Ambiente necessário | Evidência esperada |
| --- | --- | --- |
| Upgrade do k3s da versão atual para `v1.36.5+k3s1` | VPS/VM descartável com k3s single-node e snapshot | Log do playbook, versão final, nó `Ready`, `k3s-verify` e smoke test |
| Falha antes da substituição do binário | Ambiente descartável | Playbook falha sem alterar `/usr/local/bin/k3s` |
| Falha após a substituição com rollback desabilitado | Ambiente descartável | Binário preservado e mensagem de falha sem reinício em loop |
| Rollback de binário com `k3s_upgrade_binary_rollback=true` | Ambiente descartável | Binário anterior restaurado, serviço ativo e API acessível |
| Upgrade do ArgoCD pela role existente | Cluster descartável ou homologação | Aplicação saudável, senhas e Applications validadas |
| Atualização de Gateway API, NGF e cert-manager | Homologação ou cluster descartável | CRDs, Gateway, certificados e rotas validados |
| Atualização do Ubuntu e reboot | VPS descartável com console | SSH, k3s, ArgoCD e workloads após o reboot |
| Acesso emergencial sem Actions e sem SSH habitual | VPS descartável e console do provedor | Acesso restaurado e intervenção registrada |
| Rotação de chave SSH e senha do ArgoCD | Homologação | Credencial nova funciona e antiga é rejeitada |
| Detecção de drift e reaplicação controlada | Homologação | Drift identificado, revertido e registrado |
| Restauração de datastore e dados | Depende da #108 | Restauração validada e registrada |

## Limitações e riscos

- A decisão sobre Ubuntu 24.04, Ubuntu Pro/ESM ou reconstrução do host continua
  pendente e pertence ao Tomaz. O critério 2 não está concluído.
- O playbook do k3s foi validado por lint, `--syntax-check` e por um teste
  local isolado da inicialização do estado; não houve execução em cluster.
  Erros de comportamento, compatibilidade ou tempo de reinício só aparecem em
  ambiente controlado.
- O `rescue` restaura o binário apenas com autorização explícita. Se a versão
  nova já tiver migrado o datastore, a restauração do binário pode não ser
  suficiente; esse caso exige o procedimento de restauração da #108.
- A evidência de backup e restauração depende da #108. Este pacote apenas
  define o pré-requisito e o ponto de verificação.
- A prontidão para produção não pode ser afirmada com base apenas em validação
  estática.

## Próximos passos

1. Decidir a evolução do Ubuntu 22.04 e registrar a decisão.
2. Executar os testes dinâmicos em ambiente descartável ou homologação.
3. Anexar logs e resultados sanitizados a esta pasta ou à issue #117.
4. Revisar o PR #181 e manter a issue aberta até a evidência dinâmica ou o
   aceite explícito dos revisores.

## Referências

- [Issue #117](https://github.com/IFPBEsp/APAE-INFRA/issues/117)
- [PR #181](https://github.com/IFPBEsp/APAE-INFRA/pull/181)
- [Issue #91 — Bootstrap do ArgoCD via Ansible](https://github.com/IFPBEsp/APAE-INFRA/issues/91)
- [Issue #107 — Estratégia de backup](https://github.com/IFPBEsp/APAE-INFRA/issues/107)
- [Issue #108 — Implementar backups e validar recuperação](https://github.com/IFPBEsp/APAE-INFRA/issues/108)
- [Issue #110 — Aplicação protegida de Ansible](https://github.com/IFPBEsp/APAE-INFRA/issues/110)
