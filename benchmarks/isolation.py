"""Exercise the image with non-destructive, local checks."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ["RUNNER_ENABLED"] = "true"
from app.services.runner import execute

probe = """
import os
import resource
import socket
from pathlib import Path

assert os.getuid() == 65532
assert not Path('/var/run/docker.sock').exists()
assert not any('TOKEN' in k or 'KEY' in k or 'PROXY' in k for k in os.environ)
assert resource.getrlimit(resource.RLIMIT_AS)[1] == 512*1024**2
assert resource.getrlimit(resource.RLIMIT_NPROC)[1] == 32
assert resource.getrlimit(resource.RLIMIT_CPU)[1] == 12
for operation in [socket.socket, os.fork, lambda: Path('/opt/forbidden').touch()]:
    try:
        operation()
    except OSError:
        pass
    else:
        raise AssertionError('isolation failure')
print("isolation OK")
"""
result = execute({"main.py": probe}, "run")
assert result["exit_code"] == 0 and "isolation OK" in result["output"], result
print(result)
