"""Create only the JARVIS test guest; does not start or install guest Windows."""
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / '.cache/windows-vm'
VBOX = r'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe'
NAME = 'Jarvis-Windows-Test'

def call(*args):
    result = subprocess.run([VBOX, *args], capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return result.stdout

def main():
    data = json.loads((BASE / 'setup.json').read_text(encoding='utf-8-sig'))
    iso = Path(data['iso_path'])
    if not iso.is_file() or iso.stat().st_size != data['size_bytes']:
        raise ValueError('Verified installation image missing or size changed.')
    if shutil.disk_usage(ROOT).free < 50 * 1024**3:
        raise ValueError('Insufficient setup storage headroom; need 50GiB free before creation.')
    if f'"{NAME}"' in call('list', 'vms') or (BASE / NAME).exists():
        raise ValueError('VM name/directory already exists. Inspect and resume; never overwrite.')
    steps = []
    def execute(*args):
        output = call(*args)
        steps.append(args[0])
        data.update(status='partially_configured', completed_steps=steps)
        (BASE / 'setup.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
        return output
    execute('createvm', '--name', NAME, '--ostype', 'Windows11_64', '--basefolder', str(BASE), '--register')
    execute('modifyvm', NAME, '--memory', '4096', '--cpus', '3', '--cpu-execution-cap', '100',
            '--firmware', 'efi', '--tpm-type', '2.0', '--ioapic', 'on',
            '--graphicscontroller', 'vboxsvga', '--vram', '128', '--accelerate-3d', 'off',
            '--clipboard-mode', 'disabled', '--drag-and-drop', 'disabled',
            '--audio-enabled', 'off', '--nic1', 'none', '--usb-ohci', 'off',
            '--usb-ehci', 'off', '--usb-xhci', 'off', '--boot1', 'dvd', '--boot2', 'disk')
    execute('modifynvram', NAME, 'inituefivarstore')
    execute('modifynvram', NAME, 'enrollmssignatures')
    execute('modifynvram', NAME, 'enrollorclpk')
    execute('modifynvram', NAME, 'secureboot', '--enable')
    disk = BASE / NAME / 'Windows-Test.vdi'
    execute('createmedium', 'disk', '--filename', str(disk), '--size', '65536', '--format', 'VDI', '--variant', 'Standard')
    execute('storagectl', NAME, '--name', 'SATA', '--add', 'sata', '--controller', 'IntelAhci', '--portcount', '2')
    execute('storageattach', NAME, '--storagectl', 'SATA', '--port', '0', '--device', '0', '--type', 'hdd', '--medium', str(disk))
    execute('storageattach', NAME, '--storagectl', 'SATA', '--port', '1', '--device', '0', '--type', 'dvddrive', '--medium', str(iso))
    info = call('showvminfo', NAME, '--machinereadable')
    (BASE / 'configuration.txt').write_text(info, encoding='utf-8')
    data.update(status='configured_not_booted', disk_path=str(disk))
    (BASE / 'setup.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
    print('Test VM configured, powered off. Windows is not installed yet.')

if __name__ == '__main__':
    main()
