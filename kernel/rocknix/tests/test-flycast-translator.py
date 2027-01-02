#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Don't call two crashed or empty runs a match."""
from pathlib import Path
import runpy
import tempfile

check = runpy.run_path(str(Path(__file__).resolve().parents[3] / "tools/cloud/check-flycast-translator.py"))
size = 0xae0000
line = f"rounds 18 hash 00112233 interrupts 416 89abcdef audio 1500 0102030405060708 state {size}"


def refused(value):
    reason, state = check["checked"](value, path)
    assert not state and reason != value


with tempfile.TemporaryDirectory() as work:
    path = Path(work) / "state"
    refused(line)
    path.write_bytes(b"")
    refused(line)
    path.write_bytes(b"x" * 938)
    refused(line)
    refused(line.replace(str(size), "938"))
    with path.open("wb") as out:
        out.truncate(size)
    refused(line)
    with path.open("r+b") as out:
        for low, high in check["OWN_ADDRESSES"]:
            out.seek(high - 1)
            out.write(b"x")
    refused(line)
    with path.open("r+b") as out:
        out.seek(size - 1)
        out.write(b"g")
    for bad in [line[:-1], "bad", line + " ", *[line.replace(n, "0 ") for n in ("18 ", "416 ", "1500 ")]]:
        refused(bad)
    msg, data = check["checked"](line, path)
    assert msg == line and data == bytes(size - 1) + b"g"
    compare = check["compare"]
    assert compare(("error", b""), ("error", b""))
    assert compare((line, b"a"), (line, b"aa"))
    assert compare((line, b"ab"), (line, b"ax")).endswith("0x1")
    assert not compare((line, data), (line, data))
print("PASS Flycast rejects missing observations, empty states, and unequal results")
