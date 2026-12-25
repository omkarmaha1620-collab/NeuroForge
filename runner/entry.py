"""Trusted container entrypoint. No shell, inherited credentials or host mounts."""

import ctypes as c
import errno
import json
import os
from pathlib import Path
import resource
import runpy
import sys


def restrict():
    for resource_id, limit in [
        (resource.RLIMIT_AS, 512 * 1024**2),
        (resource.RLIMIT_CPU, 12),
        (resource.RLIMIT_FSIZE, 4 * 1024**2),
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_NOFILE, 128),
        (resource.RLIMIT_NPROC, 32),
    ]:
        resource.setrlimit(resource_id, (limit, limit))
    # Layer a second filter on Docker's default profile. Threads share one
    # address space and CPU budget. libc falls back to clone on ENOSYS.
    lib = c.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = c.c_void_p
    policy = c.c_void_p(lib.seccomp_init(0x7FFF0000))
    if not policy:
        raise RuntimeError("No seccomp")

    class Match(c.Structure):
        _fields_ = [("arg", c.c_uint), ("op", c.c_uint), ("a", c.c_uint64), ("b", c.c_uint64)]

    def deny(call, error=errno.EPERM, match=None):
        nr = lib.seccomp_syscall_resolve_name(call.encode())
        if nr == -1 or lib.seccomp_rule_add_array(
            policy, 0x50000 | error, nr, int(match is not None), c.byref(match) if match else None
        ):
            raise RuntimeError(f"Cannot filter {call}")

    for call in (
        "fork",
        "vfork",
        "execve",
        "execveat",
        "ptrace",
        "unshare",
        "setns",
        "memfd_create",
        "io_uring_setup",
    ):
        deny(call)
    deny("clone3", errno.ENOSYS)
    deny("clone", match=Match(0, 7, 0x10000, 0))  # CLONE_THREAD
    # Permit only Unix sockets for the asyncio event loop.
    deny("socket", match=Match(0, 1, 1, 0))
    if lib.seccomp_load(policy):
        raise RuntimeError("Failed to enable isolation")
    lib.seccomp_release(policy)


restrict()
request = json.loads(sys.stdin.readline())
root = Path.cwd() / "project"
root.mkdir()
os.chdir(root)
for name, content in request["files"].items():
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Invalid file path")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")

sys.path.insert(0, str(root))
if request["command"] == "run":
    target = next((f for f in ["main.py", "app.py", "src/main.py"] if Path(f).is_file()), None)
    if target is None:
        target = next((str(f) for f in sorted(root.glob("*/__main__.py"))), None)
    if not target:
        sys.exit("No supported entry point. Add main.py, app.py or package/__main__.py.")
    print(f"$ python {target}")
    if request.get("attendance") is not None:
        present, total = request["attendance"]
        namespace = runpy.run_path(target, run_name="__preview__")
        value = namespace["attendance"](present, total)
        print(f"Attendance: {value}%")
    else:
        runpy.run_path(target, run_name="__main__")
elif request["command"] == "test":
    import pytest

    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    print("$ pytest -v --cov=.")
    sys.exit(
        pytest.main(
            [
                "-p",
                "pytest_cov.plugin",
                "-c",
                "/dev/null",
                "--rootdir=.",
                "-v",
                "--tb=short",
                "--color=no",
                "--cov=.",
                "--cov-report=term",
                "--no-header",
                "-p",
                "no:cacheprovider",
                ".",
            ]
        )
    )
else:
    raise ValueError("Unsupported command")
