#!/usr/bin/env python3
"""Build original SMS/GG diagnostic media and independently computed images."""
import argparse
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent / "conformance" / "ca6-video"
sys.path.insert(0,str(ROOT))
from build import build,cases
from oracle import pixels,ppm,dimensions,digest

EXPECTED = {
    ("sms",8): ("026c2f87b8884749328be0c6a17a9b796d2ce10da42e4981a7b22348b51bebfe",
               "b82eeb645c85973efc32c3d08973cd0d69c6c4ca569851d9f4a24988c0762fb0"),
    ("sms",16): ("967a6cebc70898750c602f18798fddebd9757ea6fbdbbecb1d79d51fd4252793",
                "a1fc44103b9e3ff80b8f0f4dea98e0eb9c0998ea0453501a3bfa4f199c8a49f4"),
    ("gg",8): ("5d3473602452837d0af5dd05555628b82a0b0158a094a1a8e80aa86d18b011d8",
              "735320a142b22f23db881d48f868af758b09e80e08551006d7bf9931c5178466"),
    ("gg",16): ("1793af1bf68918bedd76a75d741ae150fd37c20d41862fa43933a2947f79a726",
               "8b5476d724e6e884c49d6f90c1e288be9654f097c725dabaa720e24cfc936ecc"),
}

def validate(target,height):
    rom=build(target=="gg",height==16)
    assert rom==build(target=="gg",height==16)
    assert len(rom)==32768 and rom[0x7FF0:0x7FF8]==b"TMR SEGA"
    assert rom[0x7FFF]==(0x6C if target=="gg" else 0x4C)
    assert int.from_bytes(rom[0x7FFA:0x7FFC],"little")==sum(rom[:0x7FF0])%65536
    # Independently inspect authored table encodings, not the emitter's
    # internal Python functions. These are our cartridge data, not a core.
    for tile in range(16):
        for y in range(8):
            row=rom[0x1000+32*tile+4*y:0x1004+32*tile+4*y]
            for x in range(8):
                c=sum(((byte>>(7-x))&1)<<p for p,byte in enumerate(row))
                assert c==(0 if tile==0 else (tile+x*(1+tile%3)+2*y)&7)
    for r in range(28):
        for c in range(32):
            at=0x1200+2*(32*r+c)
            n=int.from_bytes(rom[at:at+2],"little")
            assert n&511==(c+2*r)%5
            assert (n>>9)&1==c%2
            assert (n>>10)&1==r%2
            assert (n>>11)&1==(c//2+r)%2
            assert (n>>12)&1==((c+r)%4==0)
    for i,(x,y,t) in enumerate(((83,57,6),(86,60,8),(121,91,10),
                                  (179,129,12),(33,17,14),(220,173,4))):
        assert rom[0x1900+i]+1==y
        assert rom[0x1980+i*2:0x1982+i*2]==bytes((x,t))
    assert rom[0x1906]==0xD0
    for bank in range(2):
        for idx in range(16):
            bits=idx%8 if bank==0 else 7-idx%8
            at=(bank*16+idx)*(2 if target=="gg" else 1)
            if target=="gg":
                expected=sum(15<<(i*4) for i in range(3) if bits&(1<<i))
                actual=int.from_bytes(rom[0x1A00+at:0x1A02+at],"little")
            else:
                expected=sum(3<<(i*2) for i in range(3) if bits&(1<<i))
                actual=rom[0x1A00+at]
            assert actual==expected
    w,h=dimensions(target)
    rgb=pixels(target,height)
    assert len(rgb)==w*h*3
    assert len(set(zip(rgb[::3],rgb[1::3],rgb[2::3])))==8
    assert (hashlib.sha256(rom).hexdigest(), digest(target,height)) == EXPECTED[target,height]
    print(f"{target} 8x{height} sprite: {w}x{h}, {w*h} expected pixels; "
          f"ROM {hashlib.sha256(rom).hexdigest()}, RGB {digest(target,height)}")
    return rom

def main():
    p=argparse.ArgumentParser(__doc__)
    p.add_argument("--out",type=Path,help="new output directory for generated diagnostic ROMs and expected PPMs")
    p.add_argument("--actual-dir", type=Path, help="externally captured, unscaled RGB24 frames named mode4-HEIGHT-TARGET.rgb")
    args=p.parse_args()
    if args.out:
        args.out.mkdir(parents=True,exist_ok=False)
    for target,height in cases():
        rom=validate(target,height)
        if args.actual_dir:
            name=f"mode4-{height}-{target}.rgb"
            actual=(args.actual_dir/name).read_bytes()
            expected=pixels(target,height)
            if actual != expected:
                if len(actual)!=len(expected):
                    print(f"{name}: expected {len(expected)} bytes, got {len(actual)}", file=sys.stderr)
                else:
                    delta=sum(actual[i:i+3]!=expected[i:i+3] for i in range(0,len(expected),3))
                    print(f"{name}: {delta} different pixels",file=sys.stderr)
                return 1
            print(f"External frame {name}: {len(expected)//3} identical pixels")
        if args.out:
            (args.out/f"mode4-{height}.{target}").write_bytes(rom)
            (args.out/f"mode4-{height}-{target}.ppm").write_bytes(ppm(target,height))
    print("HOST: generated ROMs and independently computed reference images checked.")
    if args.actual_dir:
        print("External capture comparison passed; source of supplied frames not independently established.")
    else:
        print("External capture facility unavailable/not requested; no emulator executed.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
