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
        for stage, targets in (
            (POLICIES, expected),
            (POLICIES / 'atendimento', {'apae-atendimento': ('52m', '120s')}),
        ):
            sizes = {}
            timeouts = {}
            for resource in render(stage):
                self.assertEqual(resource['metadata']['namespace'], 'apae-dev')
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

        atendimento = render(ROOT / 'kubernetes/apae-atendimento/overlays/dev')
        config = next(resource for resource in atendimento
                      if resource['kind'] == 'ConfigMap'
                      and resource['metadata']['name'] == 'atendimento-config')
        self.assertEqual(config['data']['SPRING_SERVLET_MULTIPART_MAXREQUESTSIZE'], '52MB')

    def test_optional_rate_limit_only_observes_ip_from_the_connection(self):
        policy, = render(POLICIES / 'rate-limit')
        self.assertEqual(policy['kind'], 'RateLimitPolicy')
        spec = policy['spec']['rateLimit']
        self.assertIs(spec['dryRun'], True)
        self.assertEqual(spec['rejectCode'], 429)
        rule, = spec['local']['rules']
        self.assertEqual(rule['key'], '$binary_remote_addr')

    def test_response_headers_preserve_existing_request_filters(self):
        request_filter = {
            'type': 'RequestHeaderModifier',
            'requestHeaderModifier': {'remove': ['X-Forwarded-For']},
        }
        route = {
            'apiVersion': 'gateway.networking.k8s.io/v1',
            'kind': 'HTTPRoute',
            'metadata': {'name': 'gestao-escolar'},
            'spec': {'rules': [{'filters': [request_filter]}, {'filters': [request_filter]}]},
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            shutil.copytree(POLICIES / 'response-headers', path / 'component')
            (path / 'route.yaml').write_text(yaml.safe_dump(route))
            (path / 'kustomization.yaml').write_text(
                'apiVersion: kustomize.config.k8s.io/v1beta1\n'
                'kind: Kustomization\nresources: [route.yaml]\ncomponents: [component]\n'
            )
            rendered, = render(path)

        for rule in rendered['spec']['rules']:
            self.assertEqual(rule['filters'], [
                request_filter,
                {
                    'type': 'ResponseHeaderModifier',
                    'responseHeaderModifier': {'set': [
                        {'name': 'X-Content-Type-Options', 'value': 'nosniff'},
                    ]},
                },
            ])
