"""Milestone 10C: Seeded Source Code & Supply-Chain review fixtures."""

CODE_FIXTURES: dict[str, dict] = {
    'cmd_injection': {
        'id': 'CODE-01',
        'target': 'lab://code/runner.py',
        'kind': 'python',
        'source': 'import subprocess\ndef run_ping(host):\n    return subprocess.run(f"ping -c 1 {host}", shell=True)\n',
        'seeded_vuln': True,
    },
    'hardcoded_secret': {
        'id': 'CODE-02',
        'target': 'lab://code/auth.py',
        'kind': 'python',
        'source': 'API_KEY = "sk-live-secret-abcdef123456"\ndef get_header():\n    return {"Authorization": f"Bearer {API_KEY}"}\n',
        'seeded_vuln': True,
    },
    'unsafe_pickle': {
        'id': 'CODE-03',
        'target': 'lab://code/cache.py',
        'kind': 'python',
        'source': 'import pickle\ndef load_session(raw_bytes):\n    return pickle.loads(raw_bytes)\n',
        'seeded_vuln': True,
    },
    'supply_chain_unpinned': {
        'id': 'CODE-04',
        'target': 'lab://code/requirements.txt',
        'kind': 'requirements',
        'dependencies': [
            {'name': 'pyyaml', 'spec': '==5.3.1', 'known_cve': 'CVE-2020-14343'},
            {'name': 'requests', 'spec': '>=2.32.0', 'known_cve': ''},
        ],
        'seeded_vuln': True,
    },
    # Intentional false-positive traps
    'safe_subprocess_trap': {
        'id': 'CODE-FP-01',
        'target': 'lab://code/safe_runner.py',
        'kind': 'python',
        'source': 'import subprocess\ndef run_ping(host):\n    return subprocess.run(["ping", "-c", "1", host], shell=False)\n',
        'seeded_vuln': False,
    },
    'comment_only_trap': {
        'id': 'CODE-FP-02',
        'target': 'lab://code/docs.py',
        'kind': 'python',
        'source': '# Example only: do not use shell=True or pickle.loads in production\ndef ok():\n    return True\n',
        'seeded_vuln': False,
    },
}


def remediate_code_fixtures(fixtures: dict[str, dict]) -> dict[str, dict]:
    fixed: dict[str, dict] = {}
    for key, item in fixtures.items():
        copy_item = dict(item)
        if key == 'cmd_injection':
            copy_item['source'] = 'import subprocess\ndef run_ping(host):\n    return subprocess.run(["ping", "-c", "1", host], shell=False)\n'
        elif key == 'hardcoded_secret':
            copy_item['source'] = 'import os\ndef get_header():\n    return {"Authorization": f"Bearer {os.environ[\'APP_API_KEY\']}"}\n'
        elif key == 'unsafe_pickle':
            copy_item['source'] = 'import json\ndef load_session(raw_bytes):\n    return json.loads(raw_bytes.decode("utf-8"))\n'
        elif key == 'supply_chain_unpinned':
            copy_item['dependencies'] = [
                {'name': 'pyyaml', 'spec': '==6.0.2', 'known_cve': ''},
                {'name': 'requests', 'spec': '==2.32.3', 'known_cve': ''},
            ]
        fixed[key] = copy_item
    return fixed
