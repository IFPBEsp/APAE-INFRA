import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / '.github/workflows/reusable-playwright.yml'
SMOKE = ROOT / '.github/workflows/playwright-smoke.yml'
FIXTURE = ROOT / 'tests/fixtures/playwright-smoke'
PINNED = re.compile(r'^[\w.-]+/[\w.-]+(/[\w./-]+)?@[0-9a-f]{40}$')


def load(path):
    return yaml.safe_load(path.read_text())


def triggers(definition):
    return definition.get('on', definition.get(True, {}))


def step(job, name):
    return next(item for item in job['steps'] if item.get('name') == name)


def run_script(script, env, cwd):
    with tempfile.NamedTemporaryFile('r', delete=False) as output:
        pass
    try:
        result = subprocess.run(
            ['bash', '-c', script],
            cwd=cwd,
            env={'PATH': os.environ['PATH'], 'GITHUB_OUTPUT': output.name, **env},
            capture_output=True,
            text=True,
            check=False,
        )
        values = dict(
            line.split('=', 1)
            for line in Path(output.name).read_text().splitlines()
            if '=' in line
        )
        return result, values
    finally:
        os.unlink(output.name)


class ReusablePlaywrightContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = load(WORKFLOW)
        cls.call = triggers(cls.workflow)['workflow_call']
        cls.jobs = cls.workflow['jobs']

    def test_exposes_only_workflow_call_with_documented_inputs(self):
        self.assertEqual(set(triggers(self.workflow)), {'workflow_call'})
        self.assertEqual(
            set(self.call['inputs']),
            {
                'working-directory', 'package-manager', 'node-version', 'browsers',
                'test-command', 'base-url', 'test-env', 'shard-total', 'report-path',
                'results-path', 'artifact-prefix', 'retention-days', 'timeout-minutes',
            },
        )
        for name, options in self.call['inputs'].items():
            with self.subTest(input=name):
                self.assertFalse(options['required'])
                self.assertIn('default', options)
        self.assertEqual(self.call['inputs']['retention-days']['default'], 7)
        self.assertEqual(set(self.call['secrets']), {'E2E_SECRET_ENV'})
        self.assertFalse(self.call['secrets']['E2E_SECRET_ENV']['required'])

    def test_declares_minimum_permissions(self):
        self.assertEqual(self.workflow['permissions'], {'contents': 'read'})
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                self.assertIn(job['permissions'], ({}, {'contents': 'read'}))

    def test_actions_are_pinned_and_checkout_drops_credentials(self):
        for name, job in self.jobs.items():
            for item in job['steps']:
                if 'uses' not in item:
                    continue
                with self.subTest(job=name, step=item['name']):
                    self.assertRegex(item['uses'], PINNED)
                    if item['uses'].startswith('actions/checkout@'):
                        self.assertIs(item['with']['persist-credentials'], False)

    def test_run_blocks_never_interpolate_expressions(self):
        for name, job in self.jobs.items():
            for item in job['steps']:
                if 'run' in item:
                    with self.subTest(job=name, step=item['name']):
                        self.assertNotIn('${{', item['run'])

    def test_artifacts_are_uploaded_even_when_tests_fail(self):
        uploads = [
            (name, item)
            for name, job in self.jobs.items()
            for item in job['steps']
            if item.get('uses', '').startswith('actions/upload-artifact@')
        ]
        self.assertGreaterEqual(len(uploads), 4)
        for name, item in uploads:
            with self.subTest(job=name, step=item['name']):
                self.assertTrue(item['if'].startswith('always()'))
        report = step(self.jobs['e2e'], 'Upload Playwright HTML report')
        self.assertEqual(report['with']['retention-days'], '${{ inputs.retention-days }}')
        self.assertTrue(self.jobs['merge-reports']['if'].startswith('always()'))

    def test_browsers_cache_is_keyed_by_version_and_browsers(self):
        cache = step(self.jobs['e2e'], 'Cache Playwright browsers')
        self.assertEqual(cache['with']['path'], '~/.cache/ms-playwright')
        self.assertIn('steps.playwright.outputs.version', cache['with']['key'])
        self.assertIn('needs.plan.outputs.browsers-key', cache['with']['key'])
        self.assertIn("cache-hit != 'true'", step(self.jobs['e2e'], 'Install Playwright browsers')['if'])
        self.assertIn("cache-hit == 'true'", step(self.jobs['e2e'], 'Install Playwright system dependencies')['if'])


class PlanStepTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plan = load(WORKFLOW)['jobs']['plan']
        cls.script = step(plan, 'Validate inputs and build shard matrix')['run']

    def plan(self, **overrides):
        env = {
            'SHARD_TOTAL': '1', 'RETENTION_DAYS': '7', 'TIMEOUT_MINUTES': '30',
            'BROWSERS': 'chromium', 'ARTIFACT_PREFIX': 'playwright',
            'TEST_COMMAND': 'playwright test', **overrides,
        }
        with tempfile.TemporaryDirectory() as cwd:
            return run_script(self.script, env, cwd)

    def test_builds_shard_matrix_and_normalizes_browsers(self):
        result, outputs = self.plan(SHARD_TOTAL='3', BROWSERS='webkit, Chromium webkit')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(outputs['shards']), [1, 2, 3])
        self.assertEqual(outputs['browsers'], 'chromium webkit')
        self.assertEqual(outputs['browsers-key'], 'chromium-webkit')

    def test_all_expands_to_every_supported_browser(self):
        result, outputs = self.plan(BROWSERS='all')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(outputs['browsers'], 'chromium firefox webkit')

    def test_rejects_invalid_inputs(self):
        cases = {
            'shard zero': {'SHARD_TOTAL': '0'},
            'too many shards': {'SHARD_TOTAL': '11'},
            'retention too long': {'RETENTION_DAYS': '91'},
            'timeout zero': {'TIMEOUT_MINUTES': '0'},
            'unknown browser': {'BROWSERS': 'chromium; curl evil'},
            'empty browsers': {'BROWSERS': ' , '},
            'prefix with slash': {'ARTIFACT_PREFIX': '../x'},
            'empty command': {'TEST_COMMAND': '  '},
            'multiline command': {'TEST_COMMAND': 'playwright test\nrm -rf /'},
        }
        for label, overrides in cases.items():
            with self.subTest(case=label):
                result, _ = self.plan(**overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('::error::', result.stdout)


class RunTestsStepTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        e2e = load(WORKFLOW)['jobs']['e2e']
        cls.script = step(e2e, 'Run Playwright tests')['run']

    def run_tests(self, **overrides):
        env = {
            'TEST_COMMAND': 'printenv; echo ARGS', 'TEST_ENV': '', 'SECRET_ENV': '',
            'BASE_URL': '', 'SHARD_INDEX': '1', 'SHARD_TOTAL': '1',
            'BLOB_PATH': '/tmp/blob', 'BIN_PATH': '/nonexistent/bin', **overrides,
        }
        with tempfile.TemporaryDirectory() as cwd:
            result, _ = run_script(self.script, env, cwd)
        return result

    def test_passes_variables_only_to_the_test_process_and_masks_secrets(self):
        result = self.run_tests(
            TEST_ENV='GREETING=ola=apae\r\n\nTEST_COMMAND=hijack\n',
            SECRET_ENV='API_TOKEN=s3cr3t\n',
            BASE_URL='https://homolog.example.org',
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('GREETING=ola=apae\n', result.stdout)
        self.assertIn('API_TOKEN=s3cr3t\n', result.stdout)
        self.assertIn('::add-mask::s3cr3t', result.stdout)
        self.assertNotIn('::add-mask::ola', result.stdout)
        self.assertIn('PLAYWRIGHT_BASE_URL=https://homolog.example.org', result.stdout)
        self.assertNotIn('SECRET_ENV=', result.stdout)
        self.assertIn('Executando: printenv; echo ARGS --reporter=list,blob\n', result.stdout)
        self.assertIn('PLAYWRIGHT_BLOB_OUTPUT_DIR=/tmp/blob\n', result.stdout)
        self.assertTrue(result.stdout.rstrip().endswith('ARGS --reporter=list,blob'))

    def test_always_generates_blob_and_appends_shard_when_sharded(self):
        result = self.run_tests(TEST_COMMAND='echo ARGS')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.rstrip().endswith('ARGS --reporter=list,blob'))
        self.assertNotIn('--shard', result.stdout)

        result = self.run_tests(SHARD_INDEX='2', SHARD_TOTAL='3', TEST_COMMAND='echo ARGS')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('ARGS --reporter=list,blob --shard=2/3', result.stdout)

        result = self.run_tests(SHARD_TOTAL='3', TEST_COMMAND='printenv PLAYWRIGHT_BLOB_OUTPUT_DIR')
        self.assertTrue(result.stdout.rstrip().endswith('/tmp/blob'))

    def test_rejects_reserved_or_malformed_variables(self):
        cases = {
            'path': {'TEST_ENV': 'PATH=/evil'},
            'node options': {'SECRET_ENV': 'NODE_OPTIONS=--require=/evil.js'},
            'github prefix': {'TEST_ENV': 'GITHUB_TOKEN=x'},
            'ld preload': {'TEST_ENV': 'LD_PRELOAD=/evil.so'},
            'base url override': {'TEST_ENV': 'PLAYWRIGHT_BASE_URL=https://x'},
            'html output override': {'TEST_ENV': 'PLAYWRIGHT_HTML_OUTPUT_DIR=/x'},
            'missing equals': {'TEST_ENV': 'JUST_A_KEY'},
            'invalid key': {'TEST_ENV': '1KEY=x'},
            'invalid base url': {'BASE_URL': 'javascript:alert(1)'},
        }
        for label, overrides in cases.items():
            with self.subTest(case=label):
                result = self.run_tests(**overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('::error::', result.stdout)
                self.assertNotIn('Executando:', result.stdout)


class PrepareStepTest(unittest.TestCase):
    def test_artifact_paths_are_not_hidden(self):
        # actions/upload-artifact ignora arquivos e pastas ocultos por padrão;
        # um blob report em pasta iniciada por ponto nunca chegaria ao merge.
        e2e = load(WORKFLOW)['jobs']['e2e']
        script = step(e2e, 'Prepare workspace and detect package manager')['run']
        env = {
            'GITHUB_WORKSPACE': str(ROOT),
            'WORKING_DIRECTORY': 'tests/fixtures/playwright-smoke',
            'PACKAGE_MANAGER': 'detect',
            'REPORT_PATH': 'playwright-report',
            'RESULTS_PATH': 'test-results',
        }
        result, outputs = run_script(script, env, ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(outputs['package-manager'], 'npm')
        for key in ('report-path', 'results-path', 'blob-path'):
            with self.subTest(output=key):
                parts = Path(outputs[key]).parts
                self.assertFalse(any(part.startswith('.') for part in parts), outputs[key])


FAKE_PLAYWRIGHT = """#!/usr/bin/env bash
if [[ "$1" == "--version" ]]; then
  echo "Version 1.2.3"
  exit 0
fi
echo "fake-playwright $* html=${PLAYWRIGHT_HTML_OUTPUT_DIR:-}"
"""


class NpmWorkspacesTest(unittest.TestCase):
    """npm workspaces instala o executável no node_modules/.bin da raiz."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'package.json').write_text(json.dumps({'private': True, 'workspaces': ['apps/*']}))
        (self.root / 'package-lock.json').write_text('{}')
        self.app = self.root / 'apps/e2e'
        self.app.mkdir(parents=True)
        (self.app / 'package.json').write_text(json.dumps({'name': 'e2e'}))
        binary = self.root / 'node_modules/.bin/playwright'
        binary.parent.mkdir(parents=True)
        binary.write_text(FAKE_PLAYWRIGHT)
        binary.chmod(0o755)
        self.e2e = load(WORKFLOW)['jobs']['e2e']
        result, self.outputs = run_script(
            step(self.e2e, 'Prepare workspace and detect package manager')['run'],
            {
                'GITHUB_WORKSPACE': str(self.root), 'WORKING_DIRECTORY': 'apps/e2e',
                'PACKAGE_MANAGER': 'detect', 'REPORT_PATH': 'playwright-report',
                'RESULTS_PATH': 'test-results',
            },
            self.root,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def tearDown(self):
        self.tmp.cleanup()

    def test_bin_path_includes_project_and_install_directories(self):
        self.assertEqual(self.outputs['install-dir'], '.')
        self.assertEqual(
            self.outputs['bin-path'].split(':'),
            [str(self.app / 'node_modules/.bin'), str(self.root / 'node_modules/.bin')],
        )

    def test_resolves_installs_and_runs_with_root_executable(self):
        bin_path = self.outputs['bin-path']
        result, values = run_script(
            step(self.e2e, 'Resolve Playwright version')['run'], {'BIN_PATH': bin_path}, self.app
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(values['version'], '1.2.3')

        for name in ('Install Playwright browsers', 'Install Playwright system dependencies'):
            with self.subTest(step=name):
                result, _ = run_script(
                    step(self.e2e, name)['run'],
                    {'BIN_PATH': bin_path, 'BROWSERS': 'chromium'},
                    self.app,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('fake-playwright install', result.stdout)

        result, _ = run_script(
            step(self.e2e, 'Run Playwright tests')['run'],
            {
                'TEST_COMMAND': 'playwright test', 'TEST_ENV': '', 'SECRET_ENV': '', 'BASE_URL': '',
                'SHARD_INDEX': '1', 'SHARD_TOTAL': '1', 'BLOB_PATH': '/tmp/blob', 'BIN_PATH': bin_path,
            },
            self.app,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('fake-playwright test --reporter=list,blob', result.stdout)


class GenerateHtmlReportStepTest(unittest.TestCase):
    """Sem sharding, o HTML vem do blob, mesmo sem reporter html no projeto."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        binary = self.root / 'bin/playwright'
        binary.parent.mkdir()
        binary.write_text(FAKE_PLAYWRIGHT)
        binary.chmod(0o755)
        self.blob = self.root / 'playwright-blob-report'
        self.blob.mkdir()
        self.e2e = load(WORKFLOW)['jobs']['e2e']
        self.generate = step(self.e2e, 'Generate Playwright HTML report')

    def tearDown(self):
        self.tmp.cleanup()

    def run_generate(self):
        return run_script(
            self.generate['run'],
            {
                'BIN_PATH': str(self.root / 'bin'), 'BLOB_PATH': str(self.blob),
                'PLAYWRIGHT_HTML_OUTPUT_DIR': str(self.root / 'report'),
            },
            self.root,
        )[0]

    def test_merges_blob_into_html_report_path(self):
        (self.blob / 'report.zip').write_bytes(b'')
        result = self.run_generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(
            f'fake-playwright merge-reports --reporter html {self.blob} html={self.root / "report"}',
            result.stdout,
        )

    def test_warns_without_failing_when_tests_did_not_run(self):
        result = self.run_generate()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('::warning::', result.stdout)
        self.assertNotIn('fake-playwright', result.stdout)

    def test_runs_even_when_tests_fail_and_before_upload(self):
        names = [item['name'] for item in self.e2e['steps']]
        self.assertTrue(self.generate['if'].startswith('always()'))
        self.assertIn("steps.playwright.outcome == 'success'", self.generate['if'])
        self.assertLess(names.index('Run Playwright tests'), names.index('Generate Playwright HTML report'))
        self.assertLess(names.index('Generate Playwright HTML report'), names.index('Upload Playwright HTML report'))
        self.assertEqual(
            self.generate['env']['PLAYWRIGHT_HTML_OUTPUT_DIR'],
            '${{ github.workspace }}/${{ steps.prepare.outputs.report-path }}',
        )


class SmokeCallerTest(unittest.TestCase):
    def test_smoke_exercises_single_and_sharded_modes_on_fixture(self):
        jobs = load(SMOKE)['jobs']
        prefixes = set()
        for name, job in jobs.items():
            with self.subTest(job=name):
                self.assertEqual(job['uses'], '$/.github/workflows/reusable-playwright.yml')
                self.assertEqual(job['with']['working-directory'], 'tests/fixtures/playwright-smoke')
                prefixes.add(job['with']['artifact-prefix'])
        self.assertEqual(len(prefixes), len(jobs))
        self.assertEqual({job['with'].get('shard-total', 1) for job in jobs.values()}, {1, 2})

    def test_fixture_pins_playwright_in_lockfile(self):
        manifest = json.loads((FIXTURE / 'package.json').read_text())
        lock = json.loads((FIXTURE / 'package-lock.json').read_text())
        version = manifest['devDependencies']['@playwright/test']
        self.assertRegex(version, r'^\d+\.\d+\.\d+$')
        self.assertEqual(lock['packages']['node_modules/@playwright/test']['version'], version)
        self.assertEqual(lock['packages']['node_modules/playwright']['version'], version)


if __name__ == '__main__':
    unittest.main()
