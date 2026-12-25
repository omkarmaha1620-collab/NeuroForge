"""Local repository analysis, with no imports from the inspected tree."""

import ast
import math
import re
from collections import Counter
from pathlib import PurePosixPath

from sqlalchemy import select

from ..db import ProjectMemory

LANG = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "React",
    ".java": "Java",
    ".sql": "SQL",
    ".html": "HTML",
    ".css": "CSS",
    ".rs": "Rust",
    ".go": "Go",
}
GROUPS = [
    "create insert add post register",
    "delete remove destroy",
    "get read list fetch select",
    "update modify edit put patch",
    "user account auth login password",
    "test check assert pytest",
    "task todo item",
    "db database sqlite sql storage",
    "attendance present percentage absent",
]
ALIASES = {word: g.split()[0] for g in GROUPS for word in g.split()}


def vector(source):
    words = re.findall("[a-z]{2,}", re.sub("([a-z])([A-Z])", r"\1 \2", source).lower())
    counts = Counter(ALIASES.get(w, w) for w in words)
    norm = math.sqrt(sum(n * n for n in counts.values())) or 1
    return {w: round(n / norm, 5) for w, n in counts.most_common(400)}


def search(db, pid, query):
    q = vector(query)
    rows = db.scalars(select(ProjectMemory).where(ProjectMemory.project_id == pid))
    scores = [
        {
            "path": r.path,
            "summary": r.summary,
            "score": round(sum(v * r.embedding.get(k, 0) for k, v in q.items()), 4),
        }
        for r in rows
    ]
    return sorted(scores, key=lambda r: -r["score"])[:12]


def index(db, pid, files):
    db.query(ProjectMemory).filter_by(project_id=pid).delete()
    langs, imports, symbols, issues, seen = set(), set(), [], [], {}
    for path, src in files.items():
        ext = PurePosixPath(path).suffix
        if ext in LANG:
            langs.add(LANG[ext])
        names = []
        doc = ""
        if ext == ".py":
            try:
                tree = ast.parse(src)
                doc = ast.get_docstring(tree) or ""
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        imports.update(a.name.split(".")[0] for a in node.names)
                    if isinstance(node, ast.ImportFrom) and node.module:
                        imports.add(node.module.split(".")[0])
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        names.append(node.name)
                        body = list(ast.walk(node))
                        calls = sorted(
                            {ast.unparse(n.func)[:80] for n in body if isinstance(n, ast.Call)}
                        )[:20]
                        complexity = 1 + sum(
                            isinstance(n, (ast.If, ast.While, ast.For, ast.Try, ast.BoolOp))
                            for n in body
                        )
                        symbols.append(
                            dict(
                                name=node.name,
                                path=path,
                                line=node.lineno,
                                calls=calls,
                                complexity=complexity,
                                description=(ast.get_docstring(node) or "")[:250],
                            )
                        )
                        if complexity > 10 or node.end_lineno - node.lineno > 70:
                            issues.append(
                                f"{path}:{node.lineno} Split {node.name} into smaller functions."
                            )
                        signature = ast.dump(ast.Module(body=node.body, type_ignores=[]))
                        if len(node.body) >= 3 and signature in seen:
                            issues.append(
                                f"{path}:{node.lineno} Consider sharing logic with {seen[signature]}."
                            )
                        seen[signature] = node.name
                        if any(
                            isinstance(n, ast.Call)
                            and isinstance(n.func, ast.Attribute)
                            and n.func.attr == "execute"
                            for loop in body
                            if isinstance(loop, ast.For)
                            for n in ast.walk(loop)
                        ):
                            issues.append(
                                f"{path}:{node.lineno} Consider batching database calls inside loops."
                            )
            except (SyntaxError, ValueError, RecursionError, OverflowError) as exc:
                issues.append(f"{path}:{getattr(exc, 'lineno', 1)} {str(exc)[:140]}")
        summary = (doc + " " + ("Defines " + ", ".join(names) if names else src[:130])).strip()[
            :500
        ]
        db.add(
            ProjectMemory(
                project_id=pid,
                path=path,
                summary=summary,
                embedding=vector((path + " ") * 5 + summary + " " + src),
            )
        )
    dependencies = [
        v for v in files.get("requirements.txt", "").splitlines() if v and not v.startswith("#")
    ]
    if not any("test" in p for p in files):
        issues.append("Add independent tests for the public API.")
    return dict(
        languages=sorted(langs),
        frameworks=sorted(
            imports & {"fastapi", "flask", "django", "pytest", "sqlite3", "sqlalchemy"}
        ),
        imports=sorted(imports)[:100],
        dependencies=dependencies[:80],
        symbols=symbols[:250],
        review=issues[:100],
    )


RULES = [
    (
        r"(?i)(password|api[_-]?key|secret|token)\s*=\s*['\"][^'\"]{5,}|gh[pso]_[A-Za-z0-9]{25}|BEGIN [A-Z ]*PRIVATE KEY",
        "high",
        "Possible embedded secret",
        "Remove it, rotate the credential and read from the environment.",
    ),
    (
        r"\b(eval|exec)\s*\(",
        "high",
        "Dynamic code execution",
        "Use an explicit parser and validate the input.",
    ),
    (
        r"\b(shell|debug)\s*=\s*True",
        "high",
        "Unsafe shell or debug option",
        "Disable debug and use explicit command arguments.",
    ),
    (r"verify\s*=\s*False", "high", "TLS checks disabled", "Use certificate verification."),
    (r"\.execute\(\s*f['\"]", "high", "Interpolated SQL", "Bind query parameters separately."),
    (
        r"\b(pickle\.loads?|yaml\.load)\(",
        "medium",
        "Unsafe deserialization",
        "Use a safe loader or JSON.",
    ),
]


def scan(files):
    findings = []
    for path, src in files.items():
        for i, line in enumerate(src.splitlines(), 1):
            for pattern, severity, message, fix in RULES:
                if re.search(pattern, line):
                    findings.append(
                        dict(path=path, line=i, severity=severity, message=message, fix=fix)
                    )
                    if len(findings) >= 100:
                        return findings
    return findings
