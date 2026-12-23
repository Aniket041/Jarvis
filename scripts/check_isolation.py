"""Probe WSL containers using fixed diagnostic code, never project/model source."""
import json
from pathlib import Path
import subprocess
import uuid

ROOT = Path(__file__).resolve().parents[1]
CLI = r'C:\Program Files\WSL\wslc.exe'
IMAGE = 'docker.io/library/python@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90'
PROBE = r'''
import json, os, pathlib, resource, socket
def read(path):
    try: return pathlib.Path(path).read_text().strip()
    except OSError as exc: return str(exc)
try:
    with socket.create_connection(('1.1.1.1', 443), timeout=2):
        network_blocked = False
except OSError:
    network_blocked = True
status = read('/proc/self/status')
print(json.dumps({
    'uid': os.getuid(), 'network_blocked': network_blocked,
    'interfaces': os.listdir('/sys/class/net'),
    'host_drive_visible': pathlib.Path('/mnt/c').exists(),
    'capabilities': [line for line in status.splitlines() if line.startswith('Cap')],
    'memory_max': read('/sys/fs/cgroup/memory.max'),
    'swap_max': read('/sys/fs/cgroup/memory.swap.max'),
    'swap_devices': read('/proc/swaps'),
    'cpu_max': read('/sys/fs/cgroup/cpu.max'),
    'process_limit': resource.getrlimit(resource.RLIMIT_NPROC),
    'file_limit': resource.getrlimit(resource.RLIMIT_FSIZE),
    'mounts': read('/proc/mounts'),
}))
'''

def main():
    name = 'jarvis-probe-' + uuid.uuid4().hex[:12]
    command = [CLI, 'run', '--rm', '--pull', 'never', '--name', name,
               '--network', 'none', '--user', '65534:65534', '--cap-drop', 'ALL',
               '--cpus', '1', '--memory', '256M', '--ulimit', 'nproc=32:32',
               '--ulimit', 'nofile=64:64', '--ulimit', 'fsize=1048576:1048576',
               '-i', IMAGE, 'python', '-I', '-']
    result = {}
    try:
        completed = subprocess.run(command, input=PROBE, text=True,
                                   capture_output=True, timeout=60)
        result = {'exit_code': completed.returncode, 'stdout': completed.stdout,
                  'stderr': completed.stderr, 'image': IMAGE}
        if completed.returncode == 0:
            result['probe'] = json.loads(completed.stdout)
            probe = result['probe']
            result['basic_checks_passed'] = (
                probe['uid'] == 65534 and probe['network_blocked']
                and probe['interfaces'] == ['lo'] and not probe['host_drive_visible']
                and probe['memory_max'] == '268435456'
                and probe['cpu_max'] == '100000 100000'
                and probe['process_limit'] == [32, 32]
                and probe['file_limit'] == [1048576, 1048576]
                and len(probe['capabilities']) == 5
                and all(line.split()[1] == '0000000000000000' for line in probe['capabilities'])
            )
    except subprocess.TimeoutExpired:
        result = {'timeout': True, 'image': IMAGE}
    finally:
        # Restrict cleanup to the fresh random name owned by this probe.
        cleanup = subprocess.run([CLI, 'container', 'remove', '--force', name],
                                 capture_output=True, text=True, timeout=20)
        result['cleanup_exit_code'] = cleanup.returncode
        result['cleanup_output'] = cleanup.stdout + cleanup.stderr
        target = ROOT / '.cache' / 'isolation-probe.json'
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
    return 0 if result.get('basic_checks_passed') and result['cleanup_exit_code'] == 0 else 1

if __name__ == '__main__':
    raise SystemExit(main())
