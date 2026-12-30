# Deterministic evaluation

Run **python benchmarks/verify.py** with dependencies installed and the trusted image built. The harness uses an isolated SQLite database, calls the API, exports each project, reopens the ZIP and runs separate acceptance tests inside Docker. It rewrites the sample recording and [measurements](../benchmarks/results.json). Run **python benchmarks/isolation.py** to verify sandbox restrictions.

| Task | First attempt | Final tests | Coverage | Repairs | Workflow seconds |
| --- | --- | --- | --- | --- | --- |
| Attendance | Passed | 8 passed | 95% | 0 | 20.00 |
| Faulty addition | Failed | 1 passed | 86% | 1 | 41.88 |
| FastAPI CRUD | Passed | 8 passed | 95% | 0 | 21.49 |

All three exported projects passed the independent checks. First-attempt success was 2/3 and final completion was 3/3. The one injected fault was repaired. Mean attempts were 0.33 repairs per task. Coverage includes test files. Workflow times include container startup and exclude independent evaluation. No model tokens were consumed.

A single-pass template baseline passed 2/3 tasks. It lacked the repair loop. These three fixed examples cannot establish general AI performance or compare single-agent and multi-agent LLMs. Such a comparison requires a configured model, repeated runs and additional unseen tasks.
