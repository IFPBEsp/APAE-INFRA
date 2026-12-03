# Applications GitOps

Os manifests usam a `main` do APAE-INFRA e sincronização manual. A raiz
descobre `apps/dev/*.yaml` e `apps/prod/*.yaml`; cada filha reconcilia o overlay
do seu produto no namespace correspondente. Projetos, namespaces, raiz e infraestrutura de bootstrap (como `infra/sealed-secrets.yaml`) são responsabilidade do bootstrap Ansible. Em clusters já inicializados, aplique `project-sealed-secrets.yaml` e `infra/sealed-secrets.yaml` e aguarde a CRD `sealedsecrets.bitnami.com` e o `sealed-secrets-controller` ficarem prontos antes de sincronizar overlays com `SealedSecret` (detalhes em [segredos e credenciais](../docs/boas-praticas/02-segredos-e-credenciais.md#aplicação-em-clusters-já-inicializados)).

Os Deployments começam com zero réplicas. Publicação, aprovação e promoção
alteram referências de imagens por PR, sem iniciar os serviços automaticamente.

Ver [arquitetura e sincronização](../docs/argocd/fluxo-argocd.md) e
[operação de releases](../docs/workflows/releases-gitops.md).
