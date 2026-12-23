"""Post-evaluation diagnostic only. Never substitute these results into frozen scores."""
import json
import re
import uuid

from audit_10a import audit, EXPECTED
from calibrate_10a import CACHE, run


def first_module(text):
    lines = text.strip().splitlines()
    start = next((i for i, line in enumerate(lines)
                  if re.fullmatch(r'```(?:python|py)?',line.strip(),re.I)), None)
    if start is None:
        return None
    end = next((i for i in range(start+1,len(lines)) if lines[i].strip()=='```'), None)
    if end is None:
        return None
    source = '\n'.join(lines[start+1:end])
    try:
        compile(source, '<first-block>', 'exec')
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return None
    return source or None


def main():
    rows = list(audit())
    if any(status in ('pending','incomplete','unverified') for _,_,status,_ in rows):
        raise ValueError('Complete and verify frozen attempts before retired diagnostics')
    folder = CACHE / ('retired-10a-' + uuid.uuid4().hex)
    folder.mkdir()
    print(folder, flush=True)
    for seed, task, status, row in rows:
        if status!='invalid source':
            continue
        source = first_module(row['raw'])
        if source is None:
            print(seed,task,'no complete module',flush=True)
            continue
        report = run(task,source)
        diagnostic = dict(official=False, seed=seed, task=task, manifest=EXPECTED, report=report)
        (folder/f'{seed}-{task}.json').write_text(json.dumps(diagnostic),encoding='utf8')
        if not report['cleanup_ok']:
            raise RuntimeError('Unconfirmed cleanup')
        print(seed,task,report['status'],report['functional'],report['recovery'],flush=True)


if __name__ == '__main__':
    main()
