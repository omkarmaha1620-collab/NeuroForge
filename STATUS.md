# Development status

The first self-hosted prototype supports accounts, a recorded demo workspace, project generation, imports, a Monaco editor, live workflow events, isolated execution, testing, selected automatic repairs, code and security reports, search, history, rollback, export and opt-in GitHub operations.

## Interactive execution update

The Run preview supports a dedicated attendance form, Python standard input before and during execution, streamed output and full-screen mode. The preview does not host a persistent web server. Web templates still run in-process checks.

## Verified locally

- 58 backend tests passed, including the opt-in real-Docker generation regression. Ruff and Bandit at medium severity passed. Coverage was not remeasured in this review.
- The frontend production build, 2 unit tests and 4 Chromium scenarios passed.
- SQLite and PostgreSQL migrations passed. PostgreSQL also served a guest project.
- Docker isolation checks and all three [benchmark scenarios](docs/evaluation.md) passed.

## Generation reliability update

Configurable inference limits, staged file generation, bounded syntax repairs, truncation detection and repair progress are implemented. See [the reliability report](docs/reliability.md) for the findings, Windows setup and verification scope. The new Even Odd integration uses simulated model replies with genuine Docker execution and pytest; live Qwen generation is still unverified.

## Local-model acceptance command

`./scripts/verify-model.ps1 -All` runs the five progressive live-model projects in an isolated temporary database, with independent Docker acceptance checks and reports. Four additional deterministic verifier checks passed. Live Qwen results remain pending on the user machine. The filename-wrapper fix passed GitHub CI run 15.

## Remaining work

- Validate a live model and GitHub App with user-provided credentials. Provider and publishing tests used simulated responses.
- Verify Windows, ARM, and the optional multi-container worker deployment. A slow Docker startup can exceed the wall limit. Inspect stopped containers after abnormal termination.
- Expand beyond fixed Python, package, FastAPI and Flask templates. Custom authentication and student registration require additional code. Web execution currently uses in-process requests.
- Add learned embeddings or ChromaDB, deeper cross-file analysis and independent model comparisons. Current security rules are heuristic.
- Before public hosting, harden guest access, quotas, retention, worker supervision, sandbox monitoring and authentication. Use a dedicated trusted environment.
