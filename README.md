# NeuroForge

NeuroForge is a self-hosted development workspace for Python projects. Start with a brief or import source, inspect the implementation in Monaco, run tests in a disposable container, and review each repair before exporting. This is a working prototype for a trusted operator.

![NeuroForge showing the recorded TaskFlow API project, its files, test output and assistant](docs/workspace.png)

## Start locally

Use Python 3.12, Node.js 24 with npm, and Git. For execution, install Docker with BuildKit and Linux containers. The app works without a paid model. While the pull request is open, check out the feature branch.

~~~sh
git clone --branch feature/neuroforge https://github.com/omkarmaha1620-collab/NeuroForge.git
cd NeuroForge
~~~

**Linux and WSL2**

~~~sh
cp .env.example .env
bash scripts/start.sh --runner
~~~

**Windows PowerShell**

~~~powershell
Copy-Item .env.example .env
.\scripts\start.ps1 -Runner
~~~

Open [localhost on port 3000](http://127.0.0.1:3000). Omitting the runner switch keeps execution disabled with the example settings. For slower Docker engines, set RUN_TIMEOUT to 45. Do not point the API at a remote Docker daemon with unreviewed access.

On Windows on ARM, prefer an ARM64 WSL2 distribution with Python 3.12, Node 24 and Linux containers. Native Windows availability depends on the Python and Node wheel and binary packages for your architecture. See [installation and deployment](docs/installation.md).

## Run the attendance calculator

Open a Python attendance project and click **Run**. Enter **50** total classes and **35** attended. Click **Calculate attendance** to see **70.0%** in Output. No source edits are needed. See the [illustrated guide](docs/guide.md#attendance).

When upgrading, rebuild the runner image and apply Alembic migrations before starting the updated backend. The runner now reads a JSON header followed by standard input.

## Try the workspace

1. The first visit creates a guest session with a copy of a **recorded deterministic demo**. Use **Test** to produce fresh results. Register through the avatar to retain guest projects.
2. Open the project switcher and choose **New project**. Python script and package templates create attendance calculators. FastAPI and Flask templates create SQLite task APIs.
3. For custom briefs, configure a compatible backend model and operator account as described in the [guide](docs/guide.md). Demo mode uses fixed templates and bounded repair rules.
4. Open **Project history** to compare checkpoints, or **Export** to download the current files. No publishing happens automatically.

## Verify

From the repository root with the virtual environment active and a built runner image, run the following checks.

~~~sh
cd backend
alembic check
ruff check app tests
bandit -q -ll -r app ../runner
python -m pytest --cov=app
cd ../frontend
npm test
npm run build
cd ..
python benchmarks/isolation.py
python benchmarks/verify.py
~~~

Browser tests need a running server. From frontend, run **npx playwright install chromium** and **npm run e2e**. Set TEST_RUNNER=1 to include Docker-backed generation. Set CHROMIUM_PATH to use an existing Chromium executable.

## Documentation

- [User guide and demonstration scenarios](docs/guide.md)
- [Installation, model access, GitHub and Docker Compose](docs/installation.md)
- [System architecture and trust boundaries](docs/architecture.md)
- [REST and SSE guide](docs/api.md) and [OpenAPI schema](docs/openapi.json)
- [Benchmark results and method](docs/evaluation.md)
- [Development status and limitations](STATUS.md)

This prototype is designed for private use. Review its resource controls and authentication before hosting it for untrusted users. Use a dedicated machine for running untrusted projects.

## Local generation and syntax recovery

Custom generation plans filenames and generates one file per model request. Invalid
Python stays in candidate memory until validation succeeds. Syntax repair has a separate
bounded budget and appears in Debugging history. Existing tests remain protected.
Timeouts, output limits and temperature are configurable for slow local inference.

See [the reliability review](docs/reliability.md) for Windows setup, tested behavior,
known limits and the progressive live-model verification procedure.

### Verify your local model automatically

Keep Ollama and Docker Desktop running. From the repository root in PowerShell:

```powershell
.\scripts\verify-model.ps1 -All
```

This uses the configured model and a separate temporary database. It checks Even Odd,
Prime, Calculator, SQLite Expenses and Flask Tasks in order, stopping at the first
failure. Each must finish the workflow, pass independent Docker acceptance checks
and export a valid ZIP. Reports and passed-project ZIPs are saved under `verification/`.
Your existing projects and `.env` are unchanged. Omit `-All` to check only Even Odd.
CPU inference may take many minutes; progress identifies each model request.
This command uses a remote provider's API credits if your `.env` selects one.
