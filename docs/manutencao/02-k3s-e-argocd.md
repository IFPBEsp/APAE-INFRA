# Manutenção coordenada do k3s e do ArgoCD

## Objetivo

Coordenar as janelas de atualização do k3s e do ArgoCD, definir a ordem de
execução conforme compatibilidade e evitar a duplicação do mecanismo de
atualização do ArgoCD já implementado na
[issue #91](https://github.com/IFPBEsp/APAE-INFRA/issues/91).

## Versões de referência

As versões abaixo são as declaradas no repositório no momento desta entrega.
Confirme os valores efetivos antes de qualquer janela.

| Componente | Versão declarada | Onde conferir |
| --- | --- | --- |
| Ubuntu | 22.04 LTS | Inventário e role `common` |
| k3s | `v1.36.5+k3s1` | `ansible/inventories/production/group_vars/all.yml` |
| ArgoCD (chart) | `10.10.3` | `ansible/roles/argocd_bootstrap/defaults/main.yml` |
| ArgoCD (aplicação) | `v3.5.5` | `ansible/roles/argocd_bootstrap/defaults/main.yml` |
| Gateway API | `1.6.3` | `kubernetes/infra/gateway-api` e Application `gateway-api-crds` |
| NGINX Gateway Fabric | `2.8.1` | Application `nginx-gateway-fabric` |
| cert-manager | `v1.21.3` | Application `cert-manager` |

A versão do Kubernetes efetiva é a entregue pelo k3s. O chart do NGINX Gateway
Fabric declara compatibilidade com Kubernetes `>= 1.32.0-0`; confirme a versão
do k3s antes da atualização.

## Responsabilidades

| Atividade | Responsável |
| --- | --- |
| Atualização do k3s | Ansible, execução manual acompanhada |
| Atualização do ArgoCD | Ansible, pela role `argocd_bootstrap` e pelo perfil `argocd` |
| Applications e workloads | ArgoCD, conforme a política de sincronização |
| Gateway API, NGINX Gateway Fabric e cert-manager | ArgoCD, via GitOps |
| Janela, aprovação e registro | Time de infraestrutura |

O k3s não integra a allowlist do `ansible-apply`. O ArgoCD usa o mecanismo
existente; não criar um segundo playbook ou um fluxo paralelo para atualizá-lo.

## Ordem de atualização

A ordem depende da compatibilidade entre as versões de origem e destino. Não
existe uma ordem única para todos os casos.

### Cenário 1: ArgoCD atual suporta o Kubernetes de destino

1. Atualizar o k3s manualmente, com backup e janela.
2. Validar o cluster e os workloads.
3. Atualizar o ArgoCD, se houver versão de destino definida.
4. Validar as Applications e os componentes de entrada.

### Cenário 2: ArgoCD atual não suporta o Kubernetes de destino

1. Atualizar o ArgoCD primeiro, ainda no Kubernetes atual, para uma versão que
   suporte a origem e o destino.
2. Validar o ArgoCD no cluster atual.
3. Atualizar o k3s.
4. Atualizar o ArgoCD novamente, se necessário, para a versão compatível com o
   novo Kubernetes.

### Cenário 3: componente de entrada exige versão mínima do Kubernetes

Se o NGINX Gateway Fabric, a Gateway API ou o cert-manager exigirem uma versão
mínima do Kubernetes, tratar essa compatibilidade antes de atualizar o
componente. Não atualizar o componente de entrada e o k3s na mesma etapa sem
necessidade.

Em todos os cenários, uma mudança por vez, com verificação e registro entre
elas.

## Pré-requisitos

- [ ] Issue ou PR com versões de origem e destino.
- [ ] Compatibilidade revisada nas notas de release e na documentação oficial.
- [ ] Backup recuperável e evidência de restauração.
- [ ] Janela aprovada e comunicada.
- [ ] Acesso SSH e console do provedor testados.
- [ ] Modo cluster ativo e nenhuma alternância ou renovação TLS em andamento
      (o playbook adquire a trava `/run/lock/apae-runtime-mode`).
- [ ] ArgoCD com Applications `Synced` e `Healthy`.
- [ ] Nenhuma sincronização, deploy ou intervenção em andamento.
- [ ] Registro da intervenção iniciado.

## Atualização do k3s

Seguir o
[runbook de upgrade do k3s](../../ansible/docs/k3s-upgrade.md). Ele exige:

- versão e SHA-256 definidos no `group_vars`, alterados por PR;
- confirmação da janela e do backup;
- referência da mudança e do backup;
- modo cluster ativo; o playbook adquire a trava exclusiva compartilhada antes
  de ler o modo e a libera ao final;
- verificações antes e depois da substituição do binário, incluindo nó `Ready`,
  componentes essenciais, criptografia de Secrets e smoke test sob a trava;
- bloqueio de rollback apenas do binário em mudança de minor version, com
  encaminhamento para restauração do snapshot anterior.

Não usar `-e` para divergir da versão versionada. Não adicionar o playbook à
allowlist do `ansible-apply` sem revisar o desenho da janela e o tratamento de
falha.

## Atualização do ArgoCD

Seguir o
[guia de bootstrap, atualização e recuperação do ArgoCD](../../ansible/docs/argocd-bootstrap-recovery.md).

O procedimento existente já cobre:

- versões fixadas do Helm, chart e aplicação;
- backup anterior à atualização;
- validação da renderização dos manifests;
- revisão de CRDs, RBAC e recursos;
- execução pelo Ansible;
- verificações de saúde, senhas e Applications;
- reexecução para avaliar idempotência;
- recuperação em caso de falha.

A atualização do ArgoCD não deve ser feita por `kubectl apply` manual nem por
um playbook novo. O perfil `argocd` do workflow protegido pode ser usado quando
a janela e o backup estiverem atendidos.

## Compatibilidade a revisar

Antes de definir a ordem, conferir:

- versão do Kubernetes suportada pelo ArgoCD de destino;
- versão do Kubernetes suportada pelo chart do NGINX Gateway Fabric;
- compatibilidade entre a Gateway API e o NGINX Gateway Fabric;
- versão do Kubernetes suportada pelo cert-manager;
- notas de release do k3s e do Kubernetes;
- mudanças de CRDs, depreciações e remoções de APIs;
- compatibilidade das imagens e dos workloads com o novo Kubernetes;
- requisitos de sistema operacional do k3s.

Registrar a conclusão de cada verificação no registro da intervenção.

## Verificações posteriores

Além do checklist completo, confirmar:

```bash
sudo /usr/local/bin/k3s --version
sudo /usr/local/bin/k3s kubectl get nodes
sudo /usr/local/bin/k3s kubectl get pods -A
sudo /usr/local/bin/k3s kubectl get applications -n argocd
sudo /usr/local/bin/k3s kubectl get gateway,httproute,certificate -A
```

Verificar:

- nó `Ready` e componentes de `kube-system` disponíveis;
- criptografia de Secrets habilitada;
- Applications do ArgoCD `Synced` e `Healthy`;
- Gateway e HTTPRoutes com condições esperadas;
- certificados válidos e renovação funcionando;
- rotas dos produtos e do MinIO respondendo;
- timer e último snapshot de backup.

O
[checklist pós-manutenção](07-checklist-e-registro.md) detalha cada item e os
critérios de sucesso.

## Falha e recuperação

- Falha antes da substituição do binário do k3s: interromper, corrigir o
  pré-requisito e repetir.
- Falha após a substituição: o `rescue` informa o binário preservado e o
  procedimento de recuperação. Avaliar se o datastore foi migrado; em mudança
  de minor version, restaurar o snapshot anterior em vez de apenas o binário.
- Falha na atualização do ArgoCD: seguir a seção de recuperação do guia da
  #91.
- Falha de configuração: reverter o commit e reconciliar pelo ArgoCD ou
  reaplicar o Ansible, conforme o caso.
- Perda ou corrupção de dados: restaurar pelo procedimento da #108, não por
  rollback de binário.

A distinção entre os casos está em
[falhas e contingência](04-falhas-e-contingencia.md).

## Registro e evidências

Registrar versões de origem e destino, ordem executada, janela, backup,
resultado de cada verificação, desvios e links para logs. Não incluir segredos.

## Referências

- [Runbook de upgrade do k3s](../../ansible/docs/k3s-upgrade.md)
- [Bootstrap, atualização e recuperação do ArgoCD](../../ansible/docs/argocd-bootstrap-recovery.md)
- [Aplicação protegida do Ansible](../../docs/workflows/ansible-apply.md)
- [Atualizações de Gateway API, NGINX Gateway Fabric e cert-manager](03-gitops-gateway-e-tls.md)
- [Falhas e contingência](04-falhas-e-contingencia.md)
- [Checklist e registro](07-checklist-e-registro.md)
- [Issue #91](https://github.com/IFPBEsp/APAE-INFRA/issues/91)
- [Issue #110](https://github.com/IFPBEsp/APAE-INFRA/issues/110)
- [Issue #117](https://github.com/IFPBEsp/APAE-INFRA/issues/117)
