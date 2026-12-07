# Fluxo de comunicação entre os repositórios

Este documento descreve o caminho percorrido desde um commit em um repositório de aplicação até essa aplicação estar rodando no cluster, e qual o papel do repositório **APAE-INFRA** nesse processo.

## Repositórios envolvidos

- [**APAE**](https://github.com/IFPBEsp/APAE)
- [**APAE-atendimento**](https://github.com/IFPBEsp/APAE-atendimento)
- [**APAE-gestao-escolar**](https://github.com/IFPBEsp/APAE-gestao-escolar)
- [**apae-site-comemorativo**](https://github.com/IFPBEsp/apae-site-comemorativo)
- **APAE-INFRA**

Os quatro primeiros são repositórios de aplicação. Os workflows de cada produto validam seu código. A publicação e a promoção seguem o contrato comum da #106.

## Etapas do fluxo

### 1. Commit no repositório de aplicação

O desenvolvedor abre um PR a partir de uma feature branch em um dos quatro repositórios de aplicação (por exemplo, APAE-atendimento).

### 2. Pipeline de CI (GitHub Actions)

A #106 integrou o contrato de publicação rastreável a partir da `main`. Os produtos participam do fluxo conforme seus workflows e ambientes forem configurados:

1. **PR para a `dev`** — dispara a pipeline de validação da feature: lint, testes, build e validação do Dockerfile.
2. **Promoção do código para `main`** — segue a revisão e os checks aplicáveis no repositório de origem.
3. **Merge na `main`** — dispara a pipeline de build da release: testes finais, build da imagem Docker, scan de segurança e versionamento.

> **Origem da imagem:** a infraestrutura aceita somente imagens do commit atual
> da `main` de cada produto, após as verificações de publicação. `dev`, quando
> usado como nome de ambiente, significa homologação, não a branch do build.

### 3. Push da imagem

A pipeline da `main` chama o workflow reutilizável de publicação do APAE-INFRA,
também referenciado em `@main`. Após build, scan, assinatura e verificação de
proveniência, publica a tag por commit e expõe o digest OCI. O digest identifica
o conteúdo exato que pode ser enviado para a infraestrutura.

### 4. Detecção e atualização do APAE-INFRA

O fluxo preparado usa GitHub Actions: o produto envia um evento
`gitops-image-published` para o Site ou `gitops-release-published` para a
combinação frontend/backend dos demais produtos, somente após a publicação
aprovada. O receptor no
APAE-INFRA confirma o digest no GHCR, autentica a proveniência da `main` e
confere se o commit ainda é o HEAD atual da `main` do produto. Só então prepara
um PR para a `main`, atualizando os digests no overlay `dev` e registrando a
versão candidata. Eventos atrasados de builds antigos são
recusados, inclusive quando o build terminou depois de uma revisão mais nova.

O PR exige revisão e merge humanos; o sync no ArgoCD continua manual. Antes do
merge, confirmar se não houve outra atualização da `main` do produto desde a
abertura do PR. A ativação depende dos overlays, das credenciais e da
publicação dos workflows descritos em
[Publicação a partir da main](workflows/publicacao-main-produtos.md).
Veja também [inputs, credenciais e exemplos de integração](workflows/update-image-overlay.md).

Os caminhos dos overlays de homologação são:

| Produto | Overlay |
| --- | --- |
| APAE | `kubernetes/apae-geral/overlays/dev` |
| APAE-atendimento | `kubernetes/apae-atendimento/overlays/dev` |
| Site Comemorativo | `kubernetes/site-comemorativo/overlays/dev` |
| Gestão Escolar | `kubernetes/gestao-escolar/overlays/dev` |

Os overlays precisam existir em `main`. O receptor aceita apenas `dev`, rejeita
`hml` e `prod` e não recebe caminhos arbitrários no payload. A promoção de
`dev` para `prod` foi integrada pela #106 e preserva a combinação de digests aprovada,
sem novo build.

A publicação real no GHCR e a validação da atualização e promoção são acompanhadas nas [#208](https://github.com/IFPBEsp/APAE-INFRA/issues/208) e [#209](https://github.com/IFPBEsp/APAE-INFRA/issues/209).

A #106 configura sync manual na raiz e nas filhas. A automação de dispatch
executa na branch padrão da INFRA, atualmente `dev`; seus PRs alteram os
registros e overlays na `main`.

### 5. ArgoCD detecta a mudança

O ArgoCD monitora continuamente o repositório APAE-INFRA — e não o GHCR diretamente. Ao identificar que o manifesto mudou (estado do cluster passa a "Out of Sync"), ele reconhece que o estado desejado é diferente do estado atual.

### 6. Aplicação no cluster (padrão App of Apps)

O padrão **App of Apps** usa uma raiz para registrar oito Applications filhas:
uma por produto e ambiente (`dev` ou `prod`). A raiz e as filhas acompanham a
`main` e exigem sync manual. A raiz reconcilia as definições das filhas; cada
filha reconcilia os workloads do seu overlay de forma independente.

A promoção para `prod` é solicitada por um workflow separado e só utiliza
digests de um registro aprovado após homologação. O procedimento e as
evidências de rollback estão em [Releases GitOps](workflows/releases-gitops.md).

## Papel de cada repositório

| Repositório | Responsabilidade |
| --- | --- |
| APAE, APAE-atendimento, APAE-gestao-escolar, apae-site-comemorativo | Código da aplicação, testes e geração da imagem via CI |
| APAE-INFRA | GitOps repo: fonte da verdade do estado do cluster (manifestos), ponto de entrada para o ArgoCD |

## Observação

As aplicações podem depender de serviços e dados compartilhados. A gestão de manifests passa pelo APAE-INFRA. O [estado operacional](visao-geral-arquitetura.md#código-integrado-e-evidências-de-operação) distingue o fluxo versionado dos ensaios e do corte definitivo.
