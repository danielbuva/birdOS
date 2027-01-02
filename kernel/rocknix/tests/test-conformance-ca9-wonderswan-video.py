#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA9a WonderSwan original video diagnostic and independent digital raster."""
import argparse,hashlib,pathlib,shutil,struct,subprocess,sys,tempfile
sys.dont_write_bytecode=True
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent/"conformance"/"ca9-wonderswan-video"))
from build import MODES,build,tiles,pixels
from oracle import ppm

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=pathlib.Path,help="new output directory for cartridges and exact digital PPM")
    ap.add_argument("--actual-dir",type=pathlib.Path,help="external native RGB P6 PPM captures; no scaling/color correction")
    ap.add_argument("--build-only",action="store_true")
    args=ap.parse_args()
    assembler,objcopy=shutil.which("as"),shutil.which("objcopy")
    if not assembler or not objcopy:
        print("SKIP: GNU binutils x86 assembler/objcopy unavailable")
        return 77
    for tool in (assembler,objcopy):
        version=subprocess.check_output([tool,"--version"],text=True).splitlines()[0]
        print(version)
        if not version.endswith(" 2.44"):
            print("SKIP: this build is pinned to GNU Binutils 2.44")
            return 77
        print("tool SHA256",hashlib.sha256(pathlib.Path(tool).read_bytes()).hexdigest())
    assert ppm(0xc0)==ppm(0xe0), "4bpp planar and packed have the same digital scene"
    if args.out:
        args.out.mkdir()
    for name,mode in MODES.items():
        with tempfile.TemporaryDirectory(prefix="bird-ws-a-") as a,tempfile.TemporaryDirectory(prefix="bird-ws-b-") as b:
            rom=build(mode,pathlib.Path(a)/"work",assembler,objcopy)
            rhs=build(mode,pathlib.Path(b)/"other",assembler,objcopy)
            assert rom==rhs and len(rom)==131072
            assert struct.unpack("<H",rom[-2:])[0]==sum(rom[:-2])&0xffff
            assert rom[-9]==bool(mode) and rom[-5]==0
            image=ppm(mode)
            assert len(image)==len(b"P6\n224 144\n255\n")+224*144*3
            # Independently decode each encoded tile pixel (separate bit read).
            raw=tiles(mode)
            stride=4 if mode>=0xc0 else 2
            for t in range(4):
                decoded=[]
                for y in range(8):
                    for x in range(8):
                        p=(t*8+y)*stride
                        if mode==0xe0:
                            v=(raw[p+x//2]>>(0 if x%2 else 4))&15
                        else:
                            v=sum(((raw[p+i]>>(7-x))&1)<<i for i in range(stride))
                        decoded.append(v)
                assert decoded==list(pixels(t,16 if stride==4 else 4))
            ext="wsc" if mode else "ws"
            if args.out:
                (args.out/f"{name}.{ext}").write_bytes(rom)
                (args.out/f"{name}.ppm").write_bytes(image)
            if args.actual_dir:
                actual=(args.actual_dir/f"{name}.ppm").read_bytes()
                assert actual==image, f"{name}: external image differs"
            print(name,len(rom),"ROM",hashlib.sha256(rom).hexdigest(),
                  "digital image",hashlib.sha256(image).hexdigest())
    print("HOST: 4 deterministic cartridges, 1,024 decoded tile pixels and 129,024 expected digital pixels")
    if args.actual_dir:
        print("External RGB captures match")
        return 0
    print("Emulator replay NOT RUN: no supplied exact-source native captures")
    return 0 if args.build_only else 77
if __name__=="__main__":
    sys.exit(main())
