#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Original static Intellivision raster fixture; actual replay is optional."""
import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

F = Path(__file__).resolve().parent / "conformance/ca12-intv-video"
sys.path.insert(0, str(F))
from build import cartridge, CFG, SCENES
from oracle import expected, pgm
from adapter import decode_setup, decode_picture, native_capture, compare_native


def make(directory):
    directory.mkdir(parents=True, exist_ok=False)
    for mode in SCENES:
        (directory / (mode+".bin")).write_bytes(cartridge(mode))
        (directory / (mode+".cfg")).write_bytes(CFG)
        (directory / (mode+".pgm")).write_bytes(pgm(expected(mode)))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fixture-only", action="store_true")
    ap.add_argument("--output", type=Path)
    ap.add_argument("--core", type=Path, help="explicitly supplied MPL-2.0 native ivemu stand-in")
    ap.add_argument("--core-sha256", help="exact SHA-256 of the supplied core")
    ap.add_argument("--observed", type=Path, help="directory of independently captured 159x96 logical-index PGMs")
    ap.add_argument("--generate-only", type=Path, help=argparse.SUPPRESS)
    ns=ap.parse_args()
    if ns.generate_only:
        make(ns.generate_only)
        return 0
    if bool(ns.core) != bool(ns.core_sha256): ap.error('supply both core and exact core SHA')
    if ns.core:
        ns.core=ns.core.resolve(strict=True)
        if hashlib.sha256(ns.core.read_bytes()).hexdigest()!=ns.core_sha256: ap.error('core SHA does not match')
    total = 0
    writes = 0
    native = 0
    palette,reverse={},{}
    with tempfile.TemporaryDirectory(prefix="bird-intv-video-") as d:
        a,b=Path(d)/"first",Path(d)/"second"
        # Separate Python starts and directories for two builds.
        for path in (a,b):
            subprocess.run([sys.executable,"-B",__file__,"--generate-only",str(path)],check=True,timeout=30)
        for mode in SCENES:
            for ext in ("bin","cfg","pgm"):
                assert (a/(mode+"."+ext)).read_bytes()==(b/(mode+"."+ext)).read_bytes()
            raw=(a/(mode+".bin")).read_bytes()
            mem,fgbg,count=decode_setup(raw)
            got=decode_picture(mem,fgbg)
            want=expected(mode)
            assert got==want,(mode,next((i for i,(x,y) in enumerate(zip(got,want)) if x!=y),None))
            assert len(set(want))>=8
            total+=len(want)
            writes+=count
            if ns.core:
                for path in (a,b):
                    for frame in native_capture(ns.core,path/(mode+".bin")):
                        native+=compare_native(frame,want,palette,reverse)
            if ns.observed:
                assert (ns.observed/(mode+".pgm")).read_bytes()==pgm(want),mode
            print(mode,"ROM",hashlib.sha256(raw).hexdigest(),"logical picture",hashlib.sha256(want).hexdigest())
    if ns.output: make(ns.output)
    print(f"HOST: 4 reproducible original cartridges; {total} decoded exact logical pixels from {writes} setup stores")
    if ns.core:
        assert len(palette)==len(reverse)==16
        print(f"PASS native ivemu: {native//4} logical placements, {native} duplicated pixel samples, all 16 shared color classes")
    if ns.observed:
        print("PASS: supplied independent logical captures match; record capture provenance separately.")
    elif not ns.fixture_only and not ns.core:
        print("SKIP: no approved native Intellivision core and lawful EXEC/GROM facility; no emulator execution.")
        return 77
    return 0

if __name__=="__main__":
    raise SystemExit(main())
