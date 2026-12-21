import asyncio
import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update

from . import db as m
from .auth import authenticated, profile, throttle
from .config import settings
from .integrations.github import GitHub, Repository
from .services import files, intelligence
from .workflows.engine import perform, queue

router = APIRouter(prefix="/api/projects", tags=["Projects"])
SAMPLE = Path(__file__).with_name("sample.json")


class New(BaseModel):
    name: str = Field(min_length=1, max_length=70, pattern=r"\S")
    description: str = Field(default="", max_length=4000)
    kind: Literal["script", "package", "fastapi", "flask"] = "script"


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    interactive: bool = False
    stdin: str = Field(default="", max_length=4096, pattern=r"^[^\x00]*$")
    attendance: tuple[int, int] | None = None
    action: Literal["generate", "run", "test", "debug", "security", "review", "explain", "edit"]
    provider: Literal["demo", "model"] = "demo"
    prompt: str = Field(default="", max_length=4000)
    approved: bool = False
    revision: int = Field(ge=0)


class FileChange(BaseModel):
    path: str
    content: str = Field(max_length=200000)
    revision: int
    approved: bool = False


class Approval(BaseModel):
    approved: bool
    revision: int


class Publish(Repository):
    revision: int


def owned(pid: str, user=Depends(authenticated), db=Depends(m.db_session)):
    project = db.get(m.Project, pid)
    if not project or project.owner != user.id:
        raise HTTPException(404, "Project not found.")
    return project


def check(p, revision, approved=True):
    if not approved:
        raise HTTPException(403, "This change requires approval.")
    if p.active or p.revision != revision:
        raise HTTPException(409, "Project is busy or has changed. Reload and try again.")


def compact(p):
    return {
        k: getattr(p, k)
        for k in ("id", "name", "kind", "description", "revision", "active", "updated")
    }


def run_detail(db, run):
    def items(model):
        return list(db.scalars(select(model).filter_by(run_id=run.id).order_by(model.created)))

    return dict(
        id=run.id,
        action=run.action,
        provider=run.provider,
        created=run.created,
        finished=run.finished,
        prompt=run.prompt,
        summary=run.summary,
        status=run.status,
        progress=run.progress,
        revision=run.revision,
        attempts=run.attempts,
        tokens=run.tokens,
        logs=items(m.ExecutionLog),
        tasks=items(m.AgentTask),
        tests=items(m.TestResult),
        repairs=items(m.DebuggingHistory),
        plans=items(m.DevelopmentPlan),
        requirements=items(m.Requirement),
    )


def create(db, user, data):
    if db.query(m.Project).filter_by(owner=user.id).count() >= (12 if user.guest else 100):
        raise ValueError("Project quota reached.")
    p = m.Project(
        owner=user.id, name=data.name.strip(), kind=data.kind, description=data.description
    )
    db.add(p)
    db.flush()
    return p


@router.get("")
def projects(user=Depends(authenticated), db=Depends(m.db_session)):
    return [
        compact(p)
        for p in db.scalars(
            select(m.Project).filter_by(owner=user.id).order_by(m.Project.updated.desc())
        )
    ]


@router.post("", status_code=201)
def new(data: New, user=Depends(authenticated), db=Depends(m.db_session)):
    p = create(db, user, data)
    db.commit()
    return compact(p)


@router.post("/sample", status_code=201)
def sample(user=Depends(authenticated), db=Depends(m.db_session)):
    """Copy a recorded, exported demo. This endpoint never executes code."""
    if not SAMPLE.exists():
        raise HTTPException(503, "Starter project unavailable. Create a project instead.")
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    run = data["run"]
    p = create(db, user, New(name="TaskFlow API", description=run["prompt"], kind="fastapi"))
    files.save(db, p, data["files"], "Load verified TaskFlow demo")
    stored = m.WorkflowRun(
        project_id=p.id,
        revision=1,
        provider="demo",
        action="sample",
        status=run["status"],
        progress=run["progress"],
        summary=run["summary"],
        prompt=run["prompt"],
        finished=m.utc(),
    )
    db.add(stored)
    db.flush()
    for key, model in [
        ("tasks", m.AgentTask),
        ("logs", m.ExecutionLog),
        ("tests", m.TestResult),
        ("plans", m.DevelopmentPlan),
        ("requirements", m.Requirement),
    ]:
        for row in run[key]:
            db.add(
                model(
                    run_id=stored.id,
                    **{k: v for k, v in row.items() if k not in {"id", "created", "run_id"}},
                )
            )
    db.commit()
    return compact(p)


def imported(db, user, name, data, connection=None):
    tree, skipped = data
    p = create(db, user, New(name=name[:70], description="Imported source code"))
    p.kind = "import"
    files.save(db, p, tree, "Import original sources")
    if connection:
        repo, branch, sha = connection
        db.add(m.GitHubConnection(project_id=p.id, repository=repo, branch=branch, base_sha=sha))
    db.commit()
    return compact(p) | {"skipped": skipped}


@router.post("/import")
def upload(file: UploadFile, user=Depends(authenticated), db=Depends(m.db_session)):
    raw = file.file.read(4_000_001)
    if len(raw) > 4_000_000:
        raise HTTPException(413, "ZIP exceeds 4 MB.")
    return imported(
        db, user, (file.filename or "Import").removesuffix(".zip") or "Import", files.unpack(raw)
    )


@router.post("/github")
def github_import(data: Repository, user=Depends(authenticated), db=Depends(m.db_session)):
    branch, sha, archive = GitHub(user, data).download()
    return imported(
        db, user, data.repository.split("/")[-1], archive, (data.repository, branch, sha)
    )


@router.get("/{pid}")
def detail(p=Depends(owned), db=Depends(m.db_session)):
    runs = list(
        db.scalars(
            select(m.WorkflowRun)
            .filter_by(project_id=p.id)
            .order_by(m.WorkflowRun.created.desc())
            .limit(12)
        )
    )
    return compact(p) | dict(
        files=files.sources(db, p.id),
        analysis=p.analysis,
        runs=[run_detail(db, r) for r in runs],
        versions=[
            dict(v._mapping)
            for v in db.execute(
                select(m.ProjectVersion.number, m.ProjectVersion.message, m.ProjectVersion.created)
                .filter_by(project_id=p.id)
                .order_by(m.ProjectVersion.number.desc())
            )
        ],
        findings=list(
            db.scalars(select(m.SecurityFinding).filter_by(project_id=p.id, revision=p.revision))
        ),
        github=db.scalar(
            select(m.GitHubConnection)
            .filter_by(project_id=p.id)
            .order_by(m.GitHubConnection.created.desc())
        ),
    )


@router.delete("/{pid}")
def delete(data: Approval, p=Depends(owned), db=Depends(m.db_session)):
    check(p, data.revision, data.approved)
    db.delete(p)
    db.commit()
    return {"deleted": True}


@router.put("/{pid}/files")
def change(data: FileChange, p=Depends(owned), db=Depends(m.db_session)):
    tree = files.sources(db, p.id)
    check(p, data.revision, data.path not in tree or data.approved)
    files.save(db, p, tree | {data.path: data.content}, "Save " + data.path)
    db.commit()
    return compact(p)


@router.get("/{pid}/search")
def search(q: str = "", p=Depends(owned), db=Depends(m.db_session)):
    return intelligence.search(db, p.id, q[:500])


@router.get("/{pid}/versions/{number}")
def version(number: int, p=Depends(owned), db=Depends(m.db_session)):
    old = db.scalar(select(m.ProjectVersion).filter_by(project_id=p.id, number=number))
    if not old:
        raise HTTPException(404, "No such version.")
    return {"files": old.files, "diff": files.diff(old.files, files.sources(db, p.id))}


@router.post("/{pid}/versions/{number}/rollback")
def rollback(number: int, data: Approval, p=Depends(owned), db=Depends(m.db_session)):
    check(p, data.revision, data.approved)
    tree = version(number, p, db)["files"]
    protected = {
        f.path: f.content for f in db.scalars(select(m.TestCase).filter_by(project_id=p.id))
    }
    files.save(db, p, tree | protected, f"Restore v{number}, retaining protected tests")
    db.commit()
    return compact(p)


@router.get("/{pid}/export")
def export(p=Depends(owned), db=Depends(m.db_session)):
    return Response(
        files.archive(files.sources(db, p.id)),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="neuroforge.zip"'},
    )


@router.post("/{pid}/publish")
def publish(data: Publish, p=Depends(owned), user=Depends(authenticated), db=Depends(m.db_session)):
    check(p, data.revision, data.approved)
    previous = db.scalar(
        select(m.GitHubConnection).filter_by(project_id=p.id, repository=data.repository)
    )
    branch, sha, url = GitHub(user, data).publish(
        files.sources(db, p.id), previous.base_sha if previous else None
    )
    db.add(
        m.GitHubConnection(
            project_id=p.id, repository=data.repository, branch=branch, base_sha=sha, pull_url=url
        )
    )
    db.commit()
    return {"url": url}


@router.post("/{pid}/workflows", status_code=202)
def start(
    data: Operation,
    background: BackgroundTasks,
    p=Depends(owned),
    user=Depends(authenticated),
    db=Depends(m.db_session),
):
    check(p, data.revision)
    if data.provider == "model" and not profile(user)["model"]:
        raise HTTPException(403, "Model access requires a configured operator account.")
    if (data.provider == "model" or data.action in {"debug", "edit"}) and not data.approved:
        raise HTTPException(403, "Approve source sharing or file changes first.")
    if data.action == "generate" and (p.revision or p.kind == "import"):
        raise ValueError("Use a new empty project to generate.")
    if data.action != "generate" and not p.revision:
        raise ValueError("Generate or add files first.")
    if data.action != "run" and (data.interactive or data.stdin or data.attendance):
        raise ValueError("Only Run accepts input.")
    if data.attendance:
        present, total = data.attendance
        if not 0 <= present <= total <= 1000000 or total == 0 or data.interactive or data.stdin:
            raise ValueError("Enter valid attendance counts between 0 and 1,000,000.")
    throttle(user.id, 20)
    run = queue(
        db,
        p,
        data.action,
        data.prompt or (p.description if data.action == "generate" else data.action.title()),
        data.provider,
        stdin=data.stdin,
        interactive=data.interactive,
        attendance=data.attendance,
    )
    if not settings.external_worker:
        background.add_task(perform, run.id)
    return {"id": run.id}


@router.get("/{pid}/runs/{rid}")
def status(rid: str, p=Depends(owned), db=Depends(m.db_session)):
    run = db.get(m.WorkflowRun, rid)
    if not run or run.project_id != p.id:
        raise HTTPException(404, "Workflow not found.")
    return run_detail(db, run)


@router.post("/{pid}/cancel")
def cancel(p=Depends(owned), db=Depends(m.db_session)):
    if not p.active:
        raise HTTPException(409, "No active workflow.")
    db.get(m.WorkflowRun, p.active).cancelled = True
    db.commit()
    return {"cancelling": True}


@router.get("/{pid}/events")
def events(p=Depends(owned)):
    """SSE notifications use persisted state. Fetch project details only on change."""
    pid = p.id

    async def stream():
        last = None
        for _ in range(600):
            with m.Session() as db:
                run = db.scalar(
                    select(m.WorkflowRun)
                    .filter_by(project_id=pid)
                    .order_by(m.WorkflowRun.created.desc())
                )
                if not run:
                    yield "event: done\ndata: idle\n\n"
                    return
                tail = db.scalar(
                    select(m.ExecutionLog)
                    .filter_by(run_id=run.id)
                    .order_by(m.ExecutionLog.created.desc())
                )
                data = {
                    "status": run.status,
                    "progress": run.progress,
                    "size": len(tail.output) if tail else 0,
                    "attempts": run.attempts,
                    "revision": run.revision,
                }
            if data != last:
                yield "data: " + json.dumps(data) + "\n\n"
                last = data
            if data["status"] not in {"queued", "running"}:
                return
            await asyncio.sleep(0.4)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


class Line(BaseModel):
    text: str = Field(max_length=1024, pattern=r"^[^\x00\r\n]*$")


@router.post("/{pid}/runs/{rid}/input")
def send_input(rid: str, data: Line, p=Depends(owned), db=Depends(m.db_session)):
    if p.active != rid:
        raise HTTPException(409, "This program is no longer running.")
    throttle("input-" + rid, 60)
    result = db.execute(
        update(m.RunInput)
        .where(
            m.RunInput.run_id == rid, m.RunInput.interactive.is_(True), m.RunInput.pending.is_(None)
        )
        .values(pending=data.text + "\n")
    )
    if not result.rowcount:
        raise HTTPException(409, "Input is pending or this run does not accept live input.")
    db.commit()
    return {"queued": True}
