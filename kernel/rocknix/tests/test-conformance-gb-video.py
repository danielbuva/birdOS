#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Original Game Boy and Color raster oracle and optional native core replay."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

FIXTURES=Path(__file__).resolve().parent/"conformance/gb-video"
sys.path.insert(0,str(FIXTURES))
from build import CASES, build, encode_tiles
from oracle import frame, pattern, ppm, WIDTH, HEIGHT
from adapter import canonical_dmg, capture, convert

# Source-controlled witness checks, independent of any emulator or generated artifact.
HASHES={
    "dmg-u8":("1d6bee9a998702c103c895088f3d9dd9160375b993ab83a43bbde98fd6cbe393",
              "ed2030370c8ab0206d711948a97f6792f2f08ffe90997ce922f5a4a1419aff50"),
    "dmg-s16":("952da4d391a027cef246b727cb09f70fd23dffeb5d607a6548d77992e87a9d0a",
               "6c1d1dc2ca1e0a10e8fc208fa7f26a82bebe30b92253fa210b83adeee9d9b232"),
    "cgb-u8":("6a8fe644f4244f7d3aceaac390696b84dc6bb11cb9b3fa827cb5600cf33558e4",
              "77bad29d595e95c28592eea9dcf2682a52250bc43c61d5917df8f38d31150aae"),
    "cgb-s16":("1f07b2df75fe2251b3577ed55ec1d191138d9fe7f9da0e01b3e650c1bde14d17",
               "b2ffb89ffccd322bbcbb92d60eca535b298e87ec18958d90918da498bf16c94c"),
}
def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_fixtures():
    # Decode every generated tile pixel and compare independent analytic shape,
    # including alternative addressing/bank data.
    for bank in range(2):
        for signed in range(2):
            tiles=encode_tiles(bank,signed)
            for tile in range(8):
                for y in range(8):
                    lo,hi=tiles[tile*16+y*2:tile*16+y*2+2]
                    for x in range(8):
                        actual=((lo>>(7-x))&1)|(((hi>>(7-x))&1)<<1)
                        expected=(pattern(tile,x,y)+signed)%4
                        assert actual==(3-expected if bank else expected)
    # Pixel-format adapter has an independent small sample in each public format.
    for fmt,values in ((0,(0x7C00,0x03E0,0x001F)),(1,(0xFF0000,0x00FF00,0x0000FF)),
                       (2,(0xF800,0x07E0,0x001F))):
        bpp=4 if fmt==1 else 2
        raw=b"".join(v.to_bytes(bpp,sys.byteorder) for v in values)+bytes(7)
        assert convert(raw,fmt,3,1,len(raw))==b"\xff\0\0\0\xff\0\0\0\xff"
    # A known monochrome tint must recover the same shade indices.
    assert canonical_dmg(bytes((15,0,0,60,5,0,120,10,0,180,20,0)))==bytes((0,)*3+(85,)*3+(170,)*3+(255,)*3)
    for case in CASES:
        rom=build(case)
        expected=frame(case)
        assert len(rom)==32768 and len(expected)==WIDTH*HEIGHT*3
        assert rom[0x100:0x104]==bytes((0,0xC3,0x50,1))
        assert rom[0x143]==(0xC0 if case.startswith("cgb") else 0)
        assert (-sum(rom[0x134:0x14D])-25)&255==rom[0x14D]
        assert (sum(rom[:0x14E])+sum(rom[0x150:]))&65535==int.from_bytes(rom[0x14E:0x150],"big")
        assert (digest(rom),digest(expected))==HASHES[case]
        print(case, "ROM", digest(rom), "RGB", digest(expected))
    print("PASS host fixture: 4 cartridge headers, 2,048 tile pixels, 92,160 expected display pixels, adapter samples")


def write_fixtures(directory):
    directory.mkdir(parents=True,exist_ok=False)
    for case in CASES:
        (directory/(case+(".gbc" if case.startswith("cgb") else ".gb"))).write_bytes(build(case))
        (directory/(case+".ppm")).write_bytes(ppm(case))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fixture-only",action="store_true",help="verify source and generated artifacts, not an emulator")
    ap.add_argument("--output",type=Path,help="write original cartridges and expected PPM to a NEW directory")
    ap.add_argument("--core",type=Path,help="owner-approved independently prepared native libretro core")
    ap.add_argument("--core-sha256",help="required SHA-256 of that exact pinned artifact")
    ap.add_argument("--option",action="append",default=[],metavar="KEY=VALUE",help="explicit core display settings, e.g. color correction off")
    ap.add_argument("--palette-classes", action="store_true", help="separate CGB color-class placement check; not exact RGB")
    ap.add_argument("--frames",type=int,default=120)
    ap.add_argument("--worker",nargs=3,help=argparse.SUPPRESS)
    ns=ap.parse_args()
    opts=dict(v.split("=",1) for v in ns.option)
    if not 30<=ns.frames<=1800:
        ap.error("--frames must be 30..1800")
    if ns.worker:
        src,rom,dst=map(Path,ns.worker)
        pictures=capture(src,rom,ns.frames,opts)
        dst.write_bytes(b"".join(pictures))
        return 0
    check_fixtures()
    if ns.output:
        write_fixtures(ns.output)
    if ns.fixture_only:
        return 0
    if not ns.core or not ns.core_sha256:
        print("SKIP native replay: exact approved pinned GB/CGB core absent")
        return 77
    core=ns.core.resolve(strict=True)
    if digest(core.read_bytes())!=ns.core_sha256.lower():
        ap.error("core SHA-256 mismatch")
    script=Path(__file__).resolve()
    comparisons=0
    palettes={}
    size=WIDTH*HEIGHT*3
    with tempfile.TemporaryDirectory(prefix="bird-gb-video-") as tmp:
        for trial in range(2):
            for case in CASES:
                work=Path(tmp)/f"{trial}-{case}"
                work.mkdir()
                rom=work/("scene.gbc" if case.startswith("cgb") else "scene.gb")
                rom.write_bytes(build(case))
                out=work/"frames.rgb"
                cmd=[sys.executable,"-B",str(script),"--worker",str(core),str(rom),str(out),"--frames",str(ns.frames)]
                for opt in ns.option:
                    cmd.extend(("--option",opt))
                subprocess.run(cmd,cwd=work,check=True,timeout=90)
                data=out.read_bytes()
                assert len(data)==size*8,(case,len(data))
                expected=frame(case)
                for j in range(8):
                    observed=data[j*size:(j+1)*size]
                    if case.startswith("dmg"):
                        observed=canonical_dmg(observed)
                    if case.startswith("cgb") and ns.palette_classes:
                        mapping=palettes.setdefault(case,{})
                        reverse={value:key for key,value in mapping.items()}
                        for i in range(0,size,3):
                            a,b=expected[i:i+3],observed[i:i+3]
                            assert mapping.setdefault(a,b)==b, (case, trial, j, i//3, "inconsistent palette class")
                            assert reverse.setdefault(b,a)==a, (case, trial, j, i//3, "merged palette classes")
                    elif observed!=expected:
                        at=next(i for i in range(0,size,3) if observed[i:i+3]!=expected[i:i+3])
                        y,x=divmod(at//3,WIDTH)
                        raise AssertionError(f"{case}, trial {trial}, frame {j}, pixel ({x},{y}): "
                                             f"{tuple(observed[at:at+3])} != {tuple(expected[at:at+3])}")
                    comparisons+=WIDTH*HEIGHT
    mode="DMG shade / CGB palette-class placement (not exact RGB)" if ns.palette_classes else "DMG shade / CGB exact RGB"
    print(f"PASS native host only: {mode}, {comparisons} pixels, two fresh runs per cartridge; core {ns.core_sha256}")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
