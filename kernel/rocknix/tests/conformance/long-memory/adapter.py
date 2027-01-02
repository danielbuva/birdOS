"""Build and run the original bounded external workload, with no implicit fetch."""
import os
from pathlib import Path
import shlex
import subprocess


def run(work, mib, steps, delay):
    source = Path(__file__).with_name("probe.c")
    exe = work / "probe"
    frames = work / "frames"
    frames.mkdir()
    compiler = shlex.split(os.environ.get("BIRD_LONG_MEMORY_CC", "cc"))
    runner = shlex.split(os.environ.get("BIRD_LONG_MEMORY_RUNNER", ""))
    if not compiler:
        raise ValueError("empty BIRD_LONG_MEMORY_CC")
    subprocess.run([*compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    str(source), "-o", str(exe)], check=True, timeout=60)
    result = subprocess.run(
        [*runner, str(exe), str(mib), str(steps), str(delay), str(frames)],
        check=True, text=True, capture_output=True,
        timeout=120 + steps * (1 + mib / 4 + delay / 1000))
    return result.stdout.splitlines(), frames
