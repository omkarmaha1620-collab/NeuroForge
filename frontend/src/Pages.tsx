import { useState, useEffect, type FormEvent } from "react";
import {
  ArrowRight,
  Box,
  Check,
  Download,
  FileCode2,
  FlaskConical,
  GitBranch,
  Github,
  Plus,
  Search,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import {
  Bar,
  BarChart,
  ResponsiveContainer,
  XAxis,
  YAxis,
  Tooltip,
} from "recharts";
import {
  api,
  date,
  pretty,
  titles,
  type User,
  type Project,
  type Short,
  type Page,
} from "./api";
import { Icon, Status, FileMark } from "./Elements";

type Props = {
  p: Project;
  page: Page;
  user: User;
  projects: Short[];
  load: (pid: string) => Promise<void>;
  go: (p: Page) => void;
  boot: (stay: boolean) => Promise<void>;
  refresh: () => Promise<unknown>;
  open: (name: string) => void;
  attempt: (fn: () => Promise<unknown>) => void;
  start: (action: string, prompt?: string) => void;
  model: boolean;
  setModel: (v: boolean) => void;
  busy: boolean;
  notify: (s: string) => void;
  font: number;
  changeFont: (size: number) => void;
  dirty: boolean;
};
const examples: Record<string, string> = {
  script: "Calculate attendance percentages and reject invalid inputs.",
  package: "Build a reusable Python attendance calculator package.",
  fastapi:
    "Build a task management API with FastAPI and SQLite. Include CRUD endpoints and unit tests.",
  flask: "Create a Flask task API with SQLite and CRUD tests.",
};

export default function Pages({
  p,
  page,
  user,
  projects,
  load,
  go,
  boot,
  refresh,
  open,
  attempt,
  start,
  model,
  setModel,
  busy,
  notify,
  font,
  changeFont,
  dirty,
}: Props) {
  const [name, setName] = useState("");
  const [kind, setKind] = useState("script");
  const [description, setDescription] = useState(examples.script);
  const [file, setFile] = useState<File>();
  const [repo, setRepo] = useState(p.github?.repository || "");
  const [github, gitState] = useState({ connected: false, oauth: false });
  const [diff, setDiff] = useState("");
  const [results, found] = useState<
    { path: string; summary: string; score: number }[]
  >([]);
  const [selected, select] = useState(0);
  const [password, setPassword] = useState("");
  const [modelCheck, setModelCheck] = useState("");
  const [checkingModel, setCheckingModel] = useState(false);
  const path = "projects/" + p.id;
  const run = p.runs[selected];
  const tests = p.runs.filter((r) => r.tests.length);
  const test = tests[0]?.tests.at(-1);
  const chart = tests
    .slice(0, 8)
    .reverse()
    .map((r, i) => ({
      run: "v" + r.revision + " · " + (i + 1),
      passed: r.tests.at(-1)?.passed,
      failed: r.tests.at(-1)?.failed,
    }));
  const isAuth = page === "register" || page === "login";
  useEffect(() => {
    if (page === "github" || page === "import")
      api<typeof github>("github/status").then(gitState);
  }, [page]);
  function submit(e: FormEvent) {
    e.preventDefault();
    attempt(async () => {
      if (page === "new") {
        if (dirty) throw Error("Save or discard editor changes first.");
        if (!model && description.trim() !== examples[kind]) {
          throw Error(
            "Custom requirements need a model. Select your model under Generation mode, then generate again.",
          );
        }
        if (
          model &&
          !confirm(
            "Send your prompt and generated source to " +
              user.model +
              " for this workflow?",
          )
        )
          return;
        const data = await api<Short>("projects", { name, kind, description });
        await api("projects/" + data.id + "/workflows", {
          action: "generate",
          provider: model ? "model" : "demo",
          prompt: description,
          revision: 0,
          approved: true,
        });
        await load(data.id);
      } else if (page === "import" && file) {
        const form = new FormData();
        form.append("file", file);
        const data = await api<Short & { skipped: string[] }>(
          "projects/import",
          form,
        );
        await load(data.id);
        if (data.skipped.length)
          notify(data.skipped.length + " unsupported files skipped");
      } else if (page === "file") {
        if (Object.hasOwn(p.files, name))
          throw Error("That file already exists.");
        await api(
          path + "/files",
          { path: name, content: "", revision: p.revision },
          "PUT",
        );
        await refresh();
        open(name);
      } else if (isAuth) {
        await api("auth/" + page, { email: name, password });
        await boot(false);
      } else if (page === "search") {
        found(await api(path + "/search?q=" + encodeURIComponent(name)));
      }
    });
  }
  const link = (to: Page, label?: string) => (
    <button type="button" className="link" onClick={() => go(to)}>
      {label || titles[to]}
      <ArrowRight size={14} />
    </button>
  );
  const provider = (
    <label>
      Generation mode
      <select
        value={model ? "model" : "demo"}
        onChange={(e) => setModel(e.target.value === "model")}
      >
        <option value="demo">Deterministic demo</option>
        {user.model && <option value="model">{user.model}</option>}
      </select>
    </label>
  );
  const picker = run && (
    <select
      aria-label="Workflow"
      value={selected}
      onChange={(e) => select(Number(e.target.value))}
    >
      {p.runs.map((r, i) => (
        <option key={r.id} value={i}>
          {r.action} · v{r.revision} · {date(r.created)} · {r.status}
        </option>
      ))}
    </select>
  );
  const disabled = busy || !!p.active;
  const githubForm = (
    <div className="stack">
      {user.guest ? (
        <>
          {link("register", "Register to connect GitHub")}
          {link("login")}
        </>
      ) : github.connected ? (
        <>
          <label>
            Repository
            <input
              placeholder="owner/repository"
              value={repo}
              onChange={(e) => setRepo(e.target.value)}
            />
          </label>
          <button
            className="secondary"
            disabled={busy || !repo}
            onClick={() =>
              attempt(async () => {
                if (
                  !confirm(
                    "Download source files from " +
                      repo +
                      " into a new project?",
                  )
                )
                  return;
                const data = await api<Short & { skipped: string[] }>(
                  "projects/github",
                  { repository: repo, approved: true },
                );
                await load(data.id);
                if (data.skipped.length)
                  notify(data.skipped.length + " unsupported files skipped");
              })
            }
          >
            <Download size={16} />
            Import repository
          </button>
          {page === "github" && (
            <>
              <button
                disabled={disabled || !repo || !p.revision || dirty}
                className="primary"
                onClick={() =>
                  attempt(async () => {
                    if (
                      !confirm(
                        "Send all saved files in v" +
                          p.revision +
                          " to " +
                          repo +
                          " and create a branch, commit and draft pull request? This may expose source publicly.",
                      )
                    )
                      return;
                    const res = await api<{ url: string }>(path + "/publish", {
                      repository: repo,
                      approved: true,
                      revision: p.revision,
                    });
                    await refresh();
                    notify("Draft pull request created");
                  })
                }
              >
                <GitBranch size={16} />
                Create draft pull request
              </button>
              {!user.github && (
                <button
                  className="link"
                  onClick={() =>
                    attempt(async () =>
                      gitState(await api("github/disconnect", {})),
                    )
                  }
                >
                  Disconnect session
                </button>
              )}
            </>
          )}
        </>
      ) : github.oauth ? (
        <button
          className="primary"
          onClick={() =>
            attempt(async () => {
              const result = await api<{ url: string }>("github/connect", {});
              location.assign(result.url);
            })
          }
        >
          <Github size={18} />
          Connect GitHub App
        </button>
      ) : (
        <p className="note">
          GitHub is disconnected. Configure a GitHub App on the server or set an
          operator token and repository allowlist. {link("settings")}
        </p>
      )}
    </div>
  );
  return (
    <div
      className={
        "overlay " +
        (["home", "login", "register"].includes(page) ? "cover" : "")
      }
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) go("workspace");
      }}
    >
      <section
        className={"dialog scroll " + page}
        role="dialog"
        aria-label={titles[page]}
        aria-modal="true"
      >
        <div className="dialoghead">
          {page === "home" && <img width="29" src="/mark.svg" />}
          <h2>{titles[page]}</h2>
          <span className="grow" />
          <Icon label="Close dialog" onClick={() => go("workspace")}>
            <X />
          </Icon>
        </div>
        <div className="stack body">
          {page === "home" && (
            <>
              <div className="homeart">
                <img src="/mark.svg" />
              </div>
              <h1>
                Build, test and repair
                <br />
                in one workspace.
              </h1>
              <p>
                Turn a brief into a Python project, inspect every change and run
                your tests in an isolated environment.
              </p>
              <div className="row">
                <button className="primary" onClick={() => go("workspace")}>
                  Open workspace <ArrowRight size={16} />
                </button>
                {user.guest && link("login")}
              </div>
            </>
          )}
          {isAuth && (
            <form className="stack" onSubmit={submit}>
              <label>
                Email
                <input
                  type="email"
                  autoComplete="email"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </label>
              <label>
                Password
                <input
                  type="password"
                  required
                  minLength={10}
                  maxLength={128}
                  placeholder="At least 10 characters"
                  autoComplete={
                    page === "login" ? "current-password" : "new-password"
                  }
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </label>
              <button className="primary" disabled={busy}>
                {titles[page]}
              </button>
              {page === "login"
                ? link("register", "New here? Create an account")
                : link("login", "Already registered? Sign in")}
            </form>
          )}
          {page === "projects" && (
            <>
              <div className="row">
                <button className="primary" onClick={() => go("new")}>
                  <Plus size={16} />
                  New project
                </button>
                <button className="secondary" onClick={() => go("import")}>
                  <Upload size={16} />
                  Import
                </button>
              </div>
              {projects.map((s) => (
                <button
                  key={s.id}
                  className="card row"
                  onClick={() => attempt(() => load(s.id))}
                >
                  <Box size={18} className="violet" />
                  <div className="grow">
                    <strong>{s.name}</strong>
                    <p className="hint">
                      {s.kind === "import" ? "Imported" : s.kind} · v
                      {s.revision} · {date(s.updated)}
                    </p>
                  </div>
                  {s.id === p.id ? (
                    <Check size={16} />
                  ) : (
                    <ArrowRight size={15} />
                  )}
                </button>
              ))}
              <button
                className="link"
                onClick={() =>
                  attempt(async () =>
                    load((await api<Short>("projects/sample", {})).id),
                  )
                }
              >
                Create a copy of the recorded demo
              </button>
            </>
          )}
          {page === "new" && (
            <form className="stack" onSubmit={submit}>
              <label>
                Project name
                <input
                  required
                  maxLength={70}
                  placeholder="Attendance calculator"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              {provider}
              <label>
                Project type
                <select
                  value={kind}
                  onChange={(e) => {
                    setKind(e.target.value);
                    if (description === examples[kind])
                      setDescription(examples[e.target.value]);
                  }}
                >
                  <option value="script">Python script</option>
                  <option value="package">Python package</option>
                  <option value="fastapi">FastAPI + SQLite</option>
                  <option value="flask">Flask + SQLite</option>
                </select>
              </label>
              <label>
                Requirements
                <textarea
                  rows={4}
                  value={description}
                  maxLength={4000}
                  required
                  onChange={(e) => setDescription(e.target.value)}
                />
              </label>
              {!model && (
                <div className="note">
                  Demo mode uses fixed templates. Python generates an attendance
                  calculator. FastAPI and Flask generate a task API. Custom
                  instructions require a configured model.
                  {user.model && (
                    <button
                      type="button"
                      className="link"
                      onClick={() => setModel(true)}
                    >
                      Use {user.model} for custom requirements
                    </button>
                  )}
                </div>
              )}
              <button className="primary" disabled={busy}>
                {model
                  ? "Generate project"
                  : kind === "script" || kind === "package"
                    ? "Generate attendance demo"
                    : "Generate task API demo"}{" "}
                <ArrowRight size={16} />
              </button>
            </form>
          )}
          {page === "file" && (
            <form className="stack" onSubmit={submit}>
              <label>
                File path
                <input
                  required
                  placeholder="app/helpers.py"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <button className="primary" disabled={disabled}>
                Create file
              </button>
            </form>
          )}
          {page === "import" && (
            <>
              <form className="stack" onSubmit={submit}>
                <label>
                  ZIP archive
                  <input
                    type="file"
                    accept=".zip"
                    onChange={(e) => setFile(e.target.files?.[0])}
                  />
                </label>
                <p className="hint">
                  Up to 4 MB compressed, 2 MB of supported UTF-8 files. Imported
                  code is indexed without execution.
                </p>
                <button className="primary" disabled={!file || busy}>
                  Import ZIP
                </button>
              </form>
              <h3>From GitHub</h3>
              {githubForm}
            </>
          )}
          {page === "github" && (
            <>
              <p>
                Create a new project from a repository, or send the current
                version to a new branch for review. Existing branches stay
                intact.
              </p>
              {githubForm}
              {p.github && (
                <div className="card">
                  {p.github.repository} · {p.github.branch}
                  {p.github.pull_url && (
                    <a
                      className="link"
                      target="_blank"
                      rel="noreferrer"
                      href={p.github.pull_url}
                    >
                      Open draft pull request
                    </a>
                  )}
                </div>
              )}
            </>
          )}
          {page === "settings" && (
            <>
              <h3>{user.email || "Guest workspace"}</h3>
              {user.guest ? (
                <>
                  <p>
                    Register to keep this guest workspace. Guest access depends
                    on this browser’s session cookie.
                  </p>
                  <div className="row">
                    {link("register")}
                    {link("login")}
                  </div>
                </>
              ) : (
                <button
                  className="link"
                  onClick={() =>
                    attempt(async () => {
                      await api("auth/logout", {});
                      location.assign("/#login");
                      location.reload();
                    })
                  }
                >
                  Sign out
                </button>
              )}
              <p className="hint">Account ID · {user.id}</p>
              {provider}
              {user.model ? (
                <div className="stack">
                  <p className="hint">
                    Model configured: {user.model}. Test the connection before
                    generating a custom project.
                  </p>
                  <button
                    type="button"
                    disabled={checkingModel}
                    onClick={async () => {
                      setCheckingModel(true);
                      setModelCheck("");
                      try {
                        const result = await api<{
                          connected: boolean;
                          model: string;
                        }>("auth/model/test", {});
                        setModelCheck(
                          "Connected to " +
                            result.model +
                            ". You can select it under Generation mode.",
                        );
                      } catch (error) {
                        setModelCheck(
                          error instanceof Error
                            ? error.message
                            : "Connection failed.",
                        );
                      } finally {
                        setCheckingModel(false);
                      }
                    }}
                  >
                    {checkingModel ? "Checking…" : "Test model connection"}
                  </button>
                  {modelCheck && (
                    <p role="status" className="hint">
                      {modelCheck}
                    </p>
                  )}
                </div>
              ) : (
                <p className="hint">
                  To generate from your own requirements, register and copy your
                  Account ID above. In the root .env file, set OPERATOR_ID to
                  that ID, MODEL_KEY to your provider key, and optionally change
                  MODEL_BASE_URL and MODEL_NAME. Restart NeuroForge, then return
                  here.
                </p>
              )}
              <label>
                Editor text size · {font}px
                <input
                  type="range"
                  min="12"
                  max="20"
                  value={font}
                  onChange={(e) => changeFont(Number(e.target.value))}
                />
              </label>
              <p className="note">
                Docker runner {user.runner ? "enabled" : "disabled"} ·{" "}
                {user.retries} repairs · {user.budget} token limit
              </p>
              {link("github")}
              <a
                href="/api/docs"
                target="_blank"
                rel="noreferrer"
                className="link"
              >
                Open API documentation
              </a>
              <button
                className="danger"
                disabled={disabled}
                onClick={() =>
                  attempt(async () => {
                    if (
                      confirm(
                        "Permanently delete " + p.name + " and all versions?",
                      )
                    ) {
                      await api(
                        path,
                        { approved: true, revision: p.revision },
                        "DELETE",
                      );
                      location.assign("/#projects");
                      location.reload();
                    }
                  })
                }
              >
                Delete current project
              </button>
            </>
          )}
          {page === "search" && (
            <>
              <form className="row" onSubmit={submit}>
                <input
                  placeholder="Search by file, symbol or concept"
                  autoFocus
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
                <button className="primary">
                  <Search size={16} />
                  Search
                </button>
              </form>
              {results.map((r) => (
                <button
                  className="card"
                  key={r.path}
                  onClick={() => open(r.path)}
                >
                  <strong className="row">
                    <FileMark file={r.path} />
                    {r.path}
                  </strong>
                  <p>{r.summary}</p>
                </button>
              ))}
              {link("review", "Explore symbols and dependencies")}
            </>
          )}
          {page === "history" && (
            <>
              {p.versions.map((v) => (
                <div className="card stack" key={v.number}>
                  <strong>
                    v{v.number} · {v.message}
                  </strong>
                  <p className="hint">{date(v.created)}</p>
                  {v.number !== p.revision && (
                    <div className="row">
                      <button
                        className="link"
                        onClick={() =>
                          attempt(async () =>
                            setDiff(
                              (
                                await api<{ diff: string }>(
                                  path + "/versions/" + v.number,
                                )
                              ).diff || "No changes",
                            ),
                          )
                        }
                      >
                        Compare
                      </button>
                      <button
                        className="link"
                        disabled={disabled || dirty}
                        onClick={() =>
                          attempt(async () => {
                            if (
                              confirm(
                                "Restore version " +
                                  v.number +
                                  " and keep protected tests?",
                              )
                            ) {
                              await api(
                                path + "/versions/" + v.number + "/rollback",
                                { approved: true, revision: p.revision },
                              );
                              await load(p.id);
                            }
                          })
                        }
                      >
                        Restore
                      </button>
                    </div>
                  )}
                </div>
              ))}
              {diff && <pre>{diff}</pre>}
              {!p.versions.length && <p>No saved versions yet.</p>}
            </>
          )}
          {page === "agents" && (
            <>
              {picker}
              {run ? (
                <>
                  <p>{run.summary || run.prompt}</p>
                  <progress value={run.progress} max={100} />
                  <p className="hint">
                    {run.provider === "demo"
                      ? "Deterministic demo"
                      : "Model workflow"}{" "}
                    · {run.tokens} tokens · {run.attempts} repairs
                  </p>
                  {run.tasks.map((t, i) => (
                    <details key={i}>
                      <summary>
                        <Status state={t.status} />
                        {t.role}
                        <span className="grow" />
                        {t.status} · {pretty(t.elapsed_ms)}
                      </summary>
                      <p>{t.detail}</p>
                    </details>
                  ))}
                  {run.plans.map(({ plan }, i) => (
                    <div key={i} className="card">
                      <h3>Implementation plan</h3>
                      <p>{plan.architecture}</p>
                      {plan.steps.map((s) => (
                        <p key={s.id}>
                          {s.id}. {s.task}
                        </p>
                      ))}
                    </div>
                  ))}
                </>
              ) : (
                <p>Start a workflow to see agent activity.</p>
              )}
            </>
          )}
          {page === "logs" && (
            <>
              {picker}
              {run?.logs.map((l, i) => (
                <div key={i}>
                  <h3>
                    {l.command} ·{" "}
                    {l.exit_code === null ? "Pending" : "exit " + l.exit_code} ·{" "}
                    {pretty(l.elapsed_ms)}
                  </h3>
                  <pre>{l.output}</pre>
                </div>
              ))}
              {!run?.logs.length && (
                <p>{run?.summary || "No executions yet."}</p>
              )}
            </>
          )}
          {page === "tests" && (
            <>
              <button
                className="primary"
                disabled={disabled}
                onClick={() => start("test")}
              >
                <FlaskConical size={16} />
                Run tests
              </button>
              {test ? (
                <>
                  <h3>
                    v{tests[0].revision} · {test.passed} passed · {test.failed}{" "}
                    failed · {test.coverage ?? "—"}% coverage
                  </h3>
                  <ResponsiveContainer width="100%" height={145}>
                    <BarChart data={chart}>
                      <XAxis dataKey="run" tick={{ fontSize: 11 }} />
                      <YAxis width={28} allowDecimals={false} />
                      <Tooltip
                        contentStyle={{
                          background: "#181922",
                          borderColor: "#323442",
                        }}
                        cursor={false}
                      />
                      <Bar dataKey="passed" fill="#50c9a1" maxBarSize={64} />
                      <Bar dataKey="failed" fill="#f28c96" maxBarSize={64} />
                    </BarChart>
                  </ResponsiveContainer>
                  {test.cases.map((c) => (
                    <div className="row testrow" key={c.name}>
                      <Status state={c.status} />
                      {c.name} <span className="grow" />
                      {c.status}
                    </div>
                  ))}
                </>
              ) : (
                <p>No test results for this project.</p>
              )}
              {link("logs")}
            </>
          )}
          {page === "debug" && (
            <>
              <button
                className="primary"
                onClick={() => start("debug")}
                disabled={disabled}
              >
                Run and debug
              </button>
              {!p.runs.some((r) => r.repairs.length) && (
                <p>
                  No repairs recorded. Debug runs the project and its tests,
                  then attempts a validated patch if they fail.
                </p>
              )}
              {p.runs
                .flatMap((r) => r.repairs)
                .map((d, i) => (
                  <div className="stack" key={i}>
                    <h3>
                      v{d.before} → v{d.after} · {d.outcome}
                    </h3>
                    <p>{d.explanation}</p>
                    <details>
                      <summary>Original error</summary>
                      <pre>{d.error}</pre>
                    </details>
                    <pre>{d.diff}</pre>
                  </div>
                ))}
              {link("history")}
            </>
          )}
          {page === "security" && (
            <>
              <button
                className="primary"
                onClick={() => start("security")}
                disabled={disabled}
              >
                <ShieldCheck size={16} />
                Scan saved files
              </button>
              {p.findings.map((f, i) => (
                <div className="card" key={i}>
                  <strong>
                    {f.severity} · {f.message}
                  </strong>
                  <p>{f.fix}</p>
                  <button className="link" onClick={() => open(f.path)}>
                    {f.path}:{f.line}
                  </button>
                </div>
              ))}
              {!p.findings.length && (
                <p>
                  {p.runs.some(
                    (r) =>
                      r.revision === p.revision &&
                      r.tasks.some(
                        (t) =>
                          t.role === "Security" && t.status === "completed",
                      ),
                  )
                    ? "No matches in this version."
                    : "This version has no recorded scan."}
                </p>
              )}
              <p className="hint">
                Static rules check for common unsafe patterns and exposed
                secrets. A clean report cannot guarantee security.
              </p>
              {link("review")}
            </>
          )}
          {page === "review" && (
            <>
              <h3>
                {[
                  ...(p.analysis.languages || []),
                  ...(p.analysis.frameworks || []),
                ].join(" · ")}
              </h3>
              <p>
                Dependencies ·{" "}
                {p.analysis.dependencies?.join(", ") ||
                  "No requirements.txt entries"}
              </p>
              {p.analysis.review?.length ? (
                p.analysis.review.map((v, i) => (
                  <p key={i} className="note">
                    {v}
                  </p>
                ))
              ) : (
                <p>No structural warnings in the local AST index.</p>
              )}
              <h3>Symbols and calls</h3>
              {p.analysis.symbols?.map((s, i) => (
                <button className="card" key={i} onClick={() => open(s.path)}>
                  <strong>
                    {s.name} · {s.path}:{s.line}
                  </strong>
                  <p>{s.description || s.calls.join(" → ")}</p>
                </button>
              ))}
            </>
          )}
          {page === "help" && (
            <>
              <h3>Start with a project</h3>
              <p>
                Click the project name to switch, generate or import. Select a
                file in Explorer and press Ctrl / ⌘ + S to checkpoint edits.
                Existing tests are protected.
              </p>
              <h3>Use the assistant</h3>
              <p>
                In demo mode ask to run, test, review, scan for security
                problems, or fix the project. Other prompts search the local
                index. Model mode can propose and apply custom edits with
                approval.
              </p>
              <p>
                Run starts a temporary Python process. Web templates make an
                in-process request. Export and follow the README to serve the
                API locally.
              </p>
              {link("projects")}
              {link("debug")}
              {link("logs")}
              {link("settings")}
            </>
          )}
        </div>
      </section>
    </div>
  );
}
