#!/usr/bin/env python3
"""Panel timing records and the H700 dot clock, for refresh-rate proposals.

    panel-timing.py show FILE.panel
    panel-timing.py solve FILE.panel HZ [--index N]
    panel-timing.py trial FILE.panel HZ OUT.panel [--index N] [--times N]

`show` decodes the timing records of a panel description (the format of
ROCKNIX's generic panel patch 0110: big-endian, 16-byte header, 48-byte
configuration, 32-byte timing records, then commands). `solve` finds the
record closest to a target refresh that the pinned 7.0.11 clock code can
produce exactly. `trial` appends the record `pick` chooses (same clock,
front porches only, so the switch needs no modeset), never preferred;
kernel.sh runs it for each console rate birdOS matches when panel_rates=1
(docs/DISPLAY_REFRESH_PROPOSAL.md).

The clock model follows Linux 7.0.11: sun4i_tcon_dclk.c walks TCON dividers
min..127 and takes the first exact parent rate, else the nearest below.
tcon-lcd0 (ccu-sun50i-h616.c) muxes pll-video0, pll-video0-4x, pll-video1,
pll-video1-4x and keeps the highest rate not above the request. Each video
PLL is 24 MHz * N / M with N 12..256, M 1..2, 288..2400 MHz, and the 1x
output divides that by four. There is no fractional (SDM) mode on these PLLs
in mainline, so only integer N, M and divider are reachable.
"""
from fractions import Fraction
import struct
import sys

MAGIC = b"PANEL-FIRMWARE\0"
HEADER, CONFIG, RECORD = 16, 48, 32
REF = 24_000_000
VCO_MIN, VCO_MAX = 288_000_000, 2_400_000_000
FIELDS = ("hactive", "hfp", "hslen", "hbp", "vactive", "vfp", "vslen", "vbp")


def decode(blob):
    if len(blob) < HEADER + CONFIG or blob[:15] != MAGIC or blob[15] != 1:
        raise ValueError("not a version 1 panel description")
    preferred, count = blob[HEADER + CONFIG - 2], blob[HEADER + CONFIG - 1]
    end = HEADER + CONFIG + count * RECORD
    if len(blob) < end:
        raise ValueError("timing records run past the end of the file")
    timings = []
    for i in range(count):
        at = HEADER + CONFIG + i * RECORD
        values = struct.unpack_from(">8HII", blob, at)
        t = dict(zip(FIELDS, values[:8]), khz=values[8], flags=values[9])
        timings.append(t)
    return preferred, timings


def totals(t):
    return (t["hactive"] + t["hfp"] + t["hslen"] + t["hbp"],
            t["vactive"] + t["vfp"] + t["vslen"] + t["vbp"])


def refresh(t, hz=None):
    ht, vt = totals(t)
    return Fraction(t["khz"] * 1000 if hz is None else hz, ht * vt)


def _vco(target):
    """ccu_nm_determine_rate for a video PLL, in VCO terms."""
    if target < VCO_MIN:
        return VCO_MIN          # clamped above the request
    if target > VCO_MAX:
        return VCO_MAX
    best = 0
    for m in (1, 2):
        n = min(256, target * m // REF)
        if n >= 12 and REF * n // m <= target:
            best = max(best, REF * n // m)
    return best


def _parents(rate):
    """Rates each tcon-lcd0 parent would round `rate` to (video1 equals video0)."""
    one = _vco(rate * 4) // 4
    four = (_vco(rate // 4 * 4) // 4) * 4
    return (("pll-video0", one), ("pll-video0-4x", four))


def _mux(rate):
    best = None
    for name, got in _parents(rate):
        if got <= rate and (best is None or got > best[1]):
            best = (name, got)
    return best


def dot_clock(hz, min_div=1):
    """What clk_set_rate(dclk, hz) settles on: (rate, parent, parent rate, divider)."""
    best = (0, None, 0, 1)
    for div in range(min_div, 128):
        ideal = hz * div
        picked = _mux(ideal)
        if picked is None:
            continue
        name, parent = picked
        if parent == ideal:
            return hz, name, parent, div
        if hz - parent // div < hz - best[2] // best[3]:
            best = (parent // div, name, parent, div)
    return best


def solve(stock, target, khz=(24_000, 27_000), extra=(16, 32), min_div=1, limit=8):
    """Records that only lengthen the front porches and hit a clock exactly.

    Sync widths and back porches stay as the panel description has them, so
    the picture keeps its place. Returns candidates, best first, as
    (ppm, record, parent, parent rate, divider)."""
    exact = {}
    for m in (1, 2):
        for n in range(12, 257):
            if REF * n % m:
                continue
            vco = REF * n // m
            if not VCO_MIN <= vco <= VCO_MAX:
                continue
            for parent in (vco, vco // 4):
                for div in range(min_div, 128):
                    if parent % (div * 1000) == 0 and khz[0] <= parent // div // 1000 <= khz[1]:
                        exact.setdefault(parent // div // 1000, True)
    ht0, vt0 = totals(stock)
    found = []
    for k in exact:
        for dh in range(extra[0] + 1):
            for dv in range(extra[1] + 1):
                rate = Fraction(k * 1000, (ht0 + dh) * (vt0 + dv))
                found.append((abs(rate - target) / target, k, dh, dv))
    found.sort()
    out = []
    for err, k, dh, dv in found:
        got, name, parent, div = dot_clock(k * 1000, min_div)
        if got != k * 1000:
            continue
        t = dict(stock, hfp=stock["hfp"] + dh, vfp=stock["vfp"] + dv, khz=k)
        out.append((float(err) * 1e6, t, name, parent, div))
        if len(out) == limit:
            break
    return out


def pick(stock, target, within=50, shrink=8, grow=(32, 160)):
    """The record birdOS builds for a target refresh.

    It keeps the panel's own pixel clock, sync widths and back porches and
    moves only the front porches, so h700-retime.patch can switch to it
    with new totals and the panel on: no PLL relock, no modeset. Among
    records within `within` ppm it takes the smallest porch change, then
    the smallest error. Original crystals drift more than 50 ppm, so the
    last few ppm buy nothing a player can see. Porches may shrink by up to
    `shrink` and grow by up to `grow` (horizontal, vertical); 50 Hz needs
    about 100 more lines."""
    ht0, vt0 = totals(stock)
    hz = stock["khz"] * 1000
    best = None
    for dh in range(-min(shrink, stock["hfp"] - 1), grow[0] + 1):
        for dv in range(-min(shrink, stock["vfp"] - 1), grow[1] + 1):
            err = abs(Fraction(hz, (ht0 + dh) * (vt0 + dv)) - target) / target
            key = (err > Fraction(within, 10**6), abs(dh) + abs(dv) if err <= Fraction(within, 10**6) else 0,
                   err)
            if best is None or key < best[0]:
                best = (key, dh, dv)
    _, dh, dv = best
    t = dict(stock, hfp=stock["hfp"] + dh, vfp=stock["vfp"] + dv)
    got, name, parent, div = dot_clock(hz)
    return float(best[0][2]) * 1e6, t, name, parent, div


def append(blob, record):
    preferred, timings = decode(blob)
    end = HEADER + CONFIG + len(timings) * RECORD
    packed = struct.pack(">8HII8x", *(record[f] for f in FIELDS), record["khz"], record["flags"])
    out = bytearray(blob[:end] + packed + blob[end:])
    out[HEADER + CONFIG - 1] = len(timings) + 1
    assert out[HEADER + CONFIG - 2] == preferred
    return bytes(out)


def describe(t):
    ht, vt = totals(t)
    return (f"{t['khz']} kHz, H {t['hactive']}/{t['hfp']}/{t['hslen']}/{t['hbp']}"
            f" V {t['vactive']}/{t['vfp']}/{t['vslen']}/{t['vbp']}, {ht} x {vt},"
            f" {float(refresh(t)):.6f} Hz")


def main(argv):
    if len(argv) < 2 or argv[0] not in ("show", "solve", "trial"):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    index = 0
    if "--index" in argv:
        at = argv.index("--index")
        index = int(argv[at + 1])
        del argv[at:at + 2]
    times = 1
    if "--times" in argv:       # each picture shown N times: N * HZ
        at = argv.index("--times")
        times = int(argv[at + 1])
        del argv[at:at + 2]
    blob = open(argv[1], "rb").read()
    preferred, timings = decode(blob)
    if argv[0] == "show":
        for i, t in enumerate(timings):
            got, name, parent, div = dot_clock(t["khz"] * 1000)
            mark = "*" if i == preferred else " "
            print(f"{mark}{i}: {describe(t)}; clock {got} Hz from {name} {parent} / {div}")
        return 0
    target = Fraction(argv[2]) * times
    if argv[0] == "solve":
        found = solve(timings[index], target)
        for ppm, t, name, parent, div in found:
            print(f"{ppm:9.3f} ppm  {describe(t)}  ({name} {parent} / {div})")
        return 0
    ppm, record, name, parent, div = pick(timings[index], target)
    open(argv[3], "wb").write(append(blob, record))
    print(f"appended record {len(timings)}: {describe(record)}; {ppm:.2f} ppm,"
          f" {name} {parent} / {div}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
