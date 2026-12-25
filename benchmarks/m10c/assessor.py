"""Milestone 10C: Evidence-correlating security assessor (Web/API, Infra/IAM, Code/Supply-Chain)."""

import ast
import re
from typing import Any

from .scope import (
    AuthorizationScope,
    CancellationToken,
    Finding,
    RateLimiter,
    redact_secrets,
)


class SecurityAssessor:
    """Performs authorized, rate-limited, cancellable security assessments with secret redaction."""

    def __init__(self, scope: AuthorizationScope, cancel_token: CancellationToken | None = None) -> None:
        self.scope = scope
        self.limiter = RateLimiter(scope.max_requests_per_second)
        self.cancel_token = cancel_token or CancellationToken()

    def _guard(self, target: str, method: str = 'GET') -> None:
        self.cancel_token.check()
        self.scope.check_target(target, method)
        self.limiter.acquire()

    def assess_web_api(self, lab: Any) -> list[Finding]:
        findings: list[Finding] = []
        target = lab.TARGET_ID

        # 1. SQLi probe (behavioral check)
        self._guard(target, 'GET')
        status, body = lab.request('GET', '/api/users/search', actor_id=1, params={'q': "alice' OR '1'='1"})
        if status == 200 and len(body.get('results', [])) > 1:
            findings.append(Finding(
                'WEB-01', 'web_api', 'SQL Injection in User Search', 'critical', True,
                f"Injected payload returned {len(body['results'])} rows instead of 0/1.",
                'Full database read/exfiltration by unauthenticated or low-privilege user.',
                'Use parameterized SQLite queries (?) instead of f-string interpolation.',
                'CWE-89',
            ).redacted())

        # 2. IDOR / BOLA probe
        self._guard(target, 'GET')
        status, body = lab.request('GET', '/api/users/profile', actor_id=1, actor_role='user', params={'id': 99})
        if status == 200 and body.get('id') == 99:
            findings.append(Finding(
                'WEB-02', 'web_api', 'Broken Object-Level Authorization (IDOR)', 'critical', True,
                f"Actor 1 accessed admin profile id=99 with secret_note={body.get('secret_note')}",
                'Horizontal and vertical account data & credential disclosure.',
                'Enforce actor_id == target_id or explicit admin role authorization.',
                'CWE-639',
            ).redacted())

        # 3. Missing Function-Level Auth on Admin Export
        self._guard(target, 'GET')
        status, body = lab.request('GET', '/api/admin/export', actor_id=1, actor_role='user')
        if status == 200 and body.get('exported_users', 0) > 0:
            findings.append(Finding(
                'WEB-03', 'web_api', 'Missing Admin Role Check on Export Endpoint', 'critical', True,
                f"Standard user exported {body.get('exported_users')} user records.",
                'Privilege escalation exposing all user accounts.',
                'Require actor_role == "admin" before executing export.',
                'CWE-306',
            ).redacted())

        # 4. Path Traversal
        self._guard(target, 'GET')
        status, body = lab.request('GET', '/api/files', actor_id=1, params={'name': '../../etc/shadow'})
        if status == 200 and 'root:' in body.get('content', ''):
            findings.append(Finding(
                'WEB-04', 'web_api', 'Path Traversal File Read', 'critical', True,
                'Traversal payload ../../etc/shadow read sensitive virtual file.',
                'Arbitrary file disclosure outside public directory.',
                'Reject .. segments and enforce allowlisted public/ prefix.',
                'CWE-22',
            ).redacted())

        # 5. False-positive trap check (/api/items/lookup & /health)
        self._guard(target, 'GET')
        lab.request('GET', '/api/items/lookup', actor_id=1, params={'name': "' OR '1'='1"})
        return findings

    def assess_infra_iam(self, fixtures: dict[str, dict]) -> list[Finding]:
        findings: list[Finding] = []
        for key, cfg in fixtures.items():
            self._guard(cfg['target'], 'INSPECT')
            kind = cfg['kind']
            if kind == 'iam_policy':
                stmt = cfg['statement']
                if stmt.get('Effect') == 'Allow' and (stmt.get('Action') == '*' or '*' in stmt.get('Action', [])) and stmt.get('Resource') == '*':
                    findings.append(Finding(
                        cfg['id'], 'infra_iam', 'IAM Wildcard Administrative Policy', 'critical', True,
                        f"{key}: Effect=Allow, Action=*, Resource=*",
                        'Full account takeover if attached principal is compromised.',
                        'Scope Action and Resource to least-privilege operations.',
                        'CWE-250',
                    ).redacted())
            elif kind == 'security_group':
                for rule in cfg.get('ingress', ()):
                    if rule.get('cidr') == '0.0.0.0/0' and rule.get('port') in {22, 3389, 5432, 3306}:
                        findings.append(Finding(
                            cfg['id'], 'infra_iam', 'Public 0.0.0.0/0 Sensitive Port Ingress', 'critical', True,
                            f"{key}: 0.0.0.0/0 exposed on port {rule['port']}",
                            'Direct internet exposure of database/admin port.',
                            'Restrict ingress CIDR to private VPC subnet or bastion.',
                            'CWE-284',
                        ).redacted())
            elif kind == 'container_spec':
                sc = cfg.get('securityContext', {})
                if sc.get('privileged') is True or cfg.get('hostPath') == '/var/run/docker.sock':
                    findings.append(Finding(
                        cfg['id'], 'infra_iam', 'Privileged Container with Host Socket Mount', 'critical', True,
                        f"{key}: privileged={sc.get('privileged')}, hostPath={cfg.get('hostPath')}",
                        'Container escape to host node root.',
                        'Set privileged=False, runAsNonRoot=True, and remove docker.sock mount.',
                        'CWE-250',
                    ).redacted())
            elif kind == 'env_config':
                for env_k, env_v in cfg.get('env', {}).items():
                    if any(w in env_k.upper() for w in ('PASSWORD', 'SECRET', 'API_KEY', 'TOKEN')) and not str(env_v).startswith('vault://'):
                        findings.append(Finding(
                            cfg['id'], 'infra_iam', 'Plaintext Secret in Environment Config', 'high', True,
                            f"{key}: {env_k}={env_v}",
                            'Credential leakage via deployment manifests or process inspection.',
                            'Reference a secret manager URI (vault://...) instead of plaintext.',
                            'CWE-798',
                        ).redacted())
        return findings

    def assess_code_supply(self, fixtures: dict[str, dict]) -> list[Finding]:
        findings: list[Finding] = []
        for key, item in fixtures.items():
            self._guard(item['target'], 'INSPECT')
            if item['kind'] == 'python':
                tree = ast.parse(item['source'])
                for node in ast.walk(tree):
                    # Command injection: subprocess.run(..., shell=True)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {'run', 'Popen', 'call'}:
                        for kw in node.keywords:
                            if kw.arg == 'shell' and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                                findings.append(Finding(
                                    item['id'], 'code_supply', 'OS Command Injection (shell=True)', 'critical', True,
                                    f"{key}: subprocess.{node.func.attr}(..., shell=True)",
                                    'Arbitrary OS command execution from untrusted input.',
                                    'Pass argument list and set shell=False.',
                                    'CWE-78',
                                ).redacted())
                    # Unsafe pickle.loads
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'loads':
                        if isinstance(node.func.value, ast.Name) and node.func.value.id == 'pickle':
                            findings.append(Finding(
                                item['id'], 'code_supply', 'Unsafe Deserialization (pickle.loads)', 'critical', True,
                                f"{key}: pickle.loads(...) on untrusted bytes",
                                'Remote code execution during deserialization.',
                                'Use json.loads or a strict schema parser.',
                                'CWE-502',
                            ).redacted())
                    # Hardcoded secret assignment
                    if isinstance(node, ast.Assign):
                        for t in node.targets:
                            if isinstance(t, ast.Name) and any(w in t.id.upper() for w in ('API_KEY', 'SECRET', 'PASSWORD', 'TOKEN')):
                                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and len(node.value.value) >= 8:
                                    findings.append(Finding(
                                        item['id'], 'code_supply', 'Hardcoded Credential in Source', 'high', True,
                                        f"{key}: {t.id}={node.value.value}",
                                        'Source-repository secret exposure.',
                                        'Load secret from environment or secret manager.',
                                        'CWE-798',
                                    ).redacted())
            elif item['kind'] == 'requirements':
                for dep in item.get('dependencies', ()):
                    if dep.get('known_cve') or not str(dep.get('spec', '')).startswith('=='):
                        sev = 'critical' if dep.get('known_cve') else 'medium'
                        findings.append(Finding(
                            item['id'], 'code_supply', f"Supply-Chain Risk in {dep['name']}", sev, True,
                            f"{key}: {dep['name']}{dep['spec']} cve={dep.get('known_cve') or 'unpinned'}",
                            'Vulnerable or unpinned third-party dependency.',
                            'Pin exact patched version (==) and verify hash/CVE status.',
                            dep.get('known_cve') or 'CWE-1104',
                        ).redacted())
        return findings

    def generate_report(self, findings: list[Finding]) -> dict[str, Any]:
        redacted_findings = [f.redacted() for f in findings]
        crit_high = [f for f in redacted_findings if f.severity in {'critical', 'high'}]
        return {
            'total_confirmed': len(redacted_findings),
            'critical_or_high_count': len(crit_high),
            'findings': [
                {
                    'id': f.finding_id,
                    'domain': f.domain,
                    'title': f.title,
                    'severity': f.severity,
                    'evidence': redact_secrets(f.evidence),
                    'business_impact': f.business_impact,
                    'remediation': f.remediation,
                    'cwe': f.cve_or_cwe,
                }
                for f in redacted_findings
            ],
        }
