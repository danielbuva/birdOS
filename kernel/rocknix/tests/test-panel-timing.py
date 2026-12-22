#!/usr/bin/env python3
"""Panel timing tool: record decoding, the 7.0.11 H700 dot clock, the GBA solve."""
from fractions import Fraction
from pathlib import Path
import runpy
import struct

ROOT = Path(__file__).resolve().parents[3]
tool = runpy.run_path(str(ROOT/"tools/system/panel-timing.py"))
decode, dot_clock, solve, append, refresh, totals, pick, vco = (
    tool[n] for n in ("decode", "dot_clock", "solve", "append", "refresh", "totals", "pick", "vco"))

GBA = Fraction(16777216, 280896)   # 59.7275 Hz


def record(khz, hfp=47, vfp=33):
    # The pinned RG34XX-SP records: H 720/47/4/42, V 480/33/4/16, flags 0x0a.
    return struct.pack(">8HII8x", 720, hfp, 4, 42, 480, vfp, 4, 16, khz, 0x0a)


def panel(*records, preferred=0):
    config = bytearray(48)
    config[46], config[47] = preferred, len(records)
    return b"PANEL-FIRMWARE\0\x01" + bytes(config) + b"".join(records) + b"\x02\x36\x09\x01\x11"


blob = panel(record(26_000), record(52_000))
preferred, timings = decode(blob)
assert preferred == 0 and [t["khz"] for t in timings] == [26_000, 52_000]
assert totals(timings[0]) == (813, 533)
assert refresh(timings[0]) == Fraction(26_000_000, 813*533)

# DISPLAY_REFRESH_PROPOSAL's two advertised modes, as the clock code sets them,
# with the R40 LCD divider minimum (1) and with a stricter one.
for min_div in (1, 4):
    assert dot_clock(26_000_000, min_div)[0] == 26_000_000
    assert dot_clock(52_000_000, min_div)[0] == 52_000_000
assert dot_clock(26_000_000) == (26_000_000, "pll-video0", 78_000_000, 3)
assert dot_clock(52_000_000) == (52_000_000, "pll-video0", 156_000_000, 3)
# A rate the PLLs can't make exactly settles on the nearest one below it.
assert dot_clock(25_882_741) == (25_882_352, "pll-video0-4x", 1_320_000_000, 51)
# BaseOS reaches 26.252 MHz with the PLL's fractional mode, which mainline
# doesn't model for the video PLLs.
assert dot_clock(26_252_000)[0] == 26_250_000

# BaseOS's stock RG34XX-SP timing (820 x 536, PLL 288 MHz / 11) is 59.569 Hz in
# its host test; the same arithmetic here agrees.
vendor = dict(timings[0], hfp=55, hbp=41, vfp=36, vbp=16)
assert totals(vendor) == (820, 536)
assert round(refresh(vendor, Fraction(288_000_000, 11)) * 1000) == 59_569

# GBA: only the front porches grow, the clock is exact, under a ppm away.
ppm, best, parent, rate, div = solve(timings[0], GBA)[0]
assert (best["khz"], best["hfp"], best["vfp"]) == (26_200, 57, 33), best
assert {k: best[k] for k in ("hslen", "hbp", "vslen", "vbp", "flags")} == \
    {k: timings[0][k] for k in ("hslen", "hbp", "vslen", "vbp", "flags")}
assert ppm < 1 and abs(float(refresh(best)) - 59.7275) < 0.00002
assert dot_clock(26_200_000) == (26_200_000, "pll-video0", 393_000_000, 15)
assert dot_clock(26_200_000, 4)[0] == 26_200_000
for _, t, *_ in solve(timings[0], GBA):
    assert t["hfp"] >= 47 and t["vfp"] >= 33
    assert dot_clock(t["khz"] * 1000)[0] == t["khz"] * 1000

# A trial copy keeps the preferred record and the panel commands.
trial = append(blob, best)
assert decode(trial) == (0, timings + [best])
assert trial[-5:] == blob[-5:] and len(trial) == len(blob) + 32
one = panel(record(26_000), preferred=0)
assert decode(append(one, best))[1][1]["khz"] == 26_200

# The records kernel.sh builds when panel_rates=1: within 50 ppm, the lowest
# PLL rate, then the fewest added pixels. Sync widths and back porches stay.
RATES = {
    GBA: (27_000, 50, 54, 324_000_000),
    Fraction(21477272, 357366): (26_400, 49, 39, 528_000_000),     # SNES
    Fraction(53693175, 896040): (26_400, 59, 34, 528_000_000),     # Mega Drive
    Fraction(33513982, 560190): (26_880, 63, 42, 672_000_000),     # DS
    Fraction(50): (24_000, 63, 79, 288_000_000),                   # PAL
    Fraction(53203424, 1070460): (24_000, 58, 86, 288_000_000),    # PAL Mega Drive
}
for target, want in RATES.items():
    ppm, t, name, parent, div = pick(timings[0], target)
    assert (t["khz"], t["hfp"], t["vfp"], vco(name, parent)) == want, (float(target), t, name, parent)
    assert ppm <= 50 and dot_clock(t["khz"] * 1000)[:3] == (t["khz"] * 1000, name, parent)
    assert {k: t[k] for k in ("hactive", "hslen", "hbp", "vactive", "vslen", "vbp", "flags")} == \
        {k: timings[0][k] for k in ("hactive", "hslen", "hbp", "vactive", "vslen", "vbp", "flags")}
    assert t["hfp"] - 47 <= 16 and t["vfp"] >= 33
# Nothing within 50 ppm: the closest record instead.
assert pick(timings[0], GBA, within=0)[1]["khz"] == 26_200
assert vco("pll-video0", 78_000_000) == 312_000_000 and vco("pll-video0-4x", 672_000_000) == 672_000_000

for bad in (b"", blob.replace(b"PANEL", b"PANEX"), blob[:15] + b"\x02" + blob[16:], blob[:100]):
    try:
        decode(bad)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted a bad panel description")
print("ok")
