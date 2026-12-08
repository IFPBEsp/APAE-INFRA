# Credencial privada do GHCR em produção (`ghcr-pull`)

Este guia descreve a estrutura do `SealedSecret` `ghcr-pull` no namespace `apae-prod`, a ligação nos quatro overlays `cutover`, o procedimento para selar o PAT classic (`read:packages`) e a ordem segura para migrar de imagens locais (`docker.io/apae-local/...` com `imagePullPolicy: Never`) para o GHCR privado sem deixar um produto fora do ar por falha de download.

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

4. Antes de abrir o PR, confira que o token lê cada pacote. Isso testa só o acesso da estação, não o do nó. Repita o último comando para as sete imagens, com uma tag `sha-<commit>` existente:

   ```bash
   export DOCKER_CONFIG=$(mktemp -d)
   docker login ghcr.io --username <usuario-github-dono-do-pat>   # cole o token no prompt
   docker manifest inspect ghcr.io/ifpbesp/<imagem>:<tag> > /dev/null && echo OK
   docker logout ghcr.io; rm -rf "$DOCKER_CONFIG"; unset DOCKER_CONFIG
   ```

Anote a data de expiração do PAT. Com `Recreate`, um token vencido ou sem acesso deixa o produto **fora do ar** no próximo deploy, porque o pod antigo sai antes do download. Para rotacionar, repita os passos 2 a 4, faça o merge, sincronize `ghcr-pull-prod` e [valide o download no nó](#validar-o-download-no-nó-com-um-pod-descartável).

## Ordem segura de ativação

O ponto crítico: a base dos produtos define `imagePullPolicy: Always`. **Apenas apagar** a linha `Never` de uma imagem `docker.io/apae-local/...` faria o kubelet tentar baixá-la de um registro onde ela não existe. A troca intermediária é de `Never` para `IfNotPresent`.

Em produção, `ghcr-pull-prod` e as quatro Applications de produto têm sync **manual**. O merge na branch muda só o Git: a `apae-root` registra `ghcr-pull-prod`, os produtos ficam `OutOfSync` e nada reinicia.

1. **Integrar esta mudança**, sem sincronizar os produtos.
2. **Selar o PAT** (seção anterior), em PR próprio para `deploy/k3s-cutover-169`.
3. **Criar o Secret antes de qualquer produto.** Sincronize manualmente `ghcr-pull-prod`. Não sincronize com o placeholder. Confirme:

   ```bash
   sudo k3s kubectl get secret ghcr-pull -n apae-prod -o jsonpath='{.type}{"\n"}'
   # esperado: kubernetes.io/dockerconfigjson
   ```

4. **Validar o download no nó** com o [Pod descartável](#validar-o-download-no-nó-com-um-pod-descartável), para cada imagem do GHCR que for liberada, usando o digest exato. Sem esse resultado, não sincronize o produto.
5. **Sincronizar um produto por vez, em janela acordada.** Cada sync que muda o Pod reinicia o produto (`Recreate`: fora do ar até as sondas passarem). Acompanhe o rollout, a saúde HTTP, os fluxos principais e a memória do nó antes do próximo. Ordem sugerida: Site, depois os demais.

Cada produto passa por duas liberações:

* **Preparação, ainda com a imagem local:** em PR próprio, troque somente `imagePullPolicy: Never` por `imagePullPolicy: IfNotPresent` no `local-images.yaml`. Preserve `Recreate`, `rollingUpdate: null`, `enableServiceLinks: false` e `requests.cpu: 50m`. O sync aplica juntos essa troca e o `imagePullSecrets`, com um único reinício.
* **Primeira imagem do GHCR:** no próximo merge na `main` do produto, o receptor da #226 grava `newName: ghcr.io/ifpbesp/<imagem>` com o digest verificado. A Application fica `OutOfSync`. Faça o passo 4 com esse digest e só então o passo 5.

Antes de qualquer sync de produto, confira no diff do Argo CD quais imagens mudam. Um digest já gravado na branch é liberado junto, mesmo que o sync tenha outro motivo.

## Validar o download no nó com um Pod descartável

Este é um roteiro para quem tem autorização de operar o cluster. O Pod usa o mesmo namespace e o mesmo `imagePullSecrets` dos produtos, e substitui o entrypoint da imagem: a aplicação não inicia, não conecta no banco e não roda migrations. Ele não tem o label `app`, então nenhum Service o seleciona.

1. Descubra os digests que o sync vai aplicar, em um checkout atualizado da `deploy/k3s-cutover-169`:

   ```bash
   kustomize build kubernetes/<produto>/overlays/cutover | grep 'image: ghcr.io/'
   ```

2. Na VPS, crie um Pod por imagem:

   ```bash
   IMAGE='ghcr.io/ifpbesp/<imagem>@sha256:<digest>'
   POD="ghcr-pull-check-$(date +%s)"
   sudo k3s kubectl create -f - <<EOF
   apiVersion: v1
   kind: Pod
   metadata:
     name: $POD
     namespace: apae-prod
   spec:
     restartPolicy: Never
     activeDeadlineSeconds: 600
     automountServiceAccountToken: false
     enableServiceLinks: false
     imagePullSecrets:
       - name: ghcr-pull
     containers:
       - name: pull
         image: $IMAGE
         imagePullPolicy: Always
         command: ["/bin/sh", "-c", "exit 0"]
         resources:
           requests: {cpu: 10m, memory: 16Mi}
           limits: {cpu: 100m, memory: 64Mi}
         securityContext:
           runAsNonRoot: true
           runAsUser: 65534
           readOnlyRootFilesystem: true
           allowPrivilegeEscalation: false
           capabilities: {drop: [ALL]}
   EOF
   ```

3. Leia os eventos, repetindo o comando até aparecer o resultado do download:

   ```bash
   sudo k3s kubectl -n apae-prod get events --field-selector "involvedObject.name=$POD"
   ```

   | Evento | Resultado |
   | --- | --- |
   | `Pulled` com `Successfully pulled image` e o digest esperado | **Aprovado.** O estado final do contêiner não importa: sem `/bin/sh` na imagem ele falha ao iniciar, mas o download já aconteceu. |
   | `FailedToRetrieveImagePullSecret`, `Failed`, `ErrImagePull` ou `ImagePullBackOff` | **Reprovado.** Revise o Secret, o acesso do PAT ao pacote e o digest. |
   | `FailedScheduling` ou nenhum evento de download | **Inconclusivo.** Resolva a causa (memória, por exemplo) e repita. |

4. Apague o Pod:

   ```bash
   sudo k3s kubectl -n apae-prod delete pod "$POD"
   ```

A imagem baixada fica no nó, o que encurta a indisponibilidade do sync seguinte.

## Sync automático em produção

Esta mudança não habilita o sync automático. O backup da #108 aborta a captura se qualquer uma das quatro Applications de produção estiver com ele habilitado, porque o Argo CD poderia religar os workloads durante a pausa. A automação fica condicionada a:

1. rollout e revert validados em homologação com as imagens reais (#210);
2. um ensaio que comprove captura, pausa e retomada dos workloads pelo backup com a automação prevista. Se a solução for suspender o sync durante a janela, considere que a `apae-root` tem `selfHeal` e reaplica a configuração das Applications filhas.

Até lá, o receptor da #226 grava o digest no Git e a liberação em produção continua dependendo do sync manual.

### Condições por produto antes da primeira imagem do GHCR

Situação lida em 8 de dezembro de 2026. Reconfirme na data.

| Produto | Condição pendente |
| --- | --- |
| Site Comemorativo | Último build da `main` (`daac20e`) com sucesso. Conferir caminho base e links na raiz do domínio com a imagem do GHCR. |
| APAE Geral | **Bloqueado.** A `main` (`0c03816`) não tem execução de publicação, e a imagem local do frontend inclui [o patch de registro anual](../../scripts/cutover/patches/apae-geral-annual-registry-url.patch), ainda ausente na `main` do produto. Sem ele, a criação e a listagem de anos voltam a falhar. |
| APAE Gestão Escolar | O build da `main` (`49321f2`) falhou. O build local do frontend também precisou ajustar o contexto Docker (`jest.setup.ts`). |
| APAE Atendimento | A `main` (`5718171`) não tem execução de publicação. Confirmar publicação, variáveis de build do frontend e migrations. |

Imagens publicadas pela CI podem ter variáveis de build diferentes das construídas localmente, e um backend novo pode aplicar migrations no startup. Compare as variáveis e confirme o backup antes de liberar cada produto.

## Rollback

* Falha de pull ou regressão depois da liberação: **reverta o commit de produção** em `deploy/k3s-cutover-169` e sincronize manualmente o produto. O overlay volta a `docker.io/apae-local/...`, que `IfNotPresent` encontra no nó. Não remova as imagens locais do containerd até o aceite.
* Reverter a imagem não desfaz migrations de banco.
