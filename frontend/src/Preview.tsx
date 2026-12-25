import { useState, useEffect, useRef } from "react";
import {
  Maximize2,
  Minimize2,
  Play,
  RotateCcw,
  Square,
  Terminal,
  X,
  ArrowUp,
} from "lucide-react";
import { api, type Project } from "./api";
import { Icon } from "./Elements";

type Props = {
  project: Project;
  visible: boolean;
  close: () => void;
  refresh: () => Promise<unknown>;
  cancel: () => void;
};
export default function Preview({
  project: p,
  visible,
  close,
  refresh,
  cancel,
}: Props) {
  const main = p.files["main.py"] || "";
  const example = main.match(/attendance\(\s*(\d+)\s*,\s*(\d+)\s*\)/);
  const calculator =
    !!example &&
    /def attendance\(|from attendance import attendance/.test(main);
  const prompts = Object.values(p.files)
    .flatMap((src) =>
      Array.from(src.matchAll(/\binput\(\s*["']([^"'\n]+)["']/g), (m) => m[1]),
    )
    .slice(0, 5);
  const [mode, setMode] = useState(calculator);
  const [total, setTotal] = useState(example?.[2] || "20");
  const [present, setPresent] = useState(example?.[1] || "18");
  const [stdin, setStdin] = useState("");
  const [line, setLine] = useState("");
  const [error, setError] = useState("");
  const [full, setFull] = useState(false);
  const [busy, setBusy] = useState(false);
  const [rid, setRid] = useState("");
  const [submitted, setSubmitted] = useState("");
  const out = useRef<HTMLPreElement>(null);
  const url = "projects/" + p.id;
  const active = !!p.active;
  const run = p.runs.find((r) => r.id === rid);
  const log = run?.logs[0];
  const result = log?.output.match(/Attendance: ([\d.]+)%/)?.[1];
  const key = mode ? present + "/" + total : "script:" + stdin;
  const invalid =
    mode &&
    (!/^\d+$/.test(total) ||
      !/^\d+$/.test(present) ||
      +total < 1 ||
      +total > 1000000 ||
      +present > +total);
  useEffect(() => {
    if (out.current) out.current.scrollTop = out.current.scrollHeight;
  }, [log?.output]);
  useEffect(() => {
    if (!visible) return;
    function esc(e: KeyboardEvent) {
      if (e.key === "Escape") close();
    }
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [visible, close]);
  if (!visible) return null;
  async function launch() {
    if (active || busy || invalid) return;
    setBusy(true);
    setError("");
    setLine("");
    try {
      const next = await api<{ id: string }>(url + "/workflows", {
        action: "run",
        revision: p.revision,
        prompt: mode
          ? "Calculate attendance · " + present + " of " + total
          : "Run Python script",
        ...(mode
          ? { attendance: [+present, +total] }
          : { interactive: true, stdin }),
      });
      setRid(next.id);
      setSubmitted(key);
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function send() {
    setError("");
    try {
      await api(url + "/runs/" + rid + "/input", { text: line });
      setLine("");
    } catch (e) {
      setError((e as Error).message);
    }
  }
  const running = active && rid === p.active;
  const success = run?.status === "completed";
  return (
    <div className="overlay">
      <section
        role="dialog"
        aria-label="Run preview"
        className={"dialog preview scroll " + (full ? "wide" : "")}
      >
        <div className="dialoghead">
          <Terminal className="violet" size={19} />
          <h2>Run preview</h2>
          <div className="grow" />
          <Icon
            label={full ? "Restore preview" : "Full screen"}
            onClick={() => setFull(!full)}
          >
            {full ? <Minimize2 /> : <Maximize2 />}
          </Icon>
          <Icon label="Close preview" onClick={close}>
            <X />
          </Icon>
        </div>
        <div className="body stack">
          <div className="row">
            <h3 className="truncate">{p.name}</h3>
            <span className="grow" />
            {calculator && (
              <button
                className="link"
                disabled={active || busy}
                onClick={() => setMode(!mode)}
              >
                {mode ? "Run original script" : "Calculator form"}
              </button>
            )}
          </div>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              launch();
            }}
          >
            <div className="previewBox stack">
              <strong>1 · Input</strong>
              {mode ? (
                <>
                  <div className="counts">
                    <label>
                      Total classes
                      <input
                        type="number"
                        min="1"
                        max="1000000"
                        required
                        value={total}
                        disabled={active || busy}
                        onChange={(e) => setTotal(e.target.value)}
                      />
                    </label>
                    <label>
                      Classes attended
                      <input
                        type="number"
                        min="0"
                        max={total}
                        required
                        value={present}
                        disabled={active || busy}
                        onChange={(e) => setPresent(e.target.value)}
                      />
                    </label>
                  </div>
                  {invalid ? (
                    <span className="red">
                      Use whole numbers. Total must be 1 to 1,000,000 and
                      attended must be between zero and total.
                    </span>
                  ) : (
                    <p className="hint">
                      Runs attendance({present}, {total}) in your saved Python
                      code.
                    </p>
                  )}
                </>
              ) : (
                <>
                  <label>
                    Program input (optional)
                    <textarea
                      rows={3}
                      maxLength={4096}
                      disabled={active || busy}
                      value={stdin}
                      onChange={(e) => setStdin(e.target.value)}
                      placeholder="One answer per line, or respond live below"
                    />
                  </label>
                  <p className="hint">
                    {prompts.length
                      ? "Detected prompts · " + prompts.join(" · ")
                      : ["fastapi", "flask"].includes(p.kind)
                        ? "This API runs a health check and exits. Export it to serve the web API locally."
                        : "Leave blank for scripts that need no input."}{" "}
                    Avoid secrets. Programs can print answers to saved logs.
                  </p>
                </>
              )}
              {running ? (
                <button type="button" className="stop" onClick={cancel}>
                  <Square size={14} />
                  Stop
                </button>
              ) : (
                <button
                  className="primary"
                  disabled={busy || active || invalid}
                >
                  {rid ? <RotateCcw size={15} /> : <Play size={15} />}{" "}
                  {busy
                    ? "Starting…"
                    : mode
                      ? "Calculate attendance"
                      : rid
                        ? "Restart"
                        : "Run script"}
                </button>
              )}
            </div>
          </form>
          <div className="previewBox stack" aria-live="polite">
            <div className="row">
              <strong>2 · Output</strong>
              <span className="grow" />
              <span className={success ? "mint" : "muted"}>
                {running ? "Running…" : run?.status}
              </span>
            </div>
            {submitted !== key || !run ? (
              <p>
                {mode
                  ? "Click Calculate attendance to see your percentage."
                  : "Click Run script to see program output."}
              </p>
            ) : (
              <>
                {mode && success && result && (
                  <div className="percentage">
                    <span>{result}%</span>
                    <progress value={+result} max={100} />
                    <p>
                      {present} attended out of {total} classes
                    </p>
                  </div>
                )}
                {(!mode || !success || !result) && (
                  <pre ref={out}>
                    {log?.output || run.summary || "Starting isolated Python…"}
                  </pre>
                )}
                {!success && !running && <p>{run.summary}</p>}
                {running && !mode && (
                  <form
                    className="row"
                    onSubmit={(e) => {
                      e.preventDefault();
                      send();
                    }}
                  >
                    <input
                      className="grow"
                      style={{ width: 0 }}
                      aria-label="Live input"
                      maxLength={1024}
                      value={line}
                      onChange={(e) => setLine(e.target.value)}
                      placeholder="Type an answer and press Enter"
                    />
                    <button className="primary">
                      <ArrowUp size={15} />
                      Send
                    </button>
                  </form>
                )}
              </>
            )}
          </div>
          {error && (
            <div className="red" role="alert">
              {error}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
