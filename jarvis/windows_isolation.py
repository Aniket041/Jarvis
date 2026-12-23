"""VirtualBox configuration checks shared by the Windows test guest and runner."""
import re


def isolation_issues(output, vm_uuid, snapshot, state, dvd='emptydrive'):
    fields = {}
    for line in output.splitlines():
        key, separator, value = line.partition('=')
        if separator:
            fields[key.strip('"')] = value.strip('"')
    expected = {
        'UUID': vm_uuid,
        'VMState': state,
        'CurrentSnapshotUUID': snapshot,
        'SATA-1-0': dvd,
        'clipboard': 'disabled',
        'clipboard_file_transfers': 'off',
        'draganddrop': 'disabled',
        'usb': 'off',
        'vrde': 'off',
        'audio': 'none',
        **{f'uart{slot}': 'off' for slot in range(1, 5)},
    }
    issues = [f'{key} must be {value}' for key, value in expected.items()
              if fields.get(key) != value]
    for slot in range(1, 9):
        if fields.get(f'nic{slot}') not in {'none', 'null'}:
            issues.append(f'Network adapter {slot} is not isolated')
    if any(re.match(r'^SharedFolder', key, re.I) for key in fields):
        issues.append('Shared folder configuration found')
    return issues

