# Rotação e revogação de credenciais em incidentes

## Objetivo

Definir como revogar e rotacionar credenciais após suspeita de comprometimento,
perda de dispositivo, desligamento de pessoa, exposição acidental ou incidente
operacional.

A prioridade é conter o acesso. A rotação completa vem em seguida, com
validação e registro.

## Princípios

1. **Revogar primeiro.** Em suspeita de comprometimento, remover o acesso antes
   de investigar a causa.
2. **Menor privilégio.** A nova credencial deve ter apenas o escopo necessário.
3. **Não versionar segredos.** Chaves, tokens, senhas e kubeconfigs não entram
   no Git, em issues, chats ou prints.
4. **Validar antes de encerrar.** Confirmar que a credencial nova funciona e
   que a antiga foi rejeitada.
5. **Registrar.** Responsável, motivo, credenciais afetadas, horários e
   verificações ficam no registro da intervenção.
6. **Atualizar os backups.** A credencial de recuperação também precisa ser
   rotacionada e testada.

## Inventário de credenciais

| Credencial | Onde fica | Consumidores | Observações |
| --- | --- | --- | --- |
| Chave SSH da conta `ansible` | GitHub Environment `production` e estação do operador | Ansible e acesso administrativo | Chave dedicada, sem passphrase, com rotação registrada |
| Chaves SSH pessoais | Estação do operador | Operadores autorizados | Revogar em desligamento ou perda de dispositivo |
| Chave de host SSH | `ANSIBLE_KNOWN_HOSTS` e console do provedor | Ansible | Rotacionar apenas com conferência de fingerprint |
| Senha do Ansible Vault | GitHub Environment e cofre do time | Playbooks com Vault | Rekey exige atualização do segredo no Environment |
| Senhas do ArgoCD | Vault e Secrets do cluster | Administração e leitura | Hashes bcrypt; nunca texto puro no Git |
| Token do k3s | `/var/lib/rancher/k3s/server/token` e backup | Cluster e recuperação | Rotação exige cuidado com o datastore e o bootstrap |
| Senha do Restic | Cofre e arquivo root `0600` | Backup e recuperação | Guardar também a credencial de recuperação |
| Tokens do R2 | Cofre e `/etc/apae-backup/credentials` | Job de backup e recuperação | Um token de escrita e um de leitura, restritos ao bucket |
| Chave mestra do Sealed Secrets | Secret no cluster e backup offline | Descriptografia de SealedSecrets | Seguir o ADR de secrets e manter cópia segura |
| Chaves do cert-manager/ACME | Secrets do cluster e backup | Emissão e renovação TLS | A renovação é automática; comprometimento exige reemissão |
| Credenciais do provedor | Portal/cofre | Console, rede e suporte | Ativar MFA e guardar códigos de recuperação |
| Credenciais de DNS | Cofre | Publicação de nomes | Rotacionar se houver automação ou exposição |
| Credenciais de Terraform/HCP | Environment e cofre | Infraestrutura externa | Rotacionar conforme o provedor e o state |

A lista deve ser revisada quando um novo componente for adicionado. Não
preencher este documento com valores reais.

## Gatilhos

- suspeita ou confirmação de comprometimento;
- perda, roubo ou desbloqueio de dispositivo;
- desligamento ou mudança de função de pessoa com acesso;
- exposição em log, print, issue, chat ou repositório;
- incidente com acesso não autorizado;
- rotação periódica definida pelo time;
- recomendação do provedor ou do fornecedor.

## Procedimento geral

1. Declarar o incidente e registrar o horário.
2. Identificar as credenciais afetadas e o escopo de acesso.
3. Revogar ou desabilitar a credencial antiga.
4. Criar a nova credencial com o menor privilégio possível.
5. Atualizar os consumidores e os backups.
6. Validar o funcionamento e a rejeição da credencial antiga.
7. Revisar logs do período de exposição.
8. Registrar e comunicar o encerramento.

Quando não houver suspeita de comprometimento, é possível criar a nova
credencial, testar e só depois revogar a antiga. Em comprometimento confirmado,
priorizar a revogação.

## Procedimentos por credencial

### Chave SSH da conta `ansible`

1. Gerar um novo par Ed25519 na estação autorizada.
2. Adicionar somente a chave pública em `authorized_keys` da conta `ansible`.
3. Testar uma nova sessão SSH na porta `22022`.
4. Confirmar `sudo` e o playbook `check.yml`.
5. Atualizar `ANSIBLE_SSH_PRIVATE_KEY` no Environment `production`.
6. Remover a chave antiga de `authorized_keys`.
7. Confirmar que a chave antiga não autentica mais.
8. Registrar a rotação.

Não remover a chave antiga antes de testar a nova. Manter uma sessão aberta
até a confirmação.

### Chave de host SSH

1. Confirmar a necessidade da rotação.
2. Gerar ou instalar a nova chave de host no console do provedor.
3. Obter a fingerprint por canal confiável.
4. Atualizar `ANSIBLE_KNOWN_HOSTS` no Environment.
5. Testar o `check.yml`.
6. Confirmar que a fingerprint publicada no resumo do workflow corresponde à
   nova chave.
7. Registrar.

Uma mudança inesperada de fingerprint deve bloquear a execução e ser
investigada, não contornada com `StrictHostKeyChecking=no`.

### Senha do Ansible Vault

1. Confirmar quais playbooks usam Vault.
2. Executar `ansible-vault rekey` em ambiente controlado.
3. Atualizar `ANSIBLE_VAULT_PASSWORD` no Environment.
4. Testar a descriptografia e o perfil `argocd` em `--check` ou `--syntax-check`
   quando aplicável.
5. Revogar a senha antiga do cofre.
6. Registrar.

### Senhas do ArgoCD

Seguir o
[guia de bootstrap e recuperação do ArgoCD](../../ansible/docs/argocd-bootstrap-recovery.md).

1. Gerar novos hashes bcrypt para as contas administrativa e de leitura.
2. Atualizar o Vault, sem gravar texto puro.
3. Executar o perfil `argocd` com aprovação.
4. Validar o login administrativo.
5. Validar que `apae-leitura` lê, mas não sincroniza nem escreve.
6. Revogar a senha antiga.
7. Registrar.

### Token do k3s

1. Consultar a documentação oficial do k3s para rotação de token.
2. Confirmar backup do datastore, token e configuração.
3. Executar a rotação com o cluster em janela e com console disponível.
4. Atualizar os backups e o material de recuperação.
5. Validar o nó, os pods e o acesso administrativo.
6. Registrar.

Não rotacionar o token e o datastore ao mesmo tempo sem um conjunto de
recuperação validado.

### Restic e R2

1. Criar um novo token R2 restrito ao bucket de backup.
2. Atualizar `/etc/apae-backup/credentials` com permissão root `0600`.
3. Executar um backup manual e confirmar o envio.
4. Confirmar que o token de recuperação somente leitura continua funcionando.
5. Revogar o token antigo.
6. Atualizar o cofre e o registro.
7. Nunca imprimir o token em logs.

### Sealed Secrets

Seguir o
[ADR de gestão de secrets](../adr/005-estrategia-gestao-secrets.md).

1. Confirmar o backup da chave mestra.
2. Rotacionar a chave conforme o procedimento do controller.
3. Confirmar que os Secrets antigos continuam descriptografando.
4. Criptografar um Secret de teste com a chave nova.
5. Atualizar o backup offline.
6. Registrar.

A chave mestra é material de recuperação de desastre. Perdê-la pode impedir a
descriptografia de Secrets existentes.

### Certificados e ACME

1. Confirmar se o problema é de emissão, renovação ou comprometimento.
2. Preservar o Secret válido durante o diagnóstico.
3. Corrigir DNS, porta 80, Issuer, Certificate ou Challenge.
4. Forçar a renovação com `cmctl renew` quando necessário.
5. Respeitar os limites do Let's Encrypt.
6. Validar a cadeia, o SAN, a validade e o HTTPS.
7. Registrar.

O procedimento detalhado está em
[hostname e TLS no Gateway](../argocd/tls-gateway.md).

### Credenciais do provedor e DNS

1. Revogar a credencial antiga ou alterar a senha.
2. Ativar MFA quando disponível.
3. Atualizar os códigos de recuperação no cofre.
4. Revisar acessos e logs do provedor.
5. Atualizar automações que usam a credencial.
6. Registrar.

## Validação

Confirmar, conforme o caso:

- nova sessão SSH funciona e a antiga é rejeitada;
- `check.yml` passa no Environment `production`;
- ArgoCD administrativo funciona e a conta de leitura continua restrita;
- k3s e workloads continuam saudáveis;
- backup manual é enviado e o token antigo é rejeitado;
- SealedSecrets existentes e novos descriptografam;
- certificado é renovado e servido corretamente;
- logs não mostram a credencial nova.

## Registro

Registrar:

- motivo e horário;
- credenciais afetadas e escopo;
- ações de revogação e rotação;
- validações executadas;
- evidências sem segredos;
- pendências e follow-ups.

Use o
[registro de intervenção](07-checklist-e-registro.md).

## Referências

- [Secrets, SSH e segurança](../ansible/05-secrets-ssh-e-seguranca.md)
- [Boas práticas de segredos e credenciais](../boas-praticas/02-segredos-e-credenciais.md)
- [ADR 005 — Gestão de secrets](../adr/005-estrategia-gestao-secrets.md)
- [Bootstrap e recuperação do ArgoCD](../../ansible/docs/argocd-bootstrap-recovery.md)
- [Backup e recuperação](../../ansible/docs/backup-recovery.md)
- [Hostname e TLS no Gateway](../argocd/tls-gateway.md)
- [Aplicação protegida do Ansible](../workflows/ansible-apply.md)
- [Falhas e contingência](04-falhas-e-contingencia.md)
