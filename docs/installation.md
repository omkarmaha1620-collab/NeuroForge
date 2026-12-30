# Installation and deployment

## Local installation

Use CPython 3.12, its venv module, Node.js 24 with npm, and optionally Docker with Linux containers. The versioned requirements and npm lockfiles pin dependencies. The Linux script expects python3 to be 3.12. The PowerShell script uses the Windows Python launcher. Use a clean directory or preserve your existing .env file.

The start scripts perform the following steps. These manual commands work on Linux and WSL2 from the repository root.

~~~sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
docker build -t neuroforge-runner:local runner
export RUNNER_ENABLED=true
cd frontend
npm ci
npm run build
cd ../backend
alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 3000 --no-access-log
~~~

The corresponding Windows commands use PowerShell and Docker Desktop in Linux container mode.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
docker build -t neuroforge-runner:local runner
$env:RUNNER_ENABLED = 'true'
Set-Location frontend
npm.cmd ci
npm.cmd run build
Set-Location ../backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 3000 --no-access-log
~~~

For Windows on ARM use WSL2 with an ARM64 Linux distribution, a supported Docker Desktop build with WSL integration, and native Linux ARM64 builds of Python and Node. Keep the checkout in the Linux filesystem. Use the Linux commands. Where Docker is unavailable, skip the Docker build and leave RUNNER_ENABLED false. Do not replace the sandbox with direct host execution. Windows and ARM have not been tested here.

For live UI development start FastAPI on 8100 from backend, then run **npm run dev** from frontend. Vite proxies /api to that port. For the single-server build start FastAPI after building frontend/dist. Run one API process. Use an isolated database for tests. Back up project data before applying migrations.

## Configuration

Copy .env.example to .env in the repository root. Environment variables override the file. Restart after changing configuration. SQLite paths are relative to the backend working directory.

| Variable | Purpose |
| --- | --- |
| DATABASE_URL | Use sqlite:///./neuroforge.db locally or postgresql+psycopg://user:password@host/database |
| COOKIE_SECURE | Set true behind HTTPS. Local HTTP needs false |
| RUNNER_ENABLED | Enables the trusted image only when Docker is available |
| RUNNER_IMAGE | Local image name. The runner never pulls an image at job time |
| RUN_TIMEOUT | Wall time per container including start, 3 to 90 seconds |
| MAX_REPAIRS | 0 to 5 attempts per workflow |
| TOKEN_LIMIT | Cumulative model token budget. The request guard conservatively reserves input space |
| EXTERNAL_WORKER | Enable only with one separate worker and a shared database |
| OPERATOR_ID | Registered account ID permitted to use the server model and optional operator GitHub token |

### Connect a model

1. Register, open Settings and copy the account ID to OPERATOR_ID. Confirm account ownership before granting this access.
2. Set MODEL_BASE_URL to a trusted HTTPS OpenAI-compatible base URL ending in /v1, MODEL_NAME to a model supporting JSON object responses, and MODEL_KEY to its secret. The client sends POST requests to /chat/completions. A trusted local server can use a loopback URL with ALLOW_LOCAL_MODEL=true and no key.
3. Restart, open Settings and click **Test model connection**. This sends a short JSON probe without project data. A successful check confirms the endpoint accepts the configured key and JSON response format.
4. Select the model under Generation mode, create a new project and enter your requirements. Click **Generate project**. Each model-backed workflow requires confirmation. Files, errors and prompts sent to the model can contain sensitive information. Do not approve sharing confidential code without authorization. No model key is exposed to the browser or runner.
5. When usage is missing the adapter charges the reserved budget conservatively. A 429 response gets one delayed retry. Invalid patches and exhausted budgets fail visibly.

### Connect GitHub

Use a GitHub App installed only on selected repositories. For import grant Metadata and Contents read. For draft PRs grant Contents and Pull requests write. Set GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET and GITHUB_CALLBACK, for example https://your-host.example/api/github/callback. Register the exact callback in the App. The user must install and authorize the App first. Sign into NeuroForge, open GitHub and approve the authorization page. The OAuth state expires after ten minutes. User access tokens are kept in process memory for up to eight hours, cleared on restart or disconnect. Revocation at GitHub is separate. Disable access logging of OAuth callback parameters in the reverse proxy.

For one trusted operator, the local server also accepts GITHUB_TOKEN and a comma-separated GITHUB_REPOSITORIES list of exact owner/repository names. Set OPERATOR_ID explicitly. Use a short-lived fine-grained token with minimum permissions. The default Compose web environment only forwards GitHub App configuration.

## Compose

Set POSTGRES_PASSWORD in .env to a long random URL-safe value. The web service runs migrations and binds only to 127.0.0.1 on port 3000. The default stack has no Docker socket and leaves generated-code execution off.

~~~sh
docker compose up --build
~~~

To enable execution on a dedicated trusted Linux machine, first build the runner. Use a dedicated rootless daemon where possible. The optional worker is trusted infrastructure. Socket access grants broad control over its Docker daemon. Generated programs and the web service never receive that mount.

~~~sh
docker build -t neuroforge-runner:local runner
export DOCKER_SOCKET=/var/run/docker.sock
export DOCKER_GID=$(stat -Lc %g "$DOCKER_SOCKET")
docker compose -f docker-compose.yml -f compose.worker.yml up --build
~~~

Adjust DOCKER_SOCKET for the selected daemon and verify group access for the worker UID. Run a single worker. A worker restart marks in-flight jobs interrupted and keeps queued work. Use the same settings on both processes. The API health check reports external mode without certifying worker liveness.

Before shared deployment add TLS, request size and rate limits, email verification, user and project quotas, backup and retention policy, centralized job ownership and worker monitoring. Restrict guest access at the network boundary. Never expose this development configuration directly to the public internet.
