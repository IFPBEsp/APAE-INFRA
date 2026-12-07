# Workflow de lint de Markdown (`markdown-lint.yml`)

> **Arquivo do workflow:** [`.github/workflows/markdown-lint.yml`](../../.github/workflows/markdown-lint.yml)
> **Configuração de lint:** [`.markdownlint.yml`](../../.markdownlint.yml)
> **Guia de padronização:** [`docs/boas-praticas/14-padronizacao-markdown.md`](../boas-praticas/14-padronizacao-markdown.md)
> **Issue de origem:** [APAE-INFRA #189](https://github.com/IFPBEsp/APAE-INFRA/issues/189)

## Objetivo

Validar a formatação de todos os arquivos Markdown do repositório com o `markdownlint-cli2`, garantindo consistência visual, hierarquia correta de cabeçalhos e formatação de listas, tabelas e blocos de código conforme o padrão definido em [`.markdownlint.yml`](../../.markdownlint.yml).

O workflow falha o status do Pull Request caso seja encontrado qualquer erro de formatação, impedindo o merge de documentação fora dos padrões.

## Gatilhos

O workflow é disparado nos seguintes eventos:

```yaml
on:
  pull_request:
    paths:
      - '**/*.md'
      - '.markdownlint.yml'
      - '.markdownlint.yaml'
      - '.github/workflows/markdown-lint.yml'
  push:
    branches:
      - main
      - dev
    paths:
      - '**/*.md'
      - '.markdownlint.yml'
      - '.markdownlint.yaml'
      - '.github/workflows/markdown-lint.yml'
  workflow_dispatch:
```

| Gatilho | Condição |
| --- | --- |
| `pull_request` | Quando o PR altera qualquer `**/*.md`, a configuração de lint ou o próprio workflow. |
| `push` em `main`/`dev` | Quando o push altera os mesmos caminhos, mantendo uma análise de referência na branch principal. |
| `workflow_dispatch` | Execução manual, sem restrição de caminhos. |

Ao contrário do workflow de validação do Terraform, o filtro `paths` aqui é intencional: o lint só é relevante quando há alteração em Markdown ou na configuração. Como este check não é obrigatório para PRs que não alteram documentação, o filtro não bloqueia o merge.

## Inputs

Este workflow não possui inputs. Ele não é reutilizável (`workflow_call`) e o `workflow_dispatch` não expõe parâmetros.

A configuração de lint é feita pelo arquivo [`.markdownlint.yml`](../../.markdownlint.yml) na raiz do repositório:

| Regra | Configuração | Efeito |
| --- | --- | --- |
| `default` | `true` | Todas as regras padrão do markdownlint ativas. |
| `MD013` | `false` | Limite de 80 caracteres por linha desativado. |
| `MD024` | `siblings_only: true` | Títulos repetidos permitidos em seções distintas. |
| `MD025` | `front_matter_title: ""` | Evita falsos positivos com front-matter YAML. |
| `MD033` | `false` | Permite tags HTML pontuais (`<details>`, `<kbd>`, etc.). |

Para atualizar as regras, altere o `.markdownlint.yml` e valide em um PR.

## Secrets

Não há secrets. O workflow apenas verifica a formatação dos arquivos e não utiliza credenciais além do token padrão do repositório.

## Permissões

Permissões declaradas no nível do workflow:

```yaml
permissions:
  contents: read
```

A permissão é a mínima necessária para o checkout. A action `DavidAnson/markdownlint-cli2-action` é referenciada por SHA completo e o checkout usa `persist-credentials: false`.

## Exemplo de uso

### Execução automática em um PR

Crie um Pull Request alterando qualquer arquivo Markdown, por exemplo:

```text
docs/workflows/markdown-lint.md
```

O job `Lint Markdown Files` será executado automaticamente e:

- **aprovado** quando não houver erros de formatação;
- **reprovado** com anotações na aba *Files changed* apontando arquivo, linha e regra violada (ex: `MD009/trailing-spaces`).

### Correção local antes do PR

```bash
# Verificar erros de lint
npx markdownlint-cli2 "**/*.md"

# Corrigir erros automaticamente (onde suportado)
npx markdownlint-cli2 --fix "**/*.md"
```

### Execução manual

Na aba *Actions* do repositório, selecione o workflow **Markdown Lint** e clique em *Run workflow*. Útil para validar o estado atual da branch sem abrir um PR.

### Exemplo de erro que reprova o PR

```text
docs/exemplo.md:12:1 MD009/trailing-spaces Trailing spaces [Expected: 0 or 2; Actual: 3]
```

## Referências

- [Padronização de Markdown](../boas-praticas/14-padronizacao-markdown.md)
- [markdownlint-cli2](https://github.com/DavidAnson/markdownlint-cli2)
- [Regras do markdownlint](https://github.com/DavidAnson/markdownlint/blob/main/doc/Rules.md)
