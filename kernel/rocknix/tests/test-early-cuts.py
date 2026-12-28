#!/usr/bin/env python3
"""Of four cuts in Linux's start the three that A passed are on. They have a switch each, go on after boot-order.patch in the
order they build on each other, and each patch only touches the files it is about."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
RECIPE = (ROOT / "tools/system/kernel.sh").read_text()
FILES = {
    "tree-files-late": ["drivers/of/kobj.c"],
    "power-chip-first": [
        "drivers/clk/sunxi-ng/ccu-sun50i-h6-r.c", "drivers/clk/sunxi-ng/ccu-sun50i-h616.c",
        "drivers/i2c/busses/i2c-mv64xxx.c", "drivers/input/input.c", "drivers/input/misc/axp20x-pek.c",
        "drivers/mfd/axp20x-i2c.c", "drivers/of/platform.c", "drivers/pinctrl/sunxi/pinctrl-sun50i-h616-r.c",
        "drivers/regulator/axp20x-regulator.c", "drivers/regulator/fixed.c"],
    "early-records": ["kernel/dma/swiotlb.c", "mm/mm_init.c"],
    "records-beside": ["kernel/dma/contiguous.c", "mm/mm_init.c"],
}
ON = {"power-chip-first", "early-records", "records-beside"}
places = [RECIPE.index('"$recipe/page-records.patch"'), RECIPE.index('"$recipe/boot-order.patch"')]
for name, files in FILES.items():
    switch = name.replace("-", "_")
    assert re.findall(rf"^{switch}=(.*)$", RECIPE, re.M) == [str(int(name in ON))], switch
    line = f'[ "${switch}" = 0 ] || recipe_patch "$recipe/{name}.patch" -p1 --fuzz=0\n'
    assert RECIPE.count(f"{name}.patch") == RECIPE.count(line) == 1
    places.append(RECIPE.index(line))
    patch = (ROOT / f"tools/system/{name}.patch").read_text()
    assert sorted(re.findall(r"^\+\+\+ b/(.*)$", patch, re.M)) == files, name
assert places == sorted(places)

# The third one's thread gives way to others: a switch of its own behind it, off until a handheld has tried it.
assert re.findall(r"^records_give_way=(.*)$", RECIPE, re.M) == ["0"]
line = '[ "$records_beside$records_give_way" != 11 ] || recipe_patch "$recipe/records-give-way.patch" -p1 --fuzz=0\n'
assert RECIPE.count("records-give-way.patch") == RECIPE.count(line) == 1 and RECIPE.index(line) > places[-1]
patch = (ROOT / "tools/system/records-give-way.patch").read_text()
assert re.findall(r"^\+\+\+ b/(.*)$", patch, re.M) == ["mm/mm_init.c"] and "SCHED_IDLE" in patch

# What leaves the start's way (docs/LINUX_BEFORE_MENU.md#threads-that-stood-in-the-way): a switch and one place each, off until a handheld
# has tried them. What a patch builds on stands before it.
BESIDE = {
    "files-ahead": "card-1v8-split", "notices-first": "", "loop-beside": "loop-read-only", "screen-memory-beside": "records-beside",
    "pool-at-start": "", "tree-later": "files-later", "serial-beside": "", "network-beside": "", "input-numbers": "retry-early",
    "free-range": "", "probe-later": "files-later", "idle-looks": "boot-waits",
}
for name, before in BESIDE.items():
    switch = "inputs_beside" if name == "input-numbers" else name.replace("-", "_")
    assert re.findall(rf"^{switch}=(.*)$", RECIPE, re.M) == ["0"], switch
    line = f'recipe_patch "$recipe/{name}.patch" -p1 --fuzz=0\n'
    assert RECIPE.count(f"{name}.patch") == RECIPE.count(line) == 1, name
    assert RECIPE.index(f"\n{switch}=0\n") < RECIPE.index(line), name
    assert not before or RECIPE.index(f'"$recipe/{before}.patch"') < RECIPE.index(line), name
# A device can go before its link to the tree is made, with a class and without one. Else Linux would follow a pointer to nothing.
patch = (ROOT / "tools/system/tree-later.patch").read_text()
assert patch.count("+\tif (!of_link_never(dev)") == 2 and "+\t} else {\n+\t\t/* birdOS: no class, but it can wait for its link to the tree. */\n+\t\tof_link_never(dev);\n" in patch

# Who waits for the files that come later waits for the devices, too, and these three drivers alone are left for then.
patch = (ROOT / "tools/system/probe-later.patch").read_text()
assert "+\tprobe_later_wait();\n" in patch and "+\tprobe_later_start();\n" in patch
assert sorted(re.findall(r'^ \t\t\.name\s*= "(.*)",\n\+\t\t\.probe_type\s*= PROBE_WITH_INIT,$', patch, re.M)) == ["musb-sunxi", "sun8i-ce", "sun8i-thermal"]

# After Linux's first 0.3 s an idle core sleeps as it always did, and the searches' statistics begin with nothing of that time in them.
patch = (ROOT / "tools/system/idle-looks.patch").read_text()
assert "+#define BIRD_LOOKS_FOR\t(300 * NSEC_PER_MSEC)\n" in patch and "+\t\tWRITE_ONCE(bird_idle_looks, false);\n" in patch
assert patch.count("+bool bird_idle_looks __read_mostly = true;\n") == 1 and patch.count("WRITE_ONCE(bird_idle_looks") == 1

# The clock's number, rtc0's major, stays only if its driver keeps its place.
assert "rtc" not in (ROOT / "tools/system/power-chip-first.patch").read_text()

check = (ROOT / "tools/cloud/early-records-check.patch").read_text()
assert re.findall(r"^\+\+\+ b/(.*)$", check, re.M) == ["mm/mm_init.c"]
assert "page records: %d blocks, %d differ" in check and "reserved records: %d copies, %d differ" in check
print("ok - four cuts in Linux's start, three on, one switch each, and twelve that leave its way, off")
