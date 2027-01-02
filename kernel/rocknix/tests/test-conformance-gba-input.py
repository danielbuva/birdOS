#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA3c: independent GBA ten-button matrix picture and normal transitions."""
import argparse,hashlib,os,shutil,subprocess,sys,tempfile
from pathlib import Path
FIX=Path(__file__).resolve().parent/'conformance/gba-input';sys.path.insert(0,str(FIX.parent/'gb-video'));from adapter import capture
ORDER=('a','b','select','start','right','left','up','down','r','l')
IDS={'b':0,'select':2,'start':3,'up':4,'down':5,'left':6,'right':7,'a':8,'l':10,'r':11}
CASES=[(),('a',),('b',),(),('select',),('start',),('right',),('left',),(),('up',),('down',),('r',),('l',),(),('right','up','a','r'),('left','down','b','l'),('a','b','l','r'),()]
W,H=240,160

def expected(keys):return bytes(y<8 and (x//8==11 or x//8<10 and ORDER[x//8] in keys) for y in range(H) for x in range(W))

def classify(rgb):
    white=rgb[W*10*3:W*10*3+3];black=rgb[88*3:88*3+3];assert white!=black
    result=bytearray()
    for i in range(0,len(rgb),3):
        v=rgb[i:i+3];assert v in (white,black),(i//3,v);result.append(v==black)
    return bytes(result)


def build(clang,lld,folder,source=FIX/'input.c'):
    shutil.copyfile(source,folder/'scene.c')
    for name in ('start.S','rom.ld'):shutil.copyfile(FIX.parent/'gba-video'/name,folder/name)
    flags=['--target=armv4t-none-eabi','-mcpu=arm7tdmi','-marm']
    def run(args):subprocess.run(args,cwd=folder,check=True,timeout=30)
    run([clang,*flags,'-std=c11','-O2','-ffreestanding','-fno-builtin','-c','scene.c','-o','scene.o'])
    run([clang,*flags,'-c','start.S','-o','start.o'])
    run([lld,'--oformat=binary','-T','rom.ld','start.o','scene.o','-o','input.gba'])
    raw=bytearray((folder/'input.gba').read_bytes());assert len(raw)>=192 and raw[0xB2]==0x96 and raw[4:0xA0]==bytes(156)
    raw[0xBD]=(-0x19-sum(raw[0xA0:0xBD]))&255;assert (sum(raw[0xA0:0xBE])+0x19)&255==0;raw+=bytes(-len(raw)%0x10000);(folder/'input.gba').write_bytes(raw);return raw


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fixture-only',action='store_true');ap.add_argument('--core',type=Path);ap.add_argument('--core-sha256');ap.add_argument('--clang',default=os.environ.get('BIRD_GBA_CLANG','clang-19'));ap.add_argument('--lld',default=os.environ.get('BIRD_GBA_LLD','ld.lld-19'));ns=ap.parse_args()
    tools=[shutil.which(x) for x in (ns.clang,ns.lld)]
    if not all(tools):print('SKIP: LLVM 19.1.7 unavailable');return 77
    clang,lld=map(os.path.abspath,tools)
    for t in (clang,lld):
        line=subprocess.check_output([t,'--version'],text=True).splitlines()[0]
        if '19.1.7' not in line:print('SKIP: expected LLVM19.1.7, got',line);return 77
        print(line)
    for keys in CASES:assert sum(expected(keys))==64*(len(keys)+1)
    assert len({expected(k) for k in CASES})==len(set(CASES))
    warm,step=30,12;checkpoints={warm+(i+1)*step-1 for i in range(len(CASES))};count=0
    def inputs(n):return [IDS[k] for k in CASES[min(max(n-warm,0)//step,len(CASES)-1)]]
    with tempfile.TemporaryDirectory(prefix='bird-gba-input-') as temp:
        paths=[Path(temp)/x for x in ('first','second')]
        for p in paths:p.mkdir()
        a,b=(build(clang,lld,p) for p in paths);assert a==b
        print('HOST: original deterministic ROM',hashlib.sha256(a).hexdigest(),'; 18 independently expected states')
        if ns.fixture_only:return 0
        if not ns.core or not ns.core_sha256:print('SKIP: SHA-pinned native stand-in required');return 77
        core=ns.core.resolve(strict=True);assert hashlib.sha256(core.read_bytes()).hexdigest()==ns.core_sha256
        for trial,p in enumerate(paths):
            prev=os.getcwd()
            try:
                os.chdir(p);frames=capture(core,p/'input.gba',warm+step*len(CASES),{'mgba_use_bios':'OFF','mgba_skip_bios':'ON'},geometry=(W,H),inputs=inputs,checkpoints=checkpoints)
            finally:os.chdir(prev)
            assert len(frames)==len(CASES)
            for keys,f in zip(CASES,frames):
                got=classify(f);want=expected(keys);assert got==want,(trial,keys,next((i for i,(a,b) in enumerate(zip(got,want)) if a!=b),None));count+=len(want)
    print(f'PASS native placements: {count} pixels; 36 held/changed/released states')
    return 0
if __name__=='__main__':raise SystemExit(main())
