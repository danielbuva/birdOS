#!/usr/bin/env python3
"""Q11a: static analyzer gate for five known-clean native UI translation units.

Use the same matched ARM64 Clang toolchain as the picture budgets.
Analysis only: no link, program execution, service or device.
"""
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
cc=shlex.split(os.environ.get("BIRD_Q8_CC",""))
if not cc:
    print("SKIP: matched ARM64 Clang toolchain required (BIRD_Q8_CC)")
    sys.exit(77)
assert "clang version 19.1.7" in subprocess.check_output([*cc,"--version"],text=True)
# Linking flags are not used by static analysis.
cc=[arg for arg in cc if not arg.startswith("-fuse-ld=")]
apps=("calculator","screen","shortcuts","notes","radio")
with tempfile.TemporaryDirectory(prefix="bird-ui-analyzer-") as temp:
    for app in apps:
        folder=ROOT/"apps"/app
        source=folder/(app+".c")
        if not source.is_file():
            source=folder/"app.c"
        result=subprocess.run([*cc,"--analyze","-std=gnu11","-I",ROOT/"apps/kit",
                               "-I",ROOT/"tools/system","-I",ROOT/"tools/phone",
                               "-Xanalyzer","-analyzer-output=text",source,
                               "-o",Path(temp)/(app+".plist")],
                              text=True,capture_output=True,timeout=120)
        count=len(re.findall(r"\bwarning:",result.stderr))
        assert result.returncode==0 and count==0,(app,result.returncode,count)
        print(f"PASS {app}: actual ARM64 source analyzed, zero diagnostics")
