#!/usr/bin/env python3
"""CM: compile two ordinary app consumers against every device path contract.

No app is run; no path is opened. A fictional contract is the discriminating
case: today's five real contracts all supply the same two path values.
"""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
cc = shutil.which("clang") or shutil.which("gcc")
if not cc or sys.platform != "linux":
    print("SKIP: native Linux C compiler required")
    sys.exit(77)

BASE = ROOT / "launcher/bird-device-contract.h"
fields = (
    ("apps/clock/ring.c", "BIRD_DEVICE_INPUT_NODE", ""),
    ("apps/warbler-deck/deck.c", "BIRD_DEVICE_BACKLIGHT_DIRECTORY", "/brightness"),
)


def fact(header, key):
    match = re.search(r"^#define " + key + r' ("[^"]+")$', header.read_text(), re.M)
    assert match, (header, key)
    return json.loads(match.group(1))


with tempfile.TemporaryDirectory(prefix="bird-app-device-paths-") as tmp:
    work = Path(tmp)
    tsv = work / "fixture.tsv"
    fiction = work / "fixture.h"
    values = {"input.node": "/dev/input/event7", "input.preferred_event": "7",
              "backlight.directory": "/sys/class/backlight/original-fictional"}
    tsv.write_text("".join("\t".join((key, kind, values.get(key, value))) + "\n"
                           for key, kind, value in
                           (line.split("\t") for line in (ROOT / "bird-device-contract.tsv").read_text().splitlines())))
    subprocess.run([sys.executable, "-B", ROOT / "generate-device-contract.py", tsv, fiction], check=True)
    headers = sorted((ROOT / "devices").glob("*/bird-device-contract.h"))
    assert headers, "no alternate contract found"
    choices = [("default", BASE, False), ("explicit-base", BASE, True)]
    choices += [(h.parent.name, h, True) for h in headers]
    choices += [("fiction", fiction, True)]
    for source, key, suffix in fields:
        original = fact(BASE, key) + suffix
        # A literal duplicate is not a contract source (even if the compiler
        # optimizes it away). Match a quoted literal rather than any mention
        # of a dimension or path in prose.
        assert json.dumps(original) not in (ROOT / source).read_text(), source
        for name, header, explicit in choices:
            out = work / "consumer.o"
            flags = [f'-DBIRD_CONTRACT_HEADER="{header}"'] if explicit else []
            subprocess.run([cc, "-Os", "-std=gnu11", "-I", ROOT / "apps/kit",
                            "-I", ROOT / "launcher", *flags,
                            "-c", ROOT / source, "-o", out], check=True, timeout=90)
            expected = fact(header, key) + suffix
            raw = out.read_bytes()
            assert expected.encode() + b"\0" in raw, (name, source, expected)
            if expected != original:
                assert original.encode() + b"\0" not in raw, (name, source)
        print(f"PASS {source}: {len(choices)} compiled contract selections")
print("PASS default, explicit contracts and fictional changed paths; no device I/O")
