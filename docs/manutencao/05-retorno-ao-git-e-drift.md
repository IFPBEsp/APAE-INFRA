# Retorno ao Git, drift e reaplicação controlada

## Objetivo

Definir como identificar divergências entre o estado real da VPS e o estado
versionado, como classificá-las e como retornar ao Git de forma controlada.

O Git é a fonte da verdade. Alterações manuais são permitidas apenas como
intervenção temporária, com registro e retorno posterior ao repositório.

## Origens de drift

- alteração manual em SSH, firewall, pacotes ou arquivos do host;
- alteração manual em recursos Kubernetes;
- sincronização seletiva ou `kubectl apply` fora do ArgoCD;
- versão de componente diferente da declarada no Git;
- Application do ArgoCD apontando para outra revisão;
- recurso criado fora do Terraform, quando houver integração suportada;
- intervenção emergencial não representada em PR;
- mudança de configuração feita por console do provedor.

## Detecção

### ArgoCD

```bash
argocd app list
argocd app diff <application>
sudo /usr/local/bin/k3s kubectl get applications -n argocd
```

Verificar Applications `OutOfSync`, `Degraded`, `Unknown` ou com revisão
diferente da esperada. Confirmar também a Application raiz `apae-root`.

### Ansible

Executar perfis de leitura, sem alterar o host:

```bash
ansible-playbook -i inventories/production/hosts.yml playbooks/check.yml
ansible-playbook -i inventories/production/hosts.yml playbooks/k3s-verify.yml
```

Para playbooks que suportam `--check`, avaliar o diff em ambiente controlado:

```bash
ansible-playbook -i inventories/production/hosts.yml \
  playbooks/prepare.yml --check --diff
```

Cuidados:

- `--check` não é rollback e não reproduz fielmente todos os módulos;
- a alternância Compose/k3s não suporta `--check`;
- `k3s.yml` não está na allowlist do `ansible-apply` e não deve ser usado para
  “corrigir” versão ou modo;
- uma mudança de versão do k3s segue o runbook de upgrade, não um apply
  genérico.

### Terraform

Quando o recurso estiver sob Terraform, usar o workflow de plano aprovado e
comparar o plano com o estado esperado. Não aplicar mudanças manuais no
provedor sem representação no código ou registro de exceção.

### Host

Conferir:

```bash
sudo systemctl --failed
sudo sshd -t
sudo ufw status verbose
sudo /usr/local/bin/k3s --version
sudo cat /var/lib/apae/runtime-mode
```

Comparar versões, pacotes, arquivos de configuração e serviços com o commit
implantado.

## Classificação

| Tipo | Exemplo | Resposta |
| --- | --- | --- |
| Drift esperado | Mudança emergencial registrada e ainda não versionada | Abrir PR para representar a mudança e reconciliar |
| Drift não autorizado | Alteração manual sem registro | Reverter para o estado do Git, investigar e registrar |
| Drift de versão | k3s ou componente diferente do declarado | Avaliar compatibilidade e usar o runbook específico |
| Drift de configuração | Arquivo, firewall ou SSH alterado | Reaplicar o perfil Ansible correspondente |
| Drift de recurso | Recurso Kubernetes criado fora do ArgoCD | Remover ou incorporar ao Git, conforme decisão |

Não corrigir drift não autorizado com outra alteração manual. Primeiro,
entender a origem e preservar evidências.

## Reaplicação controlada

1. Abrir issue ou PR com o drift identificado e a ação proposta.
2. Se o estado desejado mudou, representar a mudança no Git.
3. Se o estado desejado não mudou, reaplicar o perfil Ansible ou sincronizar a
   Application.
4. Usar o menor perfil possível:
   - `check` para conectividade e ambiente;
   - `prepare` para pacotes e configuração base;
   - `hardening` para SSH;
   - `k3s-verify` para o cluster;
   - `argocd` para o bootstrap do ArgoCD.
5. Confirmar o diff antes de aplicar.
6. Registrar o resultado e as evidências.
7. Repetir a detecção para confirmar a convergência.

O `ansible-apply` exige código da `main`, aprovação do Environment
`production` e usa a allowlist fechada. Não executar um apply amplo para
corrigir um drift pontual.

## Mudança emergencial

Se a correção precisar ser feita fora do fluxo normal:

1. Registrar motivo, responsável, horário e comandos.
2. Fazer a menor alteração possível.
3. Validar o serviço.
4. Abrir PR com a representação da mudança.
5. Reconciliar pelo ArgoCD ou reaplicar o Ansible.
6. Confirmar que o estado real voltou a corresponder ao Git.
7. Rotacionar credenciais se houve exposição.

A intervenção emergencial não substitui o PR. Ela apenas antecipa a correção.

## Evidências

Guardar:

- saída de `argocd app diff` e do estado das Applications;
- saída dos playbooks de leitura;
- diff do commit ou do PR;
- comandos executados na intervenção;
- resultado das verificações;
- link para o registro da intervenção.

Não incluir segredos, tokens ou conteúdo de Secrets.

## Referências

- [Aplicação protegida do Ansible](../workflows/ansible-apply.md)
- [Acesso administrativo ao k3s](../../ansible/docs/k3s-access.md)
- [Runbook de upgrade do k3s](../../ansible/docs/k3s-upgrade.md)
- [Bootstrap e recuperação do ArgoCD](../../ansible/docs/argocd-bootstrap-recovery.md)
- [Fluxo do ArgoCD](../argocd/fluxo-argocd.md)
- [Boas práticas de ArgoCD e GitOps](../boas-praticas/06-argocd-e-gitops.md)
- [Falhas e contingência](04-falhas-e-contingencia.md)
- [Checklist e registro](07-checklist-e-registro.md)
