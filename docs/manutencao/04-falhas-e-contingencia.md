# Falha parcial, reversão de configuração e restauração de dados

## Objetivo

Separar três situações que exigem respostas diferentes:

1. falha parcial, com o host ou o cluster ainda acessível;
2. reversão de uma configuração ou de um commit;
3. restauração de dados a partir de backup.

Tratar os três casos como “rollback” é um erro. A reversão de configuração não
desfaz uma migração de dados, e a restauração de dados não corrige uma
configuração incompatível.

## Matriz de decisão

| Situação | Sinais típicos | Primeira resposta | O que não fazer |
| --- | --- | --- | --- |
| Falha parcial | Um ou alguns workloads degradados; nó e API acessíveis | Estabilizar, identificar a causa e reverter apenas o componente afetado | Restaurar dados ou reinstalar o cluster sem diagnóstico |
| Reversão de configuração | Erro em manifesto, values, playbook ou versão de componente | Reverter o commit/PR e reconciliar pelo ArgoCD ou reaplicar o Ansible | Editar recursos diretamente e deixar o Git divergente |
| Restauração de dados | Perda, corrupção, migração destrutiva ou volume indisponível | Conter escritas, escolher o snapshot e restaurar pelo procedimento da #108 | Reverter apenas o binário ou o manifesto e considerar o problema resolvido |
| Desastre total | Host perdido, disco irrecuperável ou cluster sem recuperação | Reconstruir a infraestrutura e restaurar o conjunto validado | Combinar datastore antigo com cluster novo em uso |

## Pré-requisito: backup recuperável

Nenhuma mudança crítica começa sem:

- backup recente e íntegro do datastore do k3s, token e configuração;
- backup dos dados persistentes relevantes;
- identificador do snapshot ou da execução;
- evidência de teste de restauração compatível;
- acesso ao destino do backup e às credenciais de recuperação;
- responsável e janela definidos.

Seguir a
[estratégia de backup](../backup/README.md) e o
[runbook de recuperação](../../ansible/docs/backup-recovery.md).

O backup do datastore não substitui os dados das aplicações. PostgreSQL, MinIO,
PVCs e objetos externos precisam de restauração própria.

## Falha parcial

Uma falha parcial ocorre quando o host responde, o SSH funciona ou o cluster
continua acessível, mas um ou mais componentes estão degradados.

Procedimento:

1. Interromper novas mudanças e registrar o horário.
2. Confirmar o escopo: host, API, k3s, ArgoCD, Gateway, TLS, banco, storage ou
   aplicação.
3. Preservar logs e o estado atual antes de alterar qualquer coisa.
4. Identificar se a causa é configuração, versão, recurso, rede ou dados.
5. Reverter somente o componente afetado, pelo caminho versionado.
6. Validar o componente e os dependentes.
7. Registrar o resultado e as pendências.

Exemplos:

- Application do ArgoCD `Degraded` após um commit: reverter o commit e
  sincronizar seletivamente.
- Pod do Gateway indisponível após atualização: reverter a versão do chart ou
  do manifesto e sincronizar a Application.
- Falha de certificado: preservar o Secret válido e seguir o runbook de TLS.

Não reiniciar o cluster inteiro como primeira resposta. Não restaurar dados se
o problema for apenas de configuração.

## Reversão de configuração

A reversão de configuração é indicada quando o estado desejado no Git está
errado ou incompatível.

Procedimento:

1. Identificar o commit, PR ou revisão que introduziu a regressão.
2. Abrir PR com `git revert` ou com a correção.
3. Revisar o diff e os recursos que serão removidos ou alterados.
4. Fazer merge na branch acompanhada.
5. Sincronizar pelo ArgoCD ou reaplicar o Ansible, conforme a ferramenta
   responsável.
6. Verificar o estado e registrar.

Cuidados:

- Não usar `git reset --hard` na `main` nem force push.
- Não editar diretamente o Deployment gerado pelo Helm.
- Não remover CRDs, Secrets TLS ou certificados válidos durante a reversão.
- `--check` do Ansible não é rollback e não reproduz todos os módulos.
- Reverter o commit não desfaz migrações de banco nem alterações de dados.

## Restauração de dados

A restauração de dados é indicada quando houve perda, corrupção, exclusão
acidental, falha de volume ou migração destrutiva.

Procedimento resumido:

1. Declarar o incidente e conter novas escritas.
2. Preservar o estado atual e os logs; não sobrescrever o único disco
   recuperável.
3. Escolher um snapshot anterior à falha ou à corrupção.
4. Confirmar a compatibilidade das versões de aplicação, banco e cluster.
5. Restaurar em área isolada quando possível.
6. Validar contagens, checksums, autenticação e fluxos de negócio.
7. Liberar o tráfego gradualmente.
8. Registrar o RPO/RTO observado e as correções.

A sequência completa está em
[operação e recuperação](../backup/03-operacao-e-recuperacao.md) e no
[runbook de recuperação](../../ansible/docs/backup-recovery.md).

Não confundir:

- rollback de binário do k3s: volta o executável, não necessariamente o
  datastore;
- reversão de manifesto: volta a configuração, não os dados;
- restauração de dados: volta o conteúdo, com perda potencial entre o snapshot
  e o incidente.

## Desastre total

Se o host ou o disco forem perdidos:

1. Declarar o incidente e conter exposição.
2. Recuperar acesso independente ao provedor, Git, DNS, registry e backup.
3. Reconstruir a VPS ou obter uma nova, com o sistema suportado.
4. Aplicar o Ansible no commit homologado.
5. Escolher entre restaurar o datastore ou criar um cluster limpo e reconstruir
   por GitOps.
6. Restaurar dados persistentes, Secrets e chaves necessários.
7. Validar e reabrir o tráfego gradualmente.

A sequência detalhada está em
[operação e recuperação](../backup/03-operacao-e-recuperacao.md).

## Acesso emergencial

O acesso emergencial é usado quando o GitHub Actions, o caminho de rede
habitual ou o acesso SSH normal estão indisponíveis.

### GitHub Actions indisponível

1. Confirmar o escopo da indisponibilidade.
2. Usar uma estação autorizada com o repositório e as credenciais necessárias.
3. Executar somente o playbook ou comando necessário, com registro.
4. Não alterar a allowlist nem criar um fluxo paralelo no workflow.
5. Retornar ao Git e reaplicar pelo caminho normal quando o serviço voltar.

### SSH habitual indisponível

1. Usar o console de recuperação do provedor.
2. Confirmar o estado da VPS, da rede e do firewall.
3. Preservar uma sessão administrativa antes de alterar `sshd` ou firewall.
4. Validar a configuração antes de reiniciar o serviço.
5. Testar uma nova sessão antes de encerrar a sessão antiga.

### Acesso comprometido ou suspeita de comprometimento

1. Revogar a credencial afetada.
2. Rotacionar chaves e tokens conforme
   [credenciais em incidentes](06-credenciais-em-incidentes.md).
3. Verificar logs e o estado do host.
4. Registrar o incidente e as ações.
5. Revisar o acesso ao GitHub Environment e ao provedor.

O acesso emergencial não é uma mudança permanente. A alteração deve ser
representada no Git e reconciliada depois.

## Comunicação e escalonamento

- Abrir ou atualizar a issue/PR da intervenção.
- Informar início, impacto e fim no canal do time.
- Escalonar para o responsável de arquitetura quando houver decisão de versão,
  migração ou mudança de topologia.
- Não compartilhar credenciais, tokens, kubeconfigs ou conteúdo de Secrets em
  issues, chats ou prints.
- Registrar horários e decisões durante o incidente.

## Encerramento

Antes de encerrar:

- confirmar SSH, rede, cluster, ArgoCD, TLS e rotas;
- confirmar o último backup e o estado dos jobs;
- representar mudanças emergenciais no Git;
- rotacionar credenciais expostas;
- preencher o
  [registro de intervenção](07-checklist-e-registro.md);
- registrar follow-ups e responsáveis.

## Referências

- [Estratégia de backup e recuperação](../backup/README.md)
- [Operação e recuperação](../backup/03-operacao-e-recuperacao.md)
- [Runbook de recuperação](../../ansible/docs/backup-recovery.md)
- [Runbook de upgrade do k3s](../../ansible/docs/k3s-upgrade.md)
- [Bootstrap e recuperação do ArgoCD](../../ansible/docs/argocd-bootstrap-recovery.md)
- [Acesso administrativo ao k3s](../../ansible/docs/k3s-access.md)
- [Secrets, SSH e segurança](../ansible/05-secrets-ssh-e-seguranca.md)
- [Fluxo GitHub Actions + Ansible](../ansible/06-fluxo-github-actions-e-ansible.md)
- [Boas práticas de rollback](../boas-praticas/10-rollback.md)
- [Boas práticas de alterações destrutivas](../boas-praticas/09-alteracoes-destrutivas.md)
