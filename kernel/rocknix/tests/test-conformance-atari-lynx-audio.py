#!/usr/bin/env python3
"""CA10j: original Lynx Mikey square-wave and stereo-route witness."""
from pathlib import Path
import argparse
import hashlib
import shutil
import sys
import tempfile
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent/'conformance'/'atari-lynx-audio'))
import build,oracle,adapter

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--py65-wheel',type=Path)
    p.add_argument('--libvgm-source',type=Path)
    p.add_argument('--cc',default='gcc')
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    if bool(a.py65_wheel)!=bool(a.libvgm_source):p.error('both CPU wheel and native Mikey source pin required')
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    cases=list(oracle.cases());samples=routes=writes=0;isolated={}
    with tempfile.TemporaryDirectory(prefix='bird-ca10j-') as tmp:
        exe=None
        if a.py65_wheel:
            cc=shutil.which(a.cc)
            if not cc:print('SKIP C compiler unavailable');return 77
            exe=adapter.compile_chip(a.libvgm_source.resolve(),Path(tmp),cc)
        for name,settings,route,want_l,want_r in cases:
            obj=build.make(settings,route); assert obj==build.make(settings,route) and obj[6:10]==b'BS93'
            if a.out:(a.out/(name+'.o')).write_bytes(obj)
            if exe:
                bus=adapter.execute(obj,a.py65_wheel)
                expected=[]
                for ch,(v,b,c) in enumerate(settings):
                    base=0xfd20+8*ch
                    expected.extend((base+r,d) for r,d in ((5,0),(0,v),(1,1),(2,0),(3,0),(4,b),(6,b),(7,0),(5,0x18|c)))
                expected.append((0xfd50,route))
                assert bus.writes==expected,(name,bus.writes,expected)
                left,right,data=adapter.render(exe,bus)
                if name.startswith('solo'):
                    ch=int(name[-1]);assert left==right
                    oracle.check_solo(left,oracle.PERIODS[ch]);isolated[ch]=left
                else:
                    assert left==oracle.mix(isolated,want_l),(name,'left')
                    assert right==oracle.mix(isolated,want_r),(name,'right')
                    routes+=len(left)+len(right)
                samples+=len(left)+len(right);writes+=len(bus.writes)
                if a.out:(a.out/(name+'.samples')).write_bytes(data)
                print(f'HOST CPU/chip: {name}, expected channel routes {want_l}/{want_r}, exact output match')
        if exe:print(f'HOST CPU/chip: {len(cases)} original executions, {writes} exact register writes, {samples} native stereo sample values, {routes} exact mixer-route values')
    print(f'HOST fixture: {len(cases)} original deterministic BLL objects; no full Lynx/BIOS/analog/hardware timing claim.')
    return 0 if a.fixture_only or a.py65_wheel else 77
if __name__=='__main__':sys.exit(main())
