# Evidências de origem das requisições no Gateway — issue #114

## Caminho da conexão HTTP

O teste foi executado em 11/11/2026, no horário de Recife. O data plane
estava exposto por `hostPort: 80`. O `iptables` confirmou o DNAT da porta
80 da VPS para a porta 80 do pod do NGINX. As regras desse `hostPort`
marcavam para `MASQUERADE` as origens da sub-rede local de pods e de
loopback.

```mermaid
flowchart LR
    A["Cliente externo"] --> B["VPS :80"]
    B -->|"DNAT do hostPort"| C["Pod do NGINX :80"]
    C -->|"HTTPRoute de teste"| D["Backend temporário :8080"]
```

Em 12/11/2026 às 19:52 (horário de Recife), uma requisição HTTP externa
feita sem proxy recebeu `404` no caminho `/__issue-114-ip-compare`.
O IPv4 registrado pelo NGINX coincidiu com o IPv4 público de saída
consultado no ipify na mesma sessão. Isso confirmou a preservação do
IPv4 de origem até o data plane no caminho testado via `hostPort:80`.

## Headers recebidos pelo backend

| Header | Sem falsificação | Com falsificação, antes do filtro | Com falsificação, após o filtro |
| --- | --- | --- | --- |
| `X-Forwarded-For` | IP observado pelo NGINX | IP falso seguido do IP observado pelo NGINX | Ausente |
| `X-Real-IP` | IP observado pelo NGINX | IP observado pelo NGINX | IP observado pelo NGINX |
| `X-Forwarded-Proto` | `http` | `http` | `http` |
| `X-Forwarded-Host` | `issue-114-headers.test` | `issue-114-headers.test` | `issue-114-headers.test` |

O filtro `RequestHeaderModifier` com `remove: [X-Forwarded-For]` removeu
o header nas requisições com e sem falsificação. A HTTPRoute, o Pod e o
Service temporários foram excluídos ao fim do teste.

## HTTPS, reinício do k3s e exposição externa

Em 12/11/2026, duas requisições externas por HTTPS, uma normal e outra
com os quatro headers falsificados, retornaram os mesmos valores com a
verificação do certificado TLS ativa. O backend temporário recebeu
`X-Forwarded-For` ausente, `X-Forwarded-Proto: https`,
`X-Forwarded-Host: issue-114-headers.test` e `X-Real-IP` igual ao IPv4
público de saída confirmado no teste HTTP. O IP de origem da conexão TCP
no backend era o do pod do NGINX.

Após reiniciar o serviço k3s, a requisição HTTPS com headers falsificados
foi repetida e retornou os mesmos valores. A varredura externa por IPv4
verificou dez portas TCP na VPS.

| Etapa (horário de Recife) | Abertas | Fechadas | Filtradas |
| --- | --- | --- | --- |
| Antes do reinício, 20:01 | 80, 443 | 3000, 5432, 8080, 9000, 9001, 9113 | 6443, 10250 |
| Após o reinício, 20:02 | 80, 443 | 3000, 5432, 8080, 9000, 9001, 9113 | 6443, 10250 |
| Após a limpeza, 20:04 | 80 | 443, 3000, 5432, 8080, 9000, 9001, 9113 | 6443, 10250 |

A rota, o Pod, o Service, o listener HTTPS e o Secret TLS temporários
foram removidos. O rollout do data plane foi concluído após a limpeza.

## Filtros nas rotas dos produtos

As HTTPRoutes da #113 passam a incluir este filtro em todas as regras de
backend, incluindo as duas regras da Gestão Escolar e a rota de Atendimento
do overlay `dev-public`. O redirect HTTP e o HTTP-01 usam suas próprias rotas.

```yaml
filters:
  - type: RequestHeaderModifier
    requestHeaderModifier:
      remove:
        - Forwarded
        - X-Forwarded-For
        - X-Forwarded-Prefix
```

O Gateway gera `X-Real-IP`, `X-Forwarded-Proto` e `X-Forwarded-Host` com
os dados da conexão e da rota. Os backends internos do Geral e do
Atendimento recebem conexões de seus frontends. Conferir o comportamento
de cada proxy intermediário antes de tratar esses headers como metadados
de origem no backend. A autenticação e a autorização continuam nas
aplicações. [Headers de proxy do NGINX Gateway Fabric](https://docs.nginx.com/nginx-gateway-fabric/traffic-management/request-response-headers/)

Na topologia atual, o Gateway recebe a conexão externa diretamente e mantém
`rewriteClientIP` e PROXY Protocol desabilitados. Se houver um intermediário
no futuro, revisar o IP observado pelo data plane e a lista de proxies
autorizados antes de alterar a configuração. O rate limiting da #115 só
deve usar a origem validada para a topologia efetiva.

Em 01/12/2026, o Gateway `ClusterIP` isolado do
[ensaio de NetworkPolicy](evidencias-networkpolicy.md#revisão-das-políticas-de-produto)
renderizou a regra do Geral e retornou `Accepted=True` e `ResolvedRefs=True`.
O backend sintético recebeu os mesmos metadados de origem na requisição
normal e na requisição com valores de teste. `Forwarded`,
`X-Forwarded-For` e `X-Forwarded-Prefix` chegaram ausentes.
`X-Forwarded-Host`, `X-Forwarded-Proto` e `X-Real-IP` foram gerados
pelo Gateway. O ensaio usou HTTP pela rede interna. As evidências de
HTTPS externo e pós-reinício acima são do ensaio de novembro.

## Aceite com os produtos

Com a revisão aprovada e as imagens ativas, registrar o estado das rotas
e dos endpoints e conferir a entrada pelo hostname HTTPS. Validar em cada
produto o esquema e o host nos redirects, a origem registrada pelo
Gateway e os metadados de origem recebidos em cada salto. Usar somente
valores sintéticos no teste e sanitizar os logs. Na janela da
[#169](https://github.com/IFPBEsp/APAE-INFRA/issues/169), repetir o teste
externo após o reinício controlado para confirmar a persistência dos
controles na configuração definitiva. Os resultados de novembro
correspondem ao ensaio com backend temporário.
