import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


LOGS = Path('/logs/verifier')


def run_tests(name, location, expected_count):
    report = LOGS / f'{name}.xml'
    log = LOGS / f'{name}.txt'
    with log.open('w') as output:
        status = subprocess.run(
            [sys.executable, '-m', 'pytest', '-q', '--tb=short', location,
             f'--junitxml={report}'],
            cwd='/app', stdout=output, stderr=subprocess.STDOUT,
        ).returncode
    if status not in (0, 1) or not report.is_file():
        raise RuntimeError(f'{name} pytest did not finish normally ({status}); see {log}')
    cases = list(ET.parse(report).iter('testcase'))
    counts = {key: 0 for key in ('passed', 'failed', 'skipped', 'errors')}
    for case in cases:
        for element, key in (('failure', 'failed'), ('error', 'errors'), ('skipped', 'skipped')):
            if case.find(element) is not None:
                counts[key] += 1
                break
        else:
            counts['passed'] += 1
    if len(cases) != expected_count or counts['errors']:
        raise RuntimeError(f'{name}: expected {expected_count} completed cases, got {counts}')
    return counts


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    regressions, features = (
        run_tests(name, location, len(json.loads((Path('/tests') / manifest).read_text())))
        for name, location, manifest in (
            ('regressions', '/app/tests', 'pass_to_pass.json'),
            ('features', '/tests/test_feature.py', 'fail_to_pass.json'),
        )
    )
    if features['skipped']:
        raise RuntimeError('Feature checks must run without skips or expected failures')
    reward = 0.0 if regressions['failed'] else features['passed'] / sum(features.values())
    (LOGS / 'counts.json').write_text(json.dumps({'regressions': regressions, 'features': features}))
    (LOGS / 'reward.txt').write_text(f'{reward}\n')


if __name__ == '__main__':
    main()
