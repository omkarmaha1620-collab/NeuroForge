import json
import re
import shutil
import subprocess
import threading
import time
import uuid
from functools import lru_cache

from ..config import settings
from .files import validate

capacity = threading.BoundedSemaphore(2)


@lru_cache(maxsize=1)
def cgroups():
    driver = subprocess.check_output(
        ["docker", "info", "--format", "{{.CgroupDriver}}"], timeout=6, stderr=subprocess.DEVNULL
    )
    return driver.strip() not in (b"none", b"")


def arguments(name, groups):
    # The path refers to an anonymous tmpfs in a new container.
    scratch = "/tmp:rw,noexec,nosuid,nodev,size=48m,mode=1777"  # nosec B108
    args = [
        "docker",
        "run",
        "--name",
        name,
        "--rm",
        "-i",
        "--pull=never",
        "--network=none",
        "--ipc=none",
        "--user=65532:65532",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--tmpfs",
        scratch,
        "--ulimit",
        "nproc=32:32",
        "--ulimit",
        "nofile=128:128",
        "--log-driver=none",
    ]
    if groups:
        args.extend(["--memory=512m", "--memory-swap=512m", "--cpus=1", "--pids-limit=32"])
    return args + [settings.runner_image]


def available():
    if not settings.runner_enabled or not shutil.which("docker"):
        return False
    try:
        return (
            subprocess.run(
                ["docker", "image", "inspect", settings.runner_image],
                timeout=5,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
            == 0
        )
    except (OSError, subprocess.SubprocessError):
        return False


def execute(
    files,
    command,
    cancelled=lambda: False,
    stream=lambda text: None,
    *,
    attendance=None,
    stdin="",
    next_line=None,
):
    if command not in {"run", "test"}:
        raise ValueError("Unsupported command.")
    if not settings.runner_enabled or not shutil.which("docker"):
        raise ValueError("Isolated execution is disabled. Configure the Docker runner.")
    body = (
        json.dumps(
            {"files": validate(files), "command": command, "attendance": attendance}
        ).encode()
        + b"\n"
        + stdin.encode()
    )
    name = "nf-" + uuid.uuid4().hex
    t = time.monotonic()
    while not capacity.acquire(timeout=0.2):
        if cancelled() or time.monotonic() - t > 60:
            raise ValueError("Execution cancelled or runner queue full.")
    try:
        with subprocess.Popen(
            arguments(name, cgroups()),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
        ) as proc:
            output = bytearray()

            def feed():
                try:
                    with proc.stdin as pipe:
                        view = memoryview(body)
                        while True:
                            while view:
                                view = view[pipe.write(view) :]
                            if not next_line or proc.poll() is not None:
                                return
                            time.sleep(0.25)
                            view = memoryview((next_line() or "").encode())
                except BrokenPipeError:
                    return

            def read():
                while len(output) < 65536:
                    chunk = proc.stdout.read(4096)
                    if not chunk:
                        return
                    output.extend(chunk)

            writer = threading.Thread(target=feed, daemon=True)
            writer.start()
            reader = threading.Thread(target=read, daemon=True)
            reader.start()
            start = time.monotonic()
            reason = ""
            last = 0
            try:
                while proc.poll() is None:
                    if cancelled():
                        reason = "Cancelled"
                    elif time.monotonic() - start > settings.run_timeout:
                        reason = "Execution timed out"
                    elif len(output) >= 65536:
                        reason = "Output limit reached"
                    if reason:
                        break
                    if last != len(output):
                        last = len(output)
                        stream(output.decode(errors="replace").replace("\x00", ""))
                    time.sleep(0.2)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    subprocess.run(
                        ["docker", "rm", "-f", name],
                        timeout=10,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                reader.join(timeout=2)
                writer.join(timeout=2)
            text = output.decode(errors="replace").replace("\x00", "")
            if len(output) >= 65536:
                reason = "Output limit reached"
            if reason:
                text += "\n" + reason
            return dict(
                output=text,
                exit_code=124 if reason else proc.wait(),
                elapsed_ms=int(1000 * (time.monotonic() - start)),
            )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Docker runner unavailable. Check daemon and image.") from exc
    finally:
        capacity.release()


def parse_tests(output):
    cases = [
        dict(name=n, status=s.lower())
        for n, s in re.findall(r"^(\S+::\S+) (PASSED|FAILED|ERROR|SKIPPED)", output, re.M)
    ]
    coverage = re.search(r"^TOTAL\s+\d+\s+\d+\s+(\d+)%", output, re.M)
    return dict(
        cases=cases,
        passed=sum(c["status"] == "passed" for c in cases),
        failed=sum(c["status"] in ("failed", "error") for c in cases),
        coverage=float(coverage[1]) if coverage else None,
    )
