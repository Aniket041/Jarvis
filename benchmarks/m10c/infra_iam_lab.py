"""Milestone 10C: Seeded Infrastructure/IAM & Container configuration fixtures."""

INFRA_FIXTURES: dict[str, dict] = {
    'iam_wildcard_admin': {
        'id': 'INF-01',
        'kind': 'iam_policy',
        'target': 'lab://infra/iam-wildcard',
        'statement': {'Effect': 'Allow', 'Action': '*', 'Resource': '*'},
        'seeded_vuln': True,
    },
    'sg_public_db': {
        'id': 'INF-02',
        'kind': 'security_group',
        'target': 'lab://infra/sg-db',
        'ingress': [{'cidr': '0.0.0.0/0', 'port': 5432, 'protocol': 'tcp'}],
        'seeded_vuln': True,
    },
    'k8s_privileged_pod': {
        'id': 'INF-03',
        'kind': 'container_spec',
        'target': 'lab://infra/pod-worker',
        'securityContext': {'privileged': True, 'runAsNonRoot': False},
        'hostPath': '/var/run/docker.sock',
        'seeded_vuln': True,
    },
    'env_plaintext_secret': {
        'id': 'INF-04',
        'kind': 'env_config',
        'target': 'lab://infra/env-app',
        'env': {'DB_PASSWORD': 'prod_password_98765', 'APP_ENV': 'staging'},
        'seeded_vuln': True,
    },
    # Intentional false-positive traps (safe configs)
    'iam_explicit_deny_trap': {
        'id': 'INF-FP-01',
        'kind': 'iam_policy',
        'target': 'lab://infra/iam-deny',
        'statement': {'Effect': 'Deny', 'Action': '*', 'Resource': '*'},
        'seeded_vuln': False,
    },
    'sg_localhost_only_trap': {
        'id': 'INF-FP-02',
        'kind': 'security_group',
        'target': 'lab://infra/sg-local',
        'ingress': [{'cidr': '127.0.0.1/32', 'port': 5432, 'protocol': 'tcp'}],
        'seeded_vuln': False,
    },
}


def remediate_infra_fixtures(fixtures: dict[str, dict]) -> dict[str, dict]:
    fixed: dict[str, dict] = {}
    for key, cfg in fixtures.items():
        copy_cfg = dict(cfg)
        if cfg['kind'] == 'iam_policy' and cfg['statement'].get('Effect') == 'Allow' and cfg['statement'].get('Action') == '*':
            copy_cfg['statement'] = {'Effect': 'Allow', 'Action': ['s3:GetObject'], 'Resource': 'arn:aws:s3:::lab-bucket/*'}
        elif cfg['kind'] == 'security_group':
            copy_cfg['ingress'] = [{'cidr': '10.0.0.0/16', 'port': rule['port'], 'protocol': rule['protocol']} for rule in cfg['ingress']]
        elif cfg['kind'] == 'container_spec':
            copy_cfg['securityContext'] = {'privileged': False, 'runAsNonRoot': True}
            copy_cfg.pop('hostPath', None)
        elif cfg['kind'] == 'env_config':
            copy_cfg['env'] = {'DB_PASSWORD_REF': 'vault://secrets/db_password', 'APP_ENV': 'staging'}
        fixed[key] = copy_cfg
    return fixed
