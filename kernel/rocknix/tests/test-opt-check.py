#!/usr/bin/env python3
"""tools/system/opt-check.py, and that every CMake configure of a recipe is followed by it."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CHECK = ROOT/"tools/system/opt-check.py"


def run(flags, *args, file="a.c"):
    with tempfile.TemporaryDirectory() as folder:
        entries = [{"file": file, "command": f"gcc {flags} -c {file}", "directory": folder}]
        (Path(folder)/"compile_commands.json").write_text(json.dumps(entries))
        return subprocess.run([sys.executable, str(CHECK), folder, *args], capture_output=True, text=True)


# What the toolchain file makes of a recipe that names no optimization, and of one with only -mcpu.
assert run("-O2 -g0 -DNDEBUG", "3").returncode
assert run("-mcpu=cortex-a53 -DNDEBUG", "2").returncode
assert not run("-O2 -g0 -O3 -DNDEBUG", "3").returncode
assert not run("-Ofast", "3").returncode
assert not run("-O2 -g0 -DNDEBUG", "2").returncode
# A project lowering one file again passes, unless the last one is asked for.
assert "lowered" in run("-O3 -O2", "3").stdout
assert run("-O3 -O2", "3", "--last").returncode
# Nothing to check is a failure, not a pass.
assert run("", "3", file="a.S").returncode

# Every configure in a recipe: a check before the next one, or before the end.
# dsperate.sh's SDL is only for its own check and is in no build.
configure = re.compile(r"^\s*(?:\{ )?cmake (?=.*(?:-S\b|-G\b))(?!-E|--)")
for script in sorted((ROOT/"tools/system").glob("*.sh")):
    lines = script.read_text().splitlines()
    starts = [i for i, line in enumerate(lines) if configure.match(line) and "sdl-src" not in line
              and ">/dev/null" not in line]
    for at, end in zip(starts, starts[1:]+[len(lines)]):
        assert any("opt-check.py" in line for line in lines[at:end]), \
            f"{script.name}:{at+1}: no opt-check.py after this configure"
        # A check for -O3 stops the build after an hour of others, so what it wants has to be given here.
        check = next(i for i in range(at, end) if "opt-check.py" in lines[i])
        if re.search(r" 3( --last)?$", lines[check]):
            given = "\n".join(lines[max(0, at-6):check])  # with the lines before it, where $fast is set; opts is dsperate.sh's
            assert re.search(r'\$\{(o3|opts)\[@\]\}|-O3|-Ofast|\$fast', given), \
                f"{script.name}:{at+1}: opt-check.py wants -O3 and this configure doesn't ask for it"
print("ok")
