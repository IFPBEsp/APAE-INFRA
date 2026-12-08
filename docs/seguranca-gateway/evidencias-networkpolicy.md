# Evidências de NetworkPolicy — issue #114

Em 11/11/2026, os logs do k3s registraram Flannel com VXLAN e a inicialização
do controlador de NetworkPolicy `v2.6.3-k3s1`. O `iptables` continha regras
`KUBE-ROUTER`.

O teste usou um servidor HTTP atrás de um Service ClusterIP na porta
`8080/TCP` e dois pods clientes no namespace `issue-114-netpol-test`.

| Etapa | Cliente permitido | Cliente bloqueado |
| --- | --- | --- |
| Antes das políticas | `ok` | `ok` |
| Política de entrada no servidor | `ok` | `Connection refused`, código 1 |
| Após remover a política de entrada | — | `ok` |
| Política de saída no cliente bloqueado, usando o IP do Service | `ok` | `Connection refused`, código 1 |
| Após remover a política de saída | — | `ok` |

O namespace temporário foi excluído ao final. A validação dos fluxos dos
produtos e do Gateway será registrada após a ativação dos workloads.

## Revisão das políticas de produto

Os testes GitOps renderizam os overlays, verificam a lista de fontes por
porta e confirmam que cada acesso do Gateway exige, na mesma regra, o
namespace e os rótulos do data plane. O frontend da Gestão Escolar e o
Gateway podem alcançar o backend da Gestão Escolar pela porta 8080. O
`management-app` fica sem ingress permitido enquanto aguarda publicação.

Antes de ativar, atualizar o AppProject `apae` pelo bootstrap e conferir
a permissão de `NetworkPolicy`. No sync manual, comparar os rótulos do
data plane e sincronizar a política antes de subir as réplicas. As
NetworkPolicies usam a wave `-1` no Argo CD, antes dos Deployments.
Confirmar que o Gateway e os frontends autorizados mantêm os acessos
previstos e que um pod de teste fora dos seletores fica bloqueado. Registrar
as condições das HTTPRoutes, os endpoints prontos e os resultados com as
imagens dos produtos.

Em 01/12/2026, um novo Gateway temporário `ClusterIP`, sem `hostPort`,
validou as políticas do Geral com pods sintéticos. Os seletores de origem
da política de frontend foram ajustados ao nome e namespace do Gateway
temporário. Os rótulos exigidos no Gateway existente foram conferidos
separadamente no Deployment do data plane.

| Fluxo do ensaio | Resultado |
| --- | --- |
| Gateway temporário → frontend pela HTTPRoute do Geral | HTTP 200 |
| Frontend → API pelo Service ClusterIP | HTTP 200 |
| Pod fora dos seletores → frontend | Bloqueado |
| Pod fora dos seletores → API | Bloqueado |

O namespace temporário foi removido. Os testes com os demais produtos e
com os serviços definitivos de dados seguem para a ativação.

O servidor Kubernetes também aceitou em `dry-run` o AppProject, as oito
NetworkPolicies e as quatro HTTPRoutes renderizadas da revisão.

## Ensaio dos overlays de produção

Em 08/12/2026, um k3s descartável (`v1.36.5+k3s1`) recebeu os Services
e as oito NetworkPolicies renderizadas dos overlays `prod` com Kustomize
`v5.8.1`. Os servidores HTTP sintéticos no namespace `apae-prod` usaram
os rótulos e as portas dos Deployments renderizados. O pod de teste do
Gateway reproduziu o namespace e os rótulos exigidos pelas políticas.
Todas as 28 chamadas retornaram HTTP 200 antes de aplicar as políticas.

| Origem e destino | Chamadas | Resultado após aplicar as políticas |
| --- | --- | --- |
| Gateway autorizado para os quatro frontends e o backend da Gestão Escolar | 5 | HTTP 200 |
| Frontends do Geral, Atendimento e Gestão Escolar para seus próprios backends | 3 | HTTP 200 |
| Pod sem os rótulos autorizados em `apae-prod` para os oito Services | 8 | Bloqueadas |
| Pod com os rótulos do Gateway em outro namespace para os mesmos cinco destinos públicos | 5 | Bloqueadas |
| Pod sem os rótulos do Gateway no namespace `nginx-gateway` para o frontend do Geral | 1 | Bloqueada |
| Pods com os rótulos dos três frontends em outro namespace para os respectivos backends | 3 | Bloqueadas |
| Gateway para as APIs internas do Geral e do Atendimento e para `management-app` | 3 | Bloqueadas |

O teste GitOps também verifica se cada seletor corresponde somente ao
Deployment esperado nos manifests de `apae-dev` e `apae-prod`.

```bash
python3 -m unittest discover -s tests -p 'test_gateway_projects.py' -v
```

As chamadas do ensaio passaram pelos Services ClusterIP com pods sintéticos.
O aceite com os digests reais dos produtos, pelo Gateway e pelo HTTPS
definitivo, segue na janela da #169. Registrar esses resultados antes de
liberar uma entrada pública ou ativar o rate limit por IP.
