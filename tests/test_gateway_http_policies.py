"""Keep HTTP policies scoped to the intended routes and activation stages."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ROOT / 'kubernetes/infra/nginx-http-policies'


def render(path):
    output = subprocess.check_output(['kustomize', 'build', str(path)], text=True)
    return list(yaml.safe_load_all(output))


class GatewayHTTPPoliciesTest(unittest.TestCase):
    def test_manual_application_targets_only_apae_dev(self):
        app = yaml.safe_load(
            (ROOT / 'argocd/apps/policies/nginx-http-policies-dev.yaml').read_text()
        )['spec']
        self.assertEqual(app['project'], 'apae')
        self.assertEqual(app['destination']['namespace'], 'apae-dev')
        self.assertFalse(app.get('syncPolicy', {}).get('automated'))
        self.assertEqual(ROOT / app['source']['path'], POLICIES)

    def test_product_limits_and_timeouts(self):
        expected = {
            'apae-geral': ('50m', '120s'),
            'gestao-escolar': ('1m', '60s'),
            'site-comemorativo': ('10m', '120s'),
        }
        atendimento = {'apae-atendimento': ('52m', '120s')}
        for stage, namespace, targets in (
            (POLICIES, 'apae-dev', expected),
            (POLICIES / 'atendimento', 'apae-dev', atendimento),
            (POLICIES / 'production', 'apae-prod', expected),
            (POLICIES / 'production/atendimento', 'apae-prod', atendimento),
        ):
            sizes = {}
            timeouts = {}
            for resource in render(stage):
                self.assertEqual(resource['metadata']['namespace'], namespace)
                spec = resource['spec']
                if resource['kind'] == 'ClientSettingsPolicy':
                    self.assertEqual(spec['body']['timeout'], '60s')
                    refs = [spec['targetRef']]
                    sizes[refs[0]['name']] = spec['body']['maxSize']
                else:
                    self.assertEqual(resource['kind'], 'ProxySettingsPolicy')
                    refs = spec['targetRefs']
                    timeout = spec['timeout']
                    self.assertEqual(timeout['connect'], '5s')
                    self.assertEqual(timeout['read'], timeout['send'])
                    for ref in refs:
                        timeouts[ref['name']] = timeout['read']
                for ref in refs:
                    self.assertEqual(ref['group'], 'gateway.networking.k8s.io')
                    self.assertEqual(ref['kind'], 'HTTPRoute')
            self.assertEqual(sizes, {name: values[0] for name, values in targets.items()})
            self.assertEqual(timeouts, {name: values[1] for name, values in targets.items()})

    def test_atendimento_multipart_config_triggers_backend_rollout(self):
        for overlay in ('dev', 'dev-public'):
            with self.subTest(overlay=overlay):
                resources = {(item['kind'], item['metadata']['name']): item
                             for item in render(ROOT / 'kubernetes/apae-atendimento/overlays' / overlay)}
                config = resources['ConfigMap', 'atendimento-config']
                self.assertEqual(config['data']['SPRING_SERVLET_MULTIPART_MAXREQUESTSIZE'], '52MB')
                self.assertEqual(config['metadata']['annotations']['argocd.argoproj.io/sync-wave'], '-1')
                template = resources['Deployment', 'atendimento']['spec']['template']
                self.assertEqual(template['metadata']['annotations'][
                    'gitops.apae.org.br/multipart-max-request-size'], '52MB')
                backend, = template['spec']['containers']
                self.assertIn({'configMapRef': {'name': 'atendimento-config'}}, backend['envFrom'])

    def test_optional_rate_limit_only_observes_ip_from_the_connection(self):
        policy, = render(POLICIES / 'rate-limit')
        self.assertEqual(policy['kind'], 'RateLimitPolicy')
        spec = policy['spec']['rateLimit']
        self.assertIs(spec['dryRun'], True)
        self.assertEqual(spec['rejectCode'], 429)
        rule, = spec['local']['rules']
        self.assertEqual(rule['key'], '$binary_remote_addr')

    def test_response_headers_preserve_origin_filters_on_all_public_routes(self):
        request_filter = {
            'type': 'RequestHeaderModifier',
            'requestHeaderModifier': {
                'remove': ['Forwarded', 'X-Forwarded-For', 'X-Forwarded-Prefix'],
            },
        }
        response_filter = {
            'type': 'ResponseHeaderModifier',
            'responseHeaderModifier': {'set': [
                {'name': 'X-Content-Type-Options', 'value': 'nosniff'},
            ]},
        }
        routes = {
            'apae-geral/overlays/dev': 'apae-geral',
            'gestao-escolar/overlays/dev': 'gestao-escolar',
            'site-comemorativo/overlays/dev': 'site-comemorativo',
            'apae-atendimento/overlays/dev-public': 'apae-atendimento',
        }
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory) / 'kubernetes'
            shutil.copytree(ROOT / 'kubernetes', checkout)
            for overlay, name in routes.items():
                with self.subTest(overlay=overlay):
                    path = checkout / overlay
                    original, = [item for item in render(path) if item['kind'] == 'HTTPRoute']
                    self.assertEqual(original['metadata']['name'], name)
                    for rule in original['spec']['rules']:
                        self.assertIn(request_filter, rule['filters'])
                        self.assertNotIn(response_filter, rule['filters'])
                        rule['filters'].append(response_filter)

                    config_path = path / 'kustomization.yaml'
                    config = yaml.safe_load(config_path.read_text())
                    config.setdefault('components', []).append(
                        '../../../infra/nginx-http-policies/response-headers'
                    )
                    config_path.write_text(yaml.safe_dump(config))
                    rendered, = [item for item in render(path) if item['kind'] == 'HTTPRoute']
                    self.assertEqual(rendered, original)
