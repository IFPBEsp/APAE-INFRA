# Upgrade controlado do k3s — APAE Produção

## Objetivo e limites

O playbook `playbooks/k3s-upgrade.yml` implementa um fluxo explícito para atualizar
o binário do k3s em uma instalação existente. Ele é separado de
`playbooks/k3s.yml`: a execução normal de provisionamento não passa a atualizar
o k3s implicitamente.

O procedimento destina-se ao cluster single-node de produção. A reinicialização
do serviço interrompe temporariamente a API e pode interromper workloads. Não
há alta disponibilidade nem drenagem de outro nó.

**Este playbook não realiza backup nem comprova que um backup é recuperável.**
O operador deve validar previamente o procedimento de backup/restauração da
issue #108, incluindo os dados persistentes das aplicações que possam ser
afetadas. Enquanto a #108 não estiver implementada e homologada, não considerar
o ambiente pronto para um upgrade de produção.

O playbook não executa upgrades automaticamente na VPS, não agenda janelas e
não substitui a aprovação operacional prevista para mudanças em produção.

## Preparação

1. Consultar as notas de release e a documentação oficial de upgrade do k3s.
2. Confirmar a versão realmente instalada na VPS e a compatibilidade entre as
   versões de origem e destino.
3. Não saltar minor versions: atualizar para a versão mais recente apropriada
   da minor atual e, depois, avançar uma minor por vez.
4. Atualizar na branch de trabalho os valores `k3s_version` e `k3s_sha256`
   em `inventories/production/group_vars/all.yml`. O SHA-256 deve vir de uma
   fonte confiável e corresponder exatamente ao binário oficial.
5. Revisar mudanças de configuração, requisitos, compatibilidade e impacto nos
   workloads.
6. Confirmar um backup externo, recente e recuperável do datastore do k3s,
   token, configuração e dados persistentes das aplicações. O backup do
   datastore não substitui backup de PVCs, bancos ou arquivos de workloads.
7. Confirmar acesso SSH administrativo e acesso emergencial pelo console do
   provedor, com credenciais funcionais.
8. Aprovar e comunicar a janela de manutenção.

A versão desejada no inventário é declarativa; ela não prova qual versão está
instalada na VPS.

## Execução

A partir do diretório `ansible/`, em uma estação autorizada, após cumprir os
pré-requisitos e obter aprovação para a janela:

```bash
ansible-playbook playbooks/k3s-upgrade.yml \
  -e k3s_upgrade_confirmed=true \
  -e k3s_upgrade_backup_validated=true
```

As duas variáveis são confirmações manuais:

- `k3s_upgrade_confirmed=true`: o operador confirma a autorização e a janela.
- `k3s_upgrade_backup_validated=true`: o operador atesta que verificou um
  backup recuperável, incluindo os dados relevantes das aplicações.

A segunda variável **não executa teste, não verifica arquivos e não consulta
nenhum sistema de backup**. Não a definir como verdadeira sem evidência da
validação.

O playbook:

1. Exige as confirmações e valida a versão e o SHA-256 de destino.
2. Confirma que o k3s já está instalado e que o serviço está ativo.
3. Identifica a versão instalada e bloqueia downgrade, mudança de major,
   repetição da versão ou salto superior a uma minor version.
4. Verifica nó Ready, deployments essenciais e criptografia de Secrets antes
   da manutenção.
5. Baixa o binário em caminho temporário e valida seu SHA-256.
6. Confirma a versão declarada pelo binário baixado.
7. Preserva o binário anterior em
   `/usr/local/bin/k3s.pre-upgrade-<timestamp>` e valida sua cópia.
8. Substitui o binário, reinicia o serviço e aguarda a API local.
9. Confirma a versão instalada e executa os playbooks existentes de verificação
   do cluster e smoke test.

A execução é limitada a um host por vez. Não executar em paralelo com outras
intervenções no cluster.

## Falha parcial e recuperação

Se alguma etapa falhar após a substituição do binário:

- O binário anterior permanece preservado em
  `/usr/local/bin/k3s.pre-upgrade-<timestamp>`.
- O binário temporário é removido ao final do bloco.
- O playbook **não faz rollback automático** e não declara o cluster recuperado.
- Interromper novas mudanças, registrar a falha e avaliar o estado do serviço,
  datastore, workloads e dados persistentes.

Restaurar somente o binário anterior não é um procedimento suficiente de
rollback. Em rollback entre minor versions, o k3s requer a restauração do
datastore correspondente à versão anterior. A recuperação pode exigir também
a restauração separada dos dados persistentes das aplicações.

Seguir o procedimento documentado em
[`k3s-backup-restore.md`](./k3s-backup-restore.md), respeitando a compatibilidade
de versão e os passos destrutivos. Não substituir o datastore em produção sem
backup validado, plano de recuperação e autorização.

Se SSH ou a rede administrativa habitual ficarem indisponíveis, utilizar o
console de recuperação do provedor. Não improvisar alterações de firewall ou
SSH sem preservar um caminho de acesso administrativo.

## Verificações e evidências

Após a manutenção, registrar:

- Data e horário de início e fim, operador e aprovação.
- Versões anterior e destino e SHA-256 do binário.
- Identificação/localização protegida do backup validado e evidência do teste
  de restauração correspondente.
- Resultado do playbook e dos testes pós-upgrade.
- Estado do serviço k3s, nó, deployments essenciais, criptografia de Secrets,
  smoke test e workloads relevantes.
- Incidentes, ações corretivas e eventual recuperação executada.

A validação automatizada cobre API local, versão, nó Ready, deployments
essenciais, criptografia de Secrets e smoke test temporário. Verificações de
SSH, firewall externo, Gateway API, TLS, rotas e aplicações devem ser
complementadas conforme a janela e os componentes instalados.

## Limitações

- O playbook não valida a existência ou recuperabilidade de backups.
- Não executa restauração do datastore nem dos dados das aplicações.
- Não executa rollback automático de binário.
- Não atualiza ArgoCD: a atualização continua sob o mecanismo existente da
  role `argocd_bootstrap` e da issue #91.
- Gateway API, NGINX Gateway Fabric e cert-manager continuam sendo atualizados
  via GitOps, conforme as issues correspondentes.
- A atualização do Ubuntu, reboot do host, rotação/revogação de credenciais e
  teste do acesso emergencial precisam de procedimentos operacionais próprios
  dentro do escopo da issue #117.
- A implementação do playbook não equivale a evidência de um upgrade testado
  em ambiente real.

## Referências

- [K3s — Manual Upgrades](https://docs.k3s.io/upgrades/manual)
- [K3s — Upgrade overview](https://docs.k3s.io/upgrades)
- [K3s — Rolling Back](https://docs.k3s.io/upgrades/roll-back)
- [K3s — Backup and Restore](https://docs.k3s.io/datastore/backup-restore)
- [Ansible — get_url](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/get_url_module.html)
- [Issue #108 — Implementar backups e validar recuperação](https://github.com/IFPBEsp/APAE-INFRA/issues/108)
- [Issue #91 — Bootstrap do ArgoCD via Ansible](https://github.com/IFPBEsp/APAE-INFRA/issues/91)
