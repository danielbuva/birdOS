#!/usr/bin/env python3
"""Switches in kernel.sh that no build may have on: the delay test's and support for other processors' features left out
among them, and those that every build has: parts built for size, zstd's decoder in registers. The first may change only
the listed symbols, from the values our kernel has today."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
TRIM = ROOT / "kernel/rocknix/trim"
RECIPE = (ROOT / "tools/system/kernel.sh").read_text()
fragment = re.findall(r"^# CONFIG_(\w+) is not set$", (TRIM / "bird-only-a53.config").read_text(), re.M)
assert fragment == sorted(set(fragment)) and "=" not in (TRIM / "bird-only-a53.config").read_text().replace("only_a53=1", "")

changes = {}
for line in (TRIM / "expected/only-a53.tsv").read_text().splitlines():
    if not line.startswith("#"):
        symbol, before, after = line.split("\t")
        changes[symbol] = before, after
assert sorted(changes) == list(changes)
assert set(fragment) <= set(changes), "each named option must really go"
# What goes with them is only what they select. Nothing is ever switched on.
assert {after for _, after in changes.values()} == {"n", "gone"}
for guard in ("STACKPROTECTOR", "RODATA", "SW_TTBR0_PAN", "INIT_STACK", "KPTI", "UNMAP_KERNEL", "RANDOMIZE", "HARDEN", "ERRATUM_8"):
    assert not any(guard in symbol for symbol in changes), guard
for path in sorted(TRIM.glob("expected/tier*.config")):
    text = path.read_text()
    for symbol, (before, _) in changes.items():
        found = re.search(rf"^(?:CONFIG_{symbol}=(\w+)|# CONFIG_{symbol} is not set)$", text, re.M)
        assert found and (found[1] or "n") == before, (path.name, symbol)

for switch, step in (("only_a53", "bird-only-a53.config"), ("zstd_registers", "zstd-registers.patch"),
                     ("delay_test", "bird-delay.patch"), ("early_marks", "early-marks.patch"),
                     ("drivers_beside", "async_probe_drv_names"), ("unused_calls_off", "BPF_SYSCALL IO_URING")):
    assert re.findall(rf"^{switch}=(.*)$", RECIPE, re.M) == ["1" if switch in ("drivers_beside", "zstd_registers") else "0"], switch
    before, trial = RECIPE.split(f'if [ "${switch}" = 1 ]; then', 1)
    trial, after = trial.split("\nfi\n", 1)
    assert step in trial and step not in before + after, switch

# What a start and a game run often is never built for size, and modules never are.
assert re.findall(r"^small_parts=(.*)$", RECIPE, re.M) == ["1"]
assert '[ "$small_parts" = 0 ] || recipe_patch "$recipe/small-parts.patch"' in RECIPE
small = (ROOT / "tools/system/small-parts.patch").read_text()
assert re.findall(r"^\+\+\+ (.*)$", small, re.M) == ["b/scripts/Makefile.lib"]
rules = "\n".join(line[1:] for line in small.splitlines() if line.startswith("+")).replace("\\\n", " ")
lists = {}
for name, words in re.findall(r"^(bird-[a-z-]+) [:+]= *(.*)$", rules, re.M):
    inside = re.fullmatch(r"\$\(addprefix ([^,]+),(.*)\)", words)
    lists.setdefault(name, set()).update({inside[1] + file for file in inside[2].split()} if inside else words.split())
assert not {word for word in lists["bird-cold"] if word.split("/")[0] in ("mm", "lib", "arch", "init", "virt")}
assert not lists["bird-cold"] & {"kernel/%", "kernel/sched/%", "kernel/time/%", "kernel/irq/%", "kernel/futex/%", "block/%"}
assert {"drivers/gpu/drm/panfrost/%", "drivers/gpu/drm/sun4i/%", "drivers/mmc/host/%", "drivers/input/joystick/%",
        "drivers/dma/%", "drivers/pinctrl/sunxi/%", "sound/soc/sunxi/%", "net/unix/%", "fs/squashfs/%", "fs/exfat/%",
        "fs/ext4/%", "fs/fat/%", "fs/overlayfs/%"} <= lists["bird-fast"]
assert {"drivers/base/", "drivers/of/"} <= lists["bird-fast-here"]
assert {"drivers/gpu/drm/drm_ioctl", "drivers/mmc/core/block", "drivers/input/evdev", "sound/core/pcm_native",
        "net/core/skbuff", "fs/read_write", "fs/eventpoll"} <= lists["bird-fast-files"]
assert "$(KBUILD_CFLAGS_KERNEL) $(CFLAGS_KERNEL) $(modfile_flags) $(bird-size)" in rules

# Who probes beside the others may not hand out a number that a program knows.
beside = "".join(re.findall(r"^    beside\+?=(\S+)$", RECIPE, re.M)).split(",")
assert len(beside) == len(set(beside)) == 11 and len(",".join(beside)) < 256
# The loader's watchdog runs until every other driver is through.
assert not any("wdt" in name for name in beside) and "late_initcall_sync(sunxi_wdt_init);" in RECIPE
for numbered in ("gpio-keys", "joypad", "pek", "codec", "drm", "panfrost", "uart", "musb", "usb-phy", "rtc", "battery"):
    assert not any(numbered in name for name in beside), numbered

patch = (ROOT / "tools/system/zstd-registers.patch").read_text()
assert patch.startswith("SPDX-License-Identifier: GPL-2.0+ OR BSD-3-Clause\n")
assert re.findall(r"^\+\+\+ (.*)$", patch, re.M) == [
    "b/lib/zstd/Makefile", "b/lib/zstd/decompress/huf_decompress.c", "b/lib/zstd/decompress/zstd_decompress_block.c"]
print("ok - the A53-only kernel and zstd in registers are opt-in, with a fixed list of changes")
