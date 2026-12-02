"""Reject non-main sources and out-of-order builds using the real workflow scripts."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
PUBLISH = yaml.safe_load((ROOT / '.github/workflows/docker-build-publish-image.yml').read_text())
RECEIVE = yaml.safe_load((ROOT / '.github/workflows/update-image-overlay-reusable.yml').read_text())
SHA = 'a' * 40


def step(workflow, job, name):
    return next(item for item in workflow['jobs'][job]['steps'] if item.get('name') == name)


class CurrentMainTest(unittest.TestCase):
    def checks(self):
        return [
            step(PUBLISH, 'build-and-scan', 'Verify source is current main'),
            step(PUBLISH, 'publish', 'Recheck main before promotion'),
            step(RECEIVE, 'update-image', 'Verify source is current main'),
            step(RECEIVE, 'update-image', 'Recheck main before opening pull request'),
        ]

    def execute(self, script, *, ref='refs/heads/main', head=SHA, exit_code=0):
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory) / 'gh'
            fake.write_text(
                '#!/bin/sh\n'
                '[ "$*" = "api --method GET repos/IFPBEsp/APAE/git/ref/heads/main --jq .object.sha" ] || exit 99\n'
                'printf "%s\\n" "$TEST_HEAD"\n'
                'exit "$TEST_EXIT"\n'
            )
            fake.chmod(0o755)
            return subprocess.run(['bash', '-c', script], text=True, capture_output=True,
                                  env={**os.environ, 'PATH': directory + ':' + os.environ['PATH'],
                                       'SOURCE_REPOSITORY': 'IFPBEsp/APAE', 'SOURCE_REF': ref,
                                       'SOURCE_COMMIT': SHA, 'TEST_HEAD': head, 'TEST_EXIT': str(exit_code)})

    def test_accepts_latest_main_commit(self):
        for item in self.checks():
            with self.subTest(check=item['name']):
                result = self.execute(item['run'])
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_rejects_dev_feature_and_tag_refs(self):
        for item in self.checks():
            for ref in ('refs/heads/dev', 'refs/heads/feature', 'refs/tags/v1.0.0'):
                with self.subTest(check=item['name'], ref=ref):
                    self.assertNotEqual(self.execute(item['run'], ref=ref).returncode, 0)

    def test_rejects_stale_builds_missing_main_and_bad_api_responses(self):
        for item in self.checks():
            for head, exit_code in [('b' * 40, 0), ('', 0), ('null', 0), (SHA + '\n' + SHA, 0), (SHA, 1)]:
                with self.subTest(check=item['name'], head=head, exit_code=exit_code):
                    self.assertNotEqual(self.execute(item['run'], head=head, exit_code=exit_code).returncode, 0)

    def test_manual_dispatch_from_dev_cannot_start_a_build(self):
        condition = PUBLISH['jobs']['build-and-scan']['if']
        self.assertIn("github.ref == 'refs/heads/main'", condition)
        self.assertIn("github.event_name == 'push'", condition)
        self.assertIn("github.event_name == 'workflow_dispatch'", condition)
        tags = step(PUBLISH, 'publish', 'Generate final tags')['with']['tags']
        self.assertNotIn('value=dev', tags)
        self.assertIn("value=latest,enable=${{ github.ref == 'refs/heads/main' }}", tags)

    def test_rechecks_after_verification_and_before_mutations(self):
        for workflow, job, before, check, after in [
            (PUBLISH, 'publish', 'Verify Cosign signature', 'Check commit tag before promotion', 'Recheck main before promotion'),
            (PUBLISH, 'publish', 'Check commit tag before promotion', 'Recheck main before promotion', 'Promote verified image to final tags'),
            (RECEIVE, 'update-image', 'Verify image build provenance', 'Verify published SBOM attestation', 'Generate GitHub App token'),
            (RECEIVE, 'update-release', 'Verify both build attestations', 'Verify both SBOM attestations', 'Generate image updater GitHub App token'),
            (RECEIVE, 'update-image', 'Update and validate image reference', 'Recheck main before opening pull request', 'Create or update image pull request'),
            (RECEIVE, 'update-image', 'Validate workflow inputs', 'Verify source is current main', 'Verify published image in GHCR'),
        ]:
            names = [item.get('name') for item in workflow['jobs'][job]['steps']]
            self.assertLess(names.index(before), names.index(check))
            self.assertLess(names.index(check), names.index(after))


class ReleaseEvidenceTest(unittest.TestCase):
    def test_commit_tag_may_be_created_or_reused_with_the_same_digest(self):
        check = step(PUBLISH, 'publish', 'Check commit tag before promotion')['run']
        manifest = '{"schemaVersion":2}'
        digest = 'sha256:' + hashlib.sha256(manifest.encode()).hexdigest()
        reference = 'ghcr.io/ifpb/apae:sha-aaaaaaa'
        cases = [
            (200, manifest, digest, 0, f'existing-ref={reference}'),
            (200, manifest, 'sha256:' + '0' * 64, 1, ''),
            (404, '{"errors":[{"code":"MANIFEST_UNKNOWN"}]}', digest, 0, ''),
            (404, '{"errors":[{"code":"NAME_UNKNOWN"}]}', digest, 1, ''),
            (403, '', digest, 1, ''),
            (503, '', digest, 1, ''),
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            curl = root / 'curl'
            curl.write_text(
                '#!/bin/bash\n'
                'if [[ "${!#}" == https://ghcr.io/token ]]; then echo \'{"token":"test"}\'; exit; fi\n'
                '[[ "${!#}" == https://ghcr.io/v2/ifpb/apae/manifests/sha-aaaaaaa ]] || exit 99\n'
                'while [[ "$1" != --output ]]; do shift; done\n'
                'printf "%s" "$RESPONSE" > "$2"\n'
                'printf "%s" "$STATUS"\n'
            )
            curl.chmod(0o755)
            output = root / 'output'
            for status, response, candidate, code, expected in cases:
                with self.subTest(status=status, response=response, digest=candidate):
                    output.write_text('')
                    result = subprocess.run(['bash', '-c', check], text=True, capture_output=True, env={
                        **os.environ, 'PATH': directory + ':' + os.environ['PATH'],
                        'RUNNER_TEMP': directory, 'GITHUB_OUTPUT': str(output),
                        'IMAGE': 'ghcr.io/ifpb/apae', 'COMMIT_SHA': SHA, 'DIGEST': candidate,
                        'REGISTRY_USERNAME': 'test', 'REGISTRY_TOKEN': 'test',
                        'STATUS': str(status), 'RESPONSE': response,
                    })
                    self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                    self.assertEqual(output.read_text().strip(), expected)

    def test_receiver_requires_sbom_for_each_digest_and_records_success(self):
        backend = 'ghcr.io/ifpb/backend'
        frontend = 'ghcr.io/ifpb/frontend'
        images = {
            'backend': {'image': backend, 'digest': 'sha256:' + 'b' * 64},
            'frontend': {'image': frontend, 'digest': 'sha256:' + 'f' * 64},
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'verified-release-input.json').write_text(json.dumps({'images': images}))
            gh = root / 'gh'
            gh.write_text(
                '#!/bin/bash\n'
                '[[ "$1 $2" == "attestation verify" && "$3" == oci://*@sha256:* ]] || exit 99\n'
                '[[ "$*" == *"--predicate-type https://spdx.dev/Document/v2.3"* ]] || exit 99\n'
                '[[ "$*" == *"@refs/heads/main --source-ref refs/heads/main --source-digest $SOURCE_COMMIT"* ]] || exit 99\n'
                '[[ "$3" != "oci://$MISSING_IMAGE@"* ]] || exit 42\n'
            )
            gh.chmod(0o755)
            summary = root / 'summary'
            for job, name, verified, missing in [
                ('update-image', 'Verify published SBOM attestation', ['backend'], ''),
                ('update-image', 'Verify published SBOM attestation', [], backend),
                ('update-release', 'Verify both SBOM attestations', ['backend', 'frontend'], ''),
                ('update-release', 'Verify both SBOM attestations', ['backend'], frontend),
            ]:
                with self.subTest(job=job, missing=missing):
                    summary.write_text('')
                    result = subprocess.run(['bash', '-c', step(RECEIVE, job, name)['run']],
                                            text=True, capture_output=True, env={
                        **os.environ, 'PATH': directory + ':' + os.environ['PATH'],
                        'RUNNER_TEMP': directory, 'GITHUB_STEP_SUMMARY': str(summary),
                        'SOURCE_REPOSITORY': 'IFPBEsp/APAE', 'SOURCE_COMMIT': SHA,
                        'IMAGE': backend, 'IMAGE_DIGEST': images['backend']['digest'],
                        'MISSING_IMAGE': missing,
                    })
                    self.assertEqual(result.returncode, 42 if missing else 0, result.stderr)
                    self.assertEqual(summary.read_text().splitlines(), [
                        f"- SBOM SPDX 2.3 verificado para `{images[key]['image']}@{images[key]['digest']}`."
                        for key in verified
                    ])


if __name__ == '__main__':
    unittest.main()
