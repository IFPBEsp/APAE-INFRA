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
| Atendimento | 52 MiB | 60 s | 5 s / 120 s / 120 s | Anexar um arquivo de 50 MiB com metadados e conferir download e relatório. O overlay dev ajusta apenas o teto multipart da requisição Spring para 52 MiB. |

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

1. Integrar a #115 e reaplicar o bootstrap do Argo CD para atualizar a
   lista de tipos permitidos do AppProject `apae`. A raiz registra
   `nginx-http-policies-dev` com destino em `apae-dev` e sync manual.
2. Com as três rotas da #113 admitidas, revisar o diff e sincronizar
   `nginx-http-policies-dev`. Confirmar `Accepted=True` e `Programmed=True`
   em relação ao Gateway, nas condições de `status.ancestors`
   correspondentes à geração aplicada. Confirmar também Services com
   endpoints prontos.
3. Na revisão que ativa os headers, incluir o componente abaixo em cada
   overlay que renderiza a rota pública. O componente acrescenta o filtro à
   lista de cada regra e preserva os filtros da #114. Inicializar
   `filters: []` quando a regra ainda estiver sem filtros. Renderizar e
   conferir que existe somente um `ResponseHeaderModifier` por regra.

   ```yaml
   components:
     - ../../../infra/nginx-http-policies/response-headers
   ```

4. Validar a imagem do Atendimento e a alteração de tamanho multipart
   antes de ativar sua rota pública. Nesse aceite, adicionar `atendimento`
   aos `resources` da Kustomization de políticas e sincronizar junto ao
   overlay público do produto.
5. Após a #114 validar o IP efetivo do data plane, adicionar `rate-limit`
   aos `resources` da Kustomization de políticas. Observar o efeito da
   proposta inicial de 20 requisições/s, com burst de 40, incluindo usuários
   atrás de um NAT compartilhado. A chave `$binary_remote_addr` usa o
   endereço efetivo da conexão, sem ler diretamente headers de cliente.
   Validar a topologia e o comportamento com a configuração real de proxies.
   Alterar `dryRun` para `false` somente após revisar os resultados e testar
   a resposta `429` no ambiente de validação.

Para reverter, retirar os recursos ou componentes da revisão Git aprovada e
conferir o prune seletivo pelo Argo CD.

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

No aceite por produto, registrar revisão, digest da imagem, condições das
políticas e da rota, tamanho do arquivo e do corpo completo em bytes,
código HTTP e resultado na aplicação. Usar arquivos sintéticos e contas de
teste. Repetir com um arquivo pequeno, um próximo do limite de negócio e
uma requisição acima do teto do Gateway. Para o caso excedente, confirmar
o `413` e a ausência do envio ao upstream nos logs autorizados. Para
timeouts, usar uma operação representativa e uma resposta retardada em
teste controlado. Conferir também os headers singulares, os tipos de
conteúdo e a navegação do navegador.
