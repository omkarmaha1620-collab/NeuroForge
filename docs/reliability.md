# Generation reliability review

## Findings

The supplied Windows report describes manually edited provider.py and engine.py files.
Those edits and backups were absent from this clean cloud checkout. The exact failed
Prime Number model response could not be inspected. Its precise model-side cause
therefore remains unconfirmed.

Reproduced weaknesses in the checked-in version include immediate failure on invalid
Python, ignored completion truncation metadata, hardcoded inference timeouts, and
whole-project generation requests. JSON decoding already preserves newlines and
indentation. Blindly unescaping source again would corrupt legitimate string literals.

## Implemented changes

- backend/app/config.py and .env.example expose timeout, temperature, output/context
  ceilings, transient retry count and a separate syntax repair limit.
- backend/app/agents/provider.py validates syntax, rejects empty implementations and
  pass/ellipsis-only functions, reports truncation, distinguishes HTTP/timeout/schema
  failures, and bounds transient retries. Typed file plans and single-source schemas
  allow smaller staged generation requests.
- backend/app/workflows/engine.py plans filenames, generates individual files, and
  validates candidates before persistence or execution. Syntax failures retain the
  rejected source in memory and send filename, error type, line, source, requirements
  and prior syntax failures to a bounded repair loop. Newly generated tests use the
  same validation. Existing accepted tests remain protected. Syntax repairs are
  separate from runtime/test repairs. Debug history records candidate diffs and outcomes.
- frontend/src/Assistant.tsx displays the repair stage and current task detail. Coverage
  is shown only when measured.
- Compose files forward the new model settings to the web service and worker.
- backend/tests/test_reliability.py covers invalid syntax, indentation, unterminated
  strings, empty/stub implementations, successful/exhausted repairs, invalid new tests,
  protected tests, cancellation, malformed JSON, truncation, timeout, newline round
  trips, bounded transient retries, runtime repair and a real Docker workflow.

No new Python or npm dependencies are required.

## Recommended Windows configuration

Retain the registered OPERATOR_ID and configure the root .env file:

    MODEL_BASE_URL=http://127.0.0.1:11434/v1
    MODEL_NAME=qwen2.5-coder:3b
    MODEL_KEY=
    ALLOW_LOCAL_MODEL=true
    MODEL_TIMEOUT=900
    MODEL_PROBE_TIMEOUT=120
    MODEL_TEMPERATURE=0
    MODEL_OUTPUT_TOKENS=4096
    MODEL_CONTEXT_TOKENS=8192
    MODEL_RETRIES=1
    SYNTAX_REPAIRS=3
    MAX_REPAIRS=3
    TOKEN_LIMIT=40000
    RUN_TIMEOUT=45

MODEL_CONTEXT_TOKENS is a conservative client ceiling, not an Ollama server setting.
Check the actual Windows model with ollama show qwen2.5-coder:3b, and loaded context
with ollama ps. Configure OLLAMA_CONTEXT_LENGTH on the Ollama server to match and
restart Ollama if necessary. The effective Windows context is unverified from here.
The client reserves UTF-8 byte length conservatively when estimating prompt tokens.
A 7B model is optional and has not been validated. Larger prompts can exhaust the
workflow budget even before the server context is full.

## Preserve manual edits and start

Stop NeuroForge with Ctrl+C. Save the two manually modified files before pulling.
The following stash targets those source files. The .env file is separate.

    Set-Location C:\Users\omkar\NeuroForge
    git status --short
    git stash push -m "Local model and repair backup" -- backend/app/agents/provider.py backend/app/workflows/engine.py
    git pull --ff-only origin feature/neuroforge
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
    .\scripts\start.ps1 -Runner

Review the backup using git stash show -p to reconcile any additional customizations.
Set the timeouts through .env in this version. Resolve any pull conflict before
restarting. Keep Docker Desktop and Ollama running.

The startup script installs pinned backend/frontend dependencies, builds the runner,
migrates the database and starts the server. To install dependencies alone:

    .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
    Set-Location frontend
    npm.cmd ci

## Verification and remaining limits

The real-Docker Even Odd test uses simulated model responses and real orchestration,
validation, execution, pytest, documentation and ZIP export. It printed True False
and passed three tests. The sandbox isolation probe passed. These checks establish
infrastructure behavior, not live model generation quality.

This cloud environment has no installed/running Ollama and approximately 1.2 GB
free disk, below the approximately 1.9 GB model download alone. No live Qwen result
is claimed. The five-project AI evaluation remains blocked at the first Even Odd
project. Prime, Calculator, Expense Tracker and Flask generation were not attempted
with a live model during this review.

The sandbox retains its non-root user, read-only root, restricted network, seccomp,
resource limits, output limits and cleanup. Generated code is never run on the host
as a fallback. Dependencies use the trusted fixed image. Unsupported packages are
identified but not installed automatically.

Code review/security are heuristic, memory is the existing source index, and
documentation combines model content with verification reports. GitHub integration
continues to require user approval. Live GitHub App publishing was not exercised.
The production-readiness gaps in STATUS.md remain.

Cancellation is checked at workflow and candidate-validation boundaries. A synchronous
model request can take up to MODEL_TIMEOUT to return. Exact malformed HTTP response
bodies are not retained. Credentials are not logged. Authorized users can inspect
invalid Python candidate diffs in Debugging history. File-by-file generation adds
requests while reducing individual response size. Protected test correction still
requires an explicit user-managed import workflow.

The current review passed 58 backend checks (including the Docker integration), two
frontend unit tests, the production build, Ruff and Bandit at medium severity.
All four Chromium scenarios passed against a separate test database: editing/export,
guest registration, mobile navigation, generated demo execution/tests, and interactive input.
The CI integration job also runs the new real-Docker regression.

## Reproduce verification

    Set-Location C:\Users\omkar\NeuroForge
    .\.venv\Scripts\python.exe -m pytest backend/tests
    $env:NF_REAL_RUNNER = "1"
    .\.venv\Scripts\python.exe -m pytest backend/tests/test_reliability.py
    .\.venv\Scripts\python.exe benchmarks/isolation.py
    Set-Location frontend
    npm.cmd test
    npm.cmd run build

Create an Even Odd Python project with qwen2.5-coder:3b. Ask for is_even(n), outputs
for 4 and 7, boundary tests and README. Require completed generation, True/False
output, actual tests and a usable exported ZIP before advancing to Prime, Calculator,
SQLite Expense Tracker and Flask Task Management. Inspect repair history. Failed
or interrupted workflows are not verified deliveries.

## Filename-label regression

A subsequent live-model screenshot exposed a distinct failure: the model placed
`main.py` on the first line of both the implementation and test source. That line
is syntactically valid Python, but evaluates an undefined name during execution
and pytest collection. Syntax parsing alone cannot catch this presentation error.

Generated Python now has leading filename labels and complete Markdown fence
wrappers removed before validation and persistence. Normalization only touches the
leading presentation area; code, docstrings and interior lines remain unchanged.
Existing protected tests cannot be modified by this normalization. Prompts explicitly
require raw source and test imports. Regression checks cover wrappers, preservation,
protected tests and unchanged repairs. The real Docker generation regression now
injects the exact erroneous header into both generated files.

Previously saved projects are not rewritten. Import a corrected ZIP as a new
project, or generate a new project after updating. This fix addresses presentation
wrappers; arbitrary model logic or import errors can still require bounded repair.

## Automated live-model acceptance

Run `scripts/verify-model.ps1 -All` on Windows with Ollama and Docker running.
The script reads the root .env, creates a temporary database, probes the real model,
and generates the five progressive projects. It never substitutes demo templates
or mocked replies. Independent acceptance tests are withheld from model context and
run in the Docker sandbox. Each project must pass before the next begins. Only
successful projects receive exported ZIPs. The JSON report includes stages, execution
output, acceptance results, duration and token usage. Outputs stay in gitignored
`verification/`; inspect them before sharing. No GitHub publishing occurs.

Four deterministic verifier tests check failure gating and ZIP delivery. These tests
are not evidence of live-model success. Live evaluation remains pending on the
Windows machine; the cloud runner has no local inference model available.

### Fresh verifier database fix

The verifier now seeds the agent registry after creating its temporary schema.
Without this startup step, the Requirements task violated the foreign key to
agents.role before any inference request. Failed transactions are rolled back
before report queries, preserving the original error. Fresh-database and failed-flush
regression tests pass with SQLite foreign-key enforcement enabled. Existing user
databases require no changes or deletion.

### Script contract and test discovery

The supplied live report showed a plain script turned into a FastAPI server and
pytest collecting zero tests. Script candidates now reject imports of common web
frameworks before persistence and enter candidate repair. New test modules must
contain statically discoverable test functions or test classes before acceptance.
These checks do not replace real pytest execution. Repair context retains both the
beginning and end of execution/test diagnostics. Failed verifier reports no longer
leave the active debugging stage marked running. Existing protected tests remain
unchanged; already-saved invalid test modules require explicit user correction/import.

### Dedicated test generation and failure evidence

Planned test files now generate after implementation files using the TestModule
schema and explicit acceptance criteria. Candidate test repairs receive the main
implementation source, which is not yet persisted during staged generation.
Verifier failures include the final rejected candidate and repair history/diffs.
These reports contain generated source; review them before sharing. Test protections
and discovery validation remain enabled. Live model effectiveness is still pending.

### Resume verification after a failed project

Run `.\scripts\verify-model.ps1 -StartAt prime -All` to start a new report at Prime
and continue through the remaining projects. Omit -All for Prime alone. Earlier
results stay in their own reports. The new run generates the selected project afresh.

When a new script test module has no discoverable tests, the repair agent can
supply individual assertions against functions in main.py. NeuroForge builds
the imports and pytest functions, then validates and runs them in Docker.
The model still supplies the expected behavior. Independent acceptance checks
remain separate. This recovery supports direct function calls. Complex fixtures
and exception tests may still require a complete test module.
