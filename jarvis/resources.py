"""Local routes and memory admission for bounded workspace jobs."""
import ctypes
import os
import shutil

RAM_RESERVE_MB = 512
DISK_RESERVE_MB = 64
# Conservative admission estimates, not measured peak allocations.
CODING_RAM_MB = {'qwen2.5-coder:3b': 2560, 'qwen2.5-coder:7b': 5632}


def memory_mb():
    if os.name != 'nt':
        return os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') // (1024 * 1024)
    # MEMORYSTATUSEX consists of two DWORDs and seven 64-bit fields.
    stats = (ctypes.c_ulonglong * 8)()
    stats[0] = ctypes.sizeof(stats)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stats)):
        raise OSError('Memory query failed')
    return stats[2] // (1024 * 1024)


def capacity(folder):
    ram = memory_mb()
    disk = shutil.disk_usage(folder).free // (1024 * 1024)
    ready = ram >= RAM_RESERVE_MB and disk >= DISK_RESERVE_MB
    return ready, f'{ram} MiB RAM and {disk} MiB disk available'


def route(session, purpose):
    if purpose == 'code':
        return vars(session).get('coding_model') or session.model
    if purpose == 'chat':
        return session.model
    raise ValueError('Unknown local model route.')


def coding_options(session):
    """Avoid keeping two large models resident after switching to a coding route."""
    model = route(session, 'code')
    separate = model != session.model
    if separate:
        if model not in CODING_RAM_MB:
            raise ValueError('Unknown coding model. Select a supported local route.')
        try:
            free = memory_mb()
        except (OSError, AttributeError, ValueError) as error:
            raise ValueError('Cannot check capacity for the coding model.') from error
        required = RAM_RESERVE_MB + CODING_RAM_MB[model]
        if free < required:
            raise ValueError(f'Low memory. Separate coding model deferred. Need {required} MiB available.')
    return dict(model=model, keep_alive=0 if separate else '15m')


def describe(session):
    folder = session.workspace.root
    while not folder.exists() and folder.parent != folder:
        folder = folder.parent
    try:
        ready, info = capacity(folder)
    except (OSError, ValueError, AttributeError):
        ready, info = False, 'Capacity unknown'
    return (f"{info}. Jobs {'ready' if ready else 'deferred'}. "
            f"Minimum {RAM_RESERVE_MB} MiB RAM and {DISK_RESERVE_MB} MiB disk. "
            f"Chat: {route(session, 'chat')}. Code: {route(session, 'code')}. "
            "Project commands and jobs use no model.")
