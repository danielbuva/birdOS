#!/usr/bin/env python3
"""CA10i original Atari 7800 CPU TIA command and direct chip-tick witness."""
from pathlib import Path
import argparse
import hashlib
import shutil
import sys
import tempfile
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent/'conformance'/'atari7800-audio'))
import build,oracle,adapter

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--py65-wheel',type=Path)
    p.add_argument('--stella-source',type=Path)
    p.add_argument('--cxx',default='g++')
    p.add_argument('--out',type=Path,help='new directory for generated payloads and captures')
    a=p.parse_args()
    if bool(a.py65_wheel)!=bool(a.stella_source):p.error('both CPU wheel and TIA source required')
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    cases=list(oracle.cases());count=0;compared=0;writes=0;routes={}
    with tempfile.TemporaryDirectory(prefix='bird-ca10i-') as tmp:
        exe=None
        if a.py65_wheel:
            cxx=shutil.which(a.cxx)
            if not cxx:print('SKIP C++ compiler unavailable');return 77
            exe=adapter.compile_chip(a.stella_source.resolve(),Path(tmp),cxx)
        for name,settings,periods in cases:
            rom=build.make(settings)
            assert rom==build.make(settings) and len(rom)==49280 and rom[-128:-8]==b'\xff'*120
            if a.out:(a.out/(name+'.a78')).write_bytes(rom)
            if exe:
                bus=adapter.execute(rom,a.py65_wheel)
                expected=[(0x19,0),(0x1a,0),(0x15,settings[0][0]),(0x17,settings[0][1]),
                          (0x16,settings[1][0]),(0x18,settings[1][1]),(0x19,settings[0][2]),(0x1a,settings[1][2])]
                assert bus.writes==expected,(name,bus.writes,expected)
                traces=adapter.render(exe,bus)
                for ch,trace in enumerate(traces):
                    oracle.check(trace,periods[ch],settings[ch][2])
                    if name.startswith('dual'):
                        assert trace==routes[(ch,settings[ch])],(name,ch)
                        compared+=len(trace)
                    else:routes[ch,settings[ch]]=trace
                count+=2*4096;writes+=len(bus.writes)
                if a.out:
                    (a.out/(name+'.ticks')).write_bytes(bytes(v for pair in zip(*traces) for v in pair))
                print(f'HOST CPU/chip: {name} exact native tick periods {periods}, independent channel volumes')
        if exe:print(f'HOST CPU/chip: {len(cases)} executions, {writes} exact writes, {count} channel ticks, {compared} exact routed samples')
    print(f'HOST fixture: {len(cases)} original deterministic A78 payloads; no full 7800/BIOS/analog mix/hardware timing claim.')
    return 0 if a.fixture_only or a.py65_wheel else 77
if __name__=='__main__':sys.exit(main())
