#!/usr/bin/env python3
"""CA10d: original isolated TIA tone/noise period and silence checks."""
import argparse
import hashlib
from pathlib import Path
import sys
import tempfile
FIX=Path(__file__).resolve().parent/"conformance/atari2600-audio"
sys.path.insert(0,str(FIX))
from cartridge import build
from oracle import cases, period, score, initial_audio_registers
from adapter import capture

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fixture-only",action="store_true")
    ap.add_argument("--stella",type=Path)
    args=ap.parse_args()
    total=0;recorded=0;differences=[]
    with tempfile.TemporaryDirectory(prefix="bird-tia-audio-") as name:
        tmp=Path(name)
        for case,ch,mode,d,volume in cases():
            paths=[tmp/(case+"-a"),tmp/(case+"-b")]
            for p in paths:p.mkdir()
            a,b=build(ch,mode,d,volume),build(ch,mode,d,volume)
            assert a==b and len(a)==4096 and a[-4:]==bytes([0,0xf0,0,0xf0])
            # Independent decoder checks all six final audio setup registers.
            wanted={reg:0 for reg in range(0x15,0x1b)}
            wanted.update({0x15+ch:mode,0x17+ch:d,0x19+ch:volume})
            assert initial_audio_registers(a)==wanted
            for folder,rom in zip(paths,(a,b)):
                (folder/"original.a26").write_bytes(rom)
            assert (paths[0]/"original.a26").read_bytes()==(paths[1]/"original.a26").read_bytes()
            expected=float(period(mode,d)) if volume else None
            print(case,hashlib.sha256(a).hexdigest(),"expected lag",expected,flush=True)
            if args.fixture_only or not args.stella:continue
            for trial,folder in enumerate(paths):
                rom=folder/"original.a26"
                data,n=capture(args.stella.resolve(strict=True),rom,folder/"capture")
                recorded+=n
                # Fixed post-start windows; never search for a favorable time slice.
                for start in (24000,48000):
                    best,corr,rms=score(data[start:start+24000],mode,d,volume)
                    print("  ",trial,start,"obs",best,"corr",corr,"AC",rms,flush=True)
                    if volume and (abs(best-expected)>1 or corr<.93):
                        differences.append((case,trial,start,expected,best,corr))
                    total+=24000
    print("HOST: 21 original deterministic 4KiB cartridge pairs")
    if args.fixture_only:return 0
    if not args.stella:print("SKIP: SHA-pinned Stella SDL disk stand-in unavailable");return 77
    print(f"Native stand-in: {recorded} recorded stereo frames, {total} steady frames scored")
    for finding in differences:print("STRICT DIFFERENCE:",finding)
    print("PASS" if not differences else f"FAIL strict nominal comparisons: {len(differences)} differences")
    return int(bool(differences))

if __name__=="__main__":raise SystemExit(main())
