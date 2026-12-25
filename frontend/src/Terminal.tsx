import { useEffect, useRef, useState } from "react";
import {
  Bug,
  ChevronDown,
  FlaskConical,
  Maximize2,
  Minimize2,
  SquareTerminal,
  Trash2,
  ExternalLink,
} from "lucide-react";
import { type Project, type Page, lastTest } from "./api";
import { Icon, Status } from "./Elements";
export default function Terminal({
  p,
  go,
  expanded,
  toggle,
  close,
}: {
  p: Project;
  go: (page: Page) => void;
  expanded: boolean;
  toggle: () => void;
  close: () => void;
}) {
  const [tab, setTab] = useState("Terminal");
  const [cleared, setCleared] = useState("");
  const r = p.runs[0];
  const log = r?.logs.at(-1);
  const test = lastTest(p);
  const debug = p.runs.flatMap((r) => r.repairs);
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest" });
  }, [log?.output, tab]);
  const lines = log?.output.trim().split("\n") || [];
  const showSample = r?.action === "sample" && !expanded;
  const sample = lines.filter(
    (l) =>
      l.startsWith("$") || l.includes(" PASSED ") || l.includes(" passed,"),
  );
  const terminal = showSample
    ? [sample[0], ...sample.slice(1, 5), sample.at(-1)]
    : lines;
  return (
    <section className={"term " + (expanded ? "expanded" : "")}>
      <div className="termhead">
        {["Terminal", "Tests", "Debug"].map((label, i) => {
          const Mark = [SquareTerminal, FlaskConical, Bug][i];
          return (
            <button
              key={label}
              className={tab === label ? "current" : ""}
              onClick={() => setTab(label)}
            >
              <Mark size={15} />
              {label}
              {i === 1 && !!test && (
                <span className={"counter " + (test.failed ? "failure" : "")}>
                  {test.passed + test.failed}
                </span>
              )}
            </button>
          );
        })}
        <div className="grow" />
        <Icon
          label="Open full report"
          onClick={() =>
            go(
              tab === "Terminal" ? "logs" : tab === "Tests" ? "tests" : "debug",
            )
          }
        >
          <ExternalLink />
        </Icon>
        {tab === "Terminal" && (
          <Icon label="Clear terminal view" onClick={() => setCleared(r?.id)}>
            <Trash2 />
          </Icon>
        )}
        <Icon
          label={expanded ? "Restore terminal" : "Maximize terminal"}
          onClick={toggle}
        >
          {expanded ? <Minimize2 /> : <Maximize2 />}
        </Icon>
        <Icon label="Hide terminal" onClick={close}>
          <ChevronDown />
        </Icon>
      </div>
      <div className="output scroll">
        {tab === "Terminal" ? (
          <>
            {cleared !== r?.id &&
              (!log ? (
                <div className="muted">
                  {p.active
                    ? "Waiting for the runner…"
                    : r?.summary || "Run or test your project to see output."}
                </div>
              ) : (
                terminal.map((raw, i) => {
                  const line = raw || "";
                  const pass = line.includes(" PASSED ");
                  const summary =
                    line.includes(" passed") && line.startsWith("=");
                  if (line.startsWith("$"))
                    return (
                      <div key={i} className="prompt">
                        <b>❯</b> {line.slice(2)}
                        {showSample && <span>Recorded demo</span>}
                      </div>
                    );
                  if (pass)
                    return (
                      <div key={i} className="testline">
                        <span>{line.split(" PASSED")[0]}</span>
                        <em>PASSED</em>
                        <span className="dim">
                          {showSample ? "" : line.split("PASSED")[1]?.trim()}
                        </span>
                      </div>
                    );
                  return (
                    <div
                      key={i}
                      className={
                        summary
                          ? "mint"
                          : /FAILED|ERROR|Error:/.test(line)
                            ? "red"
                            : ""
                      }
                    >
                      {summary
                        ? line.replace(/^=+|=+$/g, "").trim() +
                          (showSample
                            ? " · " + test?.coverage + "% coverage"
                            : "")
                        : line}
                    </div>
                  );
                })
              ))}
            {!p.active && (
              <div className="prompt">
                <b>❯</b> <span className="cursor" />
              </div>
            )}
          </>
        ) : tab === "Tests" ? (
          test ? (
            test.cases.map((c) => (
              <div key={c.name} className="flex gap-2 items-center">
                <Status state={c.status} />
                {c.name}
              </div>
            ))
          ) : (
            "No tests recorded."
          )
        ) : debug.length ? (
          debug.map((d, i) => (
            <div key={i}>
              {d.explanation} · {d.outcome}
            </div>
          ))
        ) : (
          "No repair attempts yet. Use Debug to check for failures."
        )}
        <div ref={bottom} />
      </div>
    </section>
  );
}
