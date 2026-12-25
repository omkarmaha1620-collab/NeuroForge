from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import settings


def utc():
    return datetime.now(UTC).replace(tzinfo=None)


def uid():
    return uuid4().hex


engine = create_engine(settings.database_url, pool_pre_ping=True)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def configure_sqlite(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")


Session = sessionmaker(engine, expire_on_commit=False)


def db_session():
    with Session() as db:
        yield db


class Base(DeclarativeBase):
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    created: Mapped[datetime] = mapped_column(default=utc, index=True)


class User(Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str | None]
    guest: Mapped[bool] = mapped_column(default=False)


class Login(Base):
    __tablename__ = "sessions"
    digest: Mapped[str] = mapped_column(unique=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires: Mapped[datetime]


class Project(Base):
    __tablename__ = "projects"
    owner: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    kind: Mapped[str]
    description: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(default=0)
    active: Mapped[str | None]
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)
    updated: Mapped[datetime] = mapped_column(default=utc, onupdate=utc)


class Child:
    project_id: Mapped[str] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )


class ProjectFile(Child, Base):
    __tablename__ = "project_files"
    __table_args__ = (UniqueConstraint("project_id", "path"),)
    path: Mapped[str]
    content: Mapped[str] = mapped_column(Text)


class ProjectVersion(Child, Base):
    __tablename__ = "project_versions"
    __table_args__ = (UniqueConstraint("project_id", "number"),)
    number: Mapped[int]
    message: Mapped[str]
    files: Mapped[dict] = mapped_column(JSON)


class ProjectMemory(Child, Base):
    __tablename__ = "project_memory"
    path: Mapped[str]
    summary: Mapped[str]
    embedding: Mapped[dict] = mapped_column(JSON)


class WorkflowRun(Child, Base):
    __tablename__ = "workflow_runs"
    action: Mapped[str]
    prompt: Mapped[str] = mapped_column(Text)
    provider: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued")
    cancelled: Mapped[bool] = mapped_column(default=False)
    attempts: Mapped[int] = mapped_column(default=0)
    tokens: Mapped[int] = mapped_column(default=0)
    progress: Mapped[int] = mapped_column(default=0)
    summary: Mapped[str] = mapped_column(default="")
    revision: Mapped[int]
    finished: Mapped[datetime | None]


class RunChild:
    run_id: Mapped[str] = mapped_column(
        ForeignKey("workflow_runs.id", ondelete="CASCADE"), index=True
    )


class Requirement(RunChild, Base):
    __tablename__ = "requirements"
    specification: Mapped[dict] = mapped_column(JSON)


class DevelopmentPlan(RunChild, Base):
    __tablename__ = "development_plans"
    plan: Mapped[dict] = mapped_column(JSON)


class Agent(Base):
    __tablename__ = "agents"
    role: Mapped[str] = mapped_column(unique=True)
    tools: Mapped[list] = mapped_column(JSON)


class AgentTask(RunChild, Base):
    __tablename__ = "agent_tasks"
    role: Mapped[str] = mapped_column(ForeignKey("agents.role"))
    status: Mapped[str]
    detail: Mapped[str] = mapped_column(default="")
    elapsed_ms: Mapped[int] = mapped_column(default=0)


class ExecutionLog(RunChild, Base):
    __tablename__ = "execution_logs"
    command: Mapped[str]
    output: Mapped[str] = mapped_column(Text)
    exit_code: Mapped[int | None]
    elapsed_ms: Mapped[int] = mapped_column(default=0)


class DebuggingHistory(RunChild, Base):
    __tablename__ = "debugging_history"
    error: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str]
    diff: Mapped[str] = mapped_column(Text)
    before: Mapped[int]
    after: Mapped[int]
    outcome: Mapped[str]


class TestCase(Child, Base):
    __tablename__ = "test_cases"
    path: Mapped[str]
    content: Mapped[str] = mapped_column(Text)


class TestResult(RunChild, Base):
    __tablename__ = "test_results"
    passed: Mapped[int]
    failed: Mapped[int]
    coverage: Mapped[float | None]
    cases: Mapped[list] = mapped_column(JSON)


class SecurityFinding(Child, Base):
    __tablename__ = "security_findings"
    revision: Mapped[int]
    path: Mapped[str]
    line: Mapped[int]
    severity: Mapped[str]
    message: Mapped[str]
    fix: Mapped[str]


class GitHubConnection(Child, Base):
    __tablename__ = "github_connections"
    repository: Mapped[str]
    branch: Mapped[str]
    base_sha: Mapped[str]
    pull_url: Mapped[str] = mapped_column(default="")


class RunInput(RunChild, Base):
    __tablename__ = "run_inputs"
    __table_args__ = (UniqueConstraint("run_id"),)
    pending: Mapped[str | None] = mapped_column(Text)
    attendance: Mapped[list | None] = mapped_column(JSON)
    interactive: Mapped[bool]
