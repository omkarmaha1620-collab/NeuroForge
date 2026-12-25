import { useState, type ReactNode } from "react";
import {
  ChevronDown,
  ChevronRight,
  FileText,
  Folder,
  FolderOpen,
  FileCode2,
  GitBranch,
  Info,
  Check,
  LoaderCircle,
  X,
  CircleDashed,
} from "lucide-react";

export function Icon({
  label,
  children,
  onClick,
  active,
  className = "",
  disabled = false,
}: {
  label: string;
  children: ReactNode;
  onClick: () => void;
  active?: boolean;
  className?: string;
  disabled?: boolean;
}) {
  return (
    <button
      disabled={disabled}
      aria-label={label}
      title={label}
      className={"icon " + className + (active ? " active" : "")}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
export function Status({ state }: { state?: string }) {
  if (state === "completed" || state === "passed")
    return <Check size={15} className="mint" />;
  if (state === "failed" || state === "error")
    return <X size={15} className="red" />;
  if (state === "running")
    return <LoaderCircle size={15} className="spin violet" />;
  return <CircleDashed size={14} className="muted" />;
}
export function FileMark({ file }: { file: string }) {
  if (file.endsWith(".py"))
    return (
      <svg
        width="16"
        height="16"
        viewBox="0 0 32 32"
        fill="none"
        aria-hidden="true"
      >
        <path
          fill="#639FE2"
          d="M16 1C8 1 8 4 8 7v3h8v1H5c-6 0-6 13 0 13h2v-4a5 5 0 0 1 5-5h8a4 4 0 0 0 4-4V6c0-3-2-5-8-5"
        />
        <circle cx="12" cy="5" r="1.6" fill="#142638" />
        <g transform="rotate(180 16 16)">
          <path
            fill="#F5CA61"
            d="M16 1C8 1 8 4 8 7v3h8v1H5c-6 0-6 13 0 13h2v-4a5 5 0 0 1 5-5h8a4 4 0 0 0 4-4V6c0-3-2-5-8-5"
          />
          <circle cx="12" cy="5" r="1.6" fill="#433b26" />
        </g>
      </svg>
    );
  if (file.endsWith(".md")) return <Info color="#64baff" size={16} />;
  if (file.endsWith(".txt")) return <FileText color="#95a3ba" size={16} />;
  if (file === ".gitignore") return <GitBranch color="#ef835f" size={16} />;
  return <FileCode2 size={16} color="#a89ae5" />;
}
export function Tree({
  paths,
  active,
  open,
  level = 0,
  prefix = "",
}: {
  paths: string[];
  active: string;
  open: (path: string) => void;
  level?: number;
  prefix?: string;
}) {
  const [closed, setClosed] = useState<string[]>([]);
  const dirs = Array.from(
    new Set(paths.filter((p) => p.includes("/")).map((p) => p.split("/")[0])),
  ).sort();
  return (
    <>
      {dirs.map((dir) => {
        const hidden = closed.includes(dir);
        return (
          <div key={dir}>
            <button
              className="tree dir"
              onClick={() =>
                setClosed(
                  hidden ? closed.filter((d) => d !== dir) : [...closed, dir],
                )
              }
              style={{ paddingLeft: 12 + level * 15 }}
            >
              {hidden ? <ChevronRight size={14} /> : <ChevronDown size={14} />}
              {hidden ? <Folder size={16} /> : <FolderOpen size={16} />}
              {dir}
            </button>
            {!hidden && (
              <Tree
                level={level + 1}
                paths={paths
                  .filter((p) => p.startsWith(dir + "/"))
                  .map((p) => p.slice(dir.length + 1))}
                active={active}
                prefix={prefix + dir + "/"}
                open={open}
              />
            )}
          </div>
        );
      })}
      {paths
        .filter((p) => !p.includes("/"))
        .sort()
        .map((f) => (
          <button
            key={f}
            title={prefix + f}
            onClick={() => open(prefix + f)}
            className={"tree " + (active === prefix + f ? "selected" : "")}
            style={{ paddingLeft: 33 + level * 15 }}
          >
            <FileMark file={f} />
            <span className="truncate">{f}</span>
          </button>
        ))}
    </>
  );
}
