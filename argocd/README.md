# Applications GitOps

A [raiz](app-of-apps.yaml) lê a `main` do APAE-INFRA e descobre Applications
em `apps/dev/`, `apps/prod/` e `apps/infra/`. As filhas dos produtos leem a
mesma branch, usam os overlays `dev` e `prod` e sincronizam manualmente,
assim como a raiz, conforme a [#106](https://github.com/IFPBEsp/APAE-INFRA/issues/106).

Namespaces, AppProjects, raiz e objetos de bootstrap são aplicados pelo
Ansible. O [Sealed Secrets](infra/sealed-secrets.yaml) tem política automática
própria e fica fora da raiz. Em clusters existentes, aguarde o controller e a
CRD antes do sync dos overlays com `SealedSecret`. Veja o
[procedimento](../docs/boas-praticas/02-segredos-e-credenciais.md#aplicação-em-clusters-já-inicializados).

Os Deployments começam com zero réplicas. Publicação, aprovação e promoção
alteram referências de imagens por PR, sem iniciar os serviços automaticamente.

Ver [arquitetura e sincronização](../docs/argocd/fluxo-argocd.md) e
[operação de releases](../docs/workflows/releases-gitops.md).
