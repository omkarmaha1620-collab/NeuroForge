import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowUp,
  Bot,
  Check,
  ChevronDown,
  ChevronRight,
  Clock3,
  Copy,
  FileCode,
  Plus,
  Sparkles,
  Square,
  X,
} from "lucide-react";
import {
  type Project,
  type Page,
  type Run,
  type User,
  actionFor,
  pretty,
} from "./api";
import { Icon, Status } from "./Elements";

export type Props = {
  p: Project;
  user: User;
  go: (page: Page) => void;
  start: (action: string, prompt?: string) => void;
  model: boolean;
  setModel: (v: boolean) => void;
  cancel: () => void;
  avatar: string;
};
export default function Assistant({
  p,
  user,
  go,
  start,
  model,
  setModel,
  cancel,
  avatar,
}: Props) {
  const [prompt, setPrompt] = useState("");
  const [context, setContext] = useState("");
  const [menu, setMenu] = useState("");
  const [all, setAll] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const latest = p.runs[0];
  useEffect(() => {
    if (!all) bottom.current?.scrollIntoView({ block: "end" });
  }, [latest?.id, latest?.status, latest?.progress, all]);
  function send() {
    if (!prompt.trim() || p.active) return;
    const action = p.revision ? actionFor(prompt, model) : "generate";
    start(
      context && action === "explain" ? "explain" : action,
      prompt + (context ? " · " + context : ""),
    );
    setPrompt("");
    setContext("");
    setMenu("");
  }
  return (
    <aside className="assistant pane">
      <div className="panehead">
        <Sparkles size={18} className="violet" fill="#aa8afb33" />
        Forge Assistant
        <div className="grow" />
        <Icon
          label="Conversation history"
          onClick={() => setAll(!all)}
          active={all}
        >
          <Clock3 />
        </Icon>
        <Icon label="New project" onClick={() => go("new")}>
          <Plus />
        </Icon>
      </div>
      <div className="conversation scroll">
        {all && <p className="hint">Recent conversations · {p.runs.length}</p>}
        {!latest && (
          <div className="emptychat">
            <Sparkles />
            <strong>What should we build?</strong>
            <p>
              Describe your project or ask about its files. Demo mode supports
              template generation, test runs, reviews and selected repairs.
            </p>
          </div>
        )}
        {(all ? [...p.runs].reverse() : p.runs.slice(0, 1)).map((r) => (
          <Exchange
            key={r.id}
            r={r}
            p={p}
            go={go}
            avatar={avatar}
            start={start}
          />
        ))}
        <div ref={bottom} />
      </div>
      <div className="compose">
        {menu && (
          <div className="floatmenu scroll">
            {menu === "files" ? (
              Object.keys(p.files).map((f) => (
                <button
                  key={f}
                  onClick={() => {
                    setContext(f);
                    setMenu("");
                    input.current?.focus();
                  }}
                >
                  <FileCode size={15} />
                  {f}
                </button>
              ))
            ) : (
              <>
                <button
                  onClick={() => {
                    setModel(false);
                    setMenu("");
                  }}
                >
                  <Bot size={15} />
                  Deterministic demo{!model && <Check size={15} />}
                </button>
                {user.model ? (
                  <button
                    onClick={() => {
                      setModel(true);
                      setMenu("");
                    }}
                  >
                    {user.model}
                    {model && <Check size={15} />}
                  </button>
                ) : (
                  <button
                    onClick={() => {
                      setMenu("");
                      go("settings");
                    }}
                  >
                    Configure a model <ArrowRight size={14} />
                  </button>
                )}
              </>
            )}
          </div>
        )}
        {context && (
          <button className="chip" onClick={() => setContext("")}>
            {context}
            <X size={12} />
          </button>
        )}
        <textarea
          aria-label="Ask Forge"
          placeholder="Ask Forge to build or change anything..."
          value={prompt}
          ref={input}
          onChange={(e) => setPrompt(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              send();
            }
          }}
        />
        <div className="flex items-center gap-2">
          <Icon
            label="Add file context"
            disabled={!Object.keys(p.files).length}
            onClick={() => setMenu(menu === "files" ? "" : "files")}
          >
            <Plus />
          </Icon>
          <button
            className="mode"
            onClick={() => setMenu(menu === "mode" ? "" : "mode")}
          >
            {model ? user.model : "Demo mode"} <ChevronDown size={13} />
          </button>
          <div className="grow" />
          {p.active ? (
            <Icon label="Cancel workflow" onClick={cancel} className="send">
              <Square size={14} fill="currentColor" />
            </Icon>
          ) : (
            <Icon
              label="Send prompt"
              onClick={send}
              className="send"
              disabled={!prompt.trim()}
            >
              <ArrowUp />
            </Icon>
          )}
        </div>
      </div>
    </aside>
  );
}

function Exchange({
  r,
  p,
  go,
  avatar,
  start,
}: {
  r: Run;
  p: Project;
  go: Props["go"];
  avatar: string;
  start: Props["start"];
}) {
  const generate = ["generate", "sample", "edit"].includes(r.action);
  const active = ["queued", "running"].includes(r.status);
  const [copied, setCopied] = useState(false);
  const test = r.tests.at(-1);
  const code = r.tasks.find((t) => t.role === "Coding");
  const groups: [string, string, Page, string][] = [
    ["Planning", "Plan project structure", "agents", ""],
    [
      "Coding",
      "Generate code",
      "review",
      code?.detail.match(/\d+ files/)?.[0] || "",
    ],
    ["Execution", "Run script", "logs", ""],
    ["Debugging", "Repair source", "debug", ""],
    ["Testing", "Run tests", "tests", test ? test.passed + " passed" : ""],
    [
      "Security",
      "Security scan",
      "security",
      r.revision === p.revision ? p.findings.length + " issues" : "",
    ],
    ["Documentation", "Write documentation", "agents", ""],
  ];
  const time = r.tasks.find((t) => t.role === "Orchestrator")?.elapsed_ms;
  const successful = r.status === "completed";
  return (
    <article className="exchange">
      <div className="by">
        <span className="avatar small">{avatar}</span>You
      </div>
      <div className="question">{r.prompt}</div>
      <div className="by">
        <span className="assistant-logo">
          <img src="/mark.svg" alt="" />
        </span>
        NeuroForge
        <span className="sub">
          {r.action === "sample"
            ? "Recorded demo"
            : r.provider === "demo"
              ? "Demo"
              : "Model"}
        </span>
      </div>
      {generate && (
        <>
          <p>
            {successful
              ? r.summary
              : active
                ? "Preparing your project and checking each step."
                : "The workflow stopped before delivery."}
          </p>
          <div className="timeline">
            {groups.map(([role, label, page, detail]) => {
              const task = [...r.tasks].reverse().find((t) => t.role === role);
              if (role === "Debugging" && !task) return null;
              return (
                <button key={role} onClick={() => go(page)}>
                  <span className={"step " + task?.status}>
                    <Status state={task?.status} />
                  </span>
                  {label}
                  <span className="grow" />
                  <span className="sub">{detail}</span>
                  <ChevronRight size={13} />
                </button>
              );
            })}
          </div>
        </>
      )}
      {active ? (
        <div className="working">
          <div className="flex justify-between">
            <span>{r.tasks.at(-1)?.role || "Queued"}</span>
            {r.progress}%
          </div>
          <p role="status">{r.tasks.at(-1)?.detail}</p>
          <progress max={100} value={r.progress} />
        </div>
      ) : (
        <>
          {successful && generate ? (
            <>
              <div className="success">
                <span className="dot" />
                Build complete{" "}
                <span className="sub">{time ? pretty(time) : ""}</span>
              </div>
              {test && (
                <p>
                  All {test.passed} tests passed.{" "}
                  {test.coverage !== null && <b>{test.coverage}% measured coverage. </b>}
                  {r.revision === p.revision
                    ? "Your project is ready to run."
                    : "This result is for v" + r.revision + "."}
                </p>
              )}
            </>
          ) : (
            <p className={successful ? "" : "red"}>{r.summary}</p>
          )}
          {r.status === "interrupted" && (
            <button
              className="link"
              onClick={() => start(p.revision ? "debug" : "generate", r.prompt)}
            >
              Resume from checkpoint <ArrowRight />
            </button>
          )}
          <div className="chat-actions">
            {(test || !successful) && (
              <button
                className="link"
                onClick={() => go(successful ? "tests" : "logs")}
              >
                {successful ? "View test report" : "Inspect logs"}{" "}
                <ArrowRight size={14} />
              </button>
            )}
            <div className="grow" />
            <Icon
              label={copied ? "Copied" : "Copy response"}
              onClick={async () => {
                await navigator.clipboard.writeText(r.summary);
                setCopied(true);
                setTimeout(() => setCopied(false), 1400);
              }}
            >
              {copied ? <Check /> : <Copy />}
            </Icon>
          </div>
        </>
      )}
    </article>
  );
}
