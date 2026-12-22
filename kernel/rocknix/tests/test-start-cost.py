#!/usr/bin/env python3
"""tools/a53/start-cost.c on this host, and the comparison of its lines."""
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

TOOLS = Path(__file__).resolve().parents[3] / "tools/a53"
cc = shutil.which("cc")
if sys.platform != "linux" or not cc:
    print("SKIP: needs Linux and a C compiler")
    sys.exit(77)
api = runpy.run_path(str(TOOLS / "start_cost.py"))
with tempfile.TemporaryDirectory() as scratch:
    work = Path(scratch)
    probe = work / "start-cost"
    subprocess.run([cc, "-O2", "-Wall", "-Wextra", "-Werror", TOOLS / "start-cost.c", "-o", probe], check=True)
    (work / "more.c").write_text("int more(void) { return 0; }\n")
    (work / "main.c").write_text("int more(void);\nint main(void) { return more() + CODE; }\n")
    subprocess.run([cc, "-shared", "-fPIC", work / "more.c", "-o", work / "libmore.so"], check=True)
    link = [work / "libmore.so", f"-Wl,-rpath,{work}"]
    subprocess.run([cc, "-DCODE=3", work / "main.c", *link, "-o", work / "linked"], check=True)
    subprocess.run([cc, "-DCODE=3", work / "main.c", work / "more.c", "-o", work / "alone"], check=True)

    def run(*args, code=0):
        done = subprocess.run([probe, *map(str, args)], capture_output=True, text=True, timeout=60)
        assert done.returncode == code, done
        return done.stdout

    lines = []
    for arm, program in (("now", "linked"), ("cut", "alone")) * 3:
        row = json.loads(run("--arm", arm, "-n", 5, "--gap", 0, "--", work / program, 'a "quoted" word'))
        assert row["exit"] == 3 and row["n"] == 5 and row["command"][1] == 'a "quoted" word'
        assert 0 < row["wall_us"]["min"] <= row["wall_us"]["p50"] <= row["wall_us"]["p90"]
        assert row["minor"]["p50"] > 0
        row["command"] = ["program"]
        lines.append(row)
    # The library shows in the count of mapped files, and only there for certain.
    assert lines[0]["files"] == lines[1]["files"] + 1, lines
    (work / "lines").write_text("".join(json.dumps(row) + "\n" for row in lines))
    text = api["compare"]("now", api["load"]([work / "lines"])).splitlines()
    assert text[1].split("\t")[1:3] == ["now", "3"] and "(-1)" in text[2].split("\t")[3], text
    for bad in (("--", work / "alone"), ("--arm", "x", "--"), ("--arm", "x", "--", "alone"), ("--arm", "x", "-n", 0, "--", work / "alone")):
        run(*bad, code=2)
    run("--arm", "x", "--", work / "missing", code=1)
    try:
        api["compare"]("other", api["load"]([work / "lines"]))
    except ValueError:
        pass
    else:
        raise AssertionError("a missing control arm was accepted")
print("ok - start-cost counts mapped files, faults and time, and compares arms")
