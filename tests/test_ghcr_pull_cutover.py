"""Validate the GHCR pull SealedSecret preparation and cutover imagePullSecrets."""

import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
SEAL_SCRIPT = ROOT / "scripts/cutover/seal-ghcr-pull.sh"

CUTOVER_DEPLOYMENTS = {
    "apae-geral": {"api", "apae"},
    "apae-atendimento": {"atendimento", "atendimento-app"},
    "gestao-escolar": {"gestao-escolar-backend", "gestao-escolar-frontend"},
    "site-comemorativo": {"site-comemorativo"},
}


def render(path):
    output = subprocess.check_output(["kustomize", "build", str(path)], text=True)
    return list(yaml.safe_load_all(output))


class GhcrPullCutoverTest(unittest.TestCase):
    def test_shared_ghcr_pull_sealedsecret_and_manual_application(self):
        app = yaml.safe_load(
            (ROOT / "argocd/apps/policies/ghcr-pull-prod.yaml").read_text(encoding="utf-8")
        )
        self.assertEqual(app["metadata"]["name"], "ghcr-pull-prod")
        self.assertEqual(app["spec"]["project"], "apae")
        self.assertEqual(app["spec"]["source"]["path"], "kubernetes/infra/ghcr-pull/production")
        self.assertEqual(app["spec"]["destination"]["namespace"], "apae-prod")
        self.assertNotIn("automated", app["spec"].get("syncPolicy", {}))

        docs = render(ROOT / "kubernetes/infra/ghcr-pull/production")
        self.assertEqual(len(docs), 1)
        sealed = docs[0]
        self.assertEqual(sealed["apiVersion"], "bitnami.com/v1alpha1")
        self.assertEqual(sealed["kind"], "SealedSecret")
        self.assertEqual(sealed["metadata"]["name"], "ghcr-pull")
        self.assertEqual(sealed["metadata"]["namespace"], "apae-prod")
        self.assertEqual(sealed["spec"]["template"]["type"], "kubernetes.io/dockerconfigjson")
        self.assertEqual(sealed["spec"]["template"]["metadata"]["name"], "ghcr-pull")
        self.assertEqual(sealed["spec"]["template"]["metadata"]["namespace"], "apae-prod")
        self.assertIn(".dockerconfigjson", sealed["spec"]["encryptedData"])

    def test_cutover_overlays_attach_pull_secret_and_keep_a_safe_image_policy(self):
        # Valido antes, durante e depois da troca: o receptor da #226 grava
        # referencias do GHCR direto na branch de producao.
        for product, expected_deployments in CUTOVER_DEPLOYMENTS.items():
            with self.subTest(product=product):
                docs = render(ROOT / "kubernetes" / product / "overlays/cutover")
                self.assertFalse(
                    any(doc.get("kind") == "SealedSecret" and doc["metadata"]["name"] == "ghcr-pull" for doc in docs),
                    "ghcr-pull SealedSecret must be managed centrally to avoid Argo CD ownership conflicts",
                )
                deployments = {
                    doc["metadata"]["name"]: doc
                    for doc in docs
                    if doc.get("kind") == "Deployment"
                }
                for name in expected_deployments:
                    deploy = deployments[name]
                    spec = deploy["spec"]["template"]["spec"]
                    self.assertEqual(deploy["metadata"]["namespace"], "apae-prod")
                    self.assertEqual(deploy["spec"]["strategy"]["type"], "Recreate")
                    self.assertIs(spec["enableServiceLinks"], False)
                    self.assertEqual(spec["imagePullSecrets"], [{"name": "ghcr-pull"}])
                    for container in spec["containers"]:
                        image = container["image"]
                        self.assertIn("@sha256:", image)
                        if image.startswith("docker.io/apae-local/"):
                            # "Always" (padrao da base) tentaria baixar uma imagem que so existe no no.
                            self.assertIn(container["imagePullPolicy"], {"Never", "IfNotPresent"})
                        else:
                            self.assertTrue(image.startswith("ghcr.io/ifpbesp/"), image)
                            self.assertNotEqual(container["imagePullPolicy"], "Never")

    def test_seal_script_builds_strict_dockerconfigjson_without_leaking_token(self):
        fake_token = "example-test-secret-value-not-real"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            captured = root / "stdin.json"
            args_log = root / "args.txt"
            cert = root / "pub.pem"
            cert.write_text("dummy-cert", encoding="utf-8")
            out = root / "ghcr-pull-sealedsecret.yaml"

            fake_kubeseal = root / "kubeseal"
            fake_kubeseal.write_text(
                "#!/usr/bin/env python3\n"
                "import os, sys\n"
                "from pathlib import Path\n"
                "Path(os.environ['ARGS_LOG']).write_text(' '.join(sys.argv[1:]))\n"
                "Path(os.environ['CAPTURED_STDIN']).write_text(sys.stdin.read())\n"
                "print('''apiVersion: bitnami.com/v1alpha1\n"
                "kind: SealedSecret\n"
                "metadata:\n"
                "  creationTimestamp: null\n"
                "  name: ghcr-pull\n"
                "  namespace: apae-prod\n"
                "spec:\n"
                "  encryptedData:\n"
                "    .dockerconfigjson: AgFakeEncryptedPayload\n"
                "  template:\n"
                "    metadata:\n"
                "      name: ghcr-pull\n"
                "      namespace: apae-prod\n"
                "    type: kubernetes.io/dockerconfigjson''')\n",
                encoding="utf-8",
            )
            fake_kubeseal.chmod(0o755)

            env = {
                **os.environ,
                # O script usa o mesmo Python (com PyYAML) que executa os testes.
                "PATH": f"{root}:{Path(sys.executable).parent}:{os.environ['PATH']}",
                "GHCR_READ_TOKEN": fake_token,
                "ARGS_LOG": str(args_log),
                "CAPTURED_STDIN": str(captured),
            }
            result = subprocess.run(
                [str(SEAL_SCRIPT), "--username", "apae-bot", "--cert", str(cert), "--output", str(out)],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotIn(fake_token, out.read_text(encoding="utf-8"))
            self.assertNotIn("creationTimestamp", out.read_text(encoding="utf-8"))

            args = args_log.read_text(encoding="utf-8")
            self.assertIn("--scope strict", args)
            self.assertIn(f"--cert {cert}", args)

            secret = json.loads(captured.read_text(encoding="utf-8"))
            self.assertEqual(secret["kind"], "Secret")
            self.assertEqual(secret["type"], "kubernetes.io/dockerconfigjson")
            self.assertEqual(secret["metadata"], {"name": "ghcr-pull", "namespace": "apae-prod"})
            docker_cfg = json.loads(base64.b64decode(secret["data"][".dockerconfigjson"]).decode("utf-8"))
            self.assertEqual(docker_cfg["auths"]["ghcr.io"]["username"], "apae-bot")
            self.assertEqual(docker_cfg["auths"]["ghcr.io"]["password"], fake_token)

    def test_seal_script_never_traces_the_token(self):
        synthetic_token = "synthetic-xtrace-token-not-real"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_kubeseal = root / "kubeseal"
            # Falha depois de ler o token: o restante da selagem ja e coberto acima.
            fake_kubeseal.write_text("#!/bin/sh\ncat > /dev/null\nexit 1\n", encoding="utf-8")
            fake_kubeseal.chmod(0o755)
            base = {key: value for key, value in os.environ.items() if key != "GHCR_READ_TOKEN"}
            base["PATH"] = f"{root}:{Path(sys.executable).parent}:{base['PATH']}"
            command = [str(SEAL_SCRIPT), "--username", "apae-bot", "--output", str(root / "out.yaml")]
            cases = {
                "bash -x com variavel": (["bash", "-x", *command], {"GHCR_READ_TOKEN": synthetic_token}, ""),
                "bash -x com stdin": (["bash", "-x", *command, "--token-stdin"], {}, synthetic_token + "\n"),
                "SHELLOPTS herdado": (command, {"GHCR_READ_TOKEN": synthetic_token, "SHELLOPTS": "xtrace"}, ""),
            }
            for case, (args, extra, stdin) in cases.items():
                with self.subTest(case=case):
                    result = subprocess.run(args, capture_output=True, text=True, input=stdin,
                                            env={**base, **extra})
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn("+ set -euo pipefail", result.stderr)  # o trace estava ligado
                    self.assertNotIn(synthetic_token, result.stdout + result.stderr)

    def test_seal_script_rejects_placeholder_or_empty_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bad in ("", "SUBSTITUIR_PELO_BLOCO_CIFRADO_VIA_KUBESEAL"):
                with self.subTest(token=bad):
                    result = subprocess.run(
                        [str(SEAL_SCRIPT), "--username", "apae-bot", "--output", str(Path(tmp) / "out.yaml")],
                        capture_output=True,
                        text=True,
                        env={**os.environ, "GHCR_READ_TOKEN": bad},
                    )
                    self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
