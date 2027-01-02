"""Public subprocess adapter for the original save diagnostic."""
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys

PROBE = Path(__file__).with_name("probe.py")


@contextmanager
def run(output, rounds, delay):
    # Test process and producer never share an implementation object.
    with subprocess.Popen([sys.executable, "-B", str(PROBE), str(output),
                           "--rounds", str(rounds), "--part-delay-ms", str(delay),
                           "--step"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding="utf-8") as proc:
        yield proc


def observe(proc):
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError(f"no completed observation; producer status {proc.poll()}")
    return line


def advance(proc):
    proc.stdin.write("next\n")
    proc.stdin.flush()
