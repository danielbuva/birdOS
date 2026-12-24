#!/usr/bin/env python3
"""The six quicker pieces of Linux's start are off except the page records, measured on A, each has its own switch, start_code turns
all of them on, and each patch only touches the file it is about."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
RECIPE = (ROOT / "tools/system/kernel.sh").read_text()
PARTS = {
    "driver-match": ["drivers/of/base.c"],
    "quiet-events": ["lib/kobject_uevent.c"],
    "page-records": ["mm/internal.h", "mm/mm_init.c", "mm/page_alloc.c"],
    "tree-names": ["scripts/dtc/libfdt/fdt.c"],
    "tree-sum": ["drivers/of/Kconfig", "drivers/of/fdt.c"],
    "sysfs-activate": ["fs/kernfs/dir.c"],
}
assert re.findall(r"^start_code=(.*)$", RECIPE, re.M) == ["0"]
for name, files in PARTS.items():
    switch = name.replace("-", "_")
    assert re.findall(rf"^{switch}=(.*)$", RECIPE, re.M) == ["1" if name == "page-records" else "$start_code"], switch
    assert RECIPE.count(f"{name}.patch") == 1
    assert f'[ "${switch}" = 0 ] || recipe_patch "$recipe/{name}.patch" -p1 --fuzz=0\n' in RECIPE
    patch = (ROOT / f"tools/system/{name}.patch").read_text()
    assert re.findall(r"^\+\+\+ b/(.*)$", patch, re.M) == files, name

# These two are not part of start_code: they change what /sys holds or who does the work.
for switch, name, file, state in (("interrupt_files_off", "no-interrupt-files", "kernel/irq/irqdesc.c", "1"),
                                  ("packet_numbers", "packet-numbers", "net/ipv4/route.c", "0")):
    assert re.findall(rf"^{switch}=(.*)$", RECIPE, re.M) == [state], switch
    assert f'[ "${switch}" = 0 ] || recipe_patch "$recipe/{name}.patch" -p1 --fuzz=0\n' in RECIPE
    patch = (ROOT / f"tools/system/{name}.patch").read_text()
    assert re.findall(r"^\+\+\+ b/(\S*)", patch, re.M) == [file], name

# The check makes the records the old way beside the new, in the same file.
check = (ROOT / "tools/cloud/page-records-check.patch").read_text()
assert re.findall(r"^\+\+\+ b/(.*)$", check, re.M) == ["mm/mm_init.c"]
assert "page records: %d blocks, %d differ" in check
assert r"page records: (\d+) blocks, (\d+) differ" in (ROOT / "tools/cloud/check-start-code.py").read_text()
print("ok - six quicker pieces of Linux's start, opt-in, one switch each")
