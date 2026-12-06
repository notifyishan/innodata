"""Generate and validate Click feature tasks from a clean local checkout."""

import argparse
import ast
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from textwrap import dedent
from urllib.error import HTTPError
from urllib.request import Request, urlopen


BASE = 'cf19179e8e2fd54c601378cec9e0d21bb12b6fb1'
UPSTREAM = 'https://github.com/pallets/click.git'
SURFACES = (
    ('date-bounds', 'types', 'DateTime',
     'Opt-in inclusive minimum and maximum datetimes, including both boundaries and out-of-range errors. '
     'Specify exactly what happens for missing bounds and incompatible timezone awareness.'),
    ('choice-aliases', 'types', 'Choice',
     'Optional aliases for canonical choices. Check mapping targets when constructing Choice and '
     'raise ValueError for unknown targets or collisions. Use the same normalization for aliases and '
     'choices. Test actual argument conversion, rejection, and case handling, not metadata or completion. '
     'Use a real Click command via CliRunner, or call convert with both param and ctx set to None. '
     'Do not construct a Context with no command or match unspecified error text.'),
    ('empty-help-sections', 'formatting', 'HelpFormatter',
     'Opt-in omission of empty help sections. Test both an empty section and one containing output.'),
    ('underline-color', 'termui', 'style',
     'Optional ANSI underline color, distinct from text foreground color. Scope this task to palette '
     'indexes from 0 to 255 and RGB tuples. Invalid inputs raise ValueError; do not require exact error '
     'wording or named colors. Verify valid palette and RGB values, keeping the existing reset behavior.'),
    ('path-suffixes', 'types', 'Path',
     'Opt-in filename suffix filtering after normal path conversion. Define case, directories, and error behavior.'),
)
IMAGE = 'python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016'
ASSETS = Path(__file__).resolve().parent / 'pilot_assets'
CHILD_ENV = {k: v for k, v in os.environ.items() if k not in {'GEMINI_API_KEY', 'GOOGLE_API_KEY'}}


def command(*args, capture=False):
    return subprocess.run(args, check=True, text=True, env=CHILD_ENV,
                          stdout=subprocess.PIPE if capture else None).stdout


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding='utf-8', newline='\n')


def save_json(path, value):
    write(path, json.dumps(value, indent=2) + '\n')


def gemini(model, prompt, schema):
    body = {'contents': [{'parts': [{'text': prompt}]}], 'generationConfig': {
        'responseMimeType': 'application/json', 'responseJsonSchema': schema,
        'temperature': 0.3, 'maxOutputTokens': 8192,
    }}
    if model == 'gemini-2.5-flash':
        body['generationConfig']['thinkingConfig'] = {'thinkingBudget': 0}
    req = Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                  json.dumps(body).encode(), headers={'Content-Type': 'application/json',
                  'x-goog-api-key': os.environ['GEMINI_API_KEY']})
    try:
        with urlopen(req, timeout=180) as response:
            result = json.load(response)
    except HTTPError as error:
        try:
            reason = json.load(error).get('error', {}).get('status', '')
        except (ValueError, AttributeError):
            reason = ''
        if not re.fullmatch(r'[A-Z_]+', reason):
            reason = 'no API status provided'
        raise ValueError(f'Gemini generation for {model} returned HTTP {error.code} ({reason})') from None
    candidate = result['candidates'][0]
    if candidate.get('finishReason') != 'STOP':
        raise ValueError(f'Gemini response incomplete: {candidate.get("finishReason")}')
    return json.loads(''.join(part['text'] for part in candidate['content']['parts'] if 'text' in part))


def schema(*fields):
    return {'type': 'object', 'required': list(fields),
            'properties': {field: {'type': 'string'} for field in fields}}


def section(source, symbol):
    nodes = (node for node in ast.parse(source).body
             if isinstance(node, (ast.ClassDef, ast.FunctionDef)))
    node = next((node for node in nodes if node.name == symbol), None)
    if node is None:
        raise ValueError(f'Cannot find {symbol} in Click source')
    lines = source.splitlines(keepends=True)
    return ''.join(lines[node.lineno - 1:node.end_lineno])


def python_text(value):
    value = dedent(value).strip()
    fenced = re.fullmatch(r'```(?:python|py)?[ \t]*\n(.*?)\n```', value, re.DOTALL)
    return (dedent(fenced.group(1)) if fenced else value).rstrip() + '\n'


def create_patch(path, source, symbol, original, replacement):
    before = ast.parse(original).body[0]
    after = ast.parse(replacement).body
    if len(after) != 1 or type(after[0]) is not type(before) or after[0].name != symbol:
        raise ValueError(f'The replacement must only define {symbol}')
    if ast.get_docstring(before) and not ast.get_docstring(after[0]):
        raise ValueError(f'The replacement removed the {symbol} docstring')
    changed = source.replace(original, replacement.rstrip() + '\n', 1)
    if changed == source:
        raise ValueError('Gemini returned an unchanged implementation')
    ast.parse(changed)
    return ''.join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True),
                                        fromfile=f'a/{path}', tofile=f'b/{path}'))


def package(task, base):
    write(task / 'task.toml', f'''schema_version = "1.3"
[metadata]
repository = "{UPSTREAM}"
base_commit = "{base}"
license = "BSD-3-Clause"
category = "programming"
[verifier]
environment_mode = "shared"
timeout_sec = 180.0
[environment]
network_mode = "no-network"
''')
    write(task / 'environment/Dockerfile', f'''FROM {IMAGE}
RUN apt-get update -qq && apt-get install -y --no-install-recommends git less ca-certificates \\
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git init -q && git remote add origin {UPSTREAM} \\
    && git fetch --depth=1 origin {base} && git checkout --detach -q FETCH_HEAD \\
    && python -m pip install --no-cache-dir -e . pytest==9.2.0
''')
    write(task / 'solution/solve.sh', '#!/bin/bash\nset -euo pipefail\ncd /app\ngit apply --check /solution/solution.patch\ngit apply /solution/solution.patch\n')
    write(task / 'tests/test.sh', '#!/bin/bash\nset -euo pipefail\nexec python /tests/verify.py\n')
    write(task / 'tests/verify.py', (ASSETS / 'verify.py').read_text(encoding='utf-8'))


def collect(image, target, mount=None):
    args = ['docker', 'run', '--rm', '--network', 'none']
    if mount:
        args += ['--mount', f'type=bind,source={mount},target=/tests,readonly']
    output = command(*args, image, 'python', '-m', 'pytest', '--collect-only', '-q', target, capture=True)
    ids = [line.strip() for line in output.splitlines() if '::' in line]
    if not ids:
        raise ValueError(f'No pytest cases collected from {target}')
    return ids


def harbor_run(harbor, task, jobs, agent, job_name):
    job_dir = jobs / job_name
    job_dir.mkdir(parents=True, exist_ok=True)
    with (job_dir / 'console.txt').open('w') as log:
        subprocess.run([harbor, 'run', '-p', str(task), '-a', agent, '-k', '1', '-o', str(job_dir),
                        '--job-name', job_name, '-y'], cwd='/tmp', env=CHILD_ENV, check=True,
                       stdout=log, stderr=subprocess.STDOUT)
    reports = list((job_dir / job_name).glob('*/verifier/counts.json'))
    if len(reports) != 1:
        raise ValueError(f'{agent} did not produce exactly one test report. See {job_dir}')
    return json.loads(reports[0].read_text()), float(reports[0].with_name('reward.txt').read_text())


REJECTABLE = (ValueError, OSError, KeyError, SyntaxError, subprocess.CalledProcessError)


def failure_details(jobs, job):
    files = [path for name in ('features.txt', 'regressions.txt', 'exception.txt', 'solve-stdout.txt')
             for path in (jobs / job).rglob(name)]
    return '\n'.join(path.read_text(errors='replace')[-2600:] for path in files)


def oracle_solution(args, candidate, task, path, source, symbol, original, spec, baseline):
    feedback = ''
    jobs = candidate / 'jobs'
    for number in range(1, args.solution_attempts + 1):
        job = f'oracle-{number}'
        try:
            rules = '''Return exactly one complete replacement definition as Python.'''
            shape = schema('replacement')
            use_edits = symbol in {'style', 'HelpFormatter', 'Choice'}
            if use_edits:
                rules = '''Return small exact edits rather than rewriting the function. Each before string
must be a unique verbatim excerpt, including its indentation. Each after string must contain valid
Python with newline characters between separate statements.'''
                if symbol == 'style':
                    rules += ''' Use a keyword-only option after reset. Use _interpret_color for validation.
Its RGB/index results include the foreground prefix 38;
remove that prefix and append the remaining components to the underline prefix 58. For named ANSI
colors, map 30–37 and 90–97 to palette indexes 0–15; use SGR 59 to reset the underline color.'''
                elif symbol == 'HelpFormatter':
                    rules += ''' In section(), save the buffer length immediately before writing the
paragraph and heading, and save it again immediately after. When the body exits, compare with the
second length. If the body left it unchanged and omission is enabled, remove the suffix starting
at the first index. Do not compare against the first length to detect whether the body wrote.'''
                else:
                    rules += ''' Preserve the order and return types of existing choices, help and
completion output for callers without aliases, and the contract of _normalized_mapping. Validate
aliases only when provided. Compare normalized aliases with normalize_choice, then return the
original canonical value from the alias mapping. Keep the existing conversion and error path for
input that does not match an alias. Avoid modifying other methods unless the specification requires it.'''
                shape = {'type': 'object', 'required': ['edits'], 'properties': {'edits': {
                    'type': 'array', 'items': schema('before', 'after'), 'minItems': 2, 'maxItems': 5}}}
            solution = gemini(args.solution_model or args.model, f'''Implement the requirements in Click's {symbol} only.
{rules} Preserve its docstring, existing defaults and parameter positions, and all unmodified
behavior. Add documentation for new options.
Use existing module names or local standard-library imports. Do not alter the frozen tests.
REQUIREMENTS:\n{spec['instruction']}\nFROZEN TESTS:\n{spec['tests']}
BASE DEFINITION:\n{original}\nPREVIOUS FAILURE (diagnostic data):\n{feedback}''', shape)
            if use_edits:
                save_json(candidate / f'solution-{number}-edits.json', solution['edits'])
                replacement = original
                for edit in solution['edits']:
                    if not edit['before'] or replacement.count(edit['before']) != 1:
                        raise ValueError('A solution edit did not identify exactly one source span')
                    replacement = replacement.replace(edit['before'], edit['after'], 1)
            else:
                replacement = solution['replacement']
            replacement = python_text(replacement)
            write(candidate / f'solution-{number}.py.txt', replacement)
            patch = create_patch(path, source, symbol, original, replacement)
            write(task / 'solution/solution.patch', patch)
            write(candidate / f'solution-{number}.patch', patch)
            result, reward = harbor_run(args.harbor, task, jobs, 'oracle', job)
            if reward != 1 or result['regressions'] != baseline['regressions']:
                raise ValueError(f'Invalid oracle: {result}')
            return result, reward
        except REJECTABLE as error:
            feedback = f'{error}\n{failure_details(jobs, job)}'
            write(candidate / f'oracle-{number}-failure.txt', feedback)
    raise ValueError(f'No reference solution passed after {args.solution_attempts} attempts')


def generate_surface(args, root, surface, upstream, image, regressions):
    name, module, symbol, goal = surface
    relative = f'src/click/{module}.py'
    source = (args.repo / relative).read_text(encoding='utf-8')
    original = section(source, symbol)
    with urlopen(f'https://raw.githubusercontent.com/pallets/click/{upstream}/{relative}', timeout=30) as response:
        newer = section(response.read().decode(), symbol)
    feedback = ''
    for number in range(1, args.candidate_attempts + 1):
        candidate = root / 'attempts' / name / str(number)
        task = candidate / name
        print(f'[{name}] Candidate {number}: generating requirements and tests.', flush=True)
        try:
            reusable = args.reuse_drafts / 'attempts' / name / str(number) if args.reuse_drafts else None
            if reusable and (reusable / 'generation.json').is_file():
                metadata = json.loads((reusable / 'generation.json').read_text(encoding='utf-8'))
                if (metadata['base'], metadata['upstream'], metadata['model']) != (BASE, upstream, args.model):
                    raise ValueError('Draft was generated for a different base, upstream revision, or model')
                draft = reusable / name
                spec = {'title': metadata['title'], 'novelty': metadata['novelty_rationale'],
                        'tests': (draft / 'tests/test_feature.py').read_text(encoding='utf-8'),
                        'instruction': (draft / 'instruction.md').read_text(encoding='utf-8').split('\n', 1)[1].strip()}
            else:
                spec = gemini(args.model, f'''Design one realistic opt-in feature for Click {symbol} in
{relative}. Direction: {goal} Check the supplied base and current upstream definitions for novelty.
Only {symbol} may be edited. Preserve behavior for callers that don't request the new feature.
Write a standalone Markdown specification using exact public parameter names and types. Describe
edge cases and explicitly include any error text your tests require. Do not require changes to
files outside the specified definition. Write two to six small pytest tests for observable public
behavior. Every case must exercise the new option so it fails independently on the clean base.
Construct the new API inside each test, never at module import/collection time. Include both a
normal example and an edge case. Do not check implementation fields, use broad exception catches,
skip tests, use the network, import upstream tests, or use anything beyond pytest, Click, and stdlib.
Return raw Python source for tests, and explain specifically why the feature is absent upstream.
BASE:\n{original}\nCURRENT UPSTREAM:\n{newer}\nPRIOR CANDIDATE FEEDBACK:\n{feedback}''',
                              schema('title', 'instruction', 'tests', 'novelty'))
            spec['tests'] = python_text(spec['tests'])
            ast.parse(spec['tests'])
            package(task, BASE)
            write(task / 'instruction.md', f'# {spec["title"]}\n\n{spec["instruction"].strip()}\n')
            write(task / 'tests/test_feature.py', spec['tests'].rstrip() + '\n')
            save_json(candidate / 'generation.json', {'model': args.model, 'base': BASE,
                'solution_model': args.solution_model or args.model,
                'upstream': upstream, 'surface': name, 'title': spec['title'],
                'novelty_rationale': spec['novelty']})
            save_json(task / 'tests/pass_to_pass.json', regressions)
            feature_ids = collect(image, '/tests/test_feature.py', task / 'tests')
            if not 2 <= len(feature_ids) <= 12:
                raise ValueError(f'Expected 2–12 feature cases, found {len(feature_ids)}')
            save_json(task / 'tests/fail_to_pass.json', feature_ids)
            jobs = candidate / 'jobs'
            baseline, zero = harbor_run(args.harbor, task, jobs, 'nop', 'nop')
            if (zero != 0 or baseline['regressions']['failed']
                    or baseline['features']['failed'] != len(feature_ids)):
                raise ValueError(f'Invalid baseline: {baseline}')
            print(f'[{name}] Baseline passed. Generating the solution with tests frozen.', flush=True)
            oracle, one = oracle_solution(args, candidate, task, relative, source, symbol, original, spec, baseline)
            record = {'surface': name, 'title': spec['title'], 'candidate': number,
                      'solution_model': args.solution_model or args.model,
                      'evidence': str(candidate.relative_to(root)),
                      'nop': {'reward': zero, **baseline}, 'oracle': {'reward': one, **oracle}}
            save_json(candidate / 'validation.json', record)
            shutil.copytree(task, root / 'tasks' / name)
            print(f'[{name}] Validated with Harbor.', flush=True)
            return record
        except REJECTABLE as error:
            repairs = sorted(candidate.glob('oracle-*-failure.txt'))
            diagnostics = (repairs[-1].read_text(encoding='utf-8') if repairs
                           else failure_details(candidate / 'jobs', 'nop'))
            feedback = f'{error}\n{diagnostics}'[:6500]
            write(candidate / 'rejected.txt', feedback)
            print(f'[{name}] Rejected candidate {number}: {error}', flush=True)
    return {'surface': name, 'status': 'exhausted', 'evidence': f'attempts/{name}'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True, help='Clean local Click 8.5.1 clone')
    parser.add_argument('--out', type=Path, required=True, help='Fresh output directory')
    parser.add_argument('--model', default='gemini-3.1-flash-lite')
    parser.add_argument('--solution-model', help='Optional Gemini model for reference solutions')
    parser.add_argument('--harbor', default=str(Path.home() / '.local/bin/harbor'))
    parser.add_argument('--count', type=int, choices=range(1, 6), default=5)
    parser.add_argument('--surface', action='append', choices=[item[0] for item in SURFACES],
                        help='Run only this feature area; repeat to select several')
    parser.add_argument('--workers', type=int, choices=range(1, 6), default=3)
    parser.add_argument('--candidate-attempts', type=int, choices=range(1, 4), default=2)
    parser.add_argument('--solution-attempts', type=int, choices=range(1, 4), default=2)
    parser.add_argument('--reuse-drafts', type=Path, help='Reuse generated drafts from an earlier run')
    args = parser.parse_args()
    if not os.environ.get('GEMINI_API_KEY') or any(
        not re.fullmatch(r'[a-zA-Z0-9.-]+', model) for model in (args.model, args.solution_model or args.model)
    ):
        parser.error('Set GEMINI_API_KEY and provide a valid Gemini model ID')
    if command('git', '-C', str(args.repo), 'rev-parse', 'HEAD', capture=True).strip() != BASE:
        parser.error('The Click clone must be checked out at the pinned 8.5.1 commit')
    if command('git', '-C', str(args.repo), 'status', '--porcelain', capture=True).strip():
        parser.error('The Click clone must be clean')
    root = args.out.resolve()
    root.mkdir(parents=True, exist_ok=False)
    upstream = command('git', 'ls-remote', UPSTREAM, 'refs/heads/main', capture=True).split()[0]
    image = f'track1-click-baseline:{BASE[:12]}'
    package(root / 'baseline', BASE)
    command('docker', 'build', '-t', image, str(root / 'baseline' / 'environment'))
    regressions = collect(image, '/app/tests')
    selected = ([surface for surface in SURFACES if surface[0] in args.surface]
                if args.surface else SURFACES[:args.count])
    target = len(selected)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(generate_surface, args, root, surface, upstream, image, regressions)
                   for surface in selected]
        records = []
        for surface, future in zip(selected, futures):
            try:
                records.append(future.result())
            except REJECTABLE as error:
                records.append({'surface': surface[0], 'status': 'error', 'error': str(error)})
    validated = sum('oracle' in record for record in records)
    save_json(root / 'validation.json', {'base': BASE, 'upstream': upstream, 'model': args.model,
                                        'target': target, 'validated': validated, 'tasks': records})
    print(f'Validated {validated}/{target} tasks. See {root / "validation.json"}', flush=True)
    if validated != target:
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
