#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA11d original MSX1 AY-3-8910 diagnostics."""
import argparse,hashlib,os,struct,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'conformance/ca11-msx-audio'))
import build,oracle,adapter
Z80='788a3f6833d627c9bd6742888d9e5269ef02d3f28df38233753b613ec5f4a6b4'
PIN={'emu2149.c':'07fc71c1c43d37f36bc24e0ecddd3db3e2d25c89b8383360fcffaa12b4e82a79','emu2149.h':'58acf90feeb2ee07cb85af2b2df9e034cb45a385fffcd826410dd06577127044','LICENSE':'e0db14654c1f977ec384c3fad3baf6e1f4d21c8369946823bbb6d4e06ebc372b'}
def sha(data):return hashlib.sha256(data).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--fixture-only',action='store_true');p.add_argument('--z80ex',type=Path);p.add_argument('--emu2149-source',type=Path);p.add_argument('--out',type=Path);a=p.parse_args()
    if bool(a.z80ex)!=bool(a.emu2149_source):p.error('provide both exact CPU library and renderer sources')
    native=bool(a.z80ex)
    if native:
        a.z80ex=a.z80ex.resolve(strict=True);a.emu2149_source=a.emu2149_source.resolve(strict=True)
        assert sha(a.z80ex.read_bytes())==Z80
        for f,hash in PIN.items():assert sha((a.emu2149_source/f).read_bytes())==hash,f
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='bird-msx-ay-') as tmp:
        library=Path(tmp)/'ay.so'
        if native:subprocess.run([os.environ.get('CC','cc'),'-O2','-shared','-fPIC',str(a.emu2149_source/'emu2149.c'),'-o',str(library),'-lm'],check=True,timeout=30)
        writes=sample_count=0;results={};pcm_hashes={}
        for case in build.CASES:
            rom,again=build.make(case),build.make(case);assert rom==again
            trace=oracle.static_trace(rom);assert oracle.registers(trace)==oracle.expected(case)
            print(case[0],sha(rom),'registers',oracle.expected(case))
            if native:
                observed=adapter.cpu_trace(rom,a.z80ex);other=adapter.cpu_trace(again,a.z80ex);assert observed==other==trace
                x,y=adapter.render(observed,library),adapter.render(other,library);assert x==y
                results[case[0]]=oracle.check(case,x);pcm_hashes[case[0]]=sha(struct.pack(f'<{len(x)}h',*x));print('  native',results[case[0]],'PCM SHA256',pcm_hashes[case[0]])
                writes+=2*len(observed);sample_count+=2*len(x)
            if a.out:(a.out/(case[0]+'.rom')).write_bytes(rom)
        print('HOST:',len(build.CASES),'original deterministic cartridge pairs')
        if native:
            assert results['quiet-a'][0]<results['tone-a'][0]
            assert len({pcm_hashes[n] for n in ('noise-a','noise-b','noise-c')})==1
            print('Quiet/full AC RMS ratio',results['quiet-a'][0]/results['tone-a'][0])
            print('PASS: actual CPU/PSG chip witnesses:',writes,'port writes;',sample_count,'mono PCM samples, repeat-exact')
        elif not a.fixture_only:print('SKIP: exact native CPU/renderer unavailable');return 77
    return 0
if __name__=='__main__':raise SystemExit(main())
