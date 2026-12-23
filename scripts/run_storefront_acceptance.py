"""Build the search patch, exercise it over HTTP/gRPC and reverse it in a disposable container."""
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import uuid

from check_storefront_search import BASE, REPO, ROOT, acceptance_cases, cases

IMAGE = 'docker.io/library/golang@sha256:162be5298a40ed317005c8339c6de4d10d3eef336d66dc8e9259b03ab9d3a6d2'
FIXTURE = ROOT / 'benchmarks/m10/storefront_search'


def verify_log(text, rows):
    """Check the full ordered request record and rollback evidence before accepting a run."""
    requests = re.findall(r'^(.+) (\d+) (\d+\.\d+)s$', text, re.M)
    if len(requests) != 31 or len(rows) != len(requests):
        raise ValueError('Incomplete storefront request record')
    for (query, ids), (printed, count, seconds) in zip(rows, requests):
        if printed != repr(query) or int(count) != len(ids) or float(seconds) > 2:
            raise ValueError(f'Unexpected outcome for {query!r}')
    required = ['src/frontend/handlers.go', 'src/frontend/rpc.go',
                'src/frontend/templates/home.html', 'src/productcatalogservice/product_catalog.go',
                'src/frontend/README.md']
    lines = text.splitlines()
    if any(f'{name}: OK' not in lines for name in required):
        raise ValueError('Incomplete rollback evidence')
    if 'Storefront container cleanup confirmed.' not in lines:
        raise ValueError('Missing container cleanup evidence')
    return max(float(row[2]) for row in requests)


def main():
    src = subprocess.check_output(['git', '-C', str(REPO), 'archive', '--format=tar', BASE,
                                   'src/frontend', 'src/productcatalogservice'])
    payload = io.BytesIO(src)
    with tarfile.open(fileobj=payload, mode='a') as archive:
        extras = {name: (FIXTURE / name).read_bytes() for name in ('feature.patch', 'check.sh', 'dependencies.go')}
        extras['check_storefront_search.py'] = Path(__file__).with_name('check_storefront_search.py').read_bytes()
        extras['cases.json'] = json.dumps(list(cases())).encode()
        for name, data in extras.items():
            data = data.replace(b'\r\n', b'\n')
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    name = 'jarvis-storefront-' + uuid.uuid4().hex
    cli = r'C:\Program Files\WSL\wslc.exe'
    command = [cli, 'run', '--rm', '--name', name, '-i', '--cpus', '2', '--memory', '2g',
               '--cap-drop', 'ALL', IMAGE, 'sh', '-ec', 'mkdir /tmp/work; cd /tmp/work; tar xf -; sh check.sh']
    log = ROOT / '.cache/m10' / f'{name}.log'
    print(log, flush=True)
    with log.open('wb') as stream:
        try:
            result = subprocess.run(command, input=payload.getvalue(), stdout=stream,
                                    stderr=subprocess.STDOUT, timeout=600)
        finally:
            listed = subprocess.check_output([cli, 'container', 'list', '--all', '--filter',
                                              'name=' + name, '--quiet'], timeout=20)
            if listed.strip():
                subprocess.run([cli, 'remove', '--force', name], check=True, timeout=30)
            stream.write(b'\nStorefront container cleanup confirmed.\n')
    text = log.read_text(encoding='utf8', errors='replace')
    print(text[-3500:].encode('ascii', 'backslashreplace').decode())
    if result.returncode == 0:
        print('Max seconds:', verify_log(text, [*cases(), *acceptance_cases()]))
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())

