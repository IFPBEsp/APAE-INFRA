# Workflow de validação da configuração do Renovate (`renovate-config-test.yml`)

> **Arquivo do workflow:** [`.github/workflows/renovate-config-test.yml`](../../.github/workflows/renovate-config-test.yml)
> **Preset compartilhado:** [`default.json`](../../default.json)
> **Configuração do repositório:** [`.github/renovate.json`](../../.github/renovate.json)
> **Issue de origem:** [APAE-INFRA #189](https://github.com/IFPBEsp/APAE-INFRA/issues/189)

## Objetivo

Validar a configuração do Renovate (`default.json` e `.github/renovate.json`) com o `renovate-config-validator` em modo estrito (`--strict`), garantindo que o preset compartilhado e a configuração local estejam sintaticamente corretos e conformes ao schema antes do merge.

O workflow falha o status do Pull Request caso a configuração seja inválida, impedindo a propagação de erros para os repositórios consumidores do preset.

## Gatilhos

O workflow é disparado nos seguintes eventos:

```yaml
on:
  pull_request:
    paths:
      - default.json
      - .github/renovate.json
      - '.github/workflows/renovate-config-test.yml'
  workflow_dispatch:
```

| Gatilho | Condição |
| --- | --- |
| `pull_request` | Quando o PR altera `default.json`, `.github/renovate.json` ou o próprio workflow. |
| `workflow_dispatch` | Execução manual, sem restrição de caminhos. |

O filtro `paths` é intencional: a validação só é relevante quando há alteração na configuração do Renovate. Como este check não é obrigatório para PRs que não alteram esses arquivos, o filtro não bloqueia o merge.

## Inputs

Este workflow não possui inputs. Ele não é reutilizável (`workflow_call`) e o `workflow_dispatch` não expõe parâmetros.

A configuração é fixada no próprio YAML:

| Item | Valor | Descrição |
| --- | --- | --- |
| Runner | `ubuntu-24.04` | Ambiente de execução. |
| Node.js | `22` | Versão utilizada para rodar o validador. |
| Renovate | `44.165.1` | Versão do pacote `renovate` usada no `npx`. |

Para atualizar a versão do Renovate, altere a linha `npx --yes --package renovate@<versão>` no workflow e valide em um PR.

## Secrets

Não há secrets. O validador roda localmente contra os arquivos do repositório, sem acesso à API do Renovate nem a credenciais dos repositórios consumidores.

## Permissões

Permissões declaradas no nível do workflow:

```yaml
permissions:
  contents: read
```

A permissão é a mínima necessária para o checkout. As actions `actions/checkout` e `actions/setup-node` são referenciadas por SHA completo e o checkout usa `persist-credentials: false`.

## Exemplo de uso

### Execução automática em um PR

Abra um Pull Request alterando o preset compartilhado, por exemplo:

```text
default.json
```

O job `Validate Renovate configuration` será executado e:

- **aprovado** quando a configuração for válida em modo estrito;
- **reprovado** com o log do `renovate-config-validator` apontando o erro (campo inválido, valor fora do schema, etc.).

### Validação local antes do PR

```bash
npx --yes --package renovate@44.165.1 renovate-config-validator \
  --strict default.json .github/renovate.json
```

O mesmo comando é executado pelo CI. O modo `--strict` trata avisos como erros.

### Execução manual

Na aba *Actions* do repositório, selecione o workflow **Validate Renovate Configuration** e clique em *Run workflow*. Útil para validar o estado atual da branch sem abrir um PR.

### Exemplo de falha que reprova o PR

```text
ERROR: default.json - Invalid configuration found: "prConcurrentLimit" must be integer
```

## Arquivos validados

| Arquivo | Papel |
| --- | --- |
| `default.json` | Preset compartilhado lido pelos repositórios consumidores via `local>IFPBEsp/APAE-INFRA`. |
| `.github/renovate.json` | Configuração do próprio APAE-INFRA, que estende o preset local. |

## Referências

- [Padronização de dependências com Renovate](renovate.md)
- [renovate-config-validator](https://docs.renovatebot.com/config-validation/)
- [Schema do Renovate](https://docs.renovatebot.com/renovate-schema.json)
