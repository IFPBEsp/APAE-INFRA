# Atualizações do Ubuntu e evolução do 22.04

## Objetivo

Definir a política de atualização do sistema operacional da VPS, o tratamento
de reboot e o encaminhamento da evolução do Ubuntu 22.04 para uma versão
suportada ou para cobertura estendida.

A execução é responsabilidade do time de infraestrutura. A decisão sobre migrar
de versão, contratar cobertura estendida ou reconstruir o host é uma decisão de
arquitetura e pertence ao Tomaz, conforme registrado na
[issue #117](https://github.com/IFPBEsp/APAE-INFRA/issues/117).

## Estado atual

- A VPS de produção usa Ubuntu 22.04 LTS.
- A role `common` valida a distribuição e a versão principal `22` antes de
  aplicar a configuração.
- O estudo de Ansible adota maio de 2027 como referência conservadora para o
  fim do suporte padrão. Confirme a data oficial antes de tomar a decisão.
- O repositório não configura `unattended-upgrades` nem reinício automático.

## Política de atualizações

Proposta inicial, sujeita a revisão do time:

| Tipo | Periodicidade | Aprovação | Reinício |
| --- | --- | --- | --- |
| Correções de segurança críticas | Até 7 dias corridos, ou antes se houver risco concreto | Revisor de produção | Se o kernel ou o `sshd` exigirem |
| Atualizações de segurança altas | Até 30 dias corridos | Revisor de produção | Se necessário |
| Atualizações rotineiras de pacotes | Janela mensal | Revisor de produção | Se necessário |
| Kernel, `systemd`, `openssh-server` e bibliotecas críticas | Janela mensal, com plano de console | Revisor de produção | Sim, quando exigido |
| Mudança de versão do Ubuntu | Janela dedicada, após decisão do Tomaz | Aprovação de arquitetura e produção | Sim |

Não usar a janela mensal para mudanças de versão do Ubuntu. Isso não é um
`apt upgrade` rotineiro.

### O que não fazer

- Não executar `apt-get dist-upgrade` ou `do-release-upgrade` em produção sem
  backup, compatibilidade revisada, janela e plano de recuperação.
- Não reiniciar o host sem confirmar que o console do provedor está acessível.
- Não usar `unattended-upgrades` com reboot automático sem uma decisão
  específica e um mecanismo de validação pós-reboot.
- Não instalar pacotes de repositórios não previstos no repositório.

## Procedimento de atualização

### 1. Pré-checks

1. Confirmar a janela e a aprovação.
2. Confirmar backup recuperável e registrar o identificador.
3. Confirmar acesso SSH e console do provedor.
4. Verificar espaço em disco e memória.
5. Revisar os pacotes que serão atualizados e as notas de versão relevantes.
6. Confirmar que o k3s e os workloads estão saudáveis antes da mudança.
7. Iniciar o registro da intervenção.

Comandos de leitura:

```bash
df -h /
free -h
apt list --upgradable
test -f /var/run/reboot-required && cat /var/run/reboot-required || true
```

### 2. Atualizar o índice e revisar

```bash
sudo apt-get update
apt list --upgradable
```

Revisar se há mudanças em kernel, `systemd`, `openssh-server`, bibliotecas
críticas ou dependências que possam afetar o k3s.

### 3. Aplicar as atualizações

Para a rotina, preferir `upgrade`:

```bash
sudo apt-get upgrade
```

Usar `dist-upgrade` somente quando houver necessidade justificada de resolver
dependências ou instalar kernel novo, com aprovação e backup:

```bash
sudo apt-get dist-upgrade
```

### 4. Verificar a necessidade de reboot

```bash
test -f /var/run/reboot-required && cat /var/run/reboot-required || true
test -f /var/run/reboot-required.pkgs && cat /var/run/reboot-required.pkgs || true
command -v needrestart >/dev/null && sudo needrestart -b || true
```

Se o reboot não for necessário, seguir para as verificações pós-manutenção.

### 5. Reiniciar quando necessário

1. Confirmar que o console do provedor está acessível.
2. Confirmar que o backup está íntegro.
3. Comunicar o início do reboot.
4. Reiniciar com `sudo reboot`.
5. Aguardar o retorno da VPS e validar o acesso SSH.
6. Verificar o serviço do k3s, o nó e os workloads.
7. Executar o
   [checklist pós-manutenção](07-checklist-e-registro.md).

Se o SSH não voltar, usar o console do provedor antes de alterar firewall,
`sshd` ou rede. Não presuma que o problema é apenas o serviço do k3s.

### 6. Verificações pós-manutenção

Além do checklist completo, confirmar:

```bash
sudo systemctl --failed
sudo journalctl -b -1 -p err --no-pager
sudo systemctl status k3s --no-pager
sudo k3s kubectl get nodes
sudo k3s kubectl get pods -A
```

Se o reboot tiver sido feito, comparar o estado anterior e o posterior e
registrar qualquer workload que não voltou automaticamente.

## Evolução do Ubuntu 22.04

### Situação

O suporte padrão do Ubuntu 22.04 termina antes do fim do ciclo de vida do
projeto. O estudo adota maio de 2027 como referência conservadora. A decisão
sobre o caminho a seguir ainda está pendente e cabe ao Tomaz.

### Opções

| Opção | Vantagens | Riscos e custos |
| --- | --- | --- |
| Migrar para Ubuntu 24.04 LTS | Versão suportada por mais tempo; evita ESM no curto prazo | Exige ensaio, compatibilidade do k3s e dos componentes, janela e rollback |
| Ativar Ubuntu Pro/ESM no 22.04 | Mantém a versão atual e recebe correções além do suporte padrão | Custo/licenciamento, dependência de cobertura estendida e prazo finito |
| Reconstruir o host em 24.04 | Ambiente limpo, sem resíduos de upgrades | Exige provisionamento, restauração de dados e corte controlado |

A opção de migração para 24.04 deve ser avaliada com um ensaio em ambiente
descartável. Não executar `do-release-upgrade` diretamente na produção.

### Critérios de decisão

- compatibilidade do k3s, ArgoCD, Gateway API, NGINX Gateway Fabric,
  cert-manager, PostgreSQL e MinIO;
- esforço e risco de migração ou reconstrução;
- custo e cobertura do Ubuntu Pro/ESM;
- janela disponível e impacto nos produtos;
- existência de backup e restauração validados;
- possibilidade de ensaio em ambiente descartável;
- prazo para concluir antes do fim do suporte padrão.

### Encaminhamento proposto

1. Tomaz decide entre migrar, contratar ESM ou reconstruir.
2. A decisão é registrada em issue, ADR ou documento equivalente.
3. O caminho escolhido vira um plano com pré-requisitos, janela, ensaio,
   rollback e critérios de aceite.
4. A execução só começa após backup validado, compatibilidade revisada e
   acesso ao console confirmado.

Proposta de prazo, sujeita à decisão do Tomaz:

- decisão registrada até 31/01/2027;
- execução concluída até 30/04/2027, antes da referência de maio de 2027.

### O que não decidir neste documento

Este documento não escolhe 24.04, ESM ou reconstrução. Ele organiza as opções,
os critérios e as pendências para que a decisão seja tomada pelo responsável de
arquitetura.

## Registro e evidências

Registrar no
[registro de intervenção](07-checklist-e-registro.md):

- pacotes e versões atualizados;
- necessidade e resultado do reboot;
- estado do SSH, k3s, ArgoCD, TLS e rotas;
- falhas, desvios e ações corretivas;
- decisão sobre a evolução do Ubuntu, quando houver.

Não incluir credenciais, chaves, tokens ou conteúdo de Secrets nas evidências.

## Referências

- [Estudo de Ansible — contexto e requisitos](../ansible/01-contexto-e-requisitos.md)
- [Boas práticas de alterações destrutivas](../boas-praticas/09-alteracoes-destrutivas.md)
- [Boas práticas de rollback](../boas-praticas/10-rollback.md)
- [Backup e recuperação](../../ansible/docs/backup-recovery.md)
- [Ciclo de vida do Ubuntu](https://ubuntu.com/about/release-cycle)
- [Ubuntu Pro](https://ubuntu.com/pro)
- [Issue #117](https://github.com/IFPBEsp/APAE-INFRA/issues/117)
