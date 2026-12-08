"""Testes da promoção automática para o overlay de produção do corte."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/ci/promote_cutover.py"
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/update-image-overlay-reusable.yml").read_text())
BRANCH = "deploy/k3s-cutover-169"
COMMIT = "abcdef0" + "0" * 33
PRODUCTS = {
    "apae-geral": ("IFPBEsp/APAE", "apae-geral", ("backend", "frontend")),
    "apae-atendimento": ("IFPBEsp/APAE-atendimento", "apae-atendimento", ("backend", "frontend")),
    "apae-gestao-escolar": ("IFPBEsp/APAE-gestao-escolar", "gestao-escolar", ("backend", "frontend")),
    "site-comemorativo": ("IFPBEsp/apae-site-comemorativo", "site-comemorativo", (None,)),
}


MIGRATION_DIRS = {
    "apae-geral": "apps/api/src/main/resources/db/migration",
    "apae-atendimento": "backend/atendimento/src/main/resources/db/migration",
    "apae-gestao-escolar": "api/src/main/resources/db/migration",
    "site-comemorativo": "prisma/migrations",
}


def image_for(application, component):
    if component is None:
        return "ghcr.io/ifpbesp/apae-site-comemorativo"
    return f"ghcr.io/ifpbesp/{application}-{component}"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, text=True,
                          capture_output=True).stdout.strip()


class PromoteCutoverTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.remote = self.root / "remote.git"
        self.work = self.root / "work"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text('#!/bin/sh\ncase "$*" in\n  *git/trees/*) cat "$TREE_FILE" ;;\n'
                      '  *) printf "%s\\n" "$MAIN_HEAD" ;;\nesac\n')
        gh.chmod(0o755)

    def fixture(self, application, local_patch=True, pull_policy="Never", pull="pod",
                migrations=("V1__init.sql",), confirmed=("V1__init.sql",)):
        """Monta a branch do corte; ``pull`` e pod, sa, sa-empty, empty ou none."""
        repository, directory, components = PRODUCTS[application]
        seed = self.root / "seed"
        base = seed / "kubernetes" / directory / "base"
        base.mkdir(parents=True)
        containers = [{"name": component or "site", "image": image_for(application, component) + ":latest"}
                      for component in components]
        containers.append({"name": "sidecar", "image": "ghcr.io/other/service:1.0"})
        pod = {"containers": containers}
        resources = ["deployment.yaml"]
        if pull == "pod":
            pod["imagePullSecrets"] = [{"name": "ghcr-pull"}]
        elif pull == "empty":
            pod["imagePullSecrets"] = []
        elif pull in ("sa", "sa-empty"):
            pod["serviceAccountName"] = "app"
            account = {"apiVersion": "v1", "kind": "ServiceAccount", "metadata": {"name": "app"}}
            if pull == "sa":
                account["imagePullSecrets"] = [{"name": "ghcr-pull"}]
            (base / "serviceaccount.yaml").write_text(yaml.safe_dump(account))
            resources.append("serviceaccount.yaml")
        (base / "deployment.yaml").write_text(yaml.safe_dump({
            "apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": "app"},
            "spec": {"selector": {"matchLabels": {"app": "app"}}, "template": {
                "metadata": {"labels": {"app": "app"}}, "spec": pod}},
        }))
        (base / "kustomization.yaml").write_text(yaml.safe_dump({"resources": resources}))
        prod = base.parent / "overlays/prod"
        prod.mkdir(parents=True)
        (prod / "kustomization.yaml").write_text("resources:\n- ../../base\n")
        cutover = base.parent / "overlays/cutover"
        cutover.mkdir()
        images = [{"name": image_for(application, component),
                   "newName": "docker.io/apae-local/" + image_for(application, component).rsplit("/", 1)[1],
                   "digest": "sha256:" + "0" * 64} for component in components]
        kustomization = {"apiVersion": "kustomize.config.k8s.io/v1beta1", "kind": "Kustomization",
                         "namespace": "apae-prod", "resources": ["../prod"], "images": images}
        if local_patch:
            kustomization["patches"] = [{"path": "local-images.yaml"}]
            (cutover / "local-images.yaml").write_text(yaml.safe_dump({
                "apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": "app"},
                "spec": {"template": {"spec": {"containers": [
                    {"name": component or "site", "imagePullPolicy": pull_policy} for component in components]}}},
            }))
        if confirmed is not None:
            (cutover / "migrations-confirmed.txt").write_text(
                "# migrations aplicadas e conferidas em producao\n" + "".join(f"{m}\n" for m in confirmed))
        self.write_tree(application, migrations)
        self.overlay = cutover / "kustomization.yaml"
        self.overlay.write_text(yaml.safe_dump(kustomization, sort_keys=False))
        git(seed, "init", "--quiet", "-b", BRANCH)
        git(seed, "add", ".")
        git(seed, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", "seed")
        subprocess.run(["git", "clone", "--quiet", "--bare", str(seed), str(self.remote)], check=True)
        subprocess.run(["git", "clone", "--quiet", "--branch", BRANCH, str(self.remote), str(self.work)], check=True)
        self.overlay_path = Path("kubernetes") / directory / "overlays/cutover/kustomization.yaml"
        self.targets = [{"image": image_for(application, component), "digest": "sha256:" + char * 64}
                        for component, char in zip(components, "ab")]
        self.repository = repository
        self.application = application

    def write_tree(self, application, migrations):
        directory = MIGRATION_DIRS[application]
        tree = [{"path": "README.md", "type": "blob"}, {"path": directory, "type": "tree"}]
        for name in migrations:
            if application == "site-comemorativo":
                tree.append({"path": f"{directory}/{name}", "type": "tree"})
                tree.append({"path": f"{directory}/{name}/migration.sql", "type": "blob"})
            else:
                tree.append({"path": f"{directory}/{name}", "type": "blob"})
        if application == "site-comemorativo":
            tree.append({"path": f"{directory}/migration_lock.toml", "type": "blob"})
        self.tree_file = self.root / "tree.json"
        self.tree_file.write_text(json.dumps({"truncated": False, "tree": tree}))

    def run_script(self, main_head=COMMIT, **overrides):
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}",
               "APPLICATION": self.application, "TARGETS_JSON": json.dumps(self.targets),
               "SOURCE_REPOSITORY": self.repository, "SOURCE_COMMIT": COMMIT,
               "PRODUCTION_BRANCH": BRANCH, "COMMIT_AUTHOR_NAME": "updater[bot]",
               "COMMIT_AUTHOR_EMAIL": "1+updater[bot]@users.noreply.github.com",
               "VERIFICATION_RUN": "https://github.com/IFPBEsp/APAE-INFRA/actions/runs/1",
               "GITHUB_OUTPUT": str(self.root / "output"), "MAIN_HEAD": main_head,
               "TREE_FILE": str(self.tree_file), **overrides}
        return subprocess.run([sys.executable, str(SCRIPT)], cwd=self.work, env=env,
                              text=True, capture_output=True)

    def remote_head(self):
        return git(self.remote, "rev-parse", f"refs/heads/{BRANCH}")

    def remote_overlay(self):
        return yaml.safe_load(git(self.remote, "show", f"refs/heads/{BRANCH}:{self.overlay_path.as_posix()}"))

    def test_all_products_get_ghcr_digests_in_one_commit(self):
        for application in PRODUCTS:
            with self.subTest(application=application):
                self.tearDown_fixture()
                self.fixture(application, local_patch=False)
                before = self.remote_head()
                result = self.run_script()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(git(self.remote, "rev-parse", f"{BRANCH}~1"), before)
                changed = git(self.remote, "diff", "--name-only", before, BRANCH).splitlines()
                self.assertEqual(changed, [self.overlay_path.as_posix()])
                images = {entry["name"]: entry for entry in self.remote_overlay()["images"]}
                for target in self.targets:
                    entry = images[target["image"]]
                    self.assertEqual(entry["newName"], target["image"])
                    self.assertEqual(entry["digest"], target["digest"])
                checkout = self.root / "check"
                subprocess.run(["git", "clone", "--quiet", "--branch", BRANCH, str(self.remote), str(checkout)], check=True)
                rendered = subprocess.check_output(
                    ["kustomize", "build", str(checkout / self.overlay_path.parent)], text=True)
                for target in self.targets:
                    self.assertIn(f"{target['image']}@{target['digest']}", rendered)
                self.assertIn("ghcr.io/other/service:1.0", rendered)
                self.assertNotIn("apae-local", rendered)
                message = git(self.remote, "log", "-1", "--format=%B", BRANCH)
                self.assertIn(f"chore(gitops): atualiza producao de {application}", message)
                self.assertIn(f"{self.repository}@{COMMIT}", message)
                self.assertIn("commit=", (self.root / "output").read_text())

    def tearDown_fixture(self):
        for path in (self.root / "seed", self.remote, self.work, self.root / "check", self.root / "output",
                     self.root / "tree.json"):
            if path.is_dir():
                subprocess.run(["rm", "-rf", str(path)], check=True)
            elif path.exists():
                path.unlink()

    def test_second_delivery_is_idempotent(self):
        self.fixture("apae-geral", local_patch=False)
        self.assertEqual(self.run_script().returncode, 0)
        head = self.remote_head()
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remote_head(), head)
        self.assertIn("changed=false", (self.root / "output").read_text())

    def test_local_image_patch_blocks_promotion(self):
        self.fixture("apae-geral", local_patch=True)
        before = self.remote_head()
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("imagePullPolicy Never", result.stderr)
        self.assertEqual(self.remote_head(), before)
        self.assertEqual(git(self.work, "status", "--porcelain"), "")

    def test_local_image_patch_with_if_not_present_is_accepted(self):
        for policy in ("IfNotPresent", "Always"):
            with self.subTest(policy=policy):
                self.fixture("site-comemorativo", local_patch=True, pull_policy=policy)
                before = self.remote_head()
                result = self.run_script()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotEqual(self.remote_head(), before)
                self.assertIn("changed=true", (self.root / "output").read_text())
                self.tearDown_fixture()

    def test_missing_pull_configuration_blocks_promotion(self):
        for pull in ("none", "empty", "sa-empty"):
            with self.subTest(pull=pull):
                self.fixture("site-comemorativo", local_patch=False, pull=pull)
                before = self.remote_head()
                result = self.run_script()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("imagePullSecrets ghcr-pull", result.stderr)
                self.assertEqual(self.remote_head(), before)
                self.assertEqual(git(self.work, "status", "--porcelain"), "")
                self.tearDown_fixture()

    def test_pull_secret_on_service_account_is_accepted(self):
        self.fixture("apae-atendimento", local_patch=True, pull_policy="IfNotPresent", pull="sa")
        before = self.remote_head()
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(self.remote_head(), before)

    def test_unconfirmed_migration_holds_promotion(self):
        cases = (
            ("apae-geral", ("V1__init.sql", "V2__nova.sql"), ("V1__init.sql",), "V2__nova.sql"),
            ("site-comemorativo", ("20260123002033_init", "20261201000000_nova"),
             ("20260123002033_init",), "20261201000000_nova"),
            ("apae-gestao-escolar", ("V1__init.sql",), None, "V1__init.sql"),
        )
        for application, migrations, confirmed, pending in cases:
            with self.subTest(application=application):
                self.fixture(application, local_patch=False, migrations=migrations, confirmed=confirmed)
                before = self.remote_head()
                result = self.run_script()
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Promocao retida", result.stdout)
                self.assertIn(pending, result.stdout)
                self.assertEqual(self.remote_head(), before)
                output = (self.root / "output").read_text()
                self.assertIn("held=true", output)
                self.assertIn("changed=false", output)
                self.tearDown_fixture()

    def test_confirmed_migration_releases_promotion(self):
        self.fixture("site-comemorativo", local_patch=False,
                     migrations=("20260123002033_init",), confirmed=("20260123002033_init",))
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("held=false", (self.root / "output").read_text())
        self.assertIn("changed=true", (self.root / "output").read_text())

    def test_missing_migration_directory_fails_closed(self):
        self.fixture("apae-geral", local_patch=False)
        self.tree_file.write_text(json.dumps({"truncated": False, "tree": [{"path": "README.md", "type": "blob"}]}))
        before = self.remote_head()
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Diretorio de migrations ausente", result.stderr)
        self.assertEqual(self.remote_head(), before)

    def test_stale_source_commit_does_not_touch_production(self):
        self.fixture("site-comemorativo", local_patch=False)
        before = self.remote_head()
        result = self.run_script(main_head="f" * 40)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("HEAD da main", result.stderr)
        self.assertEqual(self.remote_head(), before)

    def test_rejected_push_is_retried_on_top_of_new_branch_head(self):
        self.fixture("apae-atendimento", local_patch=False)
        other = self.root / "other"
        subprocess.run(["git", "clone", "--quiet", "--branch", BRANCH, str(self.remote), str(other)], check=True)
        (other / "other.txt").write_text("outro produto\n")
        git(other, "add", "other.txt")
        git(other, "-c", "user.name=o", "-c", "user.email=o@o", "commit", "-qm", "other")
        git(other, "push", "-q", "origin", "HEAD:refs/heads/tmp-other")
        hook = self.remote / "hooks/pre-receive"
        marker = self.root / "rejected-once"
        # Na primeira tentativa, outro produto avança a branch e o push é recusado.
        hook.write_text(f'''#!/bin/sh
if [ ! -e "{marker}" ]; then
  touch "{marker}"
  env -u GIT_QUARANTINE_PATH git update-ref refs/heads/{BRANCH} refs/heads/tmp-other
  exit 1
fi
''')
        hook.chmod(0o755)
        result = self.run_script()
        self.assertTrue(marker.exists())
        self.assertIn("tentativa 1", result.stderr)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(git(self.remote, "rev-parse", f"{BRANCH}~1"),
                         git(self.remote, "rev-parse", "refs/heads/tmp-other"))
        self.assertEqual(self.remote_overlay()["images"][0]["newName"], self.targets[0]["image"])

    def test_invalid_contracts_fail_without_push(self):
        self.fixture("apae-geral", local_patch=False)
        before = self.remote_head()
        wrong_digest = [dict(self.targets[0], digest="sha256:bad"), self.targets[1]]
        for overrides in (
            {"TARGETS_JSON": json.dumps(self.targets[:1])},
            {"TARGETS_JSON": json.dumps(self.targets + self.targets[:1])},
            {"TARGETS_JSON": json.dumps(wrong_digest)},
            {"TARGETS_JSON": json.dumps([{"image": "ghcr.io/other/x", "digest": "sha256:" + "a" * 64},
                                         self.targets[1]])},
            {"TARGETS_JSON": "not-json"},
            {"PRODUCTION_BRANCH": "main"},
            {"SOURCE_REPOSITORY": "IFPBEsp/APAE-atendimento"},
            {"APPLICATION": "../../etc"},
            {"SOURCE_COMMIT": "123"},
        ):
            with self.subTest(overrides=overrides):
                result = self.run_script(**overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(self.remote_head(), before)

    def test_missing_rule_or_other_image_change_restores_overlay(self):
        self.fixture("apae-geral", local_patch=False)
        data = yaml.safe_load(self.overlay.read_text())
        data["images"] = data["images"][:1]
        (self.work / self.overlay_path).write_text(yaml.safe_dump(data, sort_keys=False))
        git(self.work, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "remove rule")
        git(self.work, "push", "-q", "origin", f"HEAD:{BRANCH}")
        before = self.remote_head()
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("exatamente uma regra", result.stderr)
        self.assertEqual(self.remote_head(), before)
        self.assertEqual(git(self.work, "status", "--porcelain"), "")


class WorkflowProductionStepsTest(unittest.TestCase):
    def test_production_runs_after_all_verifications_in_both_jobs(self):
        for job, verifiers in (
            ("update-image", ("Verify image build provenance", "Verify published SBOM attestation",
                              "Verify published Cosign signature", "Recheck main before opening pull request")),
            ("update-release", ("Verify both build attestations", "Verify both SBOM attestations",
                                "Verify both Cosign signatures", "Recheck main before opening pull request")),
        ):
            with self.subTest(job=job):
                steps = WORKFLOW["jobs"][job]["steps"]
                names = [step["name"] for step in steps]
                promote = names.index("Promote verified digests to production")
                checkout = names.index("Checkout production manifests")
                gate = names.index("Check production promotion switch")
                self.assertLess(gate, checkout)
                gate_step = steps[gate]
                self.assertEqual(gate_step["id"], "production-gate")
                self.assertEqual(gate_step["env"]["ENABLED_APPLICATIONS"],
                                 "${{ vars.PRODUCTION_PROMOTION_APPLICATIONS }}")
                for index in (checkout, promote):
                    self.assertEqual(steps[index]["if"], "steps.production-gate.outputs.enabled == 'true'")
                for later in steps[gate + 1:]:
                    if later["name"] not in ("Checkout production manifests",
                                             "Promote verified digests to production"):
                        self.assertNotIn("production-gate", str(later.get("if", "")))
                for verifier in verifiers:
                    self.assertLess(names.index(verifier), checkout)
                self.assertLess(checkout, promote)
                checkout_step = steps[checkout]
                self.assertEqual(checkout_step["with"]["ref"], BRANCH)
                self.assertEqual(checkout_step["with"]["path"], "cutover")
                self.assertFalse(checkout_step["with"]["persist-credentials"])
                self.assertEqual(checkout_step["with"]["token"], "${{ steps.app-token.outputs.token }}")
                step = steps[promote]
                self.assertEqual(step["working-directory"], "cutover")
                self.assertEqual(step["env"]["PRODUCTION_BRANCH"], BRANCH)
                self.assertEqual(step["env"]["SOURCE_COMMIT"], "${{ inputs.source-commit }}")
                self.assertIn("scripts/ci/promote_cutover.py", step["run"])
                self.assertIn("::add-mask::", step["run"])
                self.assertNotIn("--force", step["run"])
                self.assertNotIn("git push", step["run"])

    def test_production_switch_is_off_by_default_and_per_product(self):
        step = next(step for step in WORKFLOW["jobs"]["update-image"]["steps"]
                    if step["name"] == "Check production promotion switch")
        script = self.render_gate(step["run"])
        for enabled, application, expected in (
            ("", "site-comemorativo", "enabled=false"),
            ("site-comemorativo", "site-comemorativo", "enabled=true"),
            (" site-comemorativo , apae-atendimento", "apae-atendimento", "enabled=true"),
            ("site-comemorativo", "apae-geral", "enabled=false"),
        ):
            with self.subTest(enabled=enabled, application=application):
                result = script(enabled, application)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.output, expected)
        result = script("site-comemorativo,apae-outro", "site-comemorativo")
        self.assertNotEqual(result.returncode, 0)

    @staticmethod
    def render_gate(run):
        def execute(enabled, application):
            with tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "output"
                output.touch()
                env = {**os.environ, "ENABLED_APPLICATIONS": enabled, "APPLICATION": application,
                       "GITHUB_OUTPUT": str(output)}
                result = subprocess.run(["bash", "-c", run], env=env, text=True, capture_output=True)
                result.output = output.read_text().strip()
                return result
        return execute

    def test_release_targets_include_frontend_and_backend_together(self):
        step = next(step for step in WORKFLOW["jobs"]["update-release"]["steps"]
                    if step["name"] == "Promote verified digests to production")
        self.assertIn(".images.backend, .images.frontend", step["run"])
        self.assertIn("verified-release-input.json", step["run"])

    def test_script_never_forces_and_only_targets_cutover(self):
        source = SCRIPT.read_text()
        self.assertNotIn("--force", source)
        self.assertNotIn("+HEAD", source)
        self.assertIn('ALLOWED_BRANCHES = {"deploy/k3s-cutover-169"}', source)
        self.assertNotIn("overlays/prod\"", source)

    def test_homologation_pull_request_is_unchanged(self):
        for job, step_id in (("update-image", "pull-request"), ("update-release", "pull-request")):
            pr = next(step for step in WORKFLOW["jobs"][job]["steps"] if step.get("id") == step_id)
            self.assertEqual(pr["with"]["base"], "main")
            self.assertNotIn("auto-merge", pr["with"])


@unittest.skipUnless(
    subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "-q", f"origin/{BRANCH}"],
                   capture_output=True).returncode == 0,
    "branch de producao do corte indisponivel no clone local",
)
class RealCutoverOverlayTest(unittest.TestCase):
    """Executa a edicao nos overlays reais do corte, sem publicar nada."""

    def test_real_overlays_require_if_not_present_and_ghcr_pull_secret(self):
        sys.path.insert(0, str(ROOT / "scripts/ci"))
        try:
            import promote_cutover
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as directory:
            archive = subprocess.run(["git", "-C", str(ROOT), "archive", f"origin/{BRANCH}", "kubernetes"],
                                     check=True, capture_output=True).stdout
            subprocess.run(["tar", "-x", "-C", directory], input=archive, check=True)
            cwd = os.getcwd()
            os.chdir(directory)
            try:
                for application, (_, folder, components) in PRODUCTS.items():
                    with self.subTest(application=application):
                        targets = {image_for(application, component): "sha256:" + char * 64
                                   for component, char in zip(components, "ab")}
                        overlay = Path("kubernetes") / folder / "overlays/cutover"
                        original = (overlay / "kustomization.yaml").read_bytes()
                        with self.assertRaises(SystemExit) as raised:
                            promote_cutover.apply(application, targets)
                        self.assertIn("imagePullPolicy Never", str(raised.exception))
                        self.assertEqual((overlay / "kustomization.yaml").read_bytes(), original)
                        # Simula o PR de cada produto: o patch fica, Never vira IfNotPresent.
                        for patch in overlay.glob("*.yaml"):
                            text = patch.read_text()
                            if "imagePullPolicy: Never" in text:
                                patch.write_text(text.replace("imagePullPolicy: Never",
                                                              "imagePullPolicy: IfNotPresent"))
                        data = yaml.safe_load(original)
                        if "ghcr-pull.yaml" not in str(data.get("patches")):
                            # Sem a config de pull (PR #229), a promocao continua bloqueada.
                            with self.assertRaises(SystemExit) as raised:
                                promote_cutover.apply(application, targets)
                            self.assertIn("imagePullSecrets ghcr-pull", str(raised.exception))
                            self.assertEqual((overlay / "kustomization.yaml").read_bytes(), original)
                            # Simula o PR #229: imagePullSecrets nos mesmos Deployments do patch local.
                            deployments = yaml.safe_load_all((overlay / "local-images.yaml").read_text())
                            (overlay / "ghcr-pull.yaml").write_text(yaml.safe_dump_all([
                                {"apiVersion": "apps/v1", "kind": "Deployment",
                                 "metadata": {"name": item["metadata"]["name"]},
                                 "spec": {"template": {"spec": {"imagePullSecrets": [{"name": "ghcr-pull"}]}}}}
                                for item in deployments if item]))
                            data["patches"].append({"path": "ghcr-pull.yaml"})
                            (overlay / "kustomization.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
                        promote_cutover.apply(application, targets)
                        rendered = subprocess.check_output(["kustomize", "build", str(overlay)], text=True)
                        for image, digest in targets.items():
                            self.assertIn(f"{image}@{digest}", rendered)
                        self.assertNotIn("apae-local", rendered)
                        self.assertNotIn("imagePullPolicy: Never", rendered)
                        self.assertIn("imagePullPolicy: IfNotPresent", rendered)
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
