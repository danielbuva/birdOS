#!/usr/bin/env python3
"""Switches in kernel.sh that no build may have on: the delay test's, and two for the Cortex-A53, support for other processors'
features left out, and zstd's sequence decoder in registers. The first may change only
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
                     ("delay_test", "bird-delay.patch"), ("early_marks", "early-marks.patch")):
    assert re.findall(rf"^{switch}=(.*)$", RECIPE, re.M) == ["0"], switch
    before, trial = RECIPE.split(f'if [ "${switch}" = 1 ]; then', 1)
    trial, after = trial.split("\nfi\n", 1)
    assert step in trial and step not in before + after, switch

patch = (ROOT / "tools/system/zstd-registers.patch").read_text()
assert patch.startswith("SPDX-License-Identifier: GPL-2.0+ OR BSD-3-Clause\n")
assert re.findall(r"^\+\+\+ (.*)$", patch, re.M) == ["b/lib/zstd/decompress/zstd_decompress_block.c"]
print("ok - the A53-only kernel and zstd in registers are opt-in, with a fixed list of changes")
