"""Build/run adapter for the public memory diagnostic, independent of its oracle."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess


def run(work: Path, fixture: Path) -> dict[str, int]:
    # Native Linux by default. An explicit, already-installed cross compiler
    # and QEMU user command may be substituted; never fetch tools here.
    compiler = shlex.split(os.getenv("BIRD_MEMORY_CC", "cc"))
    runner = shlex.split(os.getenv("BIRD_MEMORY_RUNNER", ""))
    for dependency in (compiler, runner):
        if dependency and not shutil.which(dependency[0]):
            raise FileNotFoundError(dependency[0])
    if not compiler:
        raise ValueError("BIRD_MEMORY_CC must name a compiler")
    binary = work / "probe"
    source = Path(__file__).with_name("probe.c")
    subprocess.run(
        [*compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
         "-fno-builtin-memcpy", "-pthread", str(source), "-o", str(binary)],
        check=True, timeout=60,
    )
    result = subprocess.run(
        [*runner, str(binary), str(fixture)], capture_output=True, text=True,
        check=True, timeout=120,
    )
    fields = {}
    for line in result.stdout.splitlines():
        name, value = line.split("=", 1)
        if name in fields:
            raise ValueError(f"duplicate diagnostic field {name}")
        fields[name] = int(value)
    return fields
