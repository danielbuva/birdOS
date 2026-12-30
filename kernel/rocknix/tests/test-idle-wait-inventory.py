#!/usr/bin/env python3
"""Q7: exact source inventory of finite/dynamic foreground app deadlines."""
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[3]
if not shutil.which("git") or not (ROOT/".git").exists():
    print("SKIP: source wait inventory needs a Git checkout")
    sys.exit(77)
wait=re.compile(r"\b(?:kit_wait(?:_press)?|page_wait)\s*\(")
timer=re.compile(r"\b(?:timerfd_create|timerfd_settime|g_timeout_add)\s*\(")
indefinite=re.compile(r"\b(?:kit_wait(?:_press)?|page_wait)\s*\(\s*-1\s*[,)]")
rows=[]
for name in subprocess.check_output(["git","ls-files","-z","apps"],cwd=ROOT).decode().split("\0"):
    if not name or Path(name).suffix not in {".c",".h"}:
        continue
    for line in (ROOT/name).read_text(encoding="utf-8",errors="replace").splitlines():
        line=line.strip()
        if not line or line.startswith(("/*","*","//")):
            continue
        # Exclude the declarations/definitions of the waits themselves.
        if line.startswith("#define ") or re.match(r"(?:static bool|(?:static )?struct kit_event)\s+(?:kit_wait(?:_press)?|page_wait)\s*\(",line):
            continue
        if timer.search(line) or wait.search(indefinite.sub("",line)):
            rows.append(f"{name}\t{line}")
actual="\n".join(sorted(rows))+"\n"
if sys.argv[1:]==["--print"]:
    print(actual,end="")
else:
    assert not sys.argv[1:]
    expected=Path(__file__).with_name("idle-wait-inventory.tsv").read_text()
    import difflib
    assert actual==expected,"".join(difflib.unified_diff(expected.splitlines(True),actual.splitlines(True),"reviewed","current"))
    print(f"PASS {len(rows)} reviewed foreground finite/dynamic wait or timer references")
