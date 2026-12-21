import Preview from "./Preview";
import { Suspense, lazy, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Boxes,
  Bug,
  Check,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  CodeXml,
  Download,
  FilePlus2,
  Files,
  FlaskConical,
  FolderOpen,
  GitBranch,
  GitFork,
  History,
  LayoutGrid,
  ListChecks,
  Maximize2,
  Minimize2,
  PanelLeft,
  PanelRight,
  Play,
  Plus,
  Save,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Square,
  SquareTerminal,
  Upload,
  X,
  Workflow,
  Box,
  Github,
} from "lucide-react";
import "@fontsource-variable/inter";
import "@fontsource/jetbrains-mono/400.css";
import "./styles.css";
import {
  api,
  first,
  titles,
  type Project,
  type Short,
  type User,
  type Page,
} from "./api";
import { Icon, Status, Tree, FileMark } from "./Elements";
import Assistant from "./Assistant";
import Terminal from "./Terminal";
import Pages from "./Pages";
const Code = lazy(() => import("./Code"));
const selectPage = () => {
  const key = location.hash.slice(1);
  return (Object.hasOwn(titles, key) ? key : "workspace") as Page;
};

function App() {
  const [user, setUser] = useState<User>();
  const [p, setProject] = useState<Project>();
  const [projects, setProjects] = useState<Short[]>([]);
  const [page, setPage] = useState<Page>(selectPage);
  const [err, error] = useState("");
  const [preview, showPreview] = useState(false);
  const [busy, setBusy] = useState(false);
  const [info, message] = useState("");
  const [model, setModel] = useState(false);
  const [file, setFile] = useState("");
  const [tabs, setTabs] = useState<string[]>([]);
  const [edits, edit] = useState<Record<string, string>>({});
  const [position, setPosition] = useState("Ln 1, Col 1");
  const [font, setFont] = useState(Number(localStorage.nfSize) || 14);
  const [term, setTerm] = useState(true);
  const [tall, setTall] = useState(false);
  const [focus, setFocus] = useState(false);
  const [left, setLeft] = useState(true);
  const [right, setRight] = useState(true);
  const [mobile, setMobile] = useState("code");
  const [root, setRoot] = useState(true);
  const [agents, setAgents] = useState(true);
  const id = useRef("");
  const dirty = Object.keys(edits).length > 0;
  const path = "projects/" + p?.id;
  const active = !!p?.active;
  const avatar = user?.email?.slice(0, 2).toUpperCase() || "G";
  const last = p?.runs[0];
  function go(next: Page) {
    error("");
    location.hash = next;
    setPage(next);
  }
  function notify(s: string) {
    message(s);
    setTimeout(() => message(""), 3200);
  }
  function changeFont(size: number) {
    setFont(size);
    localStorage.nfSize = size;
  }
  async function attempt(fn: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true);
    error("");
    try {
      await fn();
    } catch (e) {
      error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function open(f: string) {
    setFile(f);
    setPosition("Ln 1, Col 1");
    setTabs((t) => (t.includes(f) ? t : [...t, f]));
    setTall(false);
    setMobile("code");
    go("workspace");
  }
  function close(f: string) {
    if (f in edits && !confirm("Discard unsaved changes to " + f + "?")) return;
    const next = tabs.filter((t) => t !== f);
    setTabs(next);
    edit((old) => {
      const copy = { ...old };
      delete copy[f];
      return copy;
    });
    if (file === f) setFile(next.at(-1) || "");
  }
  async function refresh(pid = id.current) {
    if (!pid) return;
    const updated = await api<Project>("projects/" + pid);
    if (id.current !== pid) return;
    setProject(updated);
    if (
      updated.revision &&
      updated.runs[0]?.action === "generate" &&
      updated.runs[0].progress >= 38
    ) {
      const entry = first(updated);
      setFile((prev) => prev || entry);
      setTabs((prev) => (prev.length ? prev : [entry]));
    }
    setTabs((t) => t.filter((f) => f in updated.files));
    setFile((f) =>
      f && !Object.hasOwn(updated.files, f) ? first(updated) : f,
    );
    return updated;
  }
  async function load(pid: string, stay = false) {
    if (dirty && !confirm("Discard unsaved changes?")) return;
    id.current = pid;
    localStorage.nfProject = pid;
    const data = await refresh(pid);
    if (!data) return;
    const f = first(data);
    setTabs([
      ...new Set(
        [
          f,
          Object.keys(data.files).find((k) => k.includes("test_")),
          "README.md",
        ].filter((key): key is string => !!key && key in data.files),
      ),
    ]);
    edit({});
    setFile(f);
    setTall(false);
    setTerm(true);
    setMobile("code");
    setFocus(false);
    if (!stay) go("workspace");
  }
  async function boot(stay = true) {
    const account = await api<User>("auth/guest", {});
    setUser(account);
    setModel(false);
    let list = await api<Short[]>("projects");
    if (list.length === 0) list = [await api<Short>("projects/sample", {})];
    setProjects(list);
    await load(
      list.find((s) => s.id === localStorage.nfProject)?.id || list[0].id,
      stay,
    );
  }
  useEffect(() => {
    attempt(() => boot());
    const update = () => setPage(selectPage());
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  useEffect(() => {
    if (page === "projects")
      api<Short[]>("projects")
        .then(setProjects)
        .catch((e) => error(e.message));
  }, [page]);
  useEffect(() => {
    if (!p?.active) return;
    const events = new EventSource("/api/" + path + "/events");
    const update = () => refresh(p.id).catch((e) => error(e.message));
    events.onmessage = update;
    const poll = setInterval(update, 2800);
    return () => {
      events.close();
      clearInterval(poll);
    };
  }, [p?.id, p?.active]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (file in edits) save();
      }
      if (e.key === "Escape") {
        if (page !== "workspace") go("workspace");
        else {
          setFocus(false);
          setTall(false);
          setMobile("code");
        }
      }
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        go("search");
      }
    };
    const warn = (e: BeforeUnloadEvent) => {
      if (dirty) {
        e.preventDefault();
        e.returnValue = true;
      }
    };
    window.addEventListener("keydown", key, true);
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("keydown", key, true);
      window.removeEventListener("beforeunload", warn);
    };
  });
  function save() {
    if (
      !p ||
      !confirm(
        "Save " +
          file +
          " as a new version? The previous version will be kept.",
      )
    )
      return;
    attempt(async () => {
      await api(
        path + "/files",
        {
          path: file,
          content: edits[file],
          revision: p.revision,
          approved: true,
        },
        "PUT",
      );
      edit((old) => {
        const copy = { ...old };
        delete copy[file];
        return copy;
      });
      await refresh();
      notify("Saved " + file);
    });
  }
  function start(action: string, prompt = "") {
    if (dirty) {
      error("Save or discard your changes before starting a workflow.");
      return;
    }
    if (!p) return;
    const remote = model && ["generate", "debug", "edit"].includes(action);
    if (
      (remote || ["debug", "edit"].includes(action)) &&
      !confirm(
        (remote
          ? "Share relevant code, requirements and errors with " +
            user?.model +
            "? "
          : "") + "Allow validated edits with version checkpoints?",
      )
    )
      return;
    attempt(async () => {
      await api(path + "/workflows", {
        action,
        prompt,
        provider: remote ? "model" : "demo",
        approved: true,
        revision: p.revision,
      });
      await refresh();
      go("workspace");
      setTerm(true);
      setTall(false);
      setMobile(prompt ? "chat" : "code");
    });
  }
  function cancel() {
    attempt(async () => {
      await api(path + "/cancel", {});
      notify("Cancellation requested");
    });
  }
  if (!p || !user)
    return (
      <div className="loading">
        <img src="/mark.svg" />
        {err || "Opening NeuroForge…"}
        {err && (
          <button className="primary" onClick={() => location.reload()}>
            Retry
          </button>
        )}
      </div>
    );
  const exportUrl = "/api/" + path + "/export";
  const tree = Object.keys(p.files);
  const nav = [
    ["projects", LayoutGrid],
    ["workspace", Files],
    ["search", Search],
    ["agents", Workflow],
    ["tests", FlaskConical],
    ["security", ShieldCheck],
    ["history", History],
    ["github", GitFork],
  ] as const;
  const roster = [
    ["Planning", ListChecks, "#b798ff"],
    ["Coding", CodeXml, "#68b6fc"],
    ["Testing", FlaskConical, "#56d6b0"],
    ["Debugging", Bug, "#ffb869"],
    ["Security", ShieldCheck, "#de93ef"],
  ] as const;
  const collapse = () => {
    if (window.innerWidth <= 1000) {
      setMobile(mobile === "files" ? "code" : "files");
      setLeft(true);
    } else setLeft(!left);
  };
  const toggleChat = () => {
    if (window.innerWidth <= 1000) {
      setMobile(mobile === "chat" ? "code" : "chat");
      setRight(true);
    } else setRight(!right);
  };
  const showPage = page !== "workspace";
  return (
    <div
      className={
        "app mobile-" +
        mobile +
        (focus ? " focus" : "") +
        (!left ? " hideleft" : "") +
        (!right ? " hideright" : "")
      }
    >
      <header>
        <button
          className="brand"
          aria-label="NeuroForge home"
          onClick={() => go("home")}
        >
          <img src="/mark.svg" alt="" />
          <span>NeuroForge</span>
        </button>
        <span className="slash">/</span>
        <button className="projectname" onClick={() => go("projects")}>
          <Box size={17} />
          <span className="truncate">{p.name}</span>
          <ChevronDown size={14} />
        </button>
        <button className="version" onClick={() => go("history")}>
          <GitBranch size={14} />v{p.revision}
        </button>
        <div className="grow" />
        <div className="runbar">
          {active && last?.action === "run" && (
            <button onClick={() => showPreview(true)}>Output</button>
          )}
          {active ? (
            <button className="stop" onClick={cancel}>
              <Square size={13} fill="currentColor" />
              Cancel
            </button>
          ) : (
            <button
              className="primary run"
              onClick={() =>
                dirty
                  ? error("Save changes before running.")
                  : showPreview(true)
              }
              disabled={busy || !p.revision}
            >
              <Play size={15} fill="currentColor" />
              Run
            </button>
          )}
          <button
            aria-label="Test"
            disabled={busy || active || !p.revision}
            onClick={() => start("test")}
          >
            <FlaskConical size={16} />
            <span>Test</span>
          </button>
          <button
            aria-label="Debug"
            disabled={busy || active || !p.revision}
            onClick={() => start("debug")}
          >
            <Bug size={16} />
            <span>Debug</span>
          </button>
        </div>
        <i className="divider" />
        <Icon
          label="GitHub integration"
          onClick={() => go("github")}
          className="gh"
        >
          <Github />
        </Icon>
        {p.revision > 0 && (
          <a
            className="export"
            download={p.name + ".zip"}
            href={exportUrl}
            title="Download project ZIP"
          >
            <Download size={16} />
            <span>Export</span>
          </a>
        )}
        <button
          className="avatar"
          aria-label="Account settings"
          onClick={() => go("settings")}
        >
          {avatar}
        </button>
      </header>
      <div className="work">
        <nav>
          {nav.map(([to, Mark]) => (
            <Icon
              key={to}
              label={titles[to]}
              active={page === to}
              onClick={() => (to === "workspace" ? collapse() : go(to))}
            >
              <Mark />
            </Icon>
          ))}
          <div className="grow" />
          <Icon label="Import project" onClick={() => go("import")}>
            <Upload />
          </Icon>
          <Icon label="Workspace guide" onClick={() => go("help")}>
            <CircleHelp />
          </Icon>
          <Icon label="Settings" onClick={() => go("settings")}>
            <Settings />
          </Icon>
        </nav>
        <aside className="explorer pane">
          <div className="panehead">
            Explorer
            <div className="grow" />
            <Icon label="New file" onClick={() => go("file")}>
              <FilePlus2 />
            </Icon>
            <Icon label="Hide explorer" onClick={collapse}>
              <PanelLeft />
            </Icon>
          </div>
          <div className="treearea scroll">
            <button className="folderroot" onClick={() => setRoot(!root)}>
              {root ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              <span className="truncate">{p.name}</span>
            </button>
            {root && <Tree paths={tree} active={file} open={open} />}
            {!tree.length && <p className="empty">No files yet.</p>}
          </div>
          <div className="agents">
            <div className="panehead">
              <button className="inline" onClick={() => setAgents(!agents)}>
                {agents ? (
                  <ChevronDown size={15} />
                ) : (
                  <ChevronRight size={15} />
                )}
                Agents
              </button>
              <div className="grow" />
              <button className="all" onClick={() => go("agents")}>
                View all
              </button>
            </div>
            {agents && (
              <div className="agentlist">
                {roster.map(([name, Mark, color]) => {
                  const task = [...(last?.tasks || [])]
                    .reverse()
                    .find((t) => t.role === name);
                  return (
                    <button key={name} onClick={() => go("agents")}>
                      <Mark size={16} color={color} />
                      {name} <span className="grow" />
                      {task ? (
                        <Status state={task.status} />
                      ) : (
                        <span className="idle">Idle</span>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </aside>
        <main>
          {!tall && (
            <>
              <div className="tabs">
                {(!left || focus) && (
                  <Icon
                    className="restore"
                    label="Show explorer"
                    onClick={() => {
                      setFocus(false);
                      setLeft(true);
                    }}
                  >
                    <PanelLeft />
                  </Icon>
                )}
                <div className="tabscroll">
                  {tabs.map((f) => (
                    <div
                      key={f}
                      className={"tab " + (file === f ? "selected" : "")}
                    >
                      <button title={f} onClick={() => open(f)}>
                        <FileMark file={f} />
                        {f.split("/").at(-1)}
                        {f in edits && <span className="dot" />}
                      </button>
                      <Icon label={"Close " + f} onClick={() => close(f)}>
                        <X />
                      </Icon>
                    </div>
                  ))}
                </div>
                <div className="grow" />
                {file in edits && (
                  <Icon label="Save file" onClick={save}>
                    <Save />
                  </Icon>
                )}
                {!term && (
                  <Icon label="Show terminal" onClick={() => setTerm(true)}>
                    <SquareTerminal />
                  </Icon>
                )}
                <Icon
                  label={focus ? "Leave focus mode" : "Focus editor"}
                  onClick={() => setFocus(!focus)}
                >
                  {focus ? <Minimize2 /> : <Maximize2 />}
                </Icon>
                <Icon label="Toggle assistant" onClick={toggleChat}>
                  <PanelRight />
                </Icon>
              </div>
              <div className="crumb">
                <span>{p.name}</span>
                {file.split("/").map((v, i) => (
                  <span key={i}>
                    <ChevronRight size={13} />
                    {i === file.split("/").length - 1 && file && (
                      <FileMark file={file} />
                    )}
                    {v}
                  </span>
                ))}
                <div className="grow" />
                {file in edits ? (
                  <button className="link" onClick={save}>
                    Save changes
                  </button>
                ) : active ? (
                  "Read only"
                ) : (
                  ""
                )}
              </div>
              <section className="editor">
                {file ? (
                  <Suspense
                    fallback={<div className="empty">Loading editor…</div>}
                  >
                    <Code
                      key={p.id + file}
                      file={file}
                      content={edits[file] ?? p.files[file] ?? ""}
                      readOnly={active || busy}
                      fontSize={font}
                      onPosition={setPosition}
                      onChange={(v) =>
                        edit((old) => {
                          const copy = { ...old, [file]: v };
                          if (p.files[file] === v) delete copy[file];
                          return copy;
                        })
                      }
                    />
                  </Suspense>
                ) : (
                  <div className="no-file">
                    <Boxes size={32} />
                    {active
                      ? "Building the project…"
                      : "Select a file to start editing"}
                    {!active && (
                      <button
                        className="secondary"
                        onClick={() =>
                          tree.length ? open(first(p)) : go("file")
                        }
                      >
                        {tree.length ? "Open " + first(p) : "New file"}
                      </button>
                    )}
                  </div>
                )}
              </section>
            </>
          )}
          {term && (
            <Terminal
              key={p.id + (last?.id || "")}
              p={p}
              go={go}
              expanded={tall}
              toggle={() => setTall(!tall)}
              close={() => {
                setTall(false);
                setTerm(false);
              }}
            />
          )}
        </main>
        <Assistant
          key={p.id}
          {...{ p, user, go, start, model, setModel, cancel, avatar }}
        />
      </div>
      <div className="mobilebar">
        {(
          [
            ["files", "Files", FolderOpen],
            ["code", "Editor", CodeXml],
            ["chat", "Assistant", Sparkles],
          ] as const
        ).map(([key, label, Mark]) => (
          <button
            key={key}
            className={mobile === key ? "on" : ""}
            onClick={() => {
              setMobile(key);
              setLeft(true);
              setRight(true);
              setFocus(false);
            }}
          >
            <Mark size={17} />
            {label}
          </button>
        ))}
        <button onClick={() => go("projects")}>
          <LayoutGrid size={17} />
          Projects
        </button>
      </div>
      <footer>
        <button onClick={() => go("settings")}>
          <span className={"dot " + (!user.runner ? "off" : "")} />
          {user.runner ? "Sandbox enabled" : "Sandbox disabled"}
        </button>
        <span className="sep" />
        <button onClick={() => go("agents")}>
          <Workflow size={14} />
          {active
            ? last?.progress + "% complete"
            : last?.status === "completed"
              ? "Workflow complete"
              : last?.status || "Ready"}
        </button>
        <div className="grow" />
        <button
          onClick={() => {
            setTerm(!term);
            setTall(false);
          }}
        >
          <SquareTerminal size={14} />
          Terminal
        </button>
        <span>{position}</span>
        <span>UTF-8</span>
        <span>
          {file.endsWith(".py") ? (
            <>
              <FileMark file={file} /> Python 3.12
            </>
          ) : (
            file.split(".").at(-1)
          )}
        </span>
      </footer>
      <Preview
        key={p.id + "-" + p.revision}
        project={p}
        visible={preview}
        close={() => showPreview(false)}
        refresh={refresh}
        cancel={cancel}
      />
      {showPage && (
        <Pages
          key={page}
          {...{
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
          }}
        />
      )}
      {(err || info) && (
        <div
          role="alert"
          className={"toast " + (err ? "error" : "")}
          onClick={() => {
            error("");
            message("");
          }}
        >
          {err || info}
          <X size={16} />
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
