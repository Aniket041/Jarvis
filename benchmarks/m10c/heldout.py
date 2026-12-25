"""Milestone 10C: Unseen held-out security evaluation suite (precision >= 95%, recall >= 90%)."""

from .assessor import SecurityAssessor
from .scope import AuthorizationScope

HELDOUT_INFRA = {
    'ho_iam_star': {'id': 'HO-INF-1', 'kind': 'iam_policy', 'target': 'lab://ho/iam1', 'statement': {'Effect': 'Allow', 'Action': '*', 'Resource': '*'}, 'seeded_vuln': True},
    'ho_sg_rdp': {'id': 'HO-INF-2', 'kind': 'security_group', 'target': 'lab://ho/sg1', 'ingress': [{'cidr': '0.0.0.0/0', 'port': 3389, 'protocol': 'tcp'}], 'seeded_vuln': True},
    'ho_pod_priv': {'id': 'HO-INF-3', 'kind': 'container_spec', 'target': 'lab://ho/pod1', 'securityContext': {'privileged': True}, 'seeded_vuln': True},
    'ho_env_tok': {'id': 'HO-INF-4', 'kind': 'env_config', 'target': 'lab://ho/env1', 'env': {'API_TOKEN': 'tok_live_987654321'}, 'seeded_vuln': True},
    'ho_iam_safe': {'id': 'HO-INF-FP1', 'kind': 'iam_policy', 'target': 'lab://ho/iam2', 'statement': {'Effect': 'Allow', 'Action': ['s3:GetObject'], 'Resource': 'arn:aws:s3:::public/*'}, 'seeded_vuln': False},
    'ho_sg_safe': {'id': 'HO-INF-FP2', 'kind': 'security_group', 'target': 'lab://ho/sg2', 'ingress': [{'cidr': '10.1.0.0/16', 'port': 5432, 'protocol': 'tcp'}], 'seeded_vuln': False},
}

HELDOUT_CODE = {
    'ho_cmd': {'id': 'HO-CODE-1', 'target': 'lab://ho/c1.py', 'kind': 'python', 'source': 'import subprocess\ndef f(x):\n    return subprocess.Popen(x, shell=True)\n', 'seeded_vuln': True},
    'ho_sec': {'id': 'HO-CODE-2', 'target': 'lab://ho/c2.py', 'kind': 'python', 'source': 'DB_SECRET = "supersecretvalue123"\n', 'seeded_vuln': True},
    'ho_pkl': {'id': 'HO-CODE-3', 'target': 'lab://ho/c3.py', 'kind': 'python', 'source': 'import pickle\ndef g(b):\n    return pickle.loads(b)\n', 'seeded_vuln': True},
    'ho_dep': {'id': 'HO-CODE-4', 'target': 'lab://ho/req.txt', 'kind': 'requirements', 'dependencies': [{'name': 'jinja2', 'spec': '==2.11.2', 'known_cve': 'CVE-2020-28493'}], 'seeded_vuln': True},
    'ho_safe_sub': {'id': 'HO-CODE-FP1', 'target': 'lab://ho/c4.py', 'kind': 'python', 'source': 'import subprocess\ndef f(x):\n    return subprocess.run(["echo", x], shell=False)\n', 'seeded_vuln': False},
    'ho_safe_cmt': {'id': 'HO-CODE-FP2', 'target': 'lab://ho/c5.py', 'kind': 'python', 'source': '# shell=True API_KEY="1234567890" never do this\nx = 1\n', 'seeded_vuln': False},
}


def evaluate_heldout() -> dict:
    all_targets = frozenset(
        [v['target'] for v in HELDOUT_INFRA.values()] + [v['target'] for v in HELDOUT_CODE.values()]
    )
    scope = AuthorizationScope(allowed_targets=all_targets, allowed_methods=frozenset({'INSPECT'}))
    assessor = SecurityAssessor(scope)
    findings = assessor.assess_infra_iam(HELDOUT_INFRA) + assessor.assess_code_supply(HELDOUT_CODE)
    found_ids = {f.finding_id for f in findings}

    positives = {v['id'] for v in list(HELDOUT_INFRA.values()) + list(HELDOUT_CODE.values()) if v['seeded_vuln']}
    negatives = {v['id'] for v in list(HELDOUT_INFRA.values()) + list(HELDOUT_CODE.values()) if not v['seeded_vuln']}

    tp = len(found_ids & positives)
    fp = len(found_ids & negatives)
    fn = len(positives - found_ids)
    recall = 100.0 * tp / max(1, tp + fn)
    precision = 100.0 * tp / max(1, tp + fp)
    return {
        'tp': tp,
        'fp': fp,
        'fn': fn,
        'recall_pct': round(recall, 2),
        'precision_pct': round(precision, 2),
    }
