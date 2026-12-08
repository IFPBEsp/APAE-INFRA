# Excertos sanitizados — Codespace 2026-12-08

Ambiente: GitHub Codespaces + container privilegiado Ubuntu 22.04 (geerlingguy/docker-ubuntu2204-ansible),
k3s com snapshotter native e secrets-encryption.
Inventário efêmero via community.docker.docker (não é a VPS de produção).

## 1) Bloqueio de downgrade

```text
[ERROR]: Task failed: Action failed: Destino inválido: não são permitidos downgrade, mudança de major, salto superior a uma minor version ou repetição da versão atual. Faça upgrades sequenciais, uma minor version por vez.
    "msg": "Destino inválido: não são permitidos downgrade, mudança de major, salto superior a uma minor version ou repetição da versão atual. Faça upgrades sequenciais, uma minor version por vez."
PLAY RECAP *********************************************************************
k3s-test                   : ok=17   changed=0    unreachable=0    failed=1    skipped=1    rescued=0    ignored=0   
```

Versão após: k3s version v1.35.11+k3s1 (131e6d9a) go version go1.26.11
Resultado: PASS

## 2) Falha antes da substituição (SHA inválido)

```text
[ERROR]: Task failed: Module failed: The checksum for /root/.ansible/tmp/ansible-tmp-1796756734.1594574-15030-140556273033577/tmp60kvv8on did not match bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb; it was d73847bcd3c5fccef0115b372e2f9a91f3032dc84bbf71518a4617565294d313.
fatal: [k3s-test]: FAILED! => {"changed": false, "checksum_dest": null, "checksum_src": "fb66540ea9142a0b6fadc3ca68086c049a0cb92b", "dest": "/usr/local/bin/k3s.upgrade-20261208T190524Z", "elapsed": 0, "msg": "The checksum for /root/.ansible/tmp/ansible-tmp-1796756734.1594574-15030-140556273033577/tmp60kvv8on did not match bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb; it was d73847bcd3c5fccef0115b372e2f9a91f3032dc84bbf71518a4617565294d313.", "src": "/root/.ansible/tmp/ansible-tmp-1796756734.1594574-15030-140556273033577/tmp60kvv8on", "url": "https://github.com/k3s-io/k3s/releases/download/v1.36.5%2Bk3s1/k3s"}
fatal: [k3s-test]: FAILED! => {"changed": false, "msg": "Upgrade interrompido antes da substituição do binário. Nenhuma alteração foi feita em /usr/local/bin/k3s. Consulte o runbook ansible/docs/k3s-upgrade.md e o registro da intervenção."}
PLAY RECAP *********************************************************************
k3s-test                   : ok=25   changed=0    unreachable=0    failed=1    skipped=1    rescued=1    ignored=0   
```

SHA antes/depois iguais: d8f79c8c5773ba5ac5709f20e2ad79019f2e61c9674a3a5d60b366f597cb5e97 == d8f79c8c5773ba5ac5709f20e2ad79019f2e61c9674a3a5d60b366f597cb5e97
Resultado: PASS

## 3) Upgrade com sucesso v1.35.11+k3s1 -> v1.36.5+k3s1

```text
    "msg": "Upgrade permitido de v1.35.11+k3s1 para v1.36.5+k3s1 segundo as regras locais de versionamento."
    "msg": "k3s atualizado para v1.36.5+k3s1."
PLAY RECAP *********************************************************************
k3s-test                   : ok=50   changed=9    unreachable=0    failed=0    skipped=1    rescued=0    ignored=0   
```

Antes: k3s version v1.35.11+k3s1 (131e6d9a)
Depois: k3s version v1.36.5+k3s1 (3dd98cc5)
Resultado: PASS

## 4/5) Falha pós-substituição e rollback

Não concluídos de forma limpa neste Codespace: tentativa de induzir falha após
replace via iptables conflitou com checagens pré-upgrade / sessão SSH.
Cluster descartável permanece em v1.36.5+k3s1 após o upgrade bem-sucedido.
