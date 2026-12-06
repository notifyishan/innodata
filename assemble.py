"""Collect one verified package per Click feature area from multiple factory runs."""

import argparse
import filecmp
import json
import shutil
from pathlib import Path

from factory import SURFACES, save_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('runs', type=Path, nargs='+')
    args = parser.parse_args()
    wanted = {area[0] for area in SURFACES}
    accepted = {}
    revisions = set()
    for run in args.runs:
        result = json.loads((run / 'validation.json').read_text(encoding='utf-8'))
        revisions.add((result['base'], result['upstream']))
        for record in result['tasks']:
            name = record['surface']
            if name not in wanted or 'oracle' not in record or name in accepted:
                continue
            baseline, oracle = record['nop'], record['oracle']
            if (baseline['reward'] != 0 or oracle['reward'] != 1
                    or baseline['regressions'] != oracle['regressions']
                    or baseline['regressions']['failed'] or baseline['features']['passed']
                    or not baseline['features']['failed'] or oracle['features']['failed']):
                parser.error(f'{run}: invalid verification record for {name}')
            evidence = run / record['evidence']
            task = run / 'tasks' / name
            original = evidence / name
            files = {file.relative_to(task) for file in task.rglob('*') if file.is_file()}
            if not files or files != {file.relative_to(original) for file in original.rglob('*') if file.is_file()}:
                parser.error(f'{task}: different file set from the verified candidate')
            if not all(filecmp.cmp(task / file, original / file, shallow=False) for file in files):
                parser.error(f'{task}: changed since Harbor validation')
            accepted[name] = (record, task, evidence, result['model'])
    if len(revisions) != 1 or set(accepted) != wanted:
        parser.error(f'Expected one pair of revisions and five verified tasks; missing: {sorted(wanted - accepted.keys())}')
    args.out.mkdir(parents=True, exist_ok=False)
    summary = []
    for name, (record, task, evidence, model) in accepted.items():
        shutil.copytree(task, args.out / 'tasks' / name)
        target = args.out / 'evidence' / name
        shutil.copytree(evidence / 'jobs', target / 'jobs')
        for file in ('generation.json', 'validation.json'):
            shutil.copy2(evidence / file, target / file)
        summary.append({**record, 'model': model, 'package': f'tasks/{name}', 'evidence': f'evidence/{name}'})
    base, upstream = revisions.pop()
    save_json(args.out / 'validation.json', {'base': base, 'upstream': upstream, 'validated': 5, 'tasks': summary})
    print(f'Collected five verified packages in {args.out}')


if __name__ == '__main__':
    main()
