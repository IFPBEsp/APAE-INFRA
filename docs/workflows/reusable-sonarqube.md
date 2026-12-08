# Workflows Reutilizáveis de Análise de Código (SonarQube)

## Objetivo

Os workflows reutilizáveis de SonarQube centralizam a análise estática de código, acompanhamento de dívida técnica, vulnerabilidades, code smells e cobertura de testes para os repositórios da organização APAE.

Para atender à diversidade de tecnologias dos projetos de produto, a solução é componentizada em dois workflows:

1. `.github/workflows/reusable-sonarqube-maven.yml`: Análise para aplicações Java que utilizam Apache Maven (ex: API/backend da APAE).
2. `.github/workflows/reusable-sonarqube-node.yml`: Análise para aplicações JavaScript / TypeScript utilizando `npm` ou `pnpm` (ex: frontends e portais).

Ambos os workflows realizam a verificação obrigatória de **Quality Gate**, falhando a pipeline de integração contínua (CI) caso os critérios mínimos de qualidade e cobertura definidos com o time de QA não sejam atingidos.

---

## Arquitetura de Execução (SonarQube Server + Self-Hosted Runner)

Os workflows executam em **runners self-hosted** com as labels `[self-hosted, linux, x64, sonar-private]`, permitindo acesso direto à instância privada do **SonarQube Server** na rede interna (via VPN/Pritunl), sem expor o servidor na internet pública.

---

## 1. Workflow Java / Maven (`reusable-sonarqube-maven.yml`)

### Inputs

| Input | Descrição | Obrigatório | Padrão |
| --- | --- | --- | --- |
| `project-key` | Chave única do projeto no SonarQube | Sim | - |
| `sonar-host-url` | URL do servidor SonarQube (ex: `${{ vars.SONAR_HOST_URL }}`) | Sim | - |
| `working-directory` | Caminho do subdiretório onde está localizado o `pom.xml` | Não | `.` |
| `java-version` | Versão do JDK utilizada para build e scan | Não | `21` |

### Secrets

| Secret | Descrição | Obrigatório |
| --- | --- | --- |
| `SONAR_TOKEN` | Token de autenticação gerado no SonarQube Server | Sim |

---

## 2. Workflow Node.js / TypeScript (`reusable-sonarqube-node.yml`)

### Inputs

| Input | Descrição | Obrigatório | Padrão |
| --- | --- | --- | --- |
| `project-key` | Chave única do projeto no SonarQube | Sim | - |
| `sonar-host-url` | URL do servidor SonarQube (ex: `${{ vars.SONAR_HOST_URL }}`) | Sim | - |
| `working-directory` | Caminho do subdiretório onde está o `package.json` | Não | `.` |
| `node-version` | Versão do Node.js | Não | `22` |
| `run-tests` | Executa suíte de testes com cobertura (`--coverage`) antes do scan | Não | `true` |

### Secrets

| Secret | Descrição | Obrigatório |
| --- | --- | --- |
| `SONAR_TOKEN` | Token de autenticação gerado no SonarQube Server | Sim |

---

## Exemplos de Uso nos Repositórios de Produto

Cada repositório chamador ("caller") precisa apenas de um arquivo enxuto em `.github/workflows/sonar.yml`, referenciando o workflow reutilizável correspondente e utilizando a variável `vars.SONAR_HOST_URL` (ou o valor direto) e o secret `secrets.SONAR_TOKEN`.

### 1. Repositório `IFPBEsp/APAE` (Monorepo com Backend Java e Frontend React)

Arquivo `.github/workflows/sonar.yml` no repositório `APAE`:

```yaml
name: SonarQube Analysis

on:
  push:
    branches: [main, dev]
  pull_request:
    branches: [main, dev]

permissions:
  contents: read

jobs:
  sonar-backend:
    name: Backend Analysis
    uses: IFPBEsp/APAE-INFRA/.github/workflows/reusable-sonarqube-maven.yml@dev
    with:
      project-key: "apae-geral-backend"
      sonar-host-url: ${{ vars.SONAR_HOST_URL }}
      working-directory: "apps/api"
      java-version: "21"
    secrets:
      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}

  sonar-frontend:
    name: Frontend Analysis
    uses: IFPBEsp/APAE-INFRA/.github/workflows/reusable-sonarqube-node.yml@dev
    with:
      project-key: "apae-geral-frontend"
      sonar-host-url: ${{ vars.SONAR_HOST_URL }}
      working-directory: "apps/apae"
      node-version: "22"
    secrets:
      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}
```

### 2. Repositório `IFPBEsp/apae-site-comemorativo` (Frontend / Estático)

Arquivo `.github/workflows/sonar.yml`:

```yaml
name: SonarQube Analysis

on:
  push:
    branches: [dev, main]
  pull_request:
    branches: [dev, main]

permissions:
  contents: read

jobs:
  sonar-frontend:
    name: Frontend Analysis (Node)
    uses: IFPBEsp/APAE-INFRA/.github/workflows/reusable-sonarqube-node.yml@dev
    with:
      project-key: "apae-site-comemorativo"
      sonar-host-url: ${{ vars.SONAR_HOST_URL }}
      working-directory: "."
      node-version: "22"
    secrets:
      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}
```

### 3. Repositórios `IFPBEsp/APAE-atendimento` e `IFPBEsp/APAE-gestao-escolar`

Para serviços em Java/Maven e/ou Node.js, adapte `project-key` e `working-directory` conforme a estrutura do repositório:

```yaml
name: SonarQube Analysis

on:
  push:
    branches: [dev, main]
  pull_request:
    branches: [dev, main]

permissions:
  contents: read

jobs:
  sonar-backend:
    name: Backend Analysis
    uses: IFPBEsp/APAE-INFRA/.github/workflows/reusable-sonarqube-maven.yml@dev
    with:
      project-key: "apae-atendimento-backend"
      sonar-host-url: ${{ vars.SONAR_HOST_URL }}
      working-directory: "backend/atendimento"
      java-version: "21"
    secrets:
      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}

  sonar-frontend:
    name: Frontend Analysis
    uses: IFPBEsp/APAE-INFRA/.github/workflows/reusable-sonarqube-node.yml@dev
    with:
      project-key: "apae-atendimento-frontend"
      sonar-host-url: ${{ vars.SONAR_HOST_URL }}
      working-directory: "frontend/atendimento-app"
      node-version: "22"
    secrets:
      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}
```

---

## Execução Local do Scanner Antes do PR

Com a VPN (`pritunl-client`) conectada à rede do SonarQube Server, os desenvolvedores podem rodar a análise localmente:

### Stack Java / Maven

```bash
./mvnw clean verify sonar:sonar \
  -Dsonar.projectKey="<SUA_PROJECT_KEY>" \
  -Dsonar.host.url="<URL_DO_SONARQUBE_SERVER>" \
  -Dsonar.token="<SEU_SONAR_TOKEN>"
```

### Stack Node / TS

Instalar globalmente o sonar-scanner ou via npx:

```bash
npm test -- --coverage
npx sonar-scanner \
  -Dsonar.projectKey="<SUA_PROJECT_KEY>" \
  -Dsonar.sources="src" \
  -Dsonar.host.url="<URL_DO_SONARQUBE_SERVER>" \
  -Dsonar.token="<SEU_SONAR_TOKEN>"
```

---

## Gestão de Credenciais

- **Criação do Token**: Gerado no SonarQube Server em `My Account` > `Security` > `Generate Tokens` (tipo: Global Analysis Token ou Project Analysis Token).
- **Configuração no GitHub**:
  - `SONAR_TOKEN` (Secret): cadastrar na organização `IFPBEsp` (ou em cada repositório) em `Settings` > `Secrets and variables` > `Actions` > `Secrets`.
  - `SONAR_HOST_URL` (Variable): cadastrar em `Settings` > `Secrets and variables` > `Actions` > `Variables` com a URL interna do SonarQube Server (ex: `http://<IP_OU_HOST>:9000`).
