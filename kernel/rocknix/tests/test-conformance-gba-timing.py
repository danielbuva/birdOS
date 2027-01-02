#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA3d: independent timer/VBlank cadence of original GBA cartridge."""
import argparse,hashlib,importlib.util,os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('gba_input_build',HERE/'test-conformance-gba-input.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
FIX=HERE/'conformance/gba-timing';from adapter import capture
W,H=240,160
# Independently documented 228 scanlines × 1232 CPU cycles, timer /64.
TICKS=228*1232//64


def decode(rgb):
    white=rgb[10*W*3:10*W*3+3];black=rgb[136*3:136*3+3];assert white!=black
    values=[]
    for row in (0,16):
        value=0
        for col in range(16):
            px=rgb[((row*W+col*8)*3):((row*W+col*8)*3)+3];assert px in (white,black)
            if px==black:value|=1<<col
        values.append(value)
    for y in range(H):
        for x in range(W):
            col=x//8;row=0 if y<8 else 1 if 16<=y<24 else None
            want=black if row is not None and (col==17 or col<16 and values[row]&(1<<col)) else white
            i=(y*W+x)*3;assert rgb[i:i+3]==want,(x,y,rgb[i:i+3],want)
    return tuple(values)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fixture-only',action='store_true');ap.add_argument('--core',type=Path);ap.add_argument('--core-sha256');ap.add_argument('--clang',default=os.environ.get('BIRD_GBA_CLANG','clang-19'));ap.add_argument('--lld',default=os.environ.get('BIRD_GBA_LLD','ld.lld-19'));ns=ap.parse_args()
    tools=[shutil.which(x) for x in (ns.clang,ns.lld)]
    if not all(tools):print('SKIP: LLVM19.1.7 unavailable');return 77
    clang,lld=map(os.path.abspath,tools)
    if any('19.1.7' not in subprocess.check_output([x,'--version'],text=True).splitlines()[0] for x in (clang,lld)):print('SKIP: expected LLVM19.1.7');return 77
    assert TICKS==4389 and TICKS*64==280896
    with tempfile.TemporaryDirectory(prefix='bird-gba-timing-') as temp:
        folders=[Path(temp)/x for x in ('first','second')]
        for folder in folders:folder.mkdir()
        a,b=[m.build(clang,lld,x,source=FIX/'timing.c') for x in folders];assert a==b
        print('HOST: original deterministic timing ROM',hashlib.sha256(a).hexdigest(),'nominal timer ticks/frame',TICKS)
        if ns.fixture_only:return 0
        if not ns.core or not ns.core_sha256:print('SKIP: SHA-pinned native core required');return 77
        core=ns.core.resolve(strict=True);assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256
        count=0
        for trial,folder in enumerate(folders):
            prev=os.getcwd()
            try:
                os.chdir(folder);frames=capture(core,folder/'input.gba',64,{'mgba_use_bios':'OFF','mgba_skip_bios':'ON'},geometry=(W,H),checkpoints=set(range(40,56)))
            finally:os.chdir(prev)
            values=[decode(f) for f in frames];assert len(values)==16
            assert all((b[1]-a[1])&65535==1 for a,b in zip(values,values[1:])),values
            # Polling VCOUNT is quantized by the free-running /64 timer and
            # may cross one tick boundary; do not infer sub-tick precision.
            assert all(abs(t-TICKS)<=1 for t,_ in values),values
            # Consecutive interval errors telescope: sample endpoints only.
            assert abs(sum(t for t,_ in values)-16*TICKS)<=1,values
            print('trial',trial,'intervals',[t for t,_ in values],'frame sequence',[c for _,c in values]);count+=len(values)*W*H
        print('PASS native picture and timer cadence',count,'logical pixels; 32 interval readings; no physical timing claim')
    return 0
if __name__=='__main__':raise SystemExit(main())
