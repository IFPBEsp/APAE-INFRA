# Políticas HTTP do Gateway

A [#115](https://github.com/IFPBEsp/APAE-INFRA/issues/115) define limites de
tráfego por produto no NGINX Gateway Fabric. A implantação do controlador
vem da #111, as rotas da #113 e a validação da origem da #114. As aplicações
continuam responsáveis por autenticação, autorização e limites de negócio.

## Limites e timeouts

| Produto | Corpo HTTP no Gateway | Envio do cliente | Conexão / envio / leitura ao backend | Operação de aceite |
| --- | --- | --- | --- | --- |
| APAE Geral | 50 MiB | 60 s | 5 s / 120 s / 120 s | Anexar arquivos de até 10 MiB e conferir requisição multipart próxima de 50 MiB no Next.js e no Spring. |
| Gestão Escolar | 1 MiB | 60 s | 5 s / 60 s / 60 s | Conferir chamadas JSON, navegação e a geração de relatórios. O teto mantém o padrão do NGINX enquanto o produto não demanda um corpo maior. |
| Site Comemorativo | 10 MiB | 60 s | 5 s / 120 s / 120 s | Enviar uma imagem pela API de publicações e conferir o armazenamento. O teto de 10 MiB é inicial e precisa de aceite do produto. |
| Atendimento | 52 MiB | 60 s | 5 s / 120 s / 120 s | Anexar um arquivo de 50 MiB com metadados e conferir download e relatório. Os overlays ajustam o teto multipart da requisição Spring para 52 MiB. |

O tamanho do corpo inclui o envelope multipart, os demais campos e o
conteúdo de todos os arquivos. No Atendimento, a diferença entre 50 MiB
por arquivo e 52 MiB por corpo deixa margem para o envelope e os campos do
formulário. No Geral, o teto de 50 MiB já inclui o envelope e o limite por
arquivo continua em 10 MiB. Os limites efetivos do Next.js, do Spring e do
armazenamento devem ser conferidos com as imagens publicadas.
[Inventário de limites dos produtos](../backup/07-limites-de-upload-das-aplicacoes.md)

`client_body_timeout`, `proxy_send_timeout` e `proxy_read_timeout` medem a
inatividade entre operações de I/O. Uma transferência que progride pode
durar mais. O teto de tempo total, se houver, é avaliado em cada salto.
[Política de cliente](https://docs.nginx.com/nginx-gateway-fabric/traffic-management/client-settings/) ·
[Política de proxy](https://docs.nginx.com/nginx-gateway-fabric/traffic-management/proxy-settings/)

## Compatibilidade e headers

Na VPS, control plane e data plane usam a edição OSS do NGF 2.8.1. O
[chart fixado](https://github.com/nginx/nginx-gateway-fabric/tree/ed383f6aaa256a3e0b75c89f6d6e9f75fbe5faa3/charts/nginx-gateway-fabric)
instala os CRDs abaixo. As referências de política são locais ao namespace
da HTTPRoute. O status do `GatewayClass/nginx` também anunciou suporte a
`HTTPRouteResponseHeaderModification` e `HTTPRouteBackendProtocolWebSocket`.

| Recurso | Decisão |
| --- | --- |
| `ClientSettingsPolicy` e `ProxySettingsPolicy` em `gateway.nginx.org/v1alpha1` | Limitar corpo e inatividade por HTTPRoute. |
| `RateLimitPolicy` em `gateway.nginx.org/v1alpha1` | Preparada em uma pasta de ativação. O primeiro estágio é observação com `dryRun: true`, após a #114. |
| WebSocket | Nenhum uso explícito encontrado nos frontends consultados. Se um produto passar a usá-lo, testar o upgrade e a manutenção da conexão antes de alterar timeouts. O suporte anunciado pelo controlador comprova disponibilidade do recurso, não a necessidade da aplicação. |
| `X-Content-Type-Options` | Aplicar `nosniff` nas regras públicas com `ResponseHeaderModifier.set`. O filtro define um único valor em respostas do upstream. Conferir JS, CSS e imagens com o tipo MIME correto. |
| CSP e `frame-ancestors` | Preservar as políticas dos produtos. Levantar scripts, imagens, fontes e usos de iframe e ensaiar CSP em modo de relatório antes de impor uma política. Conferir coerência com os `X-Frame-Options` já emitidos pelo Spring. |
| `Permissions-Policy` | Confirmar dependências de câmera, microfone e geolocalização com os produtos antes de impor restrições. Manter o header sob responsabilidade da aplicação enquanto a compatibilidade estiver em avaliação. |
| HSTS | Ativar apenas após o aceite do HTTPS no hostname de publicação. Avaliar `includeSubDomains` e `preload` separadamente antes de aplicar. |
| Versão do servidor | O schema de `NginxProxy.spec.serverTokens` (`v1alpha2`) define `off` por padrão. A resposta HTTPS observada foi `Server: nginx`, sem a versão. A supressão completa por esse campo exige Plus. Preservar o padrão e revisar também `X-Powered-By` nos frontends. |

Usar os recursos declarativos do controlador e os filtros da Gateway API
para alterações de tráfego. A publicação dispensa snippets e edições
manuais da configuração gerada do data plane. [Políticas suportadas pelo NGF](https://docs.nginx.com/nginx-gateway-fabric/overview/custom-policies/)

O lint Kubernetes obtém os schemas dessas políticas do commit exato do
Gateway Fabric fixado na Application. O `dry-run` no servidor também
valida as regras de admissão Kubernetes da versão em execução.

## Ativação GitOps

As duas Applications manuais de produção reutilizam os nomes e caminhos
adotados no corte da [#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169).

| Ambiente | Application | Caminho | HTTPRoutes |
| --- | --- | --- | --- |
| `apae-prod` | `nginx-http-policies-prod` | `kubernetes/infra/nginx-http-policies/production` | `apae-geral`, `gestao-escolar` e `site-comemorativo` |
| `apae-prod` | `nginx-http-policies-atendimento-prod` | `kubernetes/infra/nginx-http-policies/production/atendimento` | `apae-atendimento` |
| `apae-dev` | Sem Application de políticas HTTP nesta revisão | `kubernetes/infra/nginx-http-policies` e `kubernetes/infra/nginx-http-policies/atendimento`, disponíveis para adoção | Os overlays `dev` ainda não renderizam as rotas públicas. |

1. Enquanto a raiz operacional acompanhar `deploy/k3s-cutover-169`, manter
   as duas Applications de produção nessa branch. Na transição coordenada da
   #169 para a `main`, comparar o diff da raiz e atualizar as mesmas
   Applications pelo nome no namespace `argocd`. Conferir que cada recurso
   renderizado continua com um único proprietário. Se a antiga
   `nginx-http-policies-dev` aparecer no diff, conferir seus recursos em
   `apae-dev` e tratar a remoção separadamente, com sync seletivo.
2. Confirmar no AppProject `apae` os tipos de política do NGF e conferir os
   CRDs e o listener HTTPS. Seguir a ordem de sync manual da
   [#133](https://github.com/IFPBEsp/APAE-INFRA/pull/133). Sincronizar
   NetworkPolicies e ConfigMaps antes dos Deployments, aguardar o rollout e
   verificar os endpoints. Sincronizar as HTTPRoutes nas Applications dos
   produtos e aguardar `Accepted=True` e `ResolvedRefs=True`.
3. Revisar o diff e sincronizar as Applications de políticas existentes
   depois que as rotas correspondentes estiverem presentes em `apae-prod`.
   Confirmar `Accepted=True` e `Programmed=True` em `status.ancestors`
   para a geração aplicada. Manter prune desativado durante a ativação.
   Para adotar as políticas em homologação, registrar uma Application
   manual somente quando o overlay renderizar suas HTTPRoutes em `apae-dev`.
4. Na revisão que ativa os headers, incluir o componente abaixo em cada
   overlay que renderiza a rota pública. O componente acrescenta o filtro à
   lista de cada regra e preserva os filtros de origem da #114. O teste do
   CI renderiza as quatro HTTPRoutes do #180/#190, incluindo as duas
   regras da Gestão Escolar, e confere um único
   `ResponseHeaderModifier` por regra. Revisar o diff e sincronizar
   manualmente as HTTPRoutes nas Applications dos produtos.

   ```yaml
   components:
     - ../../../infra/nginx-http-policies/response-headers
   ```

5. Após a #114 validar o IP efetivo do data plane, adicionar `rate-limit`
   aos `resources` da Kustomization de políticas do ambiente em que as
   três HTTPRoutes referenciadas estiverem presentes. Observar o efeito da
   proposta inicial de 20 requisições/s, com burst de 40, incluindo usuários
   atrás de um NAT compartilhado. A chave `$binary_remote_addr` usa o
   endereço efetivo da conexão, sem ler diretamente headers de cliente.
   Validar a topologia e o comportamento com a configuração real de proxies.
   Alterar `dryRun` para `false` somente após revisar os resultados e testar
   a resposta `429` no ambiente de validação.

Para reverter, retirar os recursos ou componentes da revisão Git aprovada e
revisar o diff. No Argo CD, habilitar prune somente em sync seletivo dos
recursos que saíram da revisão.

### Atendimento e limite multipart

1. Após aprovar a imagem Kubernetes e o overlay `prod` conforme o
   [guia de rotas](rotas-produtos.md#habilitar-o-atendimento), sincronizar
   primeiro o ConfigMap e o Deployment do backend. O ConfigMap é aplicado
   na wave `-1`. O valor de `SPRING_SERVLET_MULTIPART_MAXREQUESTSIZE`
   também aparece no template do Deployment, para disparar um rollout
   quando mudar.
2. Com a quantidade de réplicas aprovada para o teste, aguardar o rollout
   e confirmar o valor nos novos pods. Para o aceite em `apae-prod`:

   ```bash
   kubectl -n apae-prod rollout status deployment/atendimento --timeout=3m
   kubectl -n apae-prod exec deployment/atendimento -- \
     printenv SPRING_SERVLET_MULTIPART_MAXREQUESTSIZE
   ```

   Esperar `52MB`. Repetir a conferência nos pods de backend prontos
   quando houver mais de uma réplica.
3. Depois que a HTTPRoute do Atendimento for aceita, sincronizar
   `nginx-http-policies-atendimento-prod`. Confirmar que as políticas
   foram aceitas e programadas antes de testar um arquivo de 50 MiB com
   o envelope multipart e uma requisição acima do teto. O overlay
   geral de produção continua responsável apenas pelos outros três
   produtos.

## Validação e evidências

Em 30/11/2026, a consulta à VPS confirmou as imagens NGF 2.8.1, os três
CRDs e os recursos anunciados pelo GatewayClass. O Kubernetes aceitou o
`dry-run` do AppProject, da Application e das oito políticas renderizadas.
Na consulta, `apae-dev` ainda estava sem HTTPRoutes de produto.

Um Gateway temporário com Service ClusterIP, sem `hostPort`, usou o mesmo
controlador da VPS e um backend sintético. A rota teve `Accepted=True` e
`ResolvedRefs=True`. As duas políticas do teste ficaram `Accepted=True` e
`Programmed=True`. O namespace temporário foi removido ao final.

| Verificação em Gateway isolado | Resultado observado |
| --- | --- |
| Multipart com arquivo de 1.024 bytes | `204` |
| Multipart com arquivo de 52.428.800 bytes (50 MiB) | `204` |
| Multipart com arquivo de 54.525.953 bytes (52 MiB + 1 byte) | `413` |
| Upstream demorou 3 s com `proxy_read_timeout` de teste de 1 s | `504` |
| Resposta do upstream | `X-Content-Type-Options: nosniff` |
| Duas requisições seguidas com rate limit de teste de 1 requisição/s e `dryRun: true` | `204`, `204` |
| Duas requisições seguidas com o mesmo limite em modo de bloqueio | `204`, `429` |

O teste isolado comprova o comportamento do Gateway; os fluxos com as
imagens e os Services de produto ainda precisam de aceite.

Em 01/12/2026, o teste de renderização confirmou o filtro `nosniff` nas
quatro HTTPRoutes do #180/#190, com os filtros de origem preservados.
Os schemas do NGF aceitaram os 15 recursos de política renderizados para
homologação e produção. O Kubernetes da VPS aceitou em `dry-run` o
ConfigMap e o Deployment revisados do Atendimento. O backend estava com
zero réplicas e o namespace `apae-prod` ainda não estava disponível.

O teste GitOps renderiza os caminhos das duas Applications de produção
e os overlays de produto. Confere a propriedade única dos sete recursos
e verifica se cada referência resolve uma HTTPRoute no namespace
`apae-prod`. As rotas e políticas do corte continuam na revisão
operacional até a reconciliação da #169.

Antes de concluir a #115, registrar uploads pequenos, próximos do teto e
acima dele, timeouts de operações representativas e headers observados
nas imagens publicadas. Identificar namespace, revisão, digests e
condições das rotas e políticas para cada evidência.

No aceite por produto, registrar revisão, digest da imagem, condições das
políticas e da rota, tamanho do arquivo e do corpo completo em bytes,
código HTTP e resultado na aplicação. Usar arquivos sintéticos e contas de
teste. Repetir com um arquivo pequeno, um próximo do limite de negócio e
uma requisição acima do teto do Gateway. Para o caso excedente, confirmar
o `413` e a ausência do envio ao upstream nos logs autorizados. Para
timeouts, usar uma operação representativa e uma resposta retardada em
teste controlado. Conferir também os headers singulares, os tipos de
conteúdo e a navegação do navegador.
