#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CA12f: original two-port Intellivision controller diagnostic."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile

D=Path(__file__).resolve().parent/'conformance'
sys.dont_write_bytecode=True

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

build=load('input_build',D/'ca12-intv-input/build.py')
oracle=load('input_oracle',D/'ca12-intv-input/oracle.py')
adapter=load('video_adapter',D/'ca12-intv-video/adapter.py')
def digest(data):return hashlib.sha256(data).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--core',type=Path)
    p.add_argument('--core-sha256')
    a=p.parse_args()
    if bool(a.core)!=bool(a.core_sha256):p.error('supply core and exact SHA256')
    if a.core:
        a.core=a.core.resolve(strict=True)
        if digest(a.core.read_bytes())!=a.core_sha256.lower():p.error('core SHA mismatch')
    expected=[oracle.expected(l,r) for l,r,_ in oracle.CASES]
    assert expected[0]==expected[5]==expected[-1] and expected[1]==expected[2]
    assert len(set(expected))==12
    with tempfile.TemporaryDirectory() as t:
        paths=[]
        for name in ('first','second'):
            path=Path(t)/name/'input.bin'
            path.parent.mkdir()
            path.write_bytes(build.cartridge())
            path.with_suffix('.cfg').write_bytes(build.CFG)
            paths.append(path)
        assert paths[0].read_bytes()==paths[1].read_bytes() and paths[0].with_suffix('.cfg').read_bytes()==paths[1].with_suffix('.cfg').read_bytes()
        print('HOST fixture: two original matching builds',digest(paths[0].read_bytes()))
        if a.fixture_only:return 0
        if not a.core:
            print('SKIP native replay: supply approved core and SHA')
            return 77
        schedule=[((l,r),8) for l,r,_ in oracle.CASES]
        palette,reverse={},{}
        runs=[]
        pixels=0
        for path in paths:
            frames=adapter.native_capture(a.core,path,count=32,input_schedule=schedule)
            assert len(frames)==len(expected)
            for i,(frame,want) in enumerate(zip(frames,expected)):
                try:pixels+=adapter.compare_native(frame,want,palette,reverse)
                except AssertionError as e:raise AssertionError((i,oracle.CASES[i],e)) from e
            assert frames[0]==frames[5]==frames[-1] and frames[1]==frames[2]
            runs.append(frames)
        assert runs[0]==runs[1] and len(palette)==len(reverse)==8
        print('HOST CORE:', pixels//4,'logical placements;',pixels,'doubled samples; sequence SHA256',digest(b''.join(runs[0])))
    return 0
if __name__=='__main__':sys.exit(main())
