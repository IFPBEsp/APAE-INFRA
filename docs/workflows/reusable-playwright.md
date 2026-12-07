# Workflow reutilizável de testes E2E com Playwright

## Objetivo

O workflow `.github/workflows/reusable-playwright.yml` padroniza a execução de testes ponta a ponta (E2E) com [Playwright](https://playwright.dev/) nos repositórios da APAE. Ele cuida de:

- instalar as dependências do projeto com `npm ci` ou `pnpm install --frozen-lockfile`;
- instalar os navegadores do Playwright com cache de `~/.cache/ms-playwright`;
- repassar variáveis de ambiente e segredos de teste com segurança;
- dividir a suíte em vários runners (*sharding*) e mesclar os relatórios;
- publicar o relatório HTML, os *traces*, as screenshots e os vídeos mesmo quando os testes falham.

## Como utilizar

No repositório da aplicação, adicione um job que chama o workflow reutilizável. O caso típico é rodar os testes E2E depois do CI do frontend, usando `needs`:

```yaml
name: CI

on:
  pull_request:
    branches:
      - dev
      - main

permissions:
  contents: read

jobs:
  build:
    uses: IFPBEsp/APAE-INFRA/.github/workflows/frontend-ci.yml@main
    with:
      working-directory: apps/apae

  e2e:
    needs: [build]
    uses: IFPBEsp/APAE-INFRA/.github/workflows/reusable-playwright.yml@main
    permissions:
      contents: read
    with:
      working-directory: apps/apae
      browsers: chromium
```

O projeto chamado precisa ter `@playwright/test` nas `devDependencies`, um lockfile versionado e um `playwright.config` no `working-directory`. Em monorepos com npm ou pnpm workspaces, o executável do Playwright é procurado no `node_modules/.bin` do `working-directory` e também no do diretório de instalação (a raiz do workspace).

O `needs: [build]` só define a ordem e impede que o E2E rode se o CI do frontend falhar. O job E2E roda em **outro runner** e não recebe nada que o job `build` gerou, como a pasta `.next`. Por isso, a aplicação testada precisa vir de uma de duas fontes:

- **build no próprio job E2E:** o `webServer` do `playwright.config` gera o build e sobe a aplicação. Veja o exemplo em [Ciclo de vida da aplicação](#ciclo-de-vida-da-aplicação-webserver-ou-url-externa);
- **aplicação já implantada:** informe a URL em `base-url`.

O workflow não baixa artefatos de outros jobs.

### Exemplo completo

```yaml
  e2e:
    needs: [build]
    uses: IFPBEsp/APAE-INFRA/.github/workflows/reusable-playwright.yml@main
    permissions:
      contents: read
    with:
      working-directory: apps/apae
      node-version: "22"
      browsers: chromium, firefox
      test-command: pnpm exec playwright test --project=chromium --project=firefox
      shard-total: 3
      retention-days: 14
      test-env: |
        E2E_USER=usuario.teste@example.org
        FEATURE_AGENDA=true
    secrets:
      E2E_SECRET_ENV: |
        E2E_PASSWORD=${{ secrets.E2E_PASSWORD }}
        API_TOKEN=${{ secrets.E2E_API_TOKEN }}
```

## Inputs

| Input | Tipo | Padrão | Descrição |
| --- | --- | --- | --- |
| `working-directory` | `string` | `.` | Diretório do projeto Playwright, relativo à raiz do repositório. |
| `package-manager` | `string` | `detect` | `detect`, `pnpm` ou `npm`. Em `detect`, usa o lockfile do `working-directory` ou, na falta dele, o da raiz (monorepo). |
| `node-version` | `string` | `22` | Versão do Node.js. |
| `browsers` | `string` | `chromium` | `chromium`, `firefox`, `webkit` (separados por espaço ou vírgula) ou `all`. |
| `test-command` | `string` | `playwright test` | Comando de execução. O `node_modules/.bin` do projeto já está no `PATH`. |
| `base-url` | `string` | `""` | URL de uma aplicação já implantada, exportada como `PLAYWRIGHT_BASE_URL`. |
| `test-env` | `string` | `""` | Variáveis **não sensíveis**, `CHAVE=valor`, uma por linha. |
| `shard-total` | `number` | `1` | Quantidade de runners paralelos, de 1 a 10. |
| `report-path` | `string` | `playwright-report` | Pasta do relatório HTML, relativa ao `working-directory`. |
| `results-path` | `string` | `test-results` | Pasta de traces, screenshots e vídeos, relativa ao `working-directory`. |
| `artifact-prefix` | `string` | `playwright` | Prefixo dos artefatos. Altere ao chamar o workflow mais de uma vez no mesmo run. |
| `retention-days` | `number` | `7` | Dias de retenção do relatório e dos resultados, de 1 a 90. |
| `timeout-minutes` | `number` | `30` | Tempo máximo de cada job de testes, de 1 a 120. |

| Secret | Obrigatório | Descrição |
| --- | --- | --- |
| `E2E_SECRET_ENV` | Não | Variáveis **sensíveis**, `CHAVE=valor`, uma por linha. Os valores são mascarados nos logs. |

## Artefatos gerados

| Artefato | Quando | Conteúdo | Retenção |
| --- | --- | --- | --- |
| `<prefixo>-report` | Sempre | Relatório HTML gerado pelo workflow, com os traces e screenshots das falhas (mesclado, quando há sharding). | `retention-days` |
| `<prefixo>-results` | Sempre, se a pasta existir | Traces, screenshots e vídeos. Com sharding, um por shard: `<prefixo>-results-<n>`. | `retention-days` |
| `<prefixo>-blob-<n>` | Apenas com sharding | Blob report intermediário de cada shard. | 1 dia |

O relatório HTML não depende dos reporters do `playwright.config`. O workflow sempre executa os testes com `--reporter=list,blob`: o `list` mostra o andamento no log, e o blob guarda os resultados. Depois dos testes, mesmo quando eles falham, o workflow converte o blob em HTML no `report-path` com `playwright merge-reports`. Com sharding, essa conversão acontece no job `merge-reports`. Como `--reporter` na linha de comando substitui os reporters do `playwright.config`, reporters extras do projeto (por exemplo, JUnit) não são gerados no CI.

Os uploads usam `if: always()`, então os artefatos ficam disponíveis justamente quando os testes quebram. Para abrir o relatório localmente, baixe o artefato e rode `npx playwright show-report <pasta>`; para um trace, `npx playwright show-trace <arquivo>.zip` ou [trace.playwright.dev](https://trace.playwright.dev/).

Para que existam traces e screenshots nas falhas, configure o projeto, por exemplo:

```js
use: {
  trace: 'on-first-retry',
  screenshot: 'only-on-failure',
},
```

## Decisões de projeto

As decisões abaixo respondem às questões levantadas na issue #158.

### Estratégia de execução: runner nativo com cache

O workflow roda em `ubuntu-24.04` com `actions/setup-node` e cache de `~/.cache/ms-playwright`, em vez do container `mcr.microsoft.com/playwright`.

- **Versão sempre alinhada ao projeto:** os navegadores são instalados pelo próprio `playwright` do lockfile do projeto. Com o container, a tag da imagem precisaria acompanhar manualmente a versão de `@playwright/test` de cada repositório, e uma diferença entre as duas quebra a execução.
- **Sem baixar a imagem a cada job:** a imagem oficial tem de 1,5 GB a 2 GB. No runner nativo, a VM começa na hora e os navegadores vêm do cache.
- **Mesma base dos outros workflows:** a detecção de `npm`/`pnpm`, o suporte a monorepo e o cache de dependências seguem o [workflow de CI para frontends](frontend-ci.md).
- **Serviços locais:** o `webServer` do Playwright e `services:` do job funcionam sem configuração de rede extra.

A chave do cache é `playwright-<SO>-<arquitetura>-<versão do Playwright>-<navegadores>`. Em um cache hit, o workflow roda apenas `playwright install-deps`, porque as bibliotecas do sistema operacional ficam fora de `~/.cache/ms-playwright`. Em um cache miss, roda `playwright install --with-deps`. Atualizar o Playwright gera uma chave nova automaticamente.

O risco do runner nativo é uma atualização da imagem do GitHub quebrar dependências do sistema. Para reduzi-lo, o workflow fixa `ubuntu-24.04` em vez de `ubuntu-latest` e sempre executa `install-deps`.

### Ciclo de vida da aplicação: `webServer` ou URL externa

O workflow aceita os dois modos, e a escolha fica no `playwright.config` do projeto:

- **`webServer` (padrão):** o Playwright gera o build e sobe a aplicação no próprio job E2E antes dos testes. Bom para PRs.
- **URL externa:** com `base-url`, o workflow exporta `PLAYWRIGHT_BASE_URL`. Bom para validar homologação depois de um deploy.

Configuração que suporta os dois modos, para uma aplicação Next.js:

```js
const externalBaseURL = process.env.PLAYWRIGHT_BASE_URL;

export default defineConfig({
  use: { baseURL: externalBaseURL || 'http://127.0.0.1:3000' },
  webServer: externalBaseURL
    ? undefined
    : {
        // O build é gerado aqui porque o job E2E não recebe a .next do job de build.
        command: process.env.CI ? 'pnpm build && pnpm start' : 'pnpm dev',
        url: 'http://127.0.0.1:3000',
        reuseExistingServer: !process.env.CI,
        timeout: 180_000,
      },
});
```

As variáveis de `test-env` e `E2E_SECRET_ENV` chegam ao processo do Playwright e, por consequência, ao comando do `webServer`. É por elas que se passam ao build as variáveis `NEXT_PUBLIC_*` de que ele precisar.

### Paralelismo e sharding

Basta informar `shard-total`. O workflow:

1. gera uma matriz com um job por shard;
2. acrescenta `--reporter=list,blob --shard=<n>/<total>` ao final do `test-command`;
3. publica o blob report de cada shard;
4. mescla os blobs em um único relatório HTML (`<prefixo>-report`) no job `merge-reports`, com a mesma versão do Playwright do projeto.

O workflow acrescenta argumentos ao final do `test-command`: `--reporter=list,blob` sempre, e `--shard` quando há sharding. Por isso, o comando precisa repassá-los ao `playwright test`. `playwright test`, `pnpm exec playwright test` e `pnpm run e2e` repassam. Com `npm run`, inclua `--`: `npm run test:e2e --`. A matriz usa `fail-fast: false`, então todos os shards rodam até o fim mesmo que algum falhe.

Use sharding só quando a suíte demorar mais do que alguns minutos. Cada shard instala dependências e navegadores de novo, e para suítes pequenas isso custa mais tempo de CI do que economiza.

### Repasse de segredos e variáveis

O workflow usa **mapeamento explícito**, não `secrets: inherit`:

- variáveis não sensíveis vão em `test-env`;
- variáveis sensíveis vão no secret `E2E_SECRET_ENV`, montado pelo chamador só com os segredos que os testes realmente usam.

Com `secrets: inherit`, todos os segredos do repositório seriam entregues ao workflow, e mesmo assim ele não conseguiria lê-los sem declarar cada nome. Com o mapeamento explícito, fica visível no repositório da aplicação quais segredos os testes recebem.

Proteções aplicadas:

- cada valor de `E2E_SECRET_ENV` é registrado com `::add-mask::` antes de qualquer saída;
- as variáveis são entregues apenas ao processo de teste (via `env`), sem `GITHUB_ENV`, e não ficam visíveis aos passos seguintes;
- chaves que alteram o ambiente de execução são rejeitadas: `PATH`, `HOME`, `NODE_OPTIONS`, `NODE_PATH`, `LD_*`, `BASH_*`, `GITHUB_*`, `RUNNER_*`, `ACTIONS_*`, `CI` e as variáveis `PLAYWRIGHT_*` controladas pelo workflow;
- nenhum input é interpolado com `${{ }}` dentro de scripts, apenas repassado por `env`.

Segredos do GitHub não chegam a workflows disparados por PRs de forks. Nesses PRs, `E2E_SECRET_ENV` chega vazio, e os testes que dependem de credenciais devem ser pulados ou executados apenas em `push`.

### Cota e retenção de artefatos

- relatório e resultados: **7 dias** por padrão (`retention-days`), suficiente para depurar a falha de um PR. Use até 14 dias para execuções em `main` ou homologação, quando o histórico for útil;
- blob reports intermediários do sharding: **1 dia**, porque só servem para o merge;
- `test-results` só é publicado se existir. Com `trace: 'on-first-retry'` e `screenshot: 'only-on-failure'`, ele só tem conteúdo quando algo falha, o que reduz o consumo de armazenamento.

## Permissões

O workflow declara `permissions: contents: read` no topo e em cada job. O job `plan` não recebe permissão nenhuma (`permissions: {}`). O checkout usa `persist-credentials: false`, e todas as actions estão fixadas por SHA.

## Validação

- **Smoke test:** `.github/workflows/playwright-smoke.yml` chama o workflow reutilizável sobre o projeto mínimo de `tests/fixtures/playwright-smoke`, em dois modos: execução única com `playwright test` e sharding em 2 runners com `npm run test:e2e --` e merge do relatório. O teste também confirma que `test-env` chega ao processo do Playwright. Ele roda em PRs que alteram o workflow ou o fixture, e por `workflow_dispatch`.
- **Testes de contrato:** `tests/test_playwright_workflow.py` executa os scripts do workflow com entradas válidas e inválidas: validação de inputs, matriz de shards, normalização de navegadores, mascaramento de segredos, bloqueio de variáveis reservadas e argumentos de sharding. Também verifica as permissões, a fixação por SHA e os uploads com `if: always()`.

Para rodar o fixture localmente:

```bash
cd tests/fixtures/playwright-smoke
npm ci
npx playwright install --with-deps chromium
npx playwright test
```
