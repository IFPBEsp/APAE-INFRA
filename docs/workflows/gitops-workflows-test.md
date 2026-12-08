# Workflow de testes dos workflows GitOps (`gitops-workflows-test.yml`)

> **Arquivo do workflow:** [`.github/workflows/gitops-workflows-test.yml`](../../.github/workflows/gitops-workflows-test.yml)
> **Suíte de testes:** [`tests/`](../../tests/)
> **Instalador do Kustomize:** [`.github/actions/setup-kustomize`](../../.github/actions/setup-kustomize/action.yml)
> **Issue de origem:** [APAE-INFRA #189](https://github.com/IFPBEsp/APAE-INFRA/issues/189)

## Objetivo

Executar a suíte de testes unitários (Python `unittest`) que valida os próprios workflows e ferramentas GitOps do repositório, cobrindo:

- a política de imagens dos overlays Kubernetes (`test_update_image_overlay.py`);
- os ambientes de release e o roteamento dos produtos (`test_release_environments.py`);
- a fronteira de confiança entre Applications de bootstrap e workloads de Gateway (`test_gateway_projects.py`);
- as referências internas dos workflows e a fronteira de confiança do commitlint reutilizável (`test_workflow_tooling.py`);
- os scripts de TLS do runtime com duplos isolados de Docker/systemd/rede (`test_runtime_tls.py`);
- a política de build/publicação restrita à `main` (`test_main_image_policy.py`);
- a allowlist do plano de aplicação do Ansible (`test_ansible_apply_plan.py`).

Os testes exercitam o código real dos workflows (steps `run`, scripts e manifests), com consultas a serviços externos simuladas por mocks. Nenhum secret de escrita, registro real ou criação de PR é utilizada.

Os testes de alternância Compose/k3s rodam no
[workflow dedicado](../../.github/workflows/runtime-mode-test.yml).
O job GitOps define `RUNTIME_MODE_TESTS_SKIP=1` para evitar executá-los
novamente. Os testes de TLS do runtime continuam na suíte GitOps.

## Gatilhos

O workflow é disparado em todo `pull_request` que altere um dos caminhos relacionados aos workflows GitOps, manifests, testes ou tooling:

```yaml
on:
  pull_request:
    paths:
      - '.github/workflows/update-image-overlay-*.yml'
      - '.github/workflows/docker-build-publish-image.yml'
      - 'argocd/**'
      - 'kubernetes/infra/nginx-gateway*/**'
      - 'ansible/roles/argocd_bootstrap/tasks/bootstrap.yml'
      - 'tests/test_gateway_projects.py'
      - 'tests/test_main_image_policy.py'
      - 'tests/test_workflow_tooling.py'
      - '.github/actionlint.yaml'
      - '.github/tools/commitlint/**'
      - '.github/workflows/commitlint*.yml'
      - '.github/workflows/gitleaks.yml'
      - '.github/workflows/k8s-lint.yml'
      - '.github/workflows/workflow-lint.yml'
      - '.github/workflows/gitops-workflows-test.yml'
      - 'tests/test_update_image_overlay.py'
      - 'tests/test_release_environments.py'
      - 'kubernetes/**'
      - 'argocd/**'
      - '.github/workflows/approve-release.yml'
      - '.github/workflows/promote-release.yml'
      - '.github/workflows/rollback-release.yml'
      - 'scripts/ci/**'
      - 'tests/test_runtime_tls.py'
      - 'ansible/roles/runtime_mode/templates/**'
      - 'ansible/inventories/production/group_vars/production.yml'
      - 'tests/test_ansible_apply_plan.py'
      - 'ansible/scripts/apply-plan.sh'
      - '.github/actions/setup-kustomize/**'
```

Como o filtro `paths` restringe a execução aos arquivos relevantes, PRs sem alterações nesses caminhos não disparam o workflow. Por ser um check de testes (não um check obrigatório de gates em todos os PRs), o filtro não bloqueia o merge de mudanças alheias ao GitOps.

## Inputs

Este workflow não possui inputs. Ele não é reutilizável (`workflow_call`) e não expõe `workflow_dispatch`.

A configuração é feita diretamente no YAML:

| Item | Valor | Descrição |
| --- | --- | --- |
| Runner | `ubuntu-24.04` | Ambiente de execução. |
| Timeout | `5` minutos | Limita a duração do job. |
| Kustomize | `v5.8.1` | Instalado pela action local `$.github/actions/setup-kustomize` com verificação de checksum SHA-256. |
| Dependências Python | `PyYAML==6.0.3`, `Jinja2==3.1.6`, `cryptography==50.0.2` | Instaladas em um venv temporário em `$RUNNER_TEMP`. |

As versões das dependências devem ser atualizadas no próprio workflow e validadas em um PR.

## Secrets

Não há secrets. O token padrão do repositório é usado apenas para o checkout e para a instalação do Kustomize (rede pública). Os testes de registro utilizam mocks e não dependem de credenciais reais.

## Permissões

Permissões declaradas no nível do workflow:

```yaml
permissions:
  contents: read
```

A permissão é a mínima necessária para o checkout. A action `actions/checkout` é referenciada por SHA completo e usa `persist-credentials: false`. A action local `$.github/actions/setup-kustomize` é resolvida pelo próprio repositório e revisão do workflow.

## Exemplo de uso

### Execução automática em um PR

Abra um Pull Request alterando, por exemplo, um teste ou um workflow GitOps:

```text
tests/test_update_image_overlay.py
```

O job `test` será executado e:

- **aprovado** quando todos os testes passarem;
- **reprovado** com o log detalhado do `unittest discover` apontando o teste e a asserção que falhou.

### Execução local

Com Python 3, PyYAML, Jinja2, cryptography e Kustomize v5.8.1 no `PATH`:

```bash
RUNTIME_MODE_TESTS_SKIP=1 python3 -B -m unittest discover -s tests -v
```

O mesmo comando é executado pelo CI. A instalação do Kustomize local pode ser feita manualmente ou pelo instalador em [`.github/actions/setup-kustomize/action.yml`](../../.github/actions/setup-kustomize/action.yml).

### Exemplo de falha que reprova o PR

```text
FAIL: test_main_image_policy.py::CurrentMainTest::test_rejects_out_of_order_build
AssertionError: Step 'Recheck main before promotion' must re-run the main guard
```

## Cobertura da suíte

| Arquivo de teste | O que valida |
| --- | --- |
| `test_update_image_overlay.py` | Inputs, payloads, allowlist de overlays, autenticação GHCR, idempotência e isolamento de checkouts do workflow de atualização de imagens. |
| `test_release_environments.py` | Roteamento dos quatro produtos, steps de release e manifests reais em cópias descartáveis. |
| `test_gateway_projects.py` | Fronteira de confiança entre Applications de bootstrap e workloads de Gateway nos AppProjects do ArgoCD. |
| `test_workflow_tooling.py` | Referências internas `$/` dos workflows e fronteira de confiança do commitlint reutilizável. |
| `test_runtime_tls.py` | Renderização e execução dos scripts de TLS do runtime com duplos de Docker/systemd/rede isolados. |
| `test_main_image_policy.py` | Restrição de build/publicação à `main` e rejeição de builds fora de ordem nos workflows de imagem. |
| `test_ansible_apply_plan.py` | Allowlist de playbooks do plano de aplicação do Ansible. |

## Referências

- [Workflow de atualização de overlay de imagens](update-image-overlay.md)
- [Publicação pela main dos produtos](publicacao-main-produtos.md)
- [Kustomize](https://kustomize.io/)
