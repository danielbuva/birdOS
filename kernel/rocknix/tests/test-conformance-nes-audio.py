#!/usr/bin/env python3
"""Original isolated NES APU signal conformance (NTSC)."""
import argparse
import hashlib
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "conformance" / "nes-audio"))
from cartridge import TONES, cartridge
from adapter import run

# Independent public hardware equations, with no core implementation constants.
CPU = 1789773


def expected_periods(name):
    return {"silent": (), "pulse1": (16*254,), "pulse2": (16*170,),
            "triangle": (32*254,), "noise-short": (202*31, 202*93),
            "dmc": (8*428,)}[name]


def corr(signal, lag):
    a, b = signal[:-lag], signal[lag:]
    return sum(x*y for x,y in zip(a,b)) / math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))


def check(name, rate, fps, pcm):
    # NES is mono, exposed as duplicate left/right by this core in default settings.
    assert len(pcm) % 2 == 0 and pcm[::2] == pcm[1::2]
    assert 59 < fps < 61
    assert abs(len(pcm)//2 - 120*rate/fps) < rate*0.04
    raw = pcm[::2][-int(rate*0.5):]
    mean = sum(raw)/len(raw)
    centered = [value-mean for value in raw]
    rms = math.sqrt(sum(value*value for value in centered)/len(centered))
    if name == "silent":
        assert rms < 4, f"unexpected AC in silent control: {rms}"
        return f"silent-control AC RMS={rms:.2f}"
    assert rms > 5, f"no significant AC in {name}: {rms}"
    # Match the expected period to the nearest sampled lag. Fractional sample
    # spacing and hardware filter variation mean raw PCM is not an exact oracle.
    signal = centered[:min(len(centered), 18000)]
    matched = []
    for cycles in expected_periods(name):
        expected = rate*cycles/CPU
        best = max((corr(signal, lag),lag) for lag in range(max(1,round(expected)-2),round(expected)+3))
        if best[0] > 0.85 and abs(best[1]-expected) <= 2:
            matched.append((cycles, expected, best))
    assert matched, f"no expected periodicity: {name}"
    cycles, expected, (value, lag) = matched[0]
    if name != "noise-short":
        assert corr(signal, max(1, round(expected/2))) < 0.75, "half-period also matches"
    return f"AC RMS={rms:.2f} expected lag={expected:.3f} observed lag={lag} corr={value:.4f}; expected {CPU/cycles:.3f} Hz"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--core", type=Path)
    p.add_argument("--fixture-only", action="store_true")
    args = p.parse_args()
    for tone in TONES:
        rom = cartridge(tone)
        assert len(rom) == 24592 and rom == cartridge(tone)
        assert int.from_bytes(rom[16+0x3ffc:16+0x3ffe],"little") == 0xc000
        assert rom[16+0x2000:16+0x2011] == bytes([15])*17
        print(tone.name, hashlib.sha256(rom).hexdigest(), "cycles", expected_periods(tone.name))
        if args.core:
            rate,fps,pcm = run(args.core,rom)
            print(f" {rate:.1f} Hz sample rate; {len(pcm)//2} stereo frames: {check(tone.name,rate,fps,pcm)}")
    if not args.core and not args.fixture_only:
        print("SKIP native execution: supply a compatible --core")
        return 77
    return 0


if __name__ == "__main__":
    sys.exit(main())
