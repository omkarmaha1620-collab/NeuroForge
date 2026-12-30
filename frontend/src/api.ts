export type User = {
  id: string;
  email: string | null;
  guest: boolean;
  model: string | null;
  github: boolean;
  runner: boolean;
  retries: number;
  budget: number;
};
export type Short = {
  id: string;
  name: string;
  description: string;
  active: string | null;
  revision: number;
  kind: string;
  updated: string;
};
export type Task = {
  role: string;
  status: string;
  elapsed_ms: number;
  detail: string;
};
export type Test = {
  passed: number;
  failed: number;
  coverage: number | null;
  cases: { name: string; status: string }[];
};
export type Log = {
  command: string;
  output: string;
  exit_code: number | null;
  elapsed_ms: number;
};
export type Run = {
  id: string;
  prompt: string;
  action: string;
  provider: string;
  status: string;
  summary: string;
  progress: number;
  revision: number;
  created: string;
  tokens: number;
  attempts: number;
  logs: Log[];
  tasks: Task[];
  tests: Test[];
  repairs: {
    diff: string;
    explanation: string;
    error: string;
    outcome: string;
    before: number;
    after: number;
  }[];
  plans: {
    plan: { architecture: string; steps: { id: number; task: string }[] };
  }[];
  requirements: { specification: { acceptance: string[] } }[];
};
export type Project = Short & {
  files: Record<string, string>;
  runs: Run[];
  analysis: {
    languages?: string[];
    frameworks?: string[];
    symbols?: {
      name: string;
      line: number;
      path: string;
      calls: string[];
      description: string;
    }[];
    review?: string[];
    dependencies?: string[];
  };
  findings: {
    path: string;
    line: number;
    severity: string;
    message: string;
    fix: string;
  }[];
  versions: { number: number; created: string; message: string }[];
  github?: { repository: string; branch: string; pull_url: string };
};
export type Page =
  | "home"
  | "login"
  | "register"
  | "projects"
  | "new"
  | "import"
  | "github"
  | "settings"
  | "history"
  | "security"
  | "agents"
  | "tests"
  | "debug"
  | "review"
  | "file"
  | "search"
  | "help"
  | "logs"
  | "workspace";
export const titles: Record<Page, string> = {
  workspace: "Workspace",
  home: "NeuroForge",
  login: "Sign in",
  register: "Create account",
  projects: "Projects",
  new: "New project",
  import: "Import project",
  github: "GitHub",
  settings: "Settings",
  history: "Project history",
  security: "Security report",
  agents: "Agent activity",
  tests: "Test results",
  debug: "Debugging history",
  review: "Code review",
  file: "New file",
  search: "Search project",
  help: "Workspace guide",
  logs: "Execution logs",
};
export async function api<T>(
  path: string,
  data?: unknown,
  method?: string,
): Promise<T> {
  const raw = data instanceof FormData;
  const res = await fetch("/api/" + path, {
    method: method ?? (data !== undefined ? "POST" : "GET"),
    headers: {
      "X-NeuroForge": "1",
      ...(!raw && data !== undefined
        ? { "Content-Type": "application/json" }
        : {}),
    },
    body: raw ? data : JSON.stringify(data),
  });
  const body = await res
    .json()
    .catch(() => ({ detail: "The server did not return JSON." }));
  if (!res.ok) throw new Error(body.detail || "Request failed");
  return body;
}
export const lastTest = (p: Project) =>
  p.runs.find((r) => r.tests.length)?.tests.at(-1);
export function actionFor(prompt: string, model: boolean) {
  if (model) return "edit";
  if (/debug|repair|fix/i.test(prompt)) return "debug";
  if (/secur|secret/i.test(prompt)) return "security";
  if (/test|coverage/i.test(prompt)) return "test";
  if (/\brun\b|execute/i.test(prompt)) return "run";
  if (/review|quality/i.test(prompt)) return "review";
  return "explain";
}
export const date = (iso: string) =>
  new Date(iso + "Z").toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
export const pretty = (ms: number) =>
  ms < 1000 ? ms + " ms" : (ms / 1000).toFixed(1) + "s";
export const first = (p: Project) =>
  "main.py" in p.files
    ? "main.py"
    : Object.keys(p.files).find((f) => f.endsWith(".py")) ||
      Object.keys(p.files)[0] ||
      "";
