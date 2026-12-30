# Architecture and trust boundaries

The React client serves a single workspace with hash navigation. Monaco loads locally. FastAPI serves the compiled client, cookie-authenticated REST API and server-sent events. SQLAlchemy stores state in SQLite or PostgreSQL. Alembic creates the schema including foreign keys, uniqueness constraints and indexes.

## Ownership and state

Argon2 hashes passwords. Random session tokens live in HttpOnly SameSite cookies. The database stores token digests and expiration. Every project operation checks the owner. A conditional database update claims one workflow per project. Revision checks reject stale edits. A save replaces current files transactionally, snapshots the full tree, protects test sources and rebuilds the project index.

The local API dispatches work after sending the response. The optional single Compose worker polls queued jobs in PostgreSQL. Restart recovery marks abandoned runs interrupted. Resume starts a fresh workflow at the last saved source version. It cannot restore in-memory Python processes.

## Workflow

LangGraph routes work through requirement analysis, planning, architecture, coding, dependency inspection, execution, testing, review, documentation, security and memory. Coding adds tests during generation. Failed verification can route through debugging and back to execution within MAX_REPAIRS. Each task records its status and timing. Debugging history links source revisions, errors, patch explanations, diffs and regression results. GitHub operations require their own explicit request.

The roles share a trusted coordinator. Only selected steps call the model. The provider accepts validated structured designs and file maps. It cannot invoke a shell or publish changes. Repository content is untrusted. The AST index extracts Python classes, functions, calls and complexity. Local retrieval ranks sparse normalized term vectors with a small synonym dictionary. Model requests include selected source excerpts. No external vector service is required.

## Execution

The host sends JSON through stdin to a pinned local image tag with pulling disabled. The image clears the environment, runs under UID 65532, drops capabilities, disables networking, uses a read-only root and gives each job a 48 MiB scratch filesystem. It never mounts user files, credentials or a daemon socket. Linux resource limits cap address space at 512 MiB, CPU at 12 seconds, processes at 32, open files at 128 and individual files at 4 MiB. A seccomp filter blocks new processes and internet sockets. Docker adds cgroup limits where available. The host caps captured output and wall time.

Only the run and test commands are available. Dependencies come from the reviewed runner image. Project installation scripts never run automatically. Test results are evidence for debugging, not attestations against malicious code. An adversarial project could mislead its own test process. Keep independent acceptance tests and review patches before publishing.
