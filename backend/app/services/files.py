import difflib
import io
import re
import stat
from pathlib import PurePosixPath
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from sqlalchemy import select, update

from ..db import Project, ProjectFile, ProjectVersion, TestCase

MAX_TOTAL = 2_000_000
MAX_FILE = 200_000
MAX_COUNT = 180
ALLOWED = {
    ".py",
    ".md",
    ".txt",
    ".json",
    ".toml",
    ".yml",
    ".yaml",
    ".css",
    ".html",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".sql",
    ".ini",
    ".rst",
    ".csv",
    ".gitignore",
    ".cfg",
    ".go",
    ".rs",
    ".sh",
}


def valid_path(name):
    parts = name.split("/")
    if not re.fullmatch(r"[a-zA-Z0-9_. /-]{1,180}", name) or len(parts) > 12:
        raise ValueError("Invalid path characters or depth.")
    for segment in parts:
        if (
            not segment
            or segment.rstrip(" .") != segment
            or segment.lower() in {".git", ".venv", "node_modules", "__pycache__"}
            or segment.lower().startswith(".env")
            or re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", segment, re.IGNORECASE)
        ):
            raise ValueError(f"Unsafe path: {name}")
    return name


def supported(name):
    path = PurePosixPath(name)
    return path.suffix.lower() in ALLOWED or path.name in {
        "Dockerfile",
        "LICENSE",
        "Makefile",
        ".gitignore",
    }


def test_path(name):
    f = PurePosixPath(name.lower())
    return (
        "tests" in f.parts
        or "test" in f.parts
        or f.name.startswith("test")
        or f.name.endswith("_test.py")
        or f.name
        in ("conftest.py", "pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml", ".coveragerc")
    )


def validate(files):
    if not files or len(files) > MAX_COUNT:
        raise ValueError("Project must contain 1 to 180 supported files.")
    paths = set()
    total = 0
    for name, content in files.items():
        valid_path(name)
        size = len(content.encode())
        total += size
        if not supported(name) or "\x00" in content or size > MAX_FILE or name.lower() in paths:
            raise ValueError(f"Unsupported, duplicate or oversized file: {name}")
        paths.add(name.lower())
    if total > MAX_TOTAL or any(
        str(p) in paths for path in paths for p in PurePosixPath(path).parents
    ):
        raise ValueError("Project too large or conflicting file paths.")
    return files


def unpack(raw, github=False):
    result = {}
    skipped = []
    try:
        with ZipFile(io.BytesIO(raw)) as z:
            if len(z.infolist()) > 500:
                raise ValueError("Too many archive members.")
            total = 0
            for item in z.infolist():
                entry = item.orig_filename.replace("\\", "/")
                name = valid_path(entry.removesuffix("/"))
                mode = item.external_attr >> 16
                if stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR) or item.flag_bits & 1:
                    raise ValueError("Links, devices and encrypted entries are forbidden.")
                if entry.endswith("/"):
                    continue
                if not supported(name):
                    skipped.append(name)
                    continue
                total += item.file_size
                if (
                    total > MAX_TOTAL
                    or item.file_size > MAX_FILE
                    or name in result
                    or item.file_size > max(4096, item.compress_size * 150)
                ):
                    raise ValueError("Unsafe archive size, ratio or duplicate.")
                result[name] = z.read(item).decode("utf-8-sig")
    except (BadZipFile, UnicodeDecodeError, NotImplementedError, RuntimeError) as exc:
        raise ValueError("Expected a valid ZIP of UTF-8 source files.") from exc
    roots = {p.split("/")[0] for p in result}
    if (
        len(roots) == 1
        and all("/" in p for p in result)
        and (github or next(iter(roots)) not in {"src", "tests", "app"})
    ):
        result = {p.split("/", 1)[1]: v for p, v in result.items()}
    return validate(result), skipped


def archive(files):
    buf = io.BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as z:
        for name, content in validate(files).items():
            z.writestr(name, content)
    return buf.getvalue()


def sources(db, pid):
    return {
        f.path: f.content
        for f in db.scalars(
            select(ProjectFile).where(ProjectFile.project_id == pid).order_by(ProjectFile.path)
        )
    }


def diff(before, after):
    return "".join(
        "".join(
            difflib.unified_diff(
                before.get(path, "").splitlines(True),
                after.get(path, "").splitlines(True),
                "a/" + path,
                "b/" + path,
            )
        )
        for path in sorted(set(before) | set(after))
    )


def save(db, p, files, message, run=None):
    from .intelligence import index

    validate(files)
    revision = p.revision
    changed = db.execute(
        update(Project)
        .where(Project.id == p.id, Project.revision == revision, Project.active == run)
        .values(revision=revision + 1)
    )
    if not changed.rowcount:
        raise ValueError("Project changed or locked. Reload to continue.")
    old = {
        t.path: t.content for t in db.scalars(select(TestCase).where(TestCase.project_id == p.id))
    }
    if any(files.get(f) != v for f, v in old.items()):
        raise ValueError("Existing tests and test configuration are protected.")
    db.query(ProjectFile).filter_by(project_id=p.id).delete()
    for path, content in files.items():
        db.add(ProjectFile(project_id=p.id, path=path, content=content))
        if test_path(path) and path not in old:
            db.add(TestCase(project_id=p.id, path=path, content=content))
    db.add(ProjectVersion(project_id=p.id, number=revision + 1, files=files, message=message))
    p.analysis = index(db, p.id, files)
    db.flush()
