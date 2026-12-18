# Upgrade controlado do k3s — APAE Produção

## Objetivo e escopo

O playbook `playbooks/k3s-upgrade.yml` atualiza o binário do k3s em uma
instalação existente. Ele é separado de `playbooks/k3s.yml`: o provisionamento
normal não passa a atualizar o k3s implicitamente.

O procedimento é destinado ao cluster single-node de produção. A reinicialização
do serviço interrompe temporariamente a API e pode interromper workloads. Não há
alta disponibilidade nem drenagem de outro nó.

O playbook **não realiza backup** e **não comprova que um backup é recuperável**.
O operador deve validar previamente o procedimento da
[issue #108](https://github.com/IFPBEsp/APAE-INFRA/issues/108), incluindo o
datastore do k3s e os dados persistentes das aplicações que possam ser afetados.

## Decisão operacional: execução manual

A atualização do k3s é executada manualmente, fora da allowlist do workflow
`ansible-apply`. O motivo está documentado em
[`docs/workflows/ansible-apply.md`](../../docs/workflows/ansible-apply.md):
o playbook reinicia o cluster single-node e exige janela, backup e
acompanhamento. O workflow protegido continua responsável pelos perfis de
rotina, como `check`, `prepare`, `hardening`, `k3s-verify` e `argocd`.

Não adicione `k3s-upgrade.yml` à allowlist sem revisar o desenho da janela, as
confirmações e o tratamento de falha. A execução manual deve ser registrada
conforme o
[registro de intervenção](../../docs/manutencao/07-checklist-e-registro.md).

## Versões e fonte da verdade

As variáveis `k3s_version` e `k3s_sha256` ficam em
`ansible/inventories/production/group_vars/all.yml`. Altere-as por Pull
Request, junto com este runbook quando necessário.

Não use `-e k3s_version=...` ou `-e k3s_sha256=...` para divergir do Git. O
próximo `k3s.yml` e o `k3s-verify.yml` usam os valores do inventário; uma
execução manual com versão diferente deixa o repositório e o host em estados
distintos.

O SHA-256 deve vir de fonte confiável e corresponder exatamente ao binário
oficial da release escolhida.

## Pré-requisitos

### Janela e aprovação

1. Abrir ou atualizar a issue/PR da manutenção com motivo, escopo e horário.
2. Obter aprovação de um revisor autorizado do Environment `production`.
3. Comunicar início e fim da janela ao time de infraestrutura.
4. Confirmar que não há outra intervenção, deploy ou sincronização em curso.

### Backup e recuperação

1. Confirmar um conjunto de backup recente e íntegro do datastore do k3s,
   token, configuração e dados persistentes relevantes.
2. Registrar o identificador do snapshot ou da execução de backup em
   `k3s_upgrade_backup_ref`.
3. Confirmar que o procedimento de restauração da
   [issue #108](../../ansible/docs/backup-recovery.md) está disponível e que
   existe evidência de teste de restauração compatível com o conjunto.
4. Confirmar acesso ao console do provedor antes de iniciar.

O backup do datastore não substitui backup de PVCs, bancos, arquivos ou
objetos externos. A restauração de dados é um procedimento separado.

### Compatibilidade

1. Consultar as notas de release e o guia oficial de upgrade do k3s.
2. Confirmar a versão instalada na VPS; a versão no Git é declarativa.
3. Não saltar minor versions: atualize para a versão apropriada da minor atual
   e, depois, avance uma minor por vez.
4. Verificar a compatibilidade com ArgoCD, Gateway API, NGINX Gateway Fabric e
   cert-manager conforme
   [`docs/manutencao/02-k3s-e-argocd.md`](../../docs/manutencao/02-k3s-e-argocd.md).
5. Revisar mudanças de configuração, requisitos, depreciações e impacto nos
   workloads.

### Acesso e modo de execução

1. Confirmar acesso SSH administrativo e acesso emergencial pelo console do
   provedor.
2. Confirmar que o modo cluster está ativo.
3. Confirmar que a trava `/run/lock/apae-runtime-mode` não existe.
4. Confirmar que o serviço `k3s` está ativo e o nó está `Ready`.

O playbook lê `/var/lib/apae/runtime-mode` quando o arquivo existe e bloqueia a
execução se o modo registrado não for `cluster`. Ele também bloqueia a execução
quando a trava da alternância está presente.

## Parâmetros da execução

| Variável | Obrigatória | Conteúdo |
| --- | --- | --- |
| `k3s_upgrade_confirmed` | Sim | `true` somente após autorizar a janela. |
| `k3s_upgrade_backup_validated` | Sim | `true` somente após verificar um backup recuperável. |
| `k3s_upgrade_change_ref` | Sim | Issue, PR ou registro da intervenção. |
| `k3s_upgrade_backup_ref` | Sim | Snapshot, execução de backup ou recibo verificável. |
| `k3s_upgrade_binary_rollback` | Não | `false` por padrão. Use `true` apenas dentro da mesma minor version e quando o rollback de binário for seguro. |

`k3s_upgrade_binary_rollback=true` é recusado quando a versão de destino muda a
minor version. Nesse cenário, uma falha após a substituição encaminha para a
restauração do snapshot anterior do datastore, não para o rollback do binário.

As confirmações são declarações feitas por pessoas. `k3s_upgrade_backup_validated=true`
não executa teste, não consulta o Restic e não verifica arquivos. Não use esse
valor sem evidência.

## Execução

A partir do diretório `ansible/`, em uma estação autorizada:

```bash
ansible-playbook -i inventories/production/hosts.yml \
  -e k3s_upgrade_confirmed=true \
  -e k3s_upgrade_backup_validated=true \
  -e k3s_upgrade_change_ref='#117' \
  -e k3s_upgrade_backup_ref='<snapshot ou execução>' \
  playbooks/k3s-upgrade.yml
```

A execução é limitada a um host por vez. Não execute em paralelo com outra
intervenção no cluster.

## O que o playbook faz

1. Exige as confirmações, as referências de mudança e de backup e valida a
   versão e o SHA-256 de destino.
2. Adquire a trava exclusiva `/run/lock/apae-runtime-mode` e a mantém até o fim
   das verificações posteriores e do smoke test.
3. Verifica o modo de execução, a existência do binário e do serviço e a saúde
   inicial do cluster.
4. Identifica a versão instalada e bloqueia downgrade, mudança de major,
   repetição da versão ou salto superior a uma minor version.
5. Recusa `k3s_upgrade_binary_rollback=true` quando a versão de destino muda a
   minor version.
6. Baixa o binário em caminho temporário e valida seu SHA-256.
7. Confirma a versão declarada pelo binário baixado.
8. Preserva o binário anterior em
   `/usr/local/bin/k3s.pre-upgrade-<timestamp>` e valida a cópia.
9. Substitui o binário, reinicia o serviço, aguarda a API local e confirma a
   versão instalada.
10. Valida nó `Ready`, deployments essenciais, criptografia de Secrets e smoke
    test ainda sob a trava e dentro do bloco protegido.
11. Libera a trava no `always`, mesmo em falha.

O smoke test cria recursos temporários no namespace de teste e os remove ao
final. Ele não substitui as verificações de SSH, rede externa, ArgoCD, TLS e
rotas.

## Verificações posteriores

Além do que o playbook executa, conclua o
[checklist pós-manutenção](../../docs/manutencao/07-checklist-e-registro.md),
com pelo menos:

- acesso SSH e elevação de privilégios;
- conectividade externa, DNS, portas e firewall;
- versão do k3s, nó, pods e eventos;
- Applications do ArgoCD sincronizadas e saudáveis;
- certificados, HTTPS e redirecionamento;
- rotas dos produtos e do MinIO;
- timer e último snapshot de backup;
- registro da intervenção e evidências.

## Falha parcial e recuperação

### Falha antes da substituição do binário

O playbook interrompe sem alterar `/usr/local/bin/k3s`. Verifique a causa,
corrija o pré-requisito e repita. Não reinicie o serviço em loop.

### Falha após a substituição do binário

O binário anterior permanece em
`/usr/local/bin/k3s.pre-upgrade-<timestamp>`. Por padrão, o playbook **não
restaura automaticamente** o binário e falha com a indicação do caminho
preservado.

Falhas no reinício, na abertura da API, na versão final, no nó `Ready`, nos
deployments essenciais, na criptografia de Secrets ou no smoke test são tratadas
como falha pós-substituição e passam pelo `rescue`. A mensagem final informa o
caminho do binário preservado e o procedimento de recuperação.

Antes de decidir, avalie:

- o k3s chegou a iniciar com a versão nova?
- o datastore foi migrado?
- a falha é de configuração, de compatibilidade ou de dados?
- existe backup recuperável anterior à mudança?

Se o datastore foi migrado, restaurar apenas o binário pode não ser suficiente.
Siga o procedimento de
[backup e restauração do k3s](../../ansible/docs/k3s-backup-restore.md) e a
[estratégia de recuperação](../../docs/backup/03-operacao-e-recuperacao.md).

### Mudança de minor version

Quando a versão de destino muda a minor version, o playbook bloqueia o rollback
apenas do binário. A versão nova pode migrar o datastore já na primeira
inicialização; restaurar o binário anterior sozinho pode deixá-lo incompatível.

Nesse cenário, o `rescue` não restaura o binário. Ele preserva a cópia em
`/usr/local/bin/k3s.pre-upgrade-<timestamp>` e orienta a restaurar o snapshot
anterior do datastore conforme
[backup e restauração do k3s](../../ansible/docs/k3s-backup-restore.md) e
[backup e recuperação](backup-recovery.md).

### Rollback de binário autorizado

Use `k3s_upgrade_binary_rollback=true` somente dentro da mesma minor version e
quando o rollback de binário for seguro, por exemplo quando a falha ocorreu
antes de a versão nova iniciar ou migrar o datastore, ou quando a
compatibilidade do datastore foi confirmada.

Com essa opção, o `rescue` restaura o binário anterior, reinicia o serviço,
aguarda a API local e falha informando que o binário foi restaurado. Ele **não**
restaura dados. Em mudança de minor version, a opção é recusada antes do
download e o cenário segue para a restauração do snapshot anterior.

### Restauração de dados

A restauração de dados é tratada separadamente, conforme a
[issue #108](../../ansible/docs/backup-recovery.md) e o documento de
[falhas e contingência](../../docs/manutencao/04-falhas-e-contingencia.md).
Não confunda rollback de binário, reversão de configuração e restauração de
dados.

## Registro e evidências

Registre, no mínimo:

- data e horário de início e fim, operador e aprovação;
- issue, PR ou registro da intervenção;
- versões anterior e de destino e SHA-256 do binário;
- identificador e localização protegida do backup validado;
- resultado do playbook, do `k3s-verify.yml` e do smoke test;
- verificações de SSH, rede, cluster, ArgoCD, TLS e rotas;
- incidentes, desvios, rollback ou restauração executados;
- links para logs e evidências, sem segredos.

Use o
[registro de intervenção](../../docs/manutencao/07-checklist-e-registro.md) e
mantenha o registro preenchido em local aprovado pelo time. Não inclua
credenciais, tokens, kubeconfigs ou conteúdo de Secrets.

## Limitações

- O playbook não valida a existência ou a recuperabilidade de backups.
- Não executa restauração do datastore nem dos dados das aplicações.
- Não executa rollback automático de binário; o rollback é opt-in e restrito à
  mesma minor version. Mudanças de minor version exigem restauração do snapshot
  anterior em caso de falha pós-substituição.
- Não atualiza o ArgoCD: isso continua sob o mecanismo da
  [issue #91](../../ansible/docs/argocd-bootstrap-recovery.md).
- Gateway API, NGINX Gateway Fabric e cert-manager continuam sendo atualizados
  via GitOps, conforme
  [`docs/manutencao/03-gitops-gateway-e-tls.md`](../../docs/manutencao/03-gitops-gateway-e-tls.md).
- A atualização do Ubuntu, o reboot do host, a rotação de credenciais e o teste
  do acesso emergencial têm procedimentos próprios na
  [área de manutenção](../../docs/manutencao/README.md).
- A validação estática do playbook não equivale a um upgrade testado em
  ambiente descartável ou em produção.

## Referências

- [K3s — Manual Upgrades](https://docs.k3s.io/upgrades/manual)
- [K3s — Upgrade overview](https://docs.k3s.io/upgrades)
- [K3s — Rolling Back](https://docs.k3s.io/upgrades/roll-back)
- [K3s — Backup and Restore](https://docs.k3s.io/datastore/backup-restore)
- [Ansible — get_url](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/get_url_module.html)
- [Issue #108 — Implementar backups e validar recuperação](https://github.com/IFPBEsp/APAE-INFRA/issues/108)
- [Issue #91 — Bootstrap do ArgoCD via Ansible](https://github.com/IFPBEsp/APAE-INFRA/issues/91)
- [Issue #110 — Aplicação protegida de Ansible](https://github.com/IFPBEsp/APAE-INFRA/issues/110)
