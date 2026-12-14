"""Guard the trust boundary between bootstrap Applications and Gateway workloads."""

from pathlib import Path
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
SERVER = 'https://kubernetes.default.svc'
REPOSITORY = 'https://github.com/IFPBEsp/APAE-INFRA.git'


def load(path):
    return yaml.safe_load((ROOT / path).read_text())


def render(path):
    output = subprocess.check_output(['kustomize', 'build', str(ROOT / path)], text=True)
    return list(yaml.safe_load_all(output))


def permits(project, group, kind, namespace=None):
    spec = project['spec']
    if namespace is None:
        whitelist = spec['clusterResourceWhitelist']
    else:
        if {'server': SERVER, 'namespace': namespace} not in spec['destinations']:
            return False
        whitelist = spec['namespaceResourceWhitelist']
    return {'group': group, 'kind': kind} in whitelist or any(
        item['group'] in (group, '*') and item['kind'] in (kind, '*')
        for item in whitelist
    )


class GatewayProjectBoundaryTest(unittest.TestCase):
    def setUp(self):
        self.infra = load('argocd/project-infra.yaml')
        self.gateway = load('argocd/project-gateway.yaml')
        self.cert_manager = load('argocd/project-cert-manager.yaml')
        self.postgresql = load('argocd/project-postgresql.yaml')
        self.minio = load('argocd/project-minio.yaml')

    def test_root_can_register_applications_but_cannot_deploy_workloads(self):
        spec = self.infra['spec']
        self.assertEqual(spec['sourceRepos'], [REPOSITORY])
        self.assertEqual(spec['destinations'], [{'server': SERVER, 'namespace': 'argocd'}])
        self.assertEqual(spec['clusterResourceWhitelist'], [])
        self.assertEqual(spec['namespaceResourceWhitelist'], [
            {'group': 'argoproj.io', 'kind': 'Application'},
        ])
        self.assertTrue(permits(self.infra, 'argoproj.io', 'Application', 'argocd'))
        for group, kind in [('apps', 'Deployment'), ('', 'ServiceAccount'),
                            ('batch', 'Job'), ('rbac.authorization.k8s.io', 'Role'),
                            ('rbac.authorization.k8s.io', 'RoleBinding')]:
            with self.subTest(kind=kind):
                self.assertFalse(permits(self.infra, group, kind, 'argocd'))

    def test_gateway_cannot_manage_argocd_or_register_applications(self):
        self.assertEqual(self.gateway['spec']['destinations'], [
            {'server': SERVER, 'namespace': 'nginx-gateway'},
        ])
        for resource in self.gateway['spec']['namespaceResourceWhitelist']:
            with self.subTest(resource=resource):
                self.assertFalse(permits(self.gateway, resource['group'], resource['kind'], 'argocd'))
        self.assertFalse(permits(self.gateway, 'argoproj.io', 'Application', 'nginx-gateway'))
        self.assertTrue(permits(self.gateway, 'apps', 'Deployment', 'nginx-gateway'))
        self.assertTrue(permits(self.gateway, 'rbac.authorization.k8s.io', 'RoleBinding', 'nginx-gateway'))

    def test_root_and_infrastructure_applications_use_their_own_projects(self):
        self.assertEqual(load('argocd/app-of-apps.yaml')['spec']['project'], 'apae-infra')
        expected_projects = {
            'gateway-api-crds': self.gateway,
            'nginx-gateway-fabric': self.gateway,
            'nginx-gateway': self.gateway,
            'cert-manager': self.cert_manager,
            'postgresql': self.postgresql,
            'postgresql-access': self.postgresql,
            'minio': self.minio,
        }
        applications = sorted((ROOT / 'argocd/apps/infra').glob('*.yaml'))
        self.assertEqual({path.stem for path in applications}, set(expected_projects))
        for path in applications:
            app = yaml.safe_load(path.read_text())
            project = expected_projects[path.stem]
            with self.subTest(application=app['metadata']['name']):
                self.assertEqual(app['spec']['project'], project['metadata']['name'])
                self.assertIn(app['spec']['source']['repoURL'], project['spec']['sourceRepos'])
                self.assertIn(app['spec']['destination'], project['spec']['destinations'])
                self.assertFalse(app['spec'].get('syncPolicy', {}).get('automated'))

    def test_tls_keeps_solver_on_http_and_only_serves_the_production_certificate(self):
        overlays = Path('kubernetes/infra/nginx-gateway-tls')
        staging_resources = render(overlays / 'staging')
        staging_gateway = next(resource for resource in staging_resources if resource['kind'] == 'Gateway')
        self.assertEqual([listener['name'] for listener in staging_gateway['spec']['listeners']], ['http'])
        self.assertFalse(any(resource['kind'] == 'HTTPRoute' for resource in staging_resources))

        resources = {
            (resource['kind'], resource['metadata']['name']): resource['spec']
            for resource in render(overlays / 'production')
        }
        listeners = {listener['name']: listener for listener in resources['Gateway', 'apae-gateway']['listeners']}
        redirect = resources['HTTPRoute', 'apae-http-redirect']
        self.assertEqual(listeners['http']['port'], 80)
        self.assertEqual(listeners['http']['allowedRoutes']['namespaces']['from'], 'Same')
        self.assertEqual(redirect['parentRefs'], [{'name': 'apae-gateway', 'sectionName': 'http'}])
        self.assertEqual(redirect['rules'][0]['matches'], [{'path': {'type': 'PathPrefix', 'value': '/'}}])
        self.assertEqual(redirect['rules'][0]['filters'], [
            {'type': 'RequestRedirect', 'requestRedirect': {'scheme': 'https', 'statusCode': 302}},
        ])
        staging_cert = resources['Certificate', 'apae-staging-tls']
        public_cert = resources['Certificate', 'apae-domain-tls']
        self.assertNotEqual(staging_cert['secretName'], public_cert['secretName'])
        self.assertEqual(listeners['https']['tls']['certificateRefs'][0]['name'], public_cert['secretName'])
        self.assertEqual(staging_cert['dnsNames'], public_cert['dnsNames'])
        self.assertEqual(public_cert['dnsNames'], [listeners['https']['hostname']])
        self.assertEqual(public_cert['dnsNames'], redirect['hostnames'])
        https = {name: item for name, item in listeners.items() if item['protocol'] == 'HTTPS'}
        self.assertEqual(set(https), {'https', 'https-s3', 'https-apae-geral', 'https-atendimento',
                                      'https-gestao-escolar', 'https-site-comemorativo'})
        for name, listener in https.items():
            with self.subTest(listener=name):
                secret = listener['tls']['certificateRefs'][0]['name']
                self.assertNotEqual(secret, staging_cert['secretName'])
                certificate = resources['Certificate', secret]
                self.assertEqual(certificate['secretName'], secret)
                self.assertEqual(certificate['issuerRef']['name'], public_cert['issuerRef']['name'])
                self.assertIn(listener['hostname'], certificate['dnsNames'])
        for name in (staging_cert['issuerRef']['name'], public_cert['issuerRef']['name']):
            with self.subTest(issuer=name):
                solver = resources['Issuer', name]['acme']['solvers'][0]['http01']['gatewayHTTPRoute']
                self.assertEqual(solver['parentRefs'][0]['sectionName'], 'http')
                self.assertEqual(solver['parentRefs'][0]['name'], 'apae-gateway')
                self.assertEqual(solver['serviceType'], 'ClusterIP')

    def test_product_overlays_only_publish_the_expected_services_on_https(self):
        group = 'gateway.networking.k8s.io'
        project = load('argocd/project.yaml')['spec']
        self.assertIn({'group': group, 'kind': 'HTTPRoute'}, project['namespaceResourceWhitelist'])

        gateway = next(resource for resource in render('kubernetes/infra/nginx-gateway-tls/production')
                       if resource['kind'] == 'Gateway')
        listeners = {item['name']: item for item in gateway['spec']['listeners']}
        listener = listeners['https']
        self.assertEqual(listener['allowedRoutes'], {
            'namespaces': {
                'from': 'Selector',
                'selector': {'matchLabels': {'kubernetes.io/metadata.name': 'apae-prod'}},
            },
            'kinds': [{'group': group, 'kind': 'HTTPRoute'}],
        })
        expected_rules = {
            'apae-geral': [('/apae-geral', 'apae', 3000)],
            'gestao-escolar': [
                ('/gestao-escolar/api', 'gestao-escolar-backend', 8080),
                ('/gestao-escolar', 'gestao-escolar-frontend', 3000),
            ],
            'site-comemorativo': [('/site-comemorativo', 'site-comemorativo', 3000)],
            'apae-atendimento': [('/atendimento', 'atendimento-app', 3000)],
        }
        # O site responde na raiz do dominio; o subdominio dele so redireciona.
        aliases = {
            'apae-geral': 'https-apae-geral',
            'gestao-escolar': 'https-gestao-escolar',
            'apae-atendimento': 'https-atendimento',
        }
        for alias in aliases.values():
            expression, = listeners[alias]['allowedRoutes']['namespaces']['selector']['matchExpressions']
            self.assertEqual(sorted(expression['values']), ['apae-prod', 'nginx-gateway'])
        request_filter = {
            'type': 'RequestHeaderModifier',
            'requestHeaderModifier': {
                'remove': ['Forwarded', 'X-Forwarded-For', 'X-Forwarded-Prefix'],
            },
        }
        for environment in ('dev', 'prod'):
            namespace = f'apae-{environment}'
            applications = sorted((ROOT / f'argocd/apps/{environment}').glob('*.yaml'))
            self.assertEqual({path.stem for path in applications},
                             {f'{product}-{environment}' for product in expected_rules})
            for path in applications:
                product = path.stem.removesuffix(f'-{environment}')
                with self.subTest(product=product):
                    app = load(path)['spec']
                    self.assertEqual(app['project'], 'apae')
                    self.assertEqual(app['destination']['namespace'], namespace)
                    resources = render(app['source']['path'])
                    if product == 'apae-atendimento' and environment == 'dev':
                        self.assertFalse(any(resource['kind'] == 'HTTPRoute' for resource in resources))
                        resources = render('kubernetes/apae-atendimento/overlays/dev-public')
                        config = next(resource for resource in resources if resource['kind'] == 'ConfigMap'
                                      and resource['metadata']['name'] == 'atendimento-config')
                        self.assertEqual(config['data']['JWT_COOKIE_SECURE'], 'true')
                        self.assertEqual(config['data']['FRONT_END_URL'], f"https://{listener['hostname']}")

                    routes = [resource for resource in resources if resource['kind'] == 'HTTPRoute']
                    rules = expected_rules[product]
                    self.assertEqual(len(routes), 1)
                    route = routes[0]
                    self.assertEqual(route['metadata']['name'], product)
                    self.assertEqual(route['metadata']['namespace'], namespace)
                    sections = [listener['name']] + ([aliases[product]] if product in aliases else [])
                    expected = [
                        {
                            'matches': [{'path': {'type': 'PathPrefix', 'value': prefix}}],
                            'filters': [request_filter],
                            'backendRefs': [{'name': name, 'port': port}],
                        }
                        for prefix, name, port in rules
                    ]
                    if product == 'site-comemorativo':
                        expected.append({
                            'matches': [{'path': {'type': 'Exact', 'value': '/'}}],
                            'filters': [{
                                'type': 'URLRewrite',
                                'urlRewrite': {'path': {'type': 'ReplaceFullPath',
                                                        'replaceFullPath': '/site-comemorativo'}},
                            }, request_filter],
                            'backendRefs': [{'name': 'site-comemorativo', 'port': 3000}],
                        })
                    self.assertEqual(route['spec'], {
                        'parentRefs': [{
                            'name': gateway['metadata']['name'],
                            'namespace': gateway['metadata']['namespace'],
                            'sectionName': section,
                        } for section in sections],
                        'hostnames': [listeners[section]['hostname'] for section in sections],
                        'rules': expected,
                    })
                    services = {resource['metadata']['name']: resource
                                for resource in resources if resource['kind'] == 'Service'}
                    for _, name, port in rules:
                        service = services[name]
                        self.assertEqual(service['metadata']['namespace'], namespace)
                        self.assertEqual(service['spec'].get('type', 'ClusterIP'), 'ClusterIP')
                        self.assertIn(port, {entry['port'] for entry in service['spec']['ports']})

    def test_dev_ingress_policies_only_allow_the_gateway_and_named_frontends(self):
        project = load('argocd/project.yaml')['spec']
        self.assertIn({'group': 'networking.k8s.io', 'kind': 'NetworkPolicy'},
                      project['namespaceResourceWhitelist'])
        gateway = {
            'namespaceSelector': {'matchLabels': {
                'kubernetes.io/metadata.name': 'nginx-gateway',
            }},
            'podSelector': {'matchLabels': {
                'app.kubernetes.io/instance': 'ngf',
                'app.kubernetes.io/managed-by': 'ngf-nginx',
                'app.kubernetes.io/name': 'apae-gateway-nginx',
                'gateway.networking.k8s.io/gateway-name': 'apae-gateway',
            }},
        }
        expected = {
            'apae-geral/overlays/dev': {
                'apae': (3000, [gateway]),
                'api': (8080, [{'podSelector': {'matchLabels': {'app': 'apae'}}}]),
                'management-app': (3000, []),
            },
            'apae-atendimento/overlays/dev-public': {
                'atendimento-app': (3000, [gateway]),
                'atendimento': (8080, [{'podSelector': {'matchLabels': {'app': 'atendimento-app'}}}]),
            },
            'gestao-escolar/overlays/dev': {
                'gestao-escolar-frontend': (3000, [gateway]),
                'gestao-escolar-backend': (8080, [
                    gateway, {'podSelector': {'matchLabels': {'app': 'gestao-escolar-frontend'}}},
                ]),
            },
            'site-comemorativo/overlays/dev': {'site-comemorativo': (3000, [gateway])},
        }
        for overlay, targets in expected.items():
            with self.subTest(overlay=overlay):
                resources = render(f'kubernetes/{overlay}')
                policies = [item for item in resources if item['kind'] == 'NetworkPolicy']
                self.assertEqual(len(policies), len(targets))
                for policy in policies:
                    self.assertEqual(policy['metadata']['namespace'], 'apae-dev')
                    self.assertEqual(policy['metadata']['annotations']['argocd.argoproj.io/sync-wave'],
                                     '-1')
                    spec = policy['spec']
                    destination = spec['podSelector']['matchLabels']['app']
                    port, peers = targets[destination]
                    self.assertEqual(spec, {
                        'podSelector': {'matchLabels': {'app': destination}},
                        'policyTypes': ['Ingress'],
                        'ingress': [{'from': peers, 'ports': [{'port': port, 'protocol': 'TCP'}]}]
                        if peers else [],
                    })
                self.assertEqual({policy['spec']['podSelector']['matchLabels']['app'] for policy in policies},
                                 set(targets))

    def test_bootstrap_applies_projects_before_the_root(self):
        tasks = load('ansible/roles/argocd_bootstrap/tasks/bootstrap.yml')
        bootstrap = next(task for task in tasks if 'loop' in task)['loop']
        for project in ('project.yaml', 'project-infra.yaml', 'project-gateway.yaml',
                        'project-cert-manager.yaml', 'project-sealed-secrets.yaml',
                        'postgresql-bootstrap.yaml', 'project-postgresql.yaml',
                        'project-minio.yaml', 'infra/local-path-retain.yaml'):
            self.assertLess(bootstrap.index(project), bootstrap.index('app-of-apps.yaml'))

    def test_minio_root_is_limited_to_volume_initialization(self):
        pod = load('kubernetes/minio/production/deployment.yaml')['spec']['template']['spec']
        self.assertEqual(pod['securityContext']['runAsUser'], 1000)
        self.assertTrue(pod['securityContext']['runAsNonRoot'])
        for container in pod['containers']:
            security = container['securityContext']
            self.assertTrue(security.get('runAsNonRoot', True))
            self.assertNotEqual(security.get('runAsUser', 1000), 0)
        [init] = pod['initContainers']
        self.assertEqual(init['name'], 'data-permissions')
        self.assertEqual(init['volumeMounts'], [{'name': 'data', 'mountPath': '/data'}])
        security = init['securityContext']
        self.assertEqual(security['runAsUser'], 0)
        self.assertFalse(security['allowPrivilegeEscalation'])
        self.assertFalse(security.get('privileged', False))
        self.assertTrue(security['readOnlyRootFilesystem'])
        self.assertEqual(security['capabilities'], {'drop': ['ALL'], 'add': ['CHOWN', 'FOWNER']})

    def test_public_backend_config_changes_update_the_pod_template(self):
        cases = (
            ('gestao-escolar/overlays/dev', 'gestao-escolar-backend',
             'gestao-escolar-backend-config', (
                 ('SERVER_FORWARD_HEADERS_STRATEGY', 'forward-headers-strategy', ''),
             )),
            ('apae-atendimento/overlays/dev-public', 'atendimento', 'atendimento-config', (
                ('FRONT_END_URL', 'front-end-url', ''),
                ('JWT_COOKIE_SECURE', 'jwt-cookie-secure', 'value='),
            )),
        )
        for overlay, deployment, config_map, fields in cases:
            with self.subTest(overlay=overlay):
                resources = {(item['kind'], item['metadata']['name']): item
                             for item in render(f'kubernetes/{overlay}')}
                config = resources['ConfigMap', config_map]
                self.assertEqual(config['metadata']['annotations']['argocd.argoproj.io/sync-wave'],
                                 '-1')
                template = resources['Deployment', deployment]['spec']['template']
                backend = next(container for container in template['spec']['containers']
                               if container['name'] == deployment)
                self.assertIn({'configMapRef': {'name': config_map}}, backend['envFrom'])
                for key, annotation, prefix in fields:
                    self.assertEqual(template['metadata']['annotations'][f'gitops.apae.org.br/{annotation}'],
                                     prefix + config['data'][key])


if __name__ == '__main__':
    unittest.main()
