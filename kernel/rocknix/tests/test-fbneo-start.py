#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""An empty comparison must fail even if both cores failed in the same way."""
from collections import Counter
import contextlib
import io
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import patch


tool = Path(__file__).resolve().parents[3] / "tools/cloud/check-fbneo-start.py"
check = runpy.run_path(str(tool))
ok = b"start 23.0 ms\nblock 65536 01\nseen 0000000000000042 60 48000\n"


def trial(folder, result, *args):
    def run(command, **kwargs):
        if command[0] == "clang":
            return subprocess.CompletedProcess(command, 0)
        if command[2].stem == "sample":
            return subprocess.CompletedProcess(command, *result)
        return subprocess.CompletedProcess(command, 0, ok)

    log = io.StringIO()
    argv = [str(tool), str(folder), "old", "new", "sample", *args]
    with patch.object(subprocess, "run", run), patch.object(sys, "argv", argv), contextlib.redirect_stdout(log):
        return check["main"](), log.getvalue()


with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    (folder / "dats").mkdir()
    (folder / "dats/FinalBurn Neo (ClrMame Pro XML, Arcade only).dat").write_text("".join(
        f'<game name="{name}"><rom name="a" size="8" crc="01020304"/></game>'
        for name in ("neogeo", "sample", "complete")))
    refused = 1, b"refused\n"
    assert trial(folder, refused)[0] == 1
    assert trial(folder, (0, b""))[0] == 1
    assert trial(folder, (0, ok.split(b"seen")[0]))[0] == 1
    assert trial(folder, (0, ok), "--strict")[0] == 0
    assert trial(folder, refused, "complete", "--jobs", "1", "--strict")[0] == 1
    code, log = trial(folder, refused, "complete", "--jobs", "1")
    assert code == 0 and "1 same, 0 different, 1 incomplete" in log, log


def result(code=0, copies=1, seen="42", extra=""):
    blocks = Counter({"block 65536 01": copies})
    if extra:
        blocks[extra] += 1
    return code, blocks, [seen] if seen else [], 1.


compare = check["compare"]
base = result()
for bad in (result(1), result(copies=2), result(seen="12"), result(seen=""), result(extra="block 70000 02")):
    assert compare(base, base, bad)[0] == "DIFFERENT"
assert compare(result(copies=2), result(copies=2), base)[0] == "DIFFERENT"
assert compare(base, result(seen="12"), base)[0] == "unstable"
assert compare(base, result(seen="12"), result(copies=2))[0] == "DIFFERENT"
assert compare(result(extra="block 70000 02"), result(extra="block 70000 03"), base)[0] == "same"
print("ok - incomplete runs, control variation, repeated blocks and required comparisons")
