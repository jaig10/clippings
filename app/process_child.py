"""Wait for the supervisor to establish process ownership before starting a tool."""

import os
from pathlib import Path
import subprocess
import sys


if __name__ == "__main__":
    ready = Path(sys.argv[1])
    temporary = ready.with_suffix(".part")
    with temporary.open("x", encoding="ascii") as report:
        report.write(str(os.getpid()))
    os.replace(temporary, ready)
    if sys.stdin.buffer.read(1) != b"1":
        raise SystemExit(125)
    result = subprocess.run(sys.argv[2:], stdin=subprocess.DEVNULL, check=False)
    raise SystemExit(result.returncode)
