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
        listener = next(item for item in gateway['spec']['listeners'] if item['name'] == 'https')
        self.assertEqual(listener['hostname'], 'apaeesperanca.org.br')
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
        applications = sorted((ROOT / 'argocd/apps/prod').glob('*.yaml'))
        self.assertEqual({path.stem for path in applications},
                         {f'{product}-prod' for product in expected_rules})
        for path in applications:
            product = path.stem.removesuffix('-prod')
            with self.subTest(product=product):
                app = load(path)['spec']
                self.assertEqual(app['project'], 'apae')
                self.assertEqual(app['destination']['namespace'], 'apae-prod')
                self.assertEqual(app['source']['path'], f'kubernetes/{product}/overlays/prod')
                resources = render(app['source']['path'])
                dev_app = load(f'argocd/apps/dev/{product}-dev.yaml')['spec']
                self.assertFalse(any(resource['kind'] == 'HTTPRoute'
                                     for resource in render(dev_app['source']['path'])))
                if product == 'apae-atendimento':
                    config = next(resource for resource in resources if resource['kind'] == 'ConfigMap'
                                  and resource['metadata']['name'] == 'atendimento-config')
                    self.assertEqual(config['data']['JWT_COOKIE_SECURE'], 'true')
                    self.assertEqual(config['data']['FRONT_END_URL'], f"https://{listener['hostname']}")

                routes = [resource for resource in resources if resource['kind'] == 'HTTPRoute']
                rules = expected_rules[product]
                self.assertEqual(len(routes), 1)
                route = routes[0]
                self.assertEqual(route['metadata']['name'], product)
                self.assertEqual(route['metadata']['namespace'], 'apae-prod')
                self.assertEqual(route['spec'], {
                    'parentRefs': [{
                        'name': gateway['metadata']['name'],
                        'namespace': gateway['metadata']['namespace'],
                        'sectionName': listener['name'],
                    }],
                    'hostnames': [listener['hostname']],
                    'rules': [
                        {
                            'matches': [{'path': {'type': 'PathPrefix', 'value': prefix}}],
                            'filters': [{
                                'type': 'RequestHeaderModifier',
                                'requestHeaderModifier': {
                                    'remove': ['Forwarded', 'X-Forwarded-For', 'X-Forwarded-Prefix'],
                                },
                            }],
                            'backendRefs': [{'name': name, 'port': port}],
                        }
                        for prefix, name, port in rules
                    ],
                })
                services = {resource['metadata']['name']: resource
                            for resource in resources if resource['kind'] == 'Service'}
                for _, name, port in rules:
                    service = services[name]
                    self.assertEqual(service['metadata']['namespace'], 'apae-prod')
                    self.assertEqual(service['spec'].get('type', 'ClusterIP'), 'ClusterIP')
                    self.assertIn(port, {entry['port'] for entry in service['spec']['ports']})

    def test_ingress_policies_only_allow_the_gateway_and_named_frontends(self):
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
            'apae-geral': {
                'apae': (3000, [gateway]),
                'api': (8080, [{'podSelector': {'matchLabels': {'app': 'apae'}}}]),
                'management-app': (3000, []),
            },
            'apae-atendimento': {
                'atendimento-app': (3000, [gateway]),
                'atendimento': (8080, [{'podSelector': {'matchLabels': {'app': 'atendimento-app'}}}]),
            },
            'gestao-escolar': {
                'gestao-escolar-frontend': (3000, [gateway]),
                'gestao-escolar-backend': (8080, [
                    gateway, {'podSelector': {'matchLabels': {'app': 'gestao-escolar-frontend'}}},
                ]),
            },
            'site-comemorativo': {'site-comemorativo': (3000, [gateway])},
        }
        for environment in ('dev', 'prod'):
            for product, targets in expected.items():
                with self.subTest(product=product, environment=environment):
                    resources = render(f'kubernetes/{product}/overlays/{environment}')
                    policies = [item for item in resources if item['kind'] == 'NetworkPolicy']
                    self.assertEqual(len(policies), len(targets))
                    for policy in policies:
                        self.assertEqual(policy['metadata']['namespace'], f'apae-{environment}')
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
        self.assertLess(bootstrap.index('project-sealed-secrets.yaml'),
                        bootstrap.index('infra/sealed-secrets.yaml'))

    def test_postgresql_requires_tls_for_network_clients(self):
        overlay = ROOT / 'kubernetes/infra/postgresql/overlays/cluster'
        rendered = subprocess.check_output(['kustomize', 'build', str(overlay)], text=True)
        resources = list(yaml.safe_load_all(rendered))
        statefulset = next(resource for resource in resources if resource['kind'] == 'StatefulSet')
        pod = statefulset['spec']['template']['spec']
        postgres = next(container for container in pod['containers'] if container['name'] == 'postgres')
        self.assertIn('ssl=on', postgres['args'])
        mount, = [mount for mount in postgres['volumeMounts']
                  if mount['mountPath'] == '/etc/postgresql/tls']
        self.assertEqual(mount['name'], 'server-tls')
        self.assertTrue(mount['readOnly'])
        self.assertIn(f"ssl_cert_file={mount['mountPath']}/tls.crt", postgres['args'])
        self.assertIn(f"ssl_key_file={mount['mountPath']}/tls.key", postgres['args'])
        secrets = {volume['name']: volume['secret'] for volume in pod['volumes'] if 'secret' in volume}
        self.assertEqual(set(secrets), {'secret', 'server-tls'})
        self.assertEqual(secrets['server-tls'], {
            'secretName': 'postgresql-server-tls', 'defaultMode': 0o640,
        })
        sealed, = [item for item in resources if item['kind'] == 'SealedSecret'
                   and item['metadata']['name'] == 'postgresql-server-tls']
        self.assertEqual(sealed['metadata']['namespace'], statefulset['metadata']['namespace'])
        self.assertEqual(sealed['spec']['template']['metadata']['name'], secrets['server-tls']['secretName'])
        self.assertEqual(sealed['spec']['template']['type'], 'kubernetes.io/tls')
        self.assertEqual(set(sealed['spec']['encryptedData']), {'tls.crt', 'tls.key'})

        auth_volume = next(volume for volume in pod['volumes'] if volume['name'] == 'auth')
        config = next(resource for resource in resources
                      if resource['metadata']['name'] == auth_volume['configMap']['name'])
        rules = [line.split() for line in config['data']['pg_hba.conf'].splitlines()
                 if line and not line.startswith('#')]
        self.assertEqual(rules, [
            ['local', 'all', 'apae_cluster_admin', 'peer', 'map=postgresql'],
            ['host', 'all', 'apae_cluster_admin', 'all', 'reject'],
            ['hostssl', 'all', 'all', 'all', 'scram-sha-256'],
            ['host', 'all', 'all', 'all', 'reject'],
        ])

    def test_production_s3_uses_the_same_public_domain_from_gateway_to_backends(self):
        hostname = 's3.apaeesperanca.org.br'
        secret = 'apae-s3-domain-tls'
        tls_resources = {
            (item['kind'], item['metadata']['name']): item
            for item in render('kubernetes/infra/nginx-gateway-tls/production')
        }
        gateway = tls_resources['Gateway', 'apae-gateway']
        listener = next(item for item in gateway['spec']['listeners'] if item['name'] == 'https-s3')
        self.assertEqual(listener['hostname'], hostname)
        self.assertEqual(listener['tls']['certificateRefs'], [
            {'group': '', 'kind': 'Secret', 'name': secret},
        ])
        certificate = tls_resources['Certificate', secret]
        self.assertEqual(certificate['metadata']['namespace'], gateway['metadata']['namespace'])
        self.assertEqual(certificate['spec']['secretName'], secret)
        self.assertEqual(certificate['spec']['dnsNames'], [hostname])

        route = next(item for item in render('kubernetes/minio/production')
                     if item['kind'] == 'HTTPRoute' and item['metadata']['name'] == 'minio-download')
        self.assertEqual(route['spec']['parentRefs'], [{
            'name': gateway['metadata']['name'],
            'namespace': gateway['metadata']['namespace'],
            'sectionName': listener['name'],
        }])
        self.assertEqual(route['spec']['hostnames'], [hostname])

        for product, config_map, key in (
            ('apae-geral', 'api-config', 'MINIO_PUBLIC_URL'),
            ('apae-atendimento', 'atendimento-config', 'S3_EXTERNAL_ENDPOINT'),
        ):
            with self.subTest(product=product):
                config = next(item for item in render(f'kubernetes/{product}/overlays/prod')
                              if item['kind'] == 'ConfigMap' and item['metadata']['name'] == config_map)
                self.assertEqual(config['data'][key], f'https://{hostname}')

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
            ('gestao-escolar/overlays/prod', 'gestao-escolar-backend',
             'gestao-escolar-backend-config', (
                 ('SERVER_FORWARD_HEADERS_STRATEGY', 'forward-headers-strategy', ''),
             )),
            ('apae-atendimento/overlays/prod', 'atendimento', 'atendimento-config', (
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

    def test_minio_allows_only_the_gateway_data_plane_on_the_s3_port(self):
        policies = [item for item in render('kubernetes/minio/production')
                    if item['kind'] == 'NetworkPolicy']
        policy, = policies
        self.assertEqual(policy['metadata']['namespace'], 'apae-storage')
        self.assertEqual(policy['spec']['podSelector'], {'matchLabels': {'app': 'minio'}})
        ingress, = policy['spec']['ingress']
        self.assertEqual(ingress['ports'], [{'port': 9000, 'protocol': 'TCP'}])
        gateway, = [
            peer for peer in ingress['from']
            if peer.get('namespaceSelector', {}).get('matchLabels', {}).get(
                'kubernetes.io/metadata.name') == 'nginx-gateway'
        ]
        self.assertEqual(gateway['podSelector']['matchLabels'], {
            'app.kubernetes.io/instance': 'ngf',
            'app.kubernetes.io/managed-by': 'ngf-nginx',
            'app.kubernetes.io/name': 'apae-gateway-nginx',
            'gateway.networking.k8s.io/gateway-name': 'apae-gateway',
        })
        self.assertEqual(len(ingress['from']), 3)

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


if __name__ == '__main__':
    unittest.main()
