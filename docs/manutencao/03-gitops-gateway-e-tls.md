# Atualizações de Gateway API, NGINX Gateway Fabric e cert-manager

## Objetivo

Definir como atualizar os componentes de entrada do cluster exclusivamente por
GitOps, com versões fixadas, avaliação de compatibilidade e verificações antes
e depois da mudança.

Este documento complementa os guias de instalação e operação existentes. Ele
não repete os manifestos nem cria um segundo fluxo de deploy.

## Componentes e fontes

| Componente | Aplicação no ArgoCD | Fonte versionada | Versão de referência |
| --- | --- | --- | --- |
| Gateway API | `gateway-api-crds` | `kubernetes/infra/gateway-api` | `1.6.3`, canal `standard` |
| NGINX Gateway Fabric | `nginx-gateway-fabric` | Chart oficial no commit `ed383f6aaa256a3e0b75c89f6d6e9f75fbe5faa3` | `2.8.1` |
| Gateway, HTTPRoutes e TLS | `nginx-gateway` | `kubernetes/infra/nginx-gateway-tls/production` | Conforme a revisão da branch `main` |
| cert-manager | `cert-manager` | Chart `cert-manager` | `v1.21.3` |
| Rotas dos produtos | Applications de produto | `argocd/apps/prod` e overlays | Conforme a revisão da `main` |

As Applications de infraestrutura são descobertas pela Application raiz
`apae-root`, que acompanha a branch `main` no caminho `argocd` e inclui
`apps/*/*.yaml`. Uma alteração só chega ao cluster depois de merge na branch
acompanhada e sincronização da Application correspondente.

## Princípios

1. **GitOps é o caminho normal.** Não editar Deployment, Service, Gateway,
   HTTPRoute, Certificate ou CRD diretamente na VPS.
2. **Versões fixadas.** Atualizar a referência no Git, não usar `latest` nem
   tag flutuante.
3. **Uma mudança por vez.** Não misturar atualização de CRD, controller,
   certificado e rota na mesma etapa sem necessidade.
4. **Compatibilidade primeiro.** Conferir Kubernetes, Gateway API, chart,
   cert-manager e CRDs antes de sincronizar.
5. **Preservar dados e certificados.** Não remover CRDs, Secrets TLS ou
   certificados válidos durante o diagnóstico.
6. **Interrupção controlada.** O data plane usa `Recreate`; a substituição do
   pod único interrompe o tráfego por um período curto.

## Compatibilidade a revisar

Antes da atualização, conferir:

- versão do Kubernetes entregue pelo k3s;
- versão mínima e máxima do Kubernetes suportada pelo chart do NGINX Gateway
  Fabric;
- compatibilidade entre a versão da Gateway API e o NGINX Gateway Fabric;
- canal da Gateway API (`standard` ou `experimental`) e CRDs instalados;
- versão do Kubernetes suportada pelo cert-manager;
- mudanças em CRDs, webhooks, RBAC e APIs removidas;
- compatibilidade dos certificados e Issuers existentes;
- suporte do provedor DNS e do desafio ACME usado;
- notas de release e guias de upgrade oficiais.

O chart do NGINX Gateway Fabric declara Kubernetes `>= 1.32.0-0`. Confirme a
versão efetiva do k3s no momento da janela.

## Ordem de atualização

A ordem abaixo é uma referência. Ajuste conforme a compatibilidade encontrada.

1. **Gateway API:** sincronizar `gateway-api-crds`, aguardar os CRDs
   `Established` e verificar a política de admissão.
2. **cert-manager:** se a atualização envolver CRDs, webhook ou API de
   certificados, sincronizar `cert-manager` antes de alterar Issuers,
   Certificates ou o listener TLS.
3. **NGINX Gateway Fabric:** sincronizar `nginx-gateway-fabric`, aguardar o
   controller e o data plane ficarem disponíveis.
4. **Gateway e rotas:** sincronizar `nginx-gateway` e as Applications de
   produto afetadas.
5. **Validação externa:** conferir HTTPS, redirecionamento, certificados e
   rotas.

Se a atualização do k3s também estiver na janela, seguir a ordem definida em
[manutenção coordenada do k3s e do ArgoCD](02-k3s-e-argocd.md).

## Procedimento

### 1. Preparar o PR

1. Abrir issue ou PR com versões de origem e destino e motivo.
2. Alterar a referência versionada no Git:
   - `argocd/apps/infra/gateway-api-crds.yaml` e
     `kubernetes/infra/gateway-api` para a Gateway API;
   - `argocd/apps/infra/nginx-gateway-fabric.yaml` para o commit do chart;
   - `argocd/apps/infra/cert-manager.yaml` para a versão do chart;
   - `kubernetes/infra/nginx-gateway-tls` para Gateway, TLS e rotas.
3. Revisar o diff e as notas de release.
4. Confirmar backup recuperável e janela aprovada.

### 2. Validar a renderização

Para o chart do NGINX Gateway Fabric, renderizar a versão de destino e revisar
os recursos gerados:

```bash
helm template ngf <chart-ou-oci> \
  --namespace nginx-gateway \
  --include-crds > /tmp/ngf-render.yaml
```

Para o cert-manager, revisar os valores e os CRDs do chart antes de sincronizar.
Não aplicar o resultado com `kubectl apply` em produção; a aplicação é feita
pelo ArgoCD.

### 3. Conferir o diff no ArgoCD

```bash
argocd app diff gateway-api-crds
argocd app diff cert-manager
argocd app diff nginx-gateway-fabric
argocd app diff nginx-gateway
```

Confirmar que as mudanças esperadas aparecem e que não há remoção acidental de
CRDs, Secrets, certificados ou rotas.

### 4. Sincronizar

Sincronizar manualmente, uma Application por vez, na ordem definida. Usar
`--prune` somente quando o diff confirmar a remoção intencional de um recurso.

```bash
argocd app sync gateway-api-crds
argocd app sync cert-manager
argocd app sync nginx-gateway-fabric
argocd app sync nginx-gateway
```

Aguardar cada etapa ficar `Synced` e `Healthy` antes de seguir.

### 5. Validar

```bash
sudo /usr/local/bin/k3s kubectl get crd | grep -E 'gateway|cert-manager'
sudo /usr/local/bin/k3s kubectl get pods -n nginx-gateway
sudo /usr/local/bin/k3s kubectl get pods -n cert-manager
sudo /usr/local/bin/k3s kubectl get gateway,httproute,certificate -A
sudo /usr/local/bin/k3s kubectl get applications -n argocd
```

Conferir:

- CRDs `Established` e sem conflito de versão;
- controller e data plane do NGINX Gateway Fabric disponíveis;
- cert-manager, webhook e cainjector disponíveis;
- Gateway com listeners `Programmed=True` e `ResolvedRefs=True`;
- HTTPRoutes aceitas e apontando para Services existentes;
- Certificates `Ready=True` e dentro da validade;
- Applications `Synced` e `Healthy`;
- respostas externas dos produtos e do MinIO.

Para TLS e rotas, seguir as verificações de
[hostname e TLS](../argocd/tls-gateway.md) e
[NGINX Gateway Fabric](../argocd/nginx-gateway-fabric.md).

## Rollback

1. Identificar o commit ou a revisão que causou a regressão.
2. Abrir PR com `git revert` ou nova versão corrigida.
3. Conferir o diff no ArgoCD.
4. Sincronizar seletivamente os recursos afetados, com prune apenas quando a
   remoção for intencional.
5. Preservar CRDs, Secrets TLS, Issuers e certificados válidos.
6. Se a mudança de CRD for incompatível, não tentar downgrade destrutivo sem
   backup e procedimento específico.

O guia de TLS descreve como voltar ao listener HTTP e sincronizar recursos
seletivamente. Ele não autoriza remover CRDs ou dados.

## Registro e evidências

Registrar versões, commits, Applications sincronizadas, diffs revisados,
resultado das verificações, indisponibilidade observada e links para logs.
Não incluir conteúdo de Secrets nem chaves privadas.

## Referências

- [NGINX Gateway Fabric no k3s](../argocd/nginx-gateway-fabric.md)
- [Hostname e TLS no Gateway](../argocd/tls-gateway.md)
- [Rotas dos produtos](../argocd/rotas-produtos.md)
- [Fluxo do ArgoCD](../argocd/fluxo-argocd.md)
- [Manutenção coordenada do k3s e do ArgoCD](02-k3s-e-argocd.md)
- [Checklist e registro](07-checklist-e-registro.md)
- [Gateway API](https://gateway-api.sigs.k8s.io/)
- [NGINX Gateway Fabric](https://github.com/nginx/nginx-gateway-fabric)
- [cert-manager](https://cert-manager.io/docs/)
