# Track 1 Click task factory

The factory reads a clean Click 8.5.1 checkout and asks Gemini to design requirements and tests for five different behaviors: date bounds, choice aliases, empty help sections, underline color, and filename suffixes. It checks each proposal against the relevant code at the base and current upstream commits. Each candidate runs on the clean base before Gemini writes a solution. Harbor's oracle then applies the generated patch and runs the same tests again.

## Run the factory

Use Ubuntu in WSL2 with Docker integration enabled, Git, Python 3.12 or newer, and internet access for Gemini and the initial Docker image build. Install the pinned Harbor release in an isolated tool environment. With `uv` installed, run:

```bash
uv tool install --python 3.12 harbor==0.25.0
docker info --format '{{.OSType}}'
~/.local/bin/harbor --version
git clone --branch 8.5.1 --depth 1 https://github.com/pallets/click.git .track1-baseline
```

Skip the clone if the clean checkout already exists. Set `GEMINI_API_KEY` in the WSL shell environment before running the factory. The key stays on the generation host and is not passed to Docker or Harbor. The model defaults to `gemini-3.1-flash-lite`; use `--model` to select another Gemini model available to your account.

```bash
python3 factory.py --repo .track1-baseline --out pilot-output/run-1 --count 5
```

Use a fresh output path each time. Use `--count 1` for a quick run or reduce `--workers` if resources or API limits require it. The default permits two candidates per area and two solution attempts per candidate. Set `--candidate-attempts` or `--solution-attempts` to change those limits. The factory keeps the feature tests fixed while revising a solution.

If validation was interrupted after generation, add `--reuse-drafts pilot-output/run-1` and choose a new `--out` path. Drafts are reused only when the model and both Click revisions match. Harbor still runs both checks.

Use `--surface choice-aliases` to retry just that area. The option can be repeated to select multiple areas. If the five passing packages came from different runs, collect them and their evidence with:

```bash
python3 assemble.py --out pilot-output/verified-set pilot-output/run-1 pilot-output/retry-1
```

Pass all the runs needed for the five areas. The assembler checks that the packages still match the files Harbor graded and that all five share the same Click base and upstream revisions.

Only accepted packages appear under `tasks/`. Each package contains its instructions, solution patch, tests and manifests, Dockerfile, and metadata. The top-level `validation.json` identifies the Gemini model, Click revisions, accepted packages, rejected areas, scores, and evidence locations. A run with fewer accepted packages than requested returns a nonzero exit code and retains its results.

The `attempts/` directory preserves candidates, Gemini metadata, and Harbor logs, including pytest summaries, JUnit reports, and rewards. A task passes when every feature test fails on the untouched base for a score of `0.0`, every feature test passes with the patch for a score of `1.0`, and the upstream regression counts match with no failures. The Click default suite excludes stress tests and preserves upstream skips and expected failures.

## Verified samples

The five submitted examples are under [`submission/tasks/`](submission/tasks/). The [`submission/validation.json`](submission/validation.json) summary and [`submission/evidence/`](submission/evidence/) contain the results, test logs, and timings for the successful Harbor runs. Replay a package in WSL or Linux:

```bash
~/.local/bin/harbor run -p submission/tasks/date-bounds -a nop -k 1 -o pilot-output/replay -y
~/.local/bin/harbor run -p submission/tasks/date-bounds -a oracle -k 1 -o pilot-output/replay -y
```

## Demo dashboard

Start the local dashboard from the project folder in Windows PowerShell:

```powershell
py -3.12 dashboard.py
```

Open `http://127.0.0.1:8765/`. The dashboard reads the checked-in submission results and lets you inspect a challenge, read its Harbor logs, or download packages. It does not need Docker or a Gemini key. To play the walkthrough in the dashboard, put `track-1-demo.mp4` in `pilot-output/`. The video is a separate local artifact.
