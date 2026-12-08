# Checklist pós-manutenção e registro de intervenção

## Objetivo

Concentrar as verificações que devem ser executadas depois de uma manutenção e
fornecer um modelo para registrar responsável, motivo, alterações e resultados.

O checklist cobre SSH, rede, cluster, ArgoCD, TLS, rotas e backup. Ele não
substitui os runbooks específicos; serve como conferência final e evidência.

## Como usar

1. Copie o checklist para a issue, PR ou local aprovado pelo time.
2. Preencha o cabeçalho antes de iniciar a janela.
3. Marque cada item com o resultado e a evidência.
4. Registre desvios e ações corretivas.
5. Anexe logs ou links, sem segredos.
6. Só encerre a janela quando todos os itens obrigatórios estiverem conferidos.

## Antes da janela

- [ ] Issue ou PR com motivo, escopo e versões.
- [ ] Aprovação de produção registrada.
- [ ] Janela comunicada ao time.
- [ ] Backup recente e recuperável, com identificador registrado.
- [ ] Evidência de teste de restauração compatível.
- [ ] Acesso SSH e console do provedor testados.
- [ ] Compatibilidade dos componentes revisada.
- [ ] Plano de falha e recuperação definido.
- [ ] Registro da intervenção iniciado.

## SSH

- [ ] Acesso SSH na porta `22022` funciona com a chave autorizada.
- [ ] Login direto como `root` está bloqueado.
- [ ] Autenticação por senha está desabilitada.
- [ ] `sudo` funciona para a conta de automação.
- [ ] Configuração do `sshd` é válida.
- [ ] Serviço `ssh` está ativo.
- [ ] Firewall preserva o acesso administrativo.
- [ ] Console do provedor continua acessível.

Comandos de referência:

```bash
ssh -p 22022 -i ~/.ssh/id_ed25519 ansible@<IP_DA_VPS>
sudo -n true
sudo sshd -t
sudo systemctl status ssh --no-pager
sudo ufw status verbose
```

## Rede

- [ ] DNS dos hostnames principais resolve para o destino esperado.
- [ ] Portas `80` e `443` respondem externamente.
- [ ] API Kubernetes não está exposta publicamente sem necessidade.
- [ ] Firewall local e do provedor estão coerentes.
- [ ] Não há conflito de portas ou serviços duplicados.
- [ ] Resolução interna do cluster funciona.

Comandos de referência:

```bash
dig +short apaeesperanca.org.br
curl --noproxy '*' -I --max-time 10 https://apaeesperanca.org.br/
sudo ss -lntp
sudo ufw status verbose
sudo /usr/local/bin/k3s kubectl run dns-test --rm -it --restart=Never \
  --image=busybox:1.36 -- nslookup kubernetes.default
```

## Cluster

- [ ] Versão do k3s corresponde à versão declarada no Git.
- [ ] Nó está `Ready`.
- [ ] Componentes de `kube-system` estão disponíveis.
- [ ] Pods de todos os namespaces estão `Running` ou `Completed`, sem
  `CrashLoopBackOff` inesperado.
- [ ] Eventos recentes não mostram falhas críticas.
- [ ] Criptografia de Secrets está habilitada.
- [ ] PVCs estão `Bound` e com espaço disponível.
- [ ] Serviço `k3s` está ativo e habilitado.

Comandos de referência:

```bash
sudo /usr/local/bin/k3s --version
sudo /usr/local/bin/k3s kubectl get nodes -o wide
sudo /usr/local/bin/k3s kubectl get pods -A
sudo /usr/local/bin/k3s kubectl get events -A --sort-by=.lastTimestamp
sudo /usr/local/bin/k3s secrets-encrypt status
sudo /usr/local/bin/k3s kubectl get pvc -A
sudo systemctl status k3s --no-pager
```

## ArgoCD

- [ ] Application raiz `apae-root` está `Synced` e `Healthy`.
- [ ] Applications de infraestrutura estão `Synced` e `Healthy`.
- [ ] Applications de produto estão `Synced` e `Healthy`.
- [ ] Não há `OutOfSync` inesperado.
- [ ] Não há sincronização automática indesejada.
- [ ] O diff das Applications afetadas foi revisado.
- [ ] O acesso administrativo e a conta de leitura funcionam.

Comandos de referência:

```bash
sudo /usr/local/bin/k3s kubectl get applications -n argocd
argocd app list
argocd app get apae-root
argocd app diff <application>
```

## TLS

- [ ] Certificados estão `Ready=True`.
- [ ] A cadeia e o SAN correspondem aos hostnames esperados.
- [ ] O certificado servido não está expirado nem próximo de expirar.
- [ ] A renovação automática está funcionando.
- [ ] O redirecionamento HTTP para HTTPS está correto.
- [ ] O Secret TLS válido foi preservado.

Comandos de referência:

```bash
sudo /usr/local/bin/k3s kubectl get certificate -A
sudo /usr/local/bin/k3s kubectl get issuer,clusterissuer -A
cmctl status certificate -n nginx-gateway apae-domain-tls
HOSTNAME_APAE=apaeesperanca.org.br
openssl s_client -connect "$HOSTNAME_APAE:443" -servername "$HOSTNAME_APAE" \
  -verify_hostname "$HOSTNAME_APAE" -verify_return_error </dev/null |
  openssl x509 -noout -issuer -serial -dates -ext subjectAltName
curl --noproxy '*' --head --max-time 10 "http://$HOSTNAME_APAE/"
```

## Rotas

- [ ] A raiz responde conforme o esperado.
- [ ] Os caminhos dos produtos respondem.
- [ ] Os subdomínios redirecionam para o destino correto.
- [ ] O MinIO responde em `/minio/health/live`.
- [ ] Gateway e HTTPRoutes estão com condições esperadas.
- [ ] Não há rota apontando para Service inexistente.

Comandos de referência:

```bash
for url in \
  https://apaeesperanca.org.br/ \
  https://apaeesperanca.org.br/apae-geral \
  https://apaeesperanca.org.br/atendimento \
  https://apaeesperanca.org.br/gestao-escolar \
  https://apaeesperanca.org.br/site-comemorativo \
  https://s3.apaeesperanca.org.br/minio/health/live; do
  curl --noproxy '*' -sSL -o /dev/null --max-time 10 \
    -w '%{http_code} %{url_effective}\n' "$url"
done

for host in apae-geral atendimento gestao-escolar site-comemorativo; do
  curl --noproxy '*' -sS -o /dev/null --max-time 10 \
    -w '%{http_code} %{redirect_url}\n' "https://$host.apaeesperanca.org.br/"
done

sudo /usr/local/bin/k3s kubectl get gateway,httproute -A
```

## Backup

- [ ] O timer de backup está ativo.
- [ ] O último conjunto foi concluído sem erro.
- [ ] O snapshot mais recente está dentro do RPO esperado.
- [ ] O destino externo está acessível.
- [ ] O token de recuperação somente leitura continua válido.
- [ ] A restauração de teste mais recente está registrada.
- [ ] O espaço no destino e no staging está adequado.

Comandos de referência:

```bash
sudo systemctl status apae-backup.timer --no-pager
sudo systemctl list-timers --all | grep apae-backup
sudo journalctl -u apae-backup.service -n 50 --no-pager
```

Consultar o
[runbook de backup](../../ansible/docs/backup-recovery.md) para os comandos
que exigem credenciais e para o procedimento de restauração.

## Observabilidade

- [ ] Prometheus, Grafana e Loki estão disponíveis, quando aplicáveis.
- [ ] Não há alerta crítico não intencional após a janela.
- [ ] Os painéis principais mostram o cluster e os produtos.
- [ ] Logs recentes não mostram erro novo relevante.

Ajustar conforme a implementação de observabilidade do repositório.

## Encerramento

- [ ] Todos os itens obrigatórios foram conferidos.
- [ ] Desvios e incidentes foram registrados.
- [ ] Mudanças emergenciais foram representadas no Git.
- [ ] Credenciais expostas foram rotacionadas.
- [ ] O registro foi preenchido e anexado.
- [ ] O time foi comunicado do fim da janela.
- [ ] Follow-ups têm responsável e prazo.

## Modelo de registro de intervenção

Copie o modelo abaixo para o local aprovado pelo time. Se o registro for
publicado em issue ou PR, remova qualquer dado sensível.

```markdown
# Registro de intervenção — AAAA-MM-DD

## Identificação

- Data e horário (America/Recife):
- Operador:
- Aprovador:
- Issue/PR:
- Ambiente:
- Janela autorizada:
- Versões de origem e destino:

## Motivo e escopo

- Motivo:
- Componentes afetados:
- O que estava fora do escopo:

## Pré-checks

- Backup/snapshot:
- Evidência de restauração:
- Acesso SSH:
- Console do provedor:
- Modo de execução:
- Compatibilidade:
- Estado do cluster/ArgoCD:

## Alterações executadas

- Commits/PRs:
- Playbooks/comandos:
- Versões instaladas:
- Recursos Kubernetes alterados:
- Mudanças manuais:

## Verificações

- SSH:
- Rede:
- Cluster:
- ArgoCD:
- TLS:
- Rotas:
- Backup:
- Observabilidade:

## Incidentes e desvios

- Ocorrência:
- Ação corretiva:
- Rollback/reversão/restauração:
- Impacto e duração:

## Evidências

- Links de logs:
- Prints ou saídas:
- CI/CD:
- Outros:

## Pendências

- Item:
- Responsável:
- Prazo:

## Aprovação

- Revisor:
- Data:
```

## Armazenamento e privacidade

- O modelo fica no repositório.
- O registro preenchido deve ficar em local aprovado pelo time.
- Se for publicado em issue ou PR, sanitizar IPs, nomes de usuário, tokens e
  qualquer conteúdo de Secret.
- Não anexar kubeconfig, chaves privadas, dumps ou arquivos de backup.
- Guardar evidências pelo prazo definido na política de retenção do time.

## Referências

- [Política e janelas](README.md)
- [Atualizações do Ubuntu](01-ubuntu.md)
- [Manutenção do k3s e do ArgoCD](02-k3s-e-argocd.md)
- [GitOps, Gateway e TLS](03-gitops-gateway-e-tls.md)
- [Falhas e contingência](04-falhas-e-contingencia.md)
- [Drift e retorno ao Git](05-retorno-ao-git-e-drift.md)
- [Credenciais em incidentes](06-credenciais-em-incidentes.md)
- [Runbook de upgrade do k3s](../../ansible/docs/k3s-upgrade.md)
- [Runbook de backup](../../ansible/docs/backup-recovery.md)
