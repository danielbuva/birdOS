#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA6b original SMS/GG PSG period, noise and stereo witnesses."""
import argparse,hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'conformance/ca6-audio'))
from build import build,cases
from oracle import expected_channels,period_clocks,check
from adapter import capture


def fixture(target,case,rom):
    assert len(rom)==32768 and rom[:3]==b'\xc3\x00\x01'
    assert rom[0x7ff0:0x7ff8]==b'TMR SEGA' and int.from_bytes(rom[0x7ffa:0x7ffc],'little')==sum(rom[:0x7ff0])%65536
    # Decode OUT statements independently into hardware register state.
    tones=[0,0,0]; att=[15]*4; noise=0; stereo=255; sel=None
    pos=0x104
    while rom[pos:pos+2]!=b'\x18\xfe':
        assert rom[pos]==0x3e and rom[pos+2]==0xd3 and rom[pos+4:pos+12]==bytes(8)
        val,port=rom[pos+1],rom[pos+3];pos+=12
        if port==6:
            assert target=='gg';stereo=val;continue
        assert port==0x7f
        if val&128:
            sel=(val>>4)&7
            if sel&1: att[sel//2]=val&15
            elif sel==6:noise=val&7
            else: tones[sel//2]=(tones[sel//2]&0x3f0)|(val&15)
        else:
            assert sel in (0,2,4); tones[sel//2]=(tones[sel//2]&15)|((val&63)<<4)
    _name,ch,n,nr,_route=case
    assert att==[4 if i==ch else 15 for i in range(4)]
    if ch is not None and ch<3:assert tones[ch]==n
    if ch==3:
        assert noise==nr
        if nr==3:assert tones[2]==n
    if target=='gg':
        l,r=expected_channels(target,case)
        assert stereo==((1<<(ch+4) if l else 0)|(1<<ch if r else 0))
    return hashlib.sha256(rom).hexdigest()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--fixture-only',action='store_true')
    ap.add_argument('--mednafen',type=Path)
    ap.add_argument('--exe-sha256')
    ap.add_argument('--out',type=Path,help='new folder for source-built ROMs (do not commit)')
    args=ap.parse_args()
    if bool(args.mednafen)!=bool(args.exe_sha256):ap.error('both executable and pin required')
    if args.mednafen and hashlib.sha256(args.mednafen.read_bytes()).hexdigest()!=args.exe_sha256:ap.error('executable pin mismatch')
    if args.out:args.out.mkdir(parents=True,exist_ok=False)
    total=0; frames=0
    for target in ('sms','gg'):
        for case in cases(target):
            rom=build(target,case);sha=fixture(target,case,rom)
            with tempfile.TemporaryDirectory(prefix='bird-psg-a-') as a,tempfile.TemporaryDirectory(prefix='bird-psg-b-') as b:
                paths=[Path(a)/('probe.'+target),Path(b)/('probe.'+target)]
                paths[0].write_bytes(rom);paths[1].write_bytes(build(target,case))
                assert paths[0].read_bytes()==paths[1].read_bytes()
                print(target,case[0],sha,'period clocks',period_clocks(case),'active L/R',expected_channels(target,case),flush=True)
                total+=1
                if args.out:(args.out/(case[0]+'.'+target)).write_bytes(rom)
                if args.mednafen and not args.fixture_only:
                    rate,ch,samples=capture(args.mednafen,paths[0],a)
                    result=check(target,case,rate,ch,samples);frames+=len(samples)//ch
                    print('NATIVE',json.dumps(result,sort_keys=True),flush=True)
    print('HOST fixture:',total,'original reproducible 32KiB ROMs')
    if args.fixture_only:return 0
    if not args.mednafen: print('SKIP: exact approved native host stand-in unavailable');return 77
    print('NATIVE host:',total,'captures',frames,'sample frames; not device timings or absolute amplitude');return 0


if __name__=='__main__':raise SystemExit(main())
