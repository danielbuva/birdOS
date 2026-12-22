#!/usr/bin/env python3
"""The verdicts of check-ram-retention.py, on made-up memory."""
from pathlib import Path
import random
import runpy

tool = runpy.run_path(str(Path(__file__).resolve().parents[3]/"tools/system/check-ram-retention.py"))
expected, classify = tool["expected"], tool["classify"]
offsets = tool["offsets"]()
rng = random.Random(1)
good = {at: expected(at) for at in offsets}
assert all(0 < at < 3*0x8000 and at % 8 == 0 for at in offsets)
assert len(set(good.values())) == len(good)
cases = {
    "kept": good,
    "moved": {at: expected(at ^ 0x40) for at in offsets},
    "decayed": {at: v ^ (1 << rng.randrange(64) if rng.random() < .2 else 0) for at, v in good.items()},
    "overwritten": dict.fromkeys(offsets, 0),
    "lost": {at: rng.getrandbits(64) for at in offsets},
}
for name, words in cases.items():
    result = classify(words)
    assert result["verdict"].startswith(name + ":"), (name, result)
print("PASS every way RAM can come back is told apart")
