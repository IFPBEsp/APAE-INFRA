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
    def test_discovered_applications_have_unique_policies_with_local_routes(self):
        expected = {
            'nginx-http-policies-prod': (
                'production', {'apae-geral', 'gestao-escolar', 'site-comemorativo'},
            ),
            'nginx-http-policies-atendimento-prod': ('production/atendimento', {'apae-atendimento'}),
        }
        apps = [yaml.safe_load(path.read_text())
                for path in (ROOT / 'argocd/apps').glob('*/*.yaml')]
        routes = set()
        owners = set()
        attachments = set()
        discovered = set()
        for app in apps:
            spec = app['spec']
            path = spec.get('source', {}).get('path', '')
            if spec['project'] == 'apae' and path.startswith('kubernetes/') and '/overlays/' in path:
                for resource in render(ROOT / path):
                    if resource['kind'] == 'HTTPRoute':
                        key = (resource['metadata']['namespace'], resource['metadata']['name'])
                        self.assertEqual(key[0], app['spec']['destination']['namespace'])
                        self.assertNotIn(key, routes)
                        routes.add(key)

        for app in apps:
            spec = app['spec']
            path = ROOT / spec.get('source', {}).get('path', '')
            if not path.is_relative_to(POLICIES):
                continue
            name = app['metadata']['name']
            with self.subTest(application=name):
                self.assertNotIn(name, discovered)
                discovered.add(name)
                overlay, expected_targets = expected[name]
                self.assertEqual(path, POLICIES / overlay)
                self.assertEqual(app['metadata']['namespace'], 'argocd')
                self.assertEqual(spec['project'], 'apae')
                self.assertEqual(spec['source']['targetRevision'], 'main')
                self.assertEqual(spec['destination']['namespace'], 'apae-prod')
                self.assertFalse(spec.get('syncPolicy', {}).get('automated'))
                targets = set()
                for policy in render(path):
                    namespace = policy['metadata']['namespace']
                    kind = policy['kind']
                    self.assertEqual(namespace, spec['destination']['namespace'])
                    resource_key = (policy['apiVersion'], kind, namespace, policy['metadata']['name'])
                    self.assertNotIn(resource_key, owners)
                    owners.add(resource_key)
                    refs = (policy['spec']['targetRefs'] if kind == 'ProxySettingsPolicy'
                            else [policy['spec']['targetRef']])
                    for ref in refs:
                        target = ref['name']
                        self.assertNotIn('namespace', ref)
                        self.assertIn((namespace, target), routes)
                        self.assertNotIn((kind, namespace, target), attachments)
                        attachments.add((kind, namespace, target))
                        targets.add(target)
                self.assertEqual(targets, expected_targets)
        self.assertEqual(discovered, set(expected))
        self.assertEqual(attachments, {
            (kind, namespace, target)
            for namespace, target in routes
            for kind in ('ClientSettingsPolicy', 'ProxySettingsPolicy')
        })
        self.assertEqual(len(owners), 7)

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
        for overlay in ('dev', 'prod'):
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
            'apae-geral/overlays/prod': 'apae-geral',
            'gestao-escolar/overlays/prod': 'gestao-escolar',
            'site-comemorativo/overlays/prod': 'site-comemorativo',
            'apae-atendimento/overlays/prod': 'apae-atendimento',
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
