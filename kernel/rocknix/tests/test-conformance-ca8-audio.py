#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA8b original NGP/NGPC sound witness, optional pinned Mednafen native replay."""
import argparse,hashlib,importlib.util,sys,tempfile
from pathlib import Path
FIX=Path(__file__).resolve().parent/'conformance/ca8-audio'
sys.path.insert(0,str(FIX))
from build import CASES,cartridge
from oracle import inspect,score

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--mednafen',type=Path);p.add_argument('--exe-sha256')
    p.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[3])
    p.add_argument('--case',choices=[c.name for c in CASES])
    ns=p.parse_args();cases=[c for c in CASES if not ns.case or c.name==ns.case]
    frames=0
    with tempfile.TemporaryDirectory(prefix='bird-ngp-audio-') as d:
        root=Path(d);(root/'a').mkdir();(root/'b').mkdir()
        for case in cases:
            ext='.ngc' if case.color else '.ngp'
            a,b=[root/q/(case.name+ext) for q in ('a','b')]
            a.write_bytes(cartridge(case));b.write_bytes(cartridge(case))
            assert a.read_bytes()==b.read_bytes()
            info=inspect(a.read_bytes(),case)
            print(case.name,hashlib.sha256(a.read_bytes()).hexdigest(),info,'lag',case.lag,flush=True)
        print('HOST BUILD',len(cases),'original reproducible cartridges')
        if ns.fixture_only:return 0
        if not ns.mednafen or not ns.exe_sha256:
            print('SKIP: no exact native facility');return 77
        exe=ns.mednafen.resolve(strict=True);assert hashlib.sha256(exe.read_bytes()).hexdigest()==ns.exe_sha256
        common=ns.repo.resolve()/'kernel/rocknix/tests/conformance/ca6-audio/adapter.py'
        spec=importlib.util.spec_from_file_location('capture_wav',common);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        for case in cases:
            work=root/case.name;work.mkdir()
            rom=root/'a'/(case.name+('.ngc' if case.color else '.ngp'))
            rate,channels,pcm=module.capture(exe,rom,work)
            result=score(rate,channels,pcm,case);frames+=len(pcm)//channels
            print('NATIVE',case.name,len(pcm)//channels,result,flush=True)
    print('PASS',len(cases),'native initializations',frames,'recorded frames',len(cases)*24000,'scored stereo frames')
    return 0
if __name__=='__main__':raise SystemExit(main())
