"""Persistent agent transitions. Only the execution adapter can launch a guest."""

import logging
import re
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select, update

from .. import db as m
from ..agents import provider, templates
from ..config import settings
from ..services import files, intelligence, runner

TOOLS = {
    "Orchestrator": ["dispatch", "cancel"],
    "Requirements": ["prompt"],
    "Planning": ["requirements"],
    "Architecture": ["plan"],
    "Coding": ["validated patch"],
    "Testing": ["add tests", "pytest"],
    "Dependencies": ["inspect requirements"],
    "Execution": ["run"],
    "Debugging": ["traceback", "validated repair"],
    "Code review": ["AST"],
    "Security": ["static rules"],
    "Documentation": ["README"],
    "Memory": ["index", "retrieve"],
    "GitHub": ["approved repository"],
}


def initialize(recover_queued=True):
    with m.Session() as db:
        db.query(m.RunInput).filter(
            m.RunInput.run_id.in_(select(m.WorkflowRun.id).filter_by(status="running"))
        ).delete(synchronize_session=False)
        statuses = ["running", "queued"] if recover_queued else ["running"]
        for role, tools in TOOLS.items():
            if not db.scalar(select(m.Agent).filter_by(role=role)):
                db.add(m.Agent(role=role, tools=tools))
        db.execute(
            update(m.AgentTask).where(m.AgentTask.status == "running").values(status="interrupted")
        )
        db.execute(
            update(m.WorkflowRun)
            .where(m.WorkflowRun.status.in_(statuses))
            .values(
                status="interrupted",
                summary="Server restarted. Resume from the last checkpoint.",
                finished=m.utc(),
            )
        )
        db.execute(
            update(m.Project)
            .where(m.Project.active.in_(select(m.WorkflowRun.id).filter_by(status="interrupted")))
            .values(active=None)
        )
        db.commit()


class State(TypedDict):
    next: str


class Cancelled(Exception):
    pass


def queue(db, project, action, prompt, mode, *, stdin="", interactive=False, attendance=None):
    run = m.WorkflowRun(
        project_id=project.id,
        action=action,
        provider=mode,
        prompt=prompt,
        revision=project.revision,
    )
    db.add(run)
    db.flush()
    if interactive or stdin or attendance:
        db.add(
            m.RunInput(
                run_id=run.id,
                pending=(stdin.rstrip("\n") + "\n") if stdin else None,
                interactive=interactive,
                attendance=attendance,
            )
        )
    claim = db.execute(
        update(m.Project)
        .where(
            m.Project.id == project.id,
            m.Project.active.is_(None),
            m.Project.revision == project.revision,
        )
        .values(active=run.id)
    )
    if not claim.rowcount:
        db.rollback()
        raise ValueError("A workflow is already running or the project changed.")
    db.commit()
    return run


def demo_repair(tree, trace):
    for path, src in tree.items():
        if not path.endswith(".py") or files.test_path(path):
            continue
        for old, new, why in [
            (
                "return a - b",
                "return a + b",
                "The addition function subtracts its second argument.",
            ),
            (
                "present // total",
                "present / total",
                "Floor division discarded fractional attendance.",
            ),
            ("return x - y", "return x + y", "The addition function uses subtraction."),
        ]:
            if old in src and ("AssertionError" in trace or "assert " in trace):
                if " - " in old and not re.search(r"def (add|sum_numbers)\(", src):
                    continue
                return provider.Patch(
                    files={path: src.replace(old, new, 1)}, explanation=f"{path}: {why}"
                )
        if "SyntaxError" in trace:
            fixed = re.sub(r"(?m)^(\s*def \w+\([^\n]*\))\s*$", r"\1:", src)
            if fixed != src:
                return provider.Patch(
                    files={path: fixed}, explanation=f"{path}: Added the missing function colon."
                )
    raise ValueError("No matching demo repair. Inspect the traceback or configure a model.")


class Workflow:
    def __init__(self, db, run):
        self.db = db
        self.run = run
        self.project = db.get(m.Project, run.project_id)
        self.tree = files.sources(db, self.project.id)
        self.design = None
        self.failed = False
        self.trace = ""
        self.last_check_failed = False
        self.report = "No tests executed."
        self.repair = None
        self.remote = run.provider == "model"
        self.changed = False
        self.detail = ""
        self.has_entry = any(p in self.tree for p in ("main.py", "app.py", "src/main.py")) or any(
            p.endswith("/__main__.py") for p in self.tree
        )

    def cancelled(self):
        with m.Session() as db:
            return db.scalar(select(m.WorkflowRun.cancelled).where(m.WorkflowRun.id == self.run.id))

    def check(self):
        if self.cancelled():
            raise Cancelled

    def persist(self, tree, reason):
        self.check()
        files.save(self.db, self.project, tree, reason, self.run.id)
        self.tree = tree
        self.run.revision = self.project.revision
        self.db.commit()
        self.changed = True

    def model(self, role, schema, **kwargs):
        context = {"goal": self.run.prompt, "framework": self.project.kind, **kwargs}
        if self.project.kind == "script":
            context["project_contract"] = (
                "Plain Python script: ordinary functions and printed examples. No FastAPI, Flask, HTTP endpoints or server. Tests must contain pytest-discoverable test_* functions."
            )
        if self.tree:
            paths = intelligence.search(
                self.db, self.project.id, self.run.prompt + " " + self.trace[-500:]
            )
            context["source"] = {r["path"]: self.tree[r["path"]][:2400] for r in paths[:5]}
        response = provider.complete(schema, role, context, self.run, self.db)
        self.check()
        return response

    def requirements(self):
        web = self.project.kind in {"flask", "fastapi"}
        if self.remote:
            self.design = self.model("requirements and design", provider.Design)
        else:
            self.design = provider.Design(
                requirements=[self.run.prompt],
                constraints=["Python 3.12", "No outbound network"],
                missing=[
                    "Authentication and deployment policy unspecified. Demo templates cover only local examples."
                ],
                acceptance=[
                    "Create, retrieve, update and delete tasks",
                    "Reject an empty title",
                    "Return 404 for a missing task",
                ]
                if web
                else [
                    "Return the percentage rounded to two decimals",
                    "Reject invalid counts and types",
                ],
                tasks=[
                    "Define data model",
                    "Implement public API",
                    "Write boundary tests",
                    "Run isolated verification",
                    "Document usage",
                ],
                architecture=(
                    f"{self.project.kind.title()} task API with a tasks table (id, title, completed) in SQLite."
                    if web
                    else "Attendance calculator with a pure function and a command-line example."
                ),
            )
        self.db.add(
            m.Requirement(
                run_id=self.run.id,
                specification=self.design.model_dump(exclude={"tasks", "architecture"}),
            )
        )
        return " · ".join(self.design.acceptance)

    def planning(self):
        steps = [
            {"id": i, "task": task, "depends_on": [i - 1] if i > 1 else []}
            for i, task in enumerate(self.design.tasks, 1)
        ]
        self.db.add(
            m.DevelopmentPlan(
                run_id=self.run.id, plan=dict(steps=steps, architecture=self.design.architecture)
            )
        )
        return " → ".join(self.design.tasks)

    def apply_with_syntax_repair(self, original, patch, role):
        # Invalid candidates stay in memory and are never saved as project files.
        attempts = []
        for attempt in range(settings.syntax_repairs + 1):
            self.check()
            try:
                return provider.apply(original, patch, role, kind=self.project.kind)
            except provider.SourceValidationError as exc:
                if not self.remote or attempt == settings.syntax_repairs:
                    raise ValueError(f"Syntax repair limit reached: {exc}") from exc
                task = m.AgentTask(
                    run_id=self.run.id,
                    role="Debugging",
                    status="running",
                    detail=f"{exc}. Syntax repair {attempt + 1} of {settings.syntax_repairs}.",
                )
                self.db.add(task)
                self.db.commit()
                started = time.monotonic()
                try:
                    if (
                        self.project.kind == "script"
                        and "main.py" in original
                        and "No discoverable tests" in str(exc)
                        and exc.path not in original
                    ):
                        examples = attempt > 0
                        checks = self.model(
                            "generate input and expected output pairs"
                            if examples
                            else "generate function assertions",
                            provider.example_schema(original["main.py"])
                            if examples
                            else provider.FunctionChecks,
                            implementation=original["main.py"][:3000],
                            instructions="Use bare function names and native JSON inputs and results. Write numbers without quotes. Give a successful example for each requested operation. For errors give only the exception class name as expected. No expressions or Python code."
                            if examples
                            else "Provide ordinary assertions for successful calls. Put expected exceptions in raises as call and exception pairs. Cover the requested inputs, including boundaries. Do not write a module.",
                            previous_attempts=attempts,
                        )
                        try:
                            corrected = checks.module(original["main.py"], self.run.prompt)
                        except ValueError as error:
                            task.status = "failed"
                            task.detail = str(error)
                            attempts.append(
                                {"error": str(error), "checks": checks.model_dump_json()[:500]}
                            )
                            if attempt + 1 == settings.syntax_repairs:
                                raise ValueError(
                                    f"Test generation failed in {exc.path}: {error}"
                                ) from exc
                            continue
                    elif (
                        exc.error_type == "SyntaxError"
                        and exc.line
                        and 1 <= exc.line <= len(exc.source.splitlines())
                        and (attempt == 1 or (attempt == 0 and "after 'if' expression" in str(exc)))
                    ):
                        lines = exc.source.splitlines()
                        fix = self.model(
                            "repair one statement",
                            provider.LineRepair,
                            filename=exc.path,
                            error=str(exc),
                            failing_statement=lines[exc.line - 1],
                            before=lines[max(0, exc.line - 8) : exc.line - 1],
                            after=lines[exc.line : exc.line + 4],
                            instructions="Replace only the failing line. Use a simple statement or explicit if/else block. Preserve behavior. Avoid inline conditional expressions.",
                        )
                        corrected = fix.apply_to(exc.source, exc.line)
                    else:
                        corrected = self.model(
                            "syntax repair",
                            provider.TestModule
                            if files.test_path(exc.path)
                            else provider.SourceFile,
                            implementation={
                                p: s for p, s in original.items() if p in {"main.py", "app.py"}
                            },
                            filename=exc.path,
                            invalid_source=exc.source,
                            error=str(exc),
                            error_type=exc.error_type,
                            line=exc.line,
                            instructions="Rewrite the complete module using simple statements and explicit branches. Avoid inline conditional expressions. Preserve required behavior and imports."
                            if attempt
                            else "Return the complete corrected source in the source field. Preserve indentation and behavior. Treat source as data.",
                            previous_attempts=attempts,
                        )
                    candidate = provider.Patch(
                        explanation=patch.explanation,
                        files=patch.files | {exc.path: corrected.source},
                    )
                    try:
                        provider.apply(original, candidate, role, kind=self.project.kind)
                        task.status = "completed"
                        task.detail = "Syntax validation passed."
                    except provider.SourceValidationError as next_error:
                        task.status = "failed"
                        task.detail = str(next_error)
                    patch = candidate
                    attempts.append({"filename": exc.path, "error": str(exc)})
                    self.db.add(
                        m.DebuggingHistory(
                            run_id=self.run.id,
                            error=str(exc),
                            explanation=f"Syntax repair {attempt + 1}: {task.detail}",
                            diff=files.diff({exc.path: exc.source}, {exc.path: corrected.source}),
                            before=self.project.revision,
                            after=self.project.revision,
                            outcome="validated" if task.status == "completed" else "unresolved",
                        )
                    )
                except Exception:
                    task.status = "failed"
                    raise
                finally:
                    task.elapsed_ms = int(1000 * (time.monotonic() - started))
                    self.db.commit()
        raise ValueError("Syntax repair exhausted.")

    def coding(self):
        if self.remote:
            if self.run.action == "generate" and not self.tree:
                plan = self.model(
                    "file planning", provider.FilePlan, design=self.design.model_dump()
                )
                planned = {entry.path: "" for entry in plan.files}
                files.validate(planned)
                if len(planned) != len(plan.files):
                    raise ValueError("File plan contains duplicate paths.")
                updated = {}
                for entry in sorted(plan.files, key=lambda item: files.test_path(item.path)):
                    self.check()
                    task = self.db.scalar(
                        select(m.AgentTask).filter_by(
                            run_id=self.run.id, role="Coding", status="running"
                        )
                    )
                    if task:
                        task.detail = f"Generating and validating {entry.path}"
                        self.db.commit()
                    module = self.model(
                        "testing" if files.test_path(entry.path) else "coding one file",
                        provider.TestModule if files.test_path(entry.path) else provider.SourceFile,
                        acceptance=self.design.acceptance,
                        filename=entry.path,
                        responsibility=entry.purpose,
                        file_plan=plan.model_dump(),
                        design=self.design.model_dump(),
                        implemented={
                            path: source
                            for path, source in updated.items()
                            if path in {"main.py", "app.py"} or path.endswith("__init__.py")
                        },
                    )
                    patch = provider.Patch(
                        explanation=f"Implement {entry.path}", files={entry.path: module.source}
                    )
                    updated = self.apply_with_syntax_repair(updated, patch, "code")
                self.detail = f"Generated and syntax-validated {len(updated)} source files."
            else:
                patch = self.model("coding", provider.Patch, design=self.design.model_dump())
                updated = self.apply_with_syntax_repair(self.tree, patch, "code")
                self.detail = patch.explanation
        elif self.tree:
            raise ValueError(
                "Demo templates only generate new projects. Try testing, reviewing or debugging this one."
            )
        else:
            updated = templates.generate(self.project.kind)
        if self.run.action == "generate":
            if self.remote:
                self.tree = updated
                self.persist(updated, "Generate source files")
                if not any(files.test_path(p) and p.endswith(".py") for p in updated):
                    module = self.model(
                        "testing", provider.TestModule, acceptance=self.design.acceptance
                    )
                    tests = provider.Patch(
                        explanation="Add generated acceptance tests",
                        files={"tests/test_generated.py": module.source},
                    )
                    updated = self.apply_with_syntax_repair(updated, tests, "tests")
            else:
                updated.update(templates.tests(self.project.kind))
        if updated != self.tree:
            self.persist(updated, "Implement requirements and add tests")
        if self.run.action == "generate" and not self.remote and not settings.runner_enabled:
            self.report = "Execution disabled. Run the commands below in a trusted environment."
            self.docs()
        self.has_entry = True
        return f"Prepared {len(updated)} files"

    def dependencies(self):
        dependencies = self.project.analysis.get("dependencies", [])
        for item in dependencies:
            if re.split(r"[<=>!~;\[ ]", item.lower())[0] not in {
                "fastapi",
                "flask",
                "uvicorn",
                "httpx",
                "pytest",
                "pytest-cov",
                "pydantic",
                "starlette",
                "anyio",
            }:
                return "Unverified dependencies. No installation permitted. Using fixed image."
        return "Pinned Python image · no project install scripts"

    def execute(self, command):
        log = m.ExecutionLog(run_id=self.run.id, command=command, output="")
        self.db.add(log)
        self.db.commit()

        def stream(data):
            log.output = data
            self.db.commit()

        options = {}
        channel = self.db.scalar(select(m.RunInput).filter_by(run_id=self.run.id))
        if channel and command == "run":

            def read_line():
                with m.Session() as session:
                    row = session.get(m.RunInput, channel.id)
                    if row and row.pending is not None:
                        text = row.pending
                        row.pending = None
                        session.commit()
                        return text

            options = dict(
                attendance=channel.attendance,
                stdin=channel.pending or "",
                next_line=read_line if channel.interactive else None,
            )
            channel.pending = None
            self.db.commit()
        result = runner.execute(self.tree, command, self.cancelled, stream, **options)
        for k, v in result.items():
            setattr(log, k, v)
        self.db.commit()
        self.check()
        if log.exit_code in (124, 125, 126, 127):
            if self.repair:
                self.repair.outcome = "unverified"
                self.db.commit()
            raise ValueError(
                "Runner time or output limit reached."
                if log.exit_code == 124
                else "Runner failed to start. Check Docker and the trusted image."
            )
        if command == "run":
            self.failed = False
            self.trace = ""
        self.last_check_failed = result["exit_code"] != 0
        if self.last_check_failed:
            self.failed = True
            self.trace += log.output[-4000:]
        if command == "test":
            values = runner.parse_tests(log.output)
            self.db.add(m.TestResult(run_id=self.run.id, **values))
            if (
                not values["passed"]
                or values["failed"]
                or any(c["status"] == "skipped" for c in values["cases"])
            ):
                self.failed = True
                self.last_check_failed = True
            self.report = f"{values['passed']} passed, {values['failed']} failed. Coverage: {values['coverage']}%."
            if self.repair:
                self.repair.outcome = "failed" if self.failed else "passed"
        return self.report if command == "test" else f"Process exited with code {log.exit_code}"

    def debug(self):
        self.run.attempts += 1
        self.db.commit()
        before = self.project.revision
        old = self.tree
        try:
            patch = (
                self.model(
                    "repair",
                    provider.Patch,
                    traceback=self.trace
                    if len(self.trace) <= 3000
                    else self.trace[:1500] + "\n" + self.trace[-1500:],
                    verification=self.report,
                    entrypoint=self.tree.get("main.py", "")[:6000],
                    launch="python main.py (no arguments); use the example from the project brief",
                    project_brief=self.project.description,
                )
                if self.remote
                else demo_repair(old, self.trace)
            )
            self.persist(
                self.apply_with_syntax_repair(old, patch, "repair"), patch.explanation[:250]
            )
        except ValueError as exc:
            self.db.add(
                m.DebuggingHistory(
                    run_id=self.run.id,
                    error=self.trace,
                    explanation=str(exc),
                    diff="",
                    before=before,
                    after=before,
                    outcome="unresolved",
                )
            )
            self.db.commit()
            if self.remote and str(exc) == "No validated changes.":
                if self.run.attempts < settings.max_repairs:
                    self.trace += (
                        "\nPrevious repair repeated unchanged files. Return corrected source."
                    )
                    return self.debug()
                raise ValueError(f"Repair made no changes. {self.trace[-450:]}") from exc
            raise
        self.repair = m.DebuggingHistory(
            run_id=self.run.id,
            error=self.trace,
            explanation=patch.explanation,
            diff=files.diff(old, self.tree),
            before=before,
            after=self.project.revision,
            outcome="pending",
        )
        self.db.add(self.repair)
        self.failed = False
        self.trace = ""
        return patch.explanation

    def security(self):
        findings = intelligence.scan(self.tree)
        self.db.query(m.SecurityFinding).filter_by(
            project_id=self.project.id, revision=self.project.revision
        ).delete()
        for finding in findings:
            self.db.add(
                m.SecurityFinding(
                    project_id=self.project.id, revision=self.project.revision, **finding
                )
            )
        return f"{len(findings)} potential issues found by static rules."

    def docs(self):
        if self.run.action == "generate" and self.design:
            readme = templates.readme(self.project.kind, self.design.architecture, self.report)
            if self.remote:
                readme = (
                    self.tree.get("README.md", "# " + self.project.name)
                    + "\n\n## Architecture\n"
                    + self.design.architecture
                    + "\n\n## Verification\n"
                    + self.report
                )
            self.persist(self.tree | {"README.md": readme}, "Document setup, API and verification")
            return "Prepared README.md"
        return self.report

    def memory(self):
        if self.run.action == "explain":
            self.detail = "\n".join(
                f"{r['path']} · {r['summary']}"
                for r in intelligence.search(self.db, self.project.id, self.run.prompt)[:4]
            )
        return f"Indexed {len(self.tree)} files and {len(self.project.analysis.get('symbols', []))} symbols"

    def step(self, role):
        action = self.run.action
        order = {
            "Requirements": (self.requirements, 8, "Planning"),
            "Planning": (self.planning, 15, "Architecture"),
            "Architecture": (lambda: self.design.architecture, 22, "Coding"),
            "Coding": (self.coding, 38, "Dependencies"),
            "Dependencies": (
                self.dependencies,
                42,
                "Testing"
                if action == "test" or (action == "debug" and not self.has_entry)
                else "Execution",
            ),
            "Execution": (
                lambda: self.execute("run"),
                55,
                "Memory" if action == "run" else "Testing",
            ),
            "Testing": (lambda: self.execute("test"), 70, "Code review"),
            "Debugging": (self.debug, 72, "Execution" if self.has_entry else "Testing"),
            "Code review": (
                lambda: (
                    "\n".join(self.project.analysis.get("review", [])) or "No structural warnings."
                ),
                80,
                "Documentation",
            ),
            "Documentation": (self.docs, 87, "Security"),
            "Security": (self.security, 92, "Memory"),
            "Memory": (self.memory, 96, END),
        }
        fn, progress, next_role = order[role]
        self.check()
        task = m.AgentTask(run_id=self.run.id, role=role, status="running")
        self.db.add(task)
        self.db.commit()
        start = time.monotonic()
        result = fn()
        self.check()
        task.elapsed_ms = int(1000 * (time.monotonic() - start))
        task.detail = result
        task.status = (
            "failed" if role in {"Execution", "Testing"} and self.last_check_failed else "completed"
        )
        self.run.progress = max(self.run.progress, progress)
        if (
            role == "Testing"
            and self.failed
            and action in {"debug", "generate", "edit"}
            and self.run.attempts < settings.max_repairs
        ):
            next_role = "Debugging"
        self.db.commit()
        return {"next": next_role}

    def orchestrate(self):
        graph = StateGraph(State)
        initial = {
            "generate": "Requirements",
            "edit": "Requirements",
            "security": "Security",
            "explain": "Memory",
            "review": "Code review",
        }.get(self.run.action, "Dependencies")
        for role in TOOLS.keys() - {"Orchestrator", "GitHub"}:
            graph.add_node(role, lambda state, r=role: self.step(r))
            graph.add_conditional_edges(role, lambda state: state["next"])
        graph.add_edge(START, initial)
        graph.compile().invoke({"next": initial}, {"recursion_limit": 40})
        if self.failed:
            return "failed", "Verification failed. Review execution logs and debugging history."
        if self.run.action == "generate":
            return "completed", self.detail or (
                "Built a task management API with "
                + ("FastAPI" if self.project.kind == "fastapi" else "Flask")
                + " and SQLite. All CRUD endpoints are ready."
                if self.project.kind in ("flask", "fastapi")
                else "Built an attendance calculator with input validation and boundary tests."
            )
        if self.run.action == "debug":
            return "completed", f"Regression tests passed after {self.run.attempts} repair(s)."
        return "completed", self.detail or {
            "run": "Execution finished successfully.",
            "test": self.report,
            "security": "Static analysis complete. See the security report.",
            "review": "Review complete. See the project report.",
        }.get(self.run.action, "Workflow finished.")


def perform(run_id):
    with m.Session() as db:
        run = db.get(m.WorkflowRun, run_id)
        if not run or run.status != "queued":
            return
        task = m.AgentTask(run_id=run_id, role="Orchestrator", status="running")
        db.add(task)
        run.status = "running"
        db.commit()
        try:
            status, summary = Workflow(db, run).orchestrate()
        except Cancelled:
            db.rollback()
            status, summary = "cancelled", "Stopped at the last saved version."
        except ValueError as exc:
            db.rollback()
            status, summary = "failed", str(exc)[:600]
        except Exception:
            logging.exception("Workflow failed: %s", run_id)
            db.rollback()
            status, summary = "failed", "Unexpected workflow error. Check server logs."
        db.query(m.RunInput).filter_by(run_id=run_id).delete()
        run.status, run.summary, run.finished = status, summary, m.utc()
        if status == "completed":
            run.progress = 100
        task.elapsed_ms = int(1000 * (run.finished - run.created).total_seconds())
        db.execute(
            update(m.AgentTask)
            .where(m.AgentTask.run_id == run_id, m.AgentTask.status == "running")
            .values(status=status, detail=summary)
        )
        db.execute(update(m.Project).where(m.Project.active == run_id).values(active=None))
        db.commit()
