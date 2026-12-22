#!/usr/bin/env python3
"""bird-va39.config: three-level page tables stay an off-by-default trial that
changes five symbols and nothing else, from the values our kernel has today."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
TRIM = ROOT / "kernel/rocknix/trim"
fragment = [l for l in (TRIM / "bird-va39.config").read_text().splitlines()
            if l.startswith("CONFIG_") or l.endswith(" is not set")]
assert fragment == ["CONFIG_ARM64_VA_BITS_39=y", "# CONFIG_ARM64_VA_BITS_48 is not set"], fragment

changes = {}
for line in (TRIM / "expected/va39.tsv").read_text().splitlines():
    if not line.startswith("#"):
        symbol, before, after = line.split("\t")
        changes[symbol] = before, after
assert sorted(changes) == list(changes) and len(changes) == 5  # the order diffconfig prints


def value(text, symbol):
    found = re.findall(rf"^CONFIG_{symbol}=(.*)$|^# CONFIG_{symbol} (is not set)$", text, re.M)
    assert len(found) == 1, symbol
    return found[0][0] or "n"


# Every tier starts from the four-level kernel, so the trial's list still holds.
expected = sorted(TRIM.glob("expected/tier*.config"))
assert len(expected) == 4
for path in expected:
    text = path.read_text()
    assert {s: value(text, s) for s in changes} == {s: b for s, (b, _) in changes.items()}, path.name
    # Nothing here needs more than 39 bits or fixes the page size to another one.
    assert value(text, "ARM64_4K_PAGES") == "y" and value(text, "ARM64_VA_BITS_52") == "n"
    # Random mapping offsets must fit the narrower space too.
    assert int(value(text, "ARCH_MMAP_RND_BITS")) <= int(changes["ARCH_MMAP_RND_BITS_MAX"][1])

recipe = (ROOT / "tools/system/kernel.sh").read_text()
assert re.findall(r"^va39=(.*)$", recipe, re.M) == ["0"], "the default kernel keeps 48 bits"
before, trial = recipe.split('if [ "$va39" = 1 ]; then', 1)
trial, after = trial.split("\nfi\n", 1)
assert "bird-va39.config" not in before + after and "VA_BITS" not in before + after
assert before.rstrip().endswith("make olddefconfig")
for step in ("merge_config.sh -m .config /integration/trim/bird-va39.config", "make olddefconfig",
             "/integration/trim/expected/va39.tsv"):
    assert step in trial, step
print("ok - three-level page tables are an opt-in trial with a fixed list of changes")
