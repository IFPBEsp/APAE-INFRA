# Manutenção controlada e contingência da VPS

Esta área reúne a política e os runbooks de manutenção da VPS de produção do
APAE-INFRA. Ela complementa os procedimentos já existentes de Ansible,
ArgoCD, backup e recuperação, sem duplicar a implementação de cada ferramenta.

**Issue de origem:** [#117](https://github.com/IFPBEsp/APAE-INFRA/issues/117).

## Escopo

Abrange:

- atualizações do Ubuntu e tratamento de reboot;
- evolução do Ubuntu 22.04 para uma versão suportada ou cobertura estendida;
- coordenação de upgrades do k3s e do ArgoCD;
- atualizações de Gateway API, NGINX Gateway Fabric e cert-manager via GitOps;
- pré-requisitos de backup e recuperação para mudanças críticas;
- falha parcial, reversão de configuração e restauração de dados;
- acesso emergencial quando o GitHub Actions ou o caminho de rede habitual
  estiverem indisponíveis;
- registro de intervenções, retorno ao Git e tratamento de drift;
- rotação e revogação de credenciais em incidentes;
- checklist pós-manutenção e evidências.

Backups e restauração completa permanecem nas
[issues #107](https://github.com/IFPBEsp/APAE-INFRA/issues/107) e
[#108](https://github.com/IFPBEsp/APAE-INFRA/issues/108). Esta área usa esses
procedimentos como pré-requisitos para mudanças críticas.

## Princípios

1. **Git é a fonte da verdade.** Mudanças permanentes passam por Pull Request e
   são reconciliadas pela ferramenta responsável.
2. **Mudanças críticas exigem janela e backup.** Sem backup recuperável e
   caminho de recuperação, a mudança não começa.
3. **Intervenção é registrada.** Responsável, motivo, alterações, verificações
   e evidências ficam documentados.
4. **Emergência é temporária.** O *break-glass* restaura o serviço primeiro;
   depois, a mudança volta ao Git.
5. **Cada ferramenta mantém sua responsabilidade.** Ansible configura o host e
   o k3s; ArgoCD reconcilia os workloads; Terraform gerencia recursos externos
   quando houver integração suportada.
6. **Não duplicar runbooks.** Os procedimentos específicos apontam para os
   guias existentes de backup, ArgoCD, Gateway/TLS e Ansible.

## Responsáveis

| Responsabilidade | Responsável |
| --- | --- |
| Decisões de arquitetura, incluindo a evolução do Ubuntu 22.04 | Tomaz, com registro na issue ou ADR |
| Aprovação de mudanças em produção | Revisores do Environment `production` no GitHub |
| Execução e acompanhamento da janela | Time de infraestrutura |
| Registro da intervenção e evidências | Operador que executou a mudança |
| Configuração do host, k3s e bootstrap do ArgoCD | Ansible |
| Workloads e componentes Kubernetes | ArgoCD |
| Recursos externos ao cluster | Terraform, quando houver integração suportada |

O nome do responsável por decisões de arquitetura deve ser confirmado no
registro da issue. A aprovação de produção usa os revisores configurados no
Environment, não uma lista informal no documento.

## Janelas e aprovação

Proposta inicial, sujeita a aprovação do time:

- **Janela de rotina:** primeira terça-feira do mês, das 20h às 23h
  (`America/Recife`).
- **Agendamento:** abrir a issue ou o PR com pelo menos cinco dias úteis de
  antecedência.
- **Mudança crítica fora da janela:** exigir justificativa, aprovação de um
  revisor de produção e registro como emergência.
- **Atualização de segurança crítica:** priorizar a correção; não esperar a
  janela mensal quando houver risco concreto e houver caminho de recuperação.
- **Congelamento:** não iniciar manutenção durante outra intervenção, deploy,
  sincronização ou incidente em andamento.

A janela só começa quando todos os pré-requisitos abaixo estiverem atendidos.

## Pré-requisitos para mudanças críticas

- [ ] Issue ou PR com motivo, escopo, versões e janela.
- [ ] Aprovação de produção registrada.
- [ ] Backup recente, íntegro e recuperável, com identificador registrado.
- [ ] Evidência de teste de restauração compatível com o conjunto.
- [ ] Acesso SSH administrativo e console do provedor testados.
- [ ] Compatibilidade entre os componentes revisada.
- [ ] Plano de falha, rollback e restauração distinto do plano de sucesso.
- [ ] Registro da intervenção iniciado.
- [ ] Checklist pós-manutenção disponível para preenchimento.

## Documentos

1. [Atualizações do Ubuntu e evolução do 22.04](01-ubuntu.md)
2. [Manutenção coordenada do k3s e do ArgoCD](02-k3s-e-argocd.md)
3. [Atualizações de Gateway API, NGINX Gateway Fabric e cert-manager](03-gitops-gateway-e-tls.md)
4. [Falha parcial, reversão de configuração e restauração de dados](04-falhas-e-contingencia.md)
5. [Retorno ao Git, drift e reaplicação controlada](05-retorno-ao-git-e-drift.md)
6. [Rotação e revogação de credenciais em incidentes](06-credenciais-em-incidentes.md)
7. [Checklist pós-manutenção e registro de intervenção](07-checklist-e-registro.md)

## Runbooks relacionados

- [Upgrade controlado do k3s](../../ansible/docs/k3s-upgrade.md)
- [Bootstrap, atualização e recuperação do ArgoCD](../../ansible/docs/argocd-bootstrap-recovery.md)
- [Backup e recuperação do k3s, PostgreSQL e MinIO](../../ansible/docs/backup-recovery.md)
- [Acesso administrativo ao k3s](../../ansible/docs/k3s-access.md)
- [Aplicação protegida do Ansible](../../docs/workflows/ansible-apply.md)
- [Estratégia de backup e recuperação](../../docs/backup/README.md)
- [NGINX Gateway Fabric](../../docs/argocd/nginx-gateway-fabric.md)
- [TLS no Gateway](../../docs/argocd/tls-gateway.md)
- [Rotas dos produtos](../../docs/argocd/rotas-produtos.md)

## Limites desta entrega

Estes documentos definem política, procedimentos e critérios de verificação.
Eles não substituem a execução controlada em ambiente descartável, o teste de
restauração da #108 nem a aprovação do time.

As evidências desta entrega estão em
[`docs/evidencias/issue-117/README.md`](../evidencias/issue-117/README.md).
