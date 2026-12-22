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
CONTROL = """#include <sys/ptrace.h>
#include <sys/wait.h>
#include <unistd.h>
int main(void) {
    int status;
    pid_t pid = fork();
    if (!pid) {
        if (ptrace(PTRACE_TRACEME, 0, 0, 0))
            _exit(1);
        execl("/proc/self/exe", "control", (char *)0);
        _exit(1);
    }
    if (pid < 0 || waitpid(pid, &status, 0) != pid || !WIFSTOPPED(status))
        return 1;
    status = ptrace(PTRACE_SETOPTIONS, pid, 0, PTRACE_O_TRACEEXIT | PTRACE_O_EXITKILL) != 0;
    ptrace(PTRACE_KILL, pid, 0, 0);
    waitpid(pid, 0, 0);
    return status;
}
"""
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
    # A host that refuses ptrace to a clean control can't count them.
    (work / "control.c").write_text(CONTROL)
    subprocess.run([cc, work / "control.c", "-o", work / "control"], check=True)
    counted = subprocess.run([work / "control"], timeout=60).returncode == 0
    if counted:
        assert lines[0]["files"] == lines[1]["files"] + 1, lines
    else:
        assert all(row["files"] == -1 for row in lines), lines
        for row in lines:  # the comparison still gets counts to compare
            row["files"] = 2 if row["arm"] == "now" else 1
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
if not counted:
    print("SKIP: this host refuses ptrace, so mapped files were not counted")
    sys.exit(77)
