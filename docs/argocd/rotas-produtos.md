# Rotas dos produtos no hostname compartilhado

A [#113](https://github.com/IFPBEsp/APAE-INFRA/issues/113) usa o Gateway
HTTPS da [#112](tls-gateway.md) e os Services das
[Applications da #92](validacao-applications-overlays.md). O hostname
temporário é `apae-143-95-170-25.sslip.io`.

## Matriz de roteamento

| Host | Prefixo HTTPS | HTTPRoute em `apae-dev` | Service em `apae-dev` | Path entregue |
| --- | --- | --- | --- | --- |
| `apae-143-95-170-25.sslip.io` | `/apae-geral`, incluindo `/apae-geral/api/*` | `apae-geral` | `apae:3000` | Integral |
| `apae-143-95-170-25.sslip.io` | `/gestao-escolar/api` | `gestao-escolar` | `gestao-escolar-backend:8080` | Integral |
| `apae-143-95-170-25.sslip.io` | `/gestao-escolar` | `gestao-escolar` | `gestao-escolar-frontend:3000` | Integral |
| `apae-143-95-170-25.sslip.io` | `/site-comemorativo` | `site-comemorativo` | `site-comemorativo:3000` | Integral |
| `apae-143-95-170-25.sslip.io` | `/atendimento`, incluindo `/atendimento/api/*` | `apae-atendimento` (overlay `dev-public`) | `atendimento-app:3000` | Integral até o Next.js |

As rotas usam `parentRefs` para `nginx-gateway/apae-gateway`, seção `https`.
O listener autoriza HTTPRoutes por meio do label de nome do namespace
`apae-dev`. Os Services estão no namespace das respectivas rotas, portanto
as referências aos backends são locais. O listener HTTP continua com o
redirect para HTTPS e o desafio ACME da #112.

- **APAE Geral.** O Next.js usa `basePath: /apae-geral` e atende os Route
  Handlers no mesmo prefixo. O frontend usa internamente
  `API_URL=http://api:8080/apae-geral/api`. O Service Spring `api` e o
  Service `management-app` ficam fora das referências de roteamento público.
- **Gestão Escolar.** O Next.js usa `basePath: /gestao-escolar` e o argumento
  de build `NEXT_PUBLIC_API_URL=/gestao-escolar/api`. O Spring configura
  `server.servlet.context-path=/gestao-escolar` e mapeia controllers sob
  `/api`. O prefixo mais específico direciona a API ao Spring e o mais amplo
  direciona páginas e assets ao Next.js. `PathPrefix` compara segmentos,
  portanto `/gestao-escolar/api-v2` fica na regra de frontend. O overlay
  configura `SERVER_FORWARD_HEADERS_STRATEGY=native` para o Tomcat considerar
  o HTTPS original informado pelo Gateway na avaliação da origem.
- **Site Comemorativo.** A imagem usa `NEXT_PUBLIC_BASE_PATH=/site-comemorativo`
  e seus links para o APAE Geral usam `NEXT_PUBLIC_URL_APAE=/apae-geral`.
  Páginas, assets e handlers de API seguem o mesmo prefixo.
- **Atendimento.** As três mudanças estão integradas na cópia local da
  `main` do produto, revisão `08cac6c`. O Next.js usa `basePath: /atendimento`
  e encaminha `/atendimento/api/*` para o backend Spring, substituindo
  `/atendimento/api` por `/atendimento`. O Gateway encaminha todo o prefixo
  para `atendimento-app`. A ativação depende da validação da imagem no
  Kubernetes, descrita abaixo.
  [#449](https://github.com/IFPBEsp/APAE-atendimento/issues/449),
  [#450](https://github.com/IFPBEsp/APAE-atendimento/issues/450),
  [#451](https://github.com/IFPBEsp/APAE-atendimento/issues/451).

## Revisão e sincronização GitOps

1. Revisar o PR e os checks de lint e GitOps. Os testes renderizam os overlays
   das Applications e conferem hostname, listener, regras de prefixo,
   Services e a disponibilidade da rota do Atendimento somente no overlay
   `dev-public`.

   ```bash
   PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_gateway_projects.py' -v
   kubectl kustomize kubernetes/infra/nginx-gateway-tls/production
   for produto in apae-geral gestao-escolar site-comemorativo apae-atendimento; do
     kubectl kustomize "kubernetes/$produto/overlays/dev"
   done
   kubectl kustomize kubernetes/apae-atendimento/overlays/dev-public
   ```

2. Integrar a revisão aprovada à `main` e aplicar o bootstrap da revisão que
   inclui o [PR #133](https://github.com/IFPBEsp/APAE-INFRA/pull/133).
   Confirmar que a raiz e as Applications de produto estão em sync manual
   conforme o #133. Para validar um PR antes da integração, seguir o
   [procedimento de revisão fixada da #92](validacao-applications-overlays.md)
   em janela acordada, mantendo a sincronização manual e registrando o SHA.
3. Confirmar o modo cluster e a disponibilidade dos CRDs e do TLS da #112.
   Reaplicar o [bootstrap do Argo CD](../../ansible/docs/argocd-bootstrap-recovery.md)
   e verificar no AppProject `apae` em execução, antes de sincronizar os
   produtos, se `spec.namespaceResourceWhitelist` inclui `HTTPRoute` no grupo
   `gateway.networking.k8s.io` e `NetworkPolicy` no grupo `networking.k8s.io`.

   ```bash
   kubectl -n argocd get appproject apae -o \
     'jsonpath={range .spec.namespaceResourceWhitelist[*]}{.group}{"/"}{.kind}{"\n"}{end}'
   ```

   Sincronizar manualmente a Application `nginx-gateway` e conferir o listener
   `https` programado.
   Sincronizar `apae-root` manualmente para registrar as definições das filhas
   e conferir o overlay, namespace e revisão de cada Application.
4. Disponibilizar os digests aprovados, configurações, segredos e réplicas
   para a janela de validação. Os overlays versionados declaram zero réplicas.
   Revisar o diff e sincronizar cada Application manualmente, por produto,
   com prune desativado. Se a janela exigir liberar o hostname somente
   depois de validar os pods, sincronizar NetworkPolicies e ConfigMaps
   antes dos Deployments e sincronizar os Services antes da HTTPRoute.
   Confirmar o rollout, os valores de ambiente dos
   backends e os EndpointSlices prontos antes de liberar ou testar a rota.
5. Conferir a entrada do Gateway nas condições de cada HTTPRoute. O comando
   a seguir exige um único parent com o controlador esperado e condições da
   geração atual. `Accepted` e `ResolvedRefs` comprovam o vínculo e a
   resolução dos objetos. A disponibilidade HTTP é verificada em seguida.

   ```bash
   set -o pipefail
   kubectl -n apae-dev get httproute apae-geral gestao-escolar site-comemorativo -o json |
     jq -e '
       .items | length == 3 and all(.[];
         .metadata.generation as $generation
         | [.status.parents[]?
            | select(.parentRef.name == "apae-gateway"
                and .parentRef.namespace == "nginx-gateway"
                and .parentRef.sectionName == "https"
                and .controllerName == "gateway.nginx.org/nginx-gateway-controller")]
         | length == 1 and (
             .[0].conditions | map(select(.status == "True" and .observedGeneration == $generation))
             | map(.type) | index("Accepted") != null and index("ResolvedRefs") != null
           )
       )'
   ```

### Retirar uma rota

1. Reverter a inclusão da HTTPRoute na revisão aprovada. Para o Atendimento,
   voltar o path de `apae-atendimento-dev` de `dev-public` para `dev` e
   sincronizar a raiz manualmente. Confirmar no diff da filha que a HTTPRoute
   aparece como recurso a remover.
2. Selecionar somente a HTTPRoute na Application filha e executar o sync
   manual com prune. Por exemplo, para o Atendimento:

   ```bash
   argocd app sync apae-atendimento-dev --prune \
     --resource gateway.networking.k8s.io:HTTPRoute:apae-atendimento
   kubectl -n apae-dev get httproute apae-atendimento --ignore-not-found
   ```

3. Confirmar a ausência da rota e que o prefixo deixou de encaminhar ao
   produto. Se o rollback também reverter configuração ou imagem, revisar
   esse diff e sincronizar os recursos correspondentes com prune desativado.

### Reverter NetworkPolicies seletivamente

Se uma NetworkPolicy interromper um fluxo autorizado, retirar primeiro a
HTTPRoute do produto pelo procedimento acima. Confirmar que o prefixo
público deixou de encaminhar tráfego e manter a rota fechada durante a
correção.

1. Identificar a política e o fluxo afetados pela
   [matriz de comunicação](../seguranca-gateway/matriz-comunicacao-cluster.md).
   Em uma revisão aprovada, restaurar a última versão funcional da política
   ou corrigir os seletores, origens e portas envolvidos. Manter as demais
   políticas do produto e do namespace.
2. Revisar o diff da Application filha e sincronizar manualmente apenas a
   NetworkPolicy afetada, selecionando
   `networking.k8s.io:NetworkPolicy:<nome-da-politica>`. Usar prune somente
   se a revisão aprovada remover esse recurso específico e conferir sua
   ausência no namespace antes de prosseguir.
3. Com a entrada pública ainda fechada, confirmar que os fluxos necessários
   voltaram a funcionar e que os acessos proibidos continuam bloqueados.
   Repetir o aceite em janela de acesso restrito, pelo HTTPS definitivo,
   antes de reabrir ao público. Registrar a política, a revisão, os digests
   e os resultados dos dois tipos de fluxo.

### Conferir a configuração dos pods

As configurações de ativação da Gestão Escolar e do Atendimento entram via
`envFrom`. O Argo CD sincroniza os ConfigMaps na wave `-1`, antes dos
Deployments. O Kustomize replica os valores de ativação para as anotações
do template dos pods, o que dispara um rollout quando eles mudam. Depois
do sync, conferir o rollout e os valores públicos no ambiente dos novos pods:

```bash
kubectl -n apae-dev rollout status deployment/gestao-escolar-backend --timeout=3m
kubectl -n apae-dev exec deployment/gestao-escolar-backend -- \
  printenv SERVER_FORWARD_HEADERS_STRATEGY

# Na janela de ativação do overlay dev-public do Atendimento:
kubectl -n apae-dev rollout status deployment/atendimento --timeout=3m
kubectl -n apae-dev exec deployment/atendimento -- \
  printenv FRONT_END_URL JWT_COOKIE_SECURE
```

Conferir `native` na Gestão Escolar e a origem HTTPS aprovada seguida de
`true` no Atendimento. Se a janela alterar outras variáveis consumidas por
`envFrom`, programar a recriação dos pods após sincronizar o ConfigMap e
confirmar os valores efetivos antes de liberar o tráfego.

### Namespace do corte definitivo

O alvo proposto para o corte da [#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169)
é `apae-prod`, namespace das Applications de produção do #133. A #169
deve confirmar essa escolha no plano aprovado. Nesta revisão, o listener
HTTPS aceita rotas de `apae-dev`, e `dev-public` habilita Atendimento
apenas nesse ambiente. Para o corte em `apae-prod`, revisar juntos a
admissão do namespace no listener, as HTTPRoutes e os Services locais dos
overlays de produção e as políticas aplicáveis ao mesmo namespace. Manter
um único conjunto de rotas para cada par hostname e prefixo no corte.

### Condições para ativar a entrada pública e o rate limit por IP

Liberar a entrada pública e ativar o rate limit por IP da
[#115](https://github.com/IFPBEsp/APAE-INFRA/issues/115) somente após validar
os produtos com as imagens reais nos digests aprovados, pelo hostname HTTPS
definitivo e com a topologia efetiva do Gateway. Usar uma janela de acesso
restrito para o aceite e registrar as evidências por produto.

- Conferir a origem observada pelo Gateway com um cliente de IP de saída
  conhecido e validar as origens HTTP aceitas e rejeitadas pela aplicação,
  incluindo `Origin` e o preflight onde se aplicar.
- Conferir os cabeçalhos de origem no Gateway e nos proxies intermediários.
  Validar a remoção de `Forwarded`, `X-Forwarded-For` e
  `X-Forwarded-Prefix` e os valores observados de `X-Real-IP`,
  `X-Forwarded-Proto` e `X-Forwarded-Host`. Usar para o rate limit o IP
  de origem validado no Gateway.
- Exercitar os fluxos autorizados e bloqueados da
  [matriz de comunicação](../seguranca-gateway/matriz-comunicacao-cluster.md),
  incluindo a conectividade exigida pelas aplicações e a negativa de acesso
  direto aos serviços internos.

Consultar as
[evidências de origem no Gateway](../seguranca-gateway/evidencias-origem-gateway.md#aceite-com-os-produtos)
para preparar o aceite com os produtos.

## Validação funcional e evidências

Executar no hostname compartilhado com TLS válido. Usar contas e dados de
teste. Registrar data, revisão Argo CD, digest por produto, situação do
listener e das rotas, código HTTP e resultado observado. Sanitizar capturas
para remover tokens, valores de cookies, credenciais e dados pessoais.

Antes dos testes de upload, sincronizar as políticas do
[PR #182](https://github.com/IFPBEsp/APAE-INFRA/pull/182) junto às rotas do
ambiente de validação. Conferir a admissão das políticas, os headers e o
comportamento com imagens reais. Testar arquivos pequenos, próximos do
teto e acima dele e registrar o resultado de upload e download, incluindo
os casos esperados de `413`. Para o Atendimento, validar o teto multipart e
o rollout do backend na mesma janela de ativação de `dev-public`.

| Produto | Navegação, redirects e assets | API e autenticação |
| --- | --- | --- |
| APAE Geral | Abrir `/apae-geral` sem sessão, conferir o redirect para `/apae-geral/auth/login` e carregar os assets `/apae-geral/_next/static/…`. Abrir uma página interna após login. | Validar `POST /apae-geral/api/auth/login` e uma API protegida pelos Route Handlers. Conferir identidade, logout, expiração do cookie e negativa da API sem sessão. |
| Gestão Escolar | Abrir `/gestao-escolar`, navegar pelo frontend e confirmar assets sob o prefixo. | Observar no navegador `POST /gestao-escolar/api/auth/login` com a origem pública e JWT. Consultar `GET /gestao-escolar/api/turmas` com conta de teste autorizada, comparar com a chamada anônima (`401`) e repetir após logout pelo navegador. |
| Site Comemorativo | Abrir `/site-comemorativo`, navegar para `/site-comemorativo/pages/30anos`, carregar a imagem `/site-comemorativo/logo-30anos.png` e seguir o link para o Geral. | Consultar `GET /site-comemorativo/api/testimonials?page=1&limit=2` e conferir `currentPage` e `itemsPerPage` nos metadados. Validar login, chamada protegida e logout com credenciais de teste. |
| Atendimento | Abrir `/atendimento/login`, conferir assets sob o prefixo e o redirect de `/atendimento/home` sem sessão. | Validar `POST /atendimento/api/auth/login`, `GET /atendimento/api/auth/me` e `POST /atendimento/api/auth/logout`. A chamada a `/auth/me` deve voltar a `401` após logout. |

Para conferir o redirect da #112 e as respostas públicas iniciais, executar
as requisições abaixo. Para conferir os redirects da aplicação, inspecionar
cada `Location` e verificar hostname, HTTPS, prefixo e query string.

```bash
HOSTNAME_APAE=apae-143-95-170-25.sslip.io
curl -sS -D - -o /dev/null "http://$HOSTNAME_APAE/apae-geral?origem=teste&pagina=2"
curl -sS -D - -o /dev/null "https://$HOSTNAME_APAE/apae-geral?origem=teste&pagina=2"
curl -sS -D - -o /dev/null "https://$HOSTNAME_APAE/gestao-escolar/api/turmas"
curl -fsS "https://$HOSTNAME_APAE/site-comemorativo/api/testimonials?page=1&limit=2"
```

Conferir ausência de encaminhamento para Services internos ao acessar
`/api`, `/management-app`, `/gestao-escolar/actuator/health` e prefixos
vizinhos como `/apae-geral-extra`. Para
`/gestao-escolar/actuator/health`, a regra ampla pode produzir uma resposta
do frontend. Confirmar que a resposta jamais veio do Spring. Conferir
também que um Host ausente da matriz recebe rejeição ou resposta sem backend.
Comparar o corpo e o upstream observado nos logs autorizados do Gateway,
pois o status HTTP sozinho pode ser produzido tanto pela aplicação quanto
pela falta de rota.

### Sessões, CSRF e CORS

- **APAE Geral.** Conferir o mesmo nome e `Path=/apae-geral` ao emitir e
  expirar o cookie, sem atributo `Domain` (host-only), com `Secure`,
  `HttpOnly` e `SameSite=Lax`. O código consultado em
  `IFPBEsp/APAE@7cac2e77` usa o nome genérico `session` e `Path=/`.
  A adequação do nome, path e expiração cabe ao frontend que cria e remove
  a sessão. Confirmar a correção na imagem implantada. Validar a proteção
  contra CSRF em login, logout e operações autenticadas com cookie em
  ambiente de teste. Confirmar a rejeição das origens fora da política e
  a ausência de credenciais em respostas CORS indevidas.
- **Gestão Escolar e Site Comemorativo.** Os frontends consultados usam
  tokens bearer em `localStorage`. As chaves de autenticação são
  `token` e `authToken`, respectivamente. Conferir a remoção da chave
  de cada produto no logout, a ausência de cookie de sessão inesperado,
  a rejeição de chamadas sem bearer nos endpoints protegidos e o
  comportamento CORS na origem pública e em uma origem externa de teste.
- **Atendimento.** O Spring emite e expira o cookie `token` com
  `Path=/atendimento`, `HttpOnly` e `SameSite=Strict`, sem `Domain`.
  O overlay de publicação configura `JWT_COOKIE_SECURE=true` e
  `FRONT_END_URL` com a origem HTTPS compartilhada. Verificar os atributos
  nas respostas de login e logout e as proteções CSRF e CORS na imagem
  executada. A configuração consultada desabilita o CSRF do Spring Security.
- **Isolamento no navegador.** Abrir os três produtos no mesmo perfil.
  Autenticar um por vez, conferir qual credencial o navegador envia a cada
  path e repetir após logout de cada produto. O navegador compartilha o
  `localStorage` entre paths da mesma origem. As chaves distintas evitam
  colisões de armazenamento, e a validação independente de cada token
  continua sendo responsabilidade de cada aplicação.

### Estado da validação

Em 30/11/2026, antes da sincronização desta revisão, o hostname público
respondeu com `302` de HTTP para HTTPS, preservando
`/apae-geral?origem=teste&pagina=2`. Os GETs HTTPS abaixo apresentaram o
estado de referência da entrada.

| Path consultado | Resposta HTTPS |
| --- | --- |
| `/apae-geral/auth/login` | `404` |
| `/gestao-escolar` e `/gestao-escolar/api/turmas` | `404` |
| `/site-comemorativo` e `/site-comemorativo/api/testimonials?page=1&limit=2` | `404` |
| `/atendimento` e `/api` | `404` |

A requisição HEAD do Postman para `/apae-geral/auth/login` também retornou
`404` (saída 1). Esses resultados registram a resposta pública anterior
à publicação e deixam o aceite dos produtos em aberto.

| Produto | Evidência local | Aceite em execução |
| --- | --- | --- |
| APAE Geral | Overlay renderizado, API sob o frontend e `API_URL` interno conferidos. Código de sessão revisado. | Pendente com a imagem real, incluindo escopo e expiração do cookie. |
| Gestão Escolar | Overlay renderizado, regra mais específica e context path do Spring conferidos. | Pendente com a imagem real, incluindo login com `Origin` pública, navegação e API. |
| Site Comemorativo | Overlay renderizado, `basePath` e argumentos de build conferidos no código do produto. | Pendente com a imagem real, incluindo assets, navegação, login e query string da API. |
| Atendimento | Merges conferidos. O overlay `dev-public` renderiza a rota e o overlay `dev` mantém a publicação desativada. | Pendente com imagem Kubernetes e validação do proxy, da sessão e dos caminhos internos. |

Em 30/11/2026, a VPS estava em modo cluster e o Gateway retornou
`Programmed=True`. Os Deployments de produto estavam com zero réplicas.
O `kubectl apply --dry-run=server` via SSH validou o AppProject, o Gateway,
o redirect HTTP e as quatro HTTPRoutes renderizadas, incluindo o overlay
opcional do Atendimento. O aceite do controller, a resolução das referências
e os testes de aplicação precisam ser coletados após a sincronização da
revisão aprovada.

Em 01/12/2026, o `dry-run` no servidor também aceitou os ConfigMaps,
Deployments e HTTPRoutes revisados da Gestão Escolar e do Atendimento.
A renderização comprovou que as mudanças nos valores de ativação alteram
o template dos pods. Os dois backends estavam com zero réplicas, e a
leitura das variáveis nos containers segue para a janela de ativação.

## Habilitar o Atendimento

1. Validar uma imagem que inclua as três mudanças e seja construída com
   `NEXT_PUBLIC_API_URL=/atendimento/api` e
   `BACKEND_URL=http://atendimento:8080`. Na revisão consultada, o fallback
   do workflow de build é `http://backend:8080`, nome usado no Compose.
   O destino do rewrite é resolvido no build do Next.js.
2. Validar a imagem em um ambiente de teste sem entrada pública. Confirmar
   os fluxos da matriz e a exclusão dos endpoints internos do backend no
   proxy. Na revisão consultada, o rewrite abrange todo `/api/:path*` e o
   Spring libera `/actuator/health/**`. A imagem pronta para publicação
   precisa excluir esses caminhos e a documentação interna do rewrite.
   O overlay verifica o frontend em `/atendimento/login`. As sondas do
   Spring continuam usando diretamente sua porta interna.
3. Após o aceite do produto, revisar a alteração de `spec.source.path` da
   Application `apae-atendimento-dev` para
   `kubernetes/apae-atendimento/overlays/dev-public` pelo Git. Sincronizar
   ConfigMap e Deployments na ordem descrita acima e confirmar os valores
   nos pods. Sincronizar a rota, conferir `Accepted` e `ResolvedRefs` e
   então sincronizar as políticas de upload do #182. Repetir a matriz em
   janela de acesso restrito e cumprir as condições de ativação pública
   antes de liberar o Atendimento. Na migração de domínio, atualizar a origem
   `FRONT_END_URL` junto com o hostname da rota.

## Incluir uma aplicação

1. Usar o overlay e a Application do produto e confirmar o Service
   `ClusterIP`, a porta e o seletor de pods. Obter com a equipe do produto
   os caminhos efetivos da imagem, as URLs públicas de API e os callbacks.
2. Escolher um prefixo por segmentos e conferir a matriz, reservando regras
   mais específicas somente para divisões intencionais. Confirmar o path
   esperado pelo backend. Quando precisar de rewrite, registrar o path de
   entrada, o path de saída e a evidência com a imagem real.
3. Declarar a HTTPRoute no overlay correspondente e referenciá-la em
   `resources`. Reusar o hostname do listener, o `parentRef` para `https`
   e o Service local. Se mudar o hostname da #112, atualizar os
   `spec.hostnames` dos overlays na mesma revisão. Para outro namespace,
   revisar a autorização do listener antes da sincronização.
4. Atualizar a matriz e os testes de renderização. Revisar os cookies,
   redirecionamentos, CORS e autenticação antes da publicação. Após aprovação
   e sync pelo Argo CD, registrar os resultados dos testes funcionais.
