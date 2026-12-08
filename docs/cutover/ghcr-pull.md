# Credencial privada do GHCR em produção (`ghcr-pull`)

Este guia descreve a estrutura do `SealedSecret` `ghcr-pull` no namespace `apae-prod`, a ligação nos quatro overlays `cutover`, o procedimento para selar o PAT classic (`read:packages`) e a ordem segura para migrar de imagens locais (`docker.io/apae-local/...` com `imagePullPolicy: Never`) para o GHCR privado sem indisponibilidade em produção.

## Arquitetura adotada

| Componente | Caminho | Responsabilidade |
| --- | --- | --- |
| `SealedSecret` compartilhado | [`kubernetes/infra/ghcr-pull/production/ghcr-pull-sealedsecret.yaml`](../../kubernetes/infra/ghcr-pull/production/ghcr-pull-sealedsecret.yaml) | Cifra `.dockerconfigjson` (`kubernetes.io/dockerconfigjson`) no escopo `strict` para `apae-prod/ghcr-pull`. |
| Kustomization da credencial | [`kubernetes/infra/ghcr-pull/production/kustomization.yaml`](../../kubernetes/infra/ghcr-pull/production/kustomization.yaml) | Renderiza exclusivamente o `SealedSecret` no namespace `apae-prod`. |
| Application Argo CD manual | [`argocd/apps/policies/ghcr-pull-prod.yaml`](../../argocd/apps/policies/ghcr-pull-prod.yaml) | Entrega `ghcr-pull` uma única vez em `apae-prod` (sem `automated`), evitando conflito de ownership entre os 4 produtos. |
| Patch de ligação nos produtos | `kubernetes/<produto>/overlays/cutover/ghcr-pull.yaml` | Adiciona `imagePullSecrets: [{ name: ghcr-pull }]` aos Deployments ativos de produção. |
| Script de selagem | [`scripts/cutover/seal-ghcr-pull.sh`](../../scripts/cutover/seal-ghcr-pull.sh) | Monta o Secret em memória e executa `kubeseal --scope strict` sem gravar o token em disco nem passá-lo como argumento de comando. |

### Por que `ghcr-pull` fica em uma Application dedicada e usa `imagePullSecrets`

* **Recurso único no namespace:** as quatro Applications de produto em produção compartilham o namespace `apae-prod`. Repetir o mesmo `SealedSecret/ghcr-pull` nos quatro overlays geraria disputa de ownership no Argo CD (`SharedResourceWarning`) e violaria o invariante de unicidade entre Applications.
* **Ligação explícita nos Deployments:** os Deployments em `cutover` usam `imagePullSecrets: [{ name: ghcr-pull }]` em patch separado (`ghcr-pull.yaml`). Isso evita alterar a `ServiceAccount` `default` pré-existente no namespace e mantém a configuração independente de `local-images.yaml`. O `management-app` segue com zero réplicas e sem a ligação.

## Avaliação da Application `sealed-secrets` no cluster

Leitura feita na VPS em 8 de dezembro de 2026, sem alterar o cluster:

* A Application `sealed-secrets` aponta para a branch `93-feat-definir-e-implantar-a-estrategia-de-gestao-de-secrets-no-cluster`, com sync automático (`prune` e `selfHeal`), `OutOfSync` e `Healthy`.
* `kubernetes/sealed-secrets/base/kustomization.yaml` é idêntico nessa branch e em `deploy/k3s-cutover-169`. O controller `0.28.0` está `1/1` em `kube-system` e os quatro `SealedSecret`s de `apae-prod` têm os Secrets correspondentes.
* **Não impede** a criação de `ghcr-pull`. O risco é de manutenção: com sync automático e `prune`, qualquer commit naquela branch vai direto para o controller. Não apague nem altere a branch antes de apontar a Application para `main`, como já declara [`argocd/infra/sealed-secrets.yaml`](../../argocd/infra/sealed-secrets.yaml). Faça isso em uma mudança separada.

## Procedimento para selar o token

Use um **PAT classic** somente com **`read:packages`**, com acesso aos sete pacotes da organização `IFPBEsp`. Nunca cole o token em chat, issue ou PR.

1. Instale o `kubeseal` na mesma versão do controller, caso ainda não exista na estação:

   ```bash
   v=0.28.0
   url=https://github.com/bitnami-labs/sealed-secrets/releases/download/v$v
   dir=$(mktemp -d)
   (cd "$dir" \
     && curl -fsSLO "$url/kubeseal-$v-linux-amd64.tar.gz" \
     && curl -fsSLO "$url/sealed-secrets_${v}_checksums.txt" \
     && sha256sum --check --ignore-missing "sealed-secrets_${v}_checksums.txt" \
     && tar -xzf "kubeseal-$v-linux-amd64.tar.gz" kubeseal \
     && install -D -m 0755 kubeseal "$HOME/.local/bin/kubeseal")
   ```

2. Busque o certificado público do controller (não é segredo):

   ```bash
   ssh -p 22022 ansible@143.95.170.25 \
     'sudo k3s kubectl get --raw /api/v1/namespaces/kube-system/services/http:sealed-secrets-controller:8080/proxy/v1/cert.pem' \
     > /tmp/apae-sealed-secrets-pub.pem
   ```

3. Em um checkout atualizado de uma branch própria, sele. O script pede o token sem exibi-lo:

   ```bash
   ./scripts/cutover/seal-ghcr-pull.sh \
     --username <usuario-github-dono-do-pat> \
     --cert /tmp/apae-sealed-secrets-pub.pem
   ```

4. Antes de abrir o PR, confira que o token lê cada pacote. Repita o último comando para as sete imagens, com uma tag `sha-<commit>` existente:

   ```bash
   export DOCKER_CONFIG=$(mktemp -d)
   docker login ghcr.io --username <usuario-github-dono-do-pat>   # cole o token no prompt
   docker manifest inspect ghcr.io/ifpbesp/<imagem>:<tag> > /dev/null && echo OK
   docker logout ghcr.io; rm -rf "$DOCKER_CONFIG"; unset DOCKER_CONFIG
   ```

Anote a data de expiração do PAT. Com `Recreate`, um token vencido ou sem acesso deixa o produto **fora do ar** no próximo deploy, porque o pod antigo sai antes do download. Para rotacionar, repita os passos 2 a 4, faça o merge e sincronize `ghcr-pull-prod`.

## Ordem segura de ativação

O ponto crítico: a base dos produtos define `imagePullPolicy: Always`. **Apenas apagar** a linha `Never` de uma imagem `docker.io/apae-local/...` faria o kubelet tentar baixá-la de um registro onde ela não existe. A troca intermediária é de `Never` para `IfNotPresent`.

1. **Integrar esta mudança antes do #225.** Sem sync automático nos produtos, o merge não reinicia nada: a `apae-root` (automática na VPS) apenas registra `ghcr-pull-prod`, e os produtos ficam `OutOfSync`. Sincronize **um produto por vez**. Cada sync reinicia os pods daquele produto (`Recreate`, indisponibilidade até as sondas passarem), ainda com a imagem local e `Never`. O Secret não precisa existir nesse momento: há no máximo um aviso de Secret de pull ausente nos eventos.
2. **Selar o PAT** (seção anterior), em PR próprio para `deploy/k3s-cutover-169`.
3. **Criar o Secret (portão obrigatório).** Sincronize manualmente `ghcr-pull-prod`. Não sincronize com o placeholder. Confirme:

   ```bash
   sudo k3s kubectl get secret ghcr-pull -n apae-prod -o jsonpath='{.type}{"\n"}'
   # esperado: kubernetes.io/dockerconfigjson
   ```

4. **Integrar o #225**, caso ainda esteja aberto.
5. **Liberar um produto por vez**, em PR que troca somente `imagePullPolicy: Never` por `imagePullPolicy: IfNotPresent` no `local-images.yaml` do produto. A imagem local continua em uso. Preserve `Recreate`, `rollingUpdate: null`, `enableServiceLinks: false` e `requests.cpu: 50m`.
6. **Primeira imagem do GHCR.** O receptor da #226 passa a aceitar o produto e grava `newName: ghcr.io/ifpbesp/<imagem>` com o digest verificado no próximo merge na `main` dele. Acompanhe o rollout, a saúde HTTP, os fluxos principais e a memória do nó antes de liberar o próximo. Ordem sugerida: Site, depois os demais.

### Condições por produto antes do passo 5

Situação lida em 8 de dezembro de 2026. Reconfirme na data.

| Produto | Condição pendente |
| --- | --- |
| Site Comemorativo | Último build da `main` (`daac20e`) com sucesso. Conferir caminho base e links na raiz do domínio com a imagem do GHCR. |
| APAE Geral | **Bloqueado.** A `main` (`0c03816`) não tem execução de publicação, e a imagem local do frontend inclui [o patch de registro anual](../../scripts/cutover/patches/apae-geral-annual-registry-url.patch), ainda ausente na `main` do produto. Sem ele, a criação e a listagem de anos voltam a falhar. |
| APAE Gestão Escolar | O build da `main` (`49321f2`) falhou. O build local do frontend também precisou ajustar o contexto Docker (`jest.setup.ts`). |
| APAE Atendimento | A `main` (`5718171`) não tem execução de publicação. Confirmar publicação, variáveis de build do frontend e migrations. |

Imagens publicadas pela CI podem ter variáveis de build diferentes das construídas localmente, e um backend novo pode aplicar migrations no startup. Compare as variáveis e confirme o backup antes de liberar cada produto.

## Rollback

* Falha de pull ou regressão depois do passo 6: com o sync automático, **reverta o commit de produção** em `deploy/k3s-cutover-169`. O overlay volta a `docker.io/apae-local/...`, que `IfNotPresent` encontra no nó. Não remova as imagens locais do containerd até o aceite.
* Reverter a imagem não desfaz migrations de banco.
