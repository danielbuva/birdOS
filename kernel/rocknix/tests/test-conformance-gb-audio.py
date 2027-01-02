#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check ordinary isolated DMG/CGB APU channels, periods and stereo routes."""
import argparse
import hashlib
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "conformance" / "gb-audio"))
from cartridge import CASES, build
from adapter import capture

# Independent dot clock and public APU period equations (in dot cycles).
DOT_CLOCK = 4194304
PERIODS = {"pulse1": 4*8*(2048-0x600), "pulse2": 4*8*(2048-0x640),
           "wave": 2*32*(2048-0x700), "noise7": 128*127,
           "noise15": 128*32767}


def center(samples):
    mean = sum(samples)/len(samples)
    return [x-mean for x in samples]


def rms(signal):
    return math.sqrt(sum(x*x for x in signal)/len(signal))


def corr(signal, lag):
    a, b = signal[:-lag], signal[lag:]
    return sum(x*y for x, y in zip(a, b))/math.sqrt(
        sum(x*x for x in a)*sum(y*y for y in b))


def check(case, rate, fps, samples):
    system, tone, route = case
    # Independent LCD frame cadence: 154 lines x 456 dots.
    assert abs(fps-DOT_CLOCK/(154*456)) < 0.02
    assert 22000 <= rate <= 196000
    assert len(samples) % 2 == 0
    assert abs(len(samples)//2 - 180*rate*(154*456)/DOT_CLOCK) <= 2
    left, right = (center(samples[i::2][-round(rate*1.6):]) for i in (0, 1))
    magnitudes = rms(left), rms(right)
    if tone == "silent":
        assert max(magnitudes) < 4, (case, magnitudes)
        return f"silence RMS L/R {magnitudes[0]:.2f}/{magnitudes[1]:.2f}"
    wanted = {"left": (left,), "right": (right,), "both": (left, right)}[route]
    blocked = {"left": (right,), "right": (left,), "both": ()}[route]
    assert all(rms(x)>5 for x in wanted), (case, magnitudes)
    assert all(rms(x)<4 and rms(x)<max(magnitudes)*.01 for x in blocked), (case, magnitudes)
    if route == "both":
        assert left == right, (case, "duplicate equal-volume channels differ")
    expected = rate * PERIODS[tone]/DOT_CLOCK
    signal = wanted[0]
    lag_range = range(max(1, round(expected)-2), round(expected)+3)
    correlation, lag = max((corr(signal, n), n) for n in lag_range)
    assert correlation > .85, (case, expected, lag, correlation)
    assert corr(signal, max(1, round(expected/2))) < .75, (case, "half-period also matches")
    return (f"RMS L/R {magnitudes[0]:.2f}/{magnitudes[1]:.2f}; "
            f"expected lag {expected:.3f}, observed {lag}, corr {correlation:.5f}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture-only", action="store_true")
    p.add_argument("--core", type=Path)
    p.add_argument("--core-sha256")
    args = p.parse_args()
    if bool(args.core) != bool(args.core_sha256):
        p.error("--core and --core-sha256 must be supplied together")
    if args.core:
        assert hashlib.sha256(args.core.read_bytes()).hexdigest() == args.core_sha256
    seen = set()
    total = 0
    routed = {}
    for case in CASES:
        rom = build(*case)
        assert rom == build(*case) and len(rom)==32768
        assert rom[0x143] == (0xC0 if case[0] == "cgb" else 0)
        assert (sum(rom[0x134:0x14D])+25+rom[0x14D]) & 255 == 0
        assert int.from_bytes(rom[0x14E:0x150],"big") == (
            sum(rom[:0x14E])+sum(rom[0x150:])) & 65535
        digest = hashlib.sha256(rom).hexdigest()
        assert digest not in seen
        seen.add(digest)
        print(*case, digest, "cycles", PERIODS.get(case[1]), flush=True)
        if args.core and not args.fixture_only:
            rate,fps,samples = capture(args.core, rom, case[0])
            total += len(samples)//2
            print(f" {rate:g}Hz, {fps:.6f}fps, {len(samples)//2} frames; "
                  + check(case, rate, fps, samples), flush=True)
            # All route fixtures differ only in NR51. Compare each side's
            # steady PCM against the same isolated signal when sent to both.
            system, tone, route = case
            if tone != "silent":
                count = round(rate*1.6)
                if route != "both":
                    lane = 0 if route == "left" else 1
                    routed[system, tone, route] = samples[lane::2][-count:]
                else:
                    assert samples[0::2][-count:] == routed.pop((system, tone, "left"))
                    assert samples[1::2][-count:] == routed.pop((system, tone, "right"))
    assert not routed
    print(f"PASS {len(seen)} deterministic original cartridges; {total} native stereo PCM frames")
    if not args.core and not args.fixture_only:
        print("SKIP native: supply --core and --core-sha256")
        return 77
    return 0


if __name__ == "__main__":
    sys.exit(main())
