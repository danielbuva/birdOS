#!/usr/bin/env python3
"""The faster copies of kernel.sh and compose.sh are off and change only the named files. What they do is
compared by tools/system/check-copy.sh, which needs Linux's sources and an AArch64 compiler."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
kernel, compose = (SYSTEM / "kernel.sh").read_text(), (SYSTEM / "compose.sh").read_text()

assert re.findall(r"^copy_ahead=(.*)$", kernel, re.M) == ["0"]
assert re.findall(r"^libc_copy_ahead=(.*)$", compose, re.M) == ["0"]
step = kernel.split('if [ "$copy_ahead" = 1 ]; then', 1)[1].split("\nfi\n", 1)[0]
# The old files are kept before the patch, and an AArch64 builder compares both.
assert step.index("copy-before") < step.index("copy-ahead.patch") < step.index("check-copy.sh")
# Off, the base volume of the C library stays valid: its patch is named only behind the switch.
uses = list(re.finditer(r"glibc-copy\.patch", compose))
assert len(uses) == 2
for use in uses:
    assert compose[:use.start()].rsplit("if [[", 1)[1].startswith(" $libc_copy_ahead = 1 && $1 != *armhf ]]; then")

patch = (SYSTEM / "copy-ahead.patch").read_text()
assert re.findall(r"^\+\+\+ b/(.*)$", patch, re.M) == [
    f"arch/arm64/lib/{name}.S" for name in ("clear_page", "copy_page", "copy_template")]
libc = (SYSTEM / "glibc-copy.patch").read_text()
assert re.findall(r"^\+\+\+ b/(.*)$", libc, re.M) == ["sysdeps/aarch64/memcpy.S"]
for text in (patch, libc):
    asked = re.findall(r"^\+.*\bprfm\s+(\S+),", text, re.M)
    assert asked and set(asked) == {"pldl1keep"}, "check-copy.sh turns exactly these into real reads"
print("ok - faster copies are opt-in, change four files, and every early request is one the comparison can test")
