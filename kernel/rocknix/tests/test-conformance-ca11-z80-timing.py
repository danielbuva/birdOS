#!/usr/bin/env python3
"""CA11: ordinary Coleco/MSX Z80 cycle-accounting diagnostic (no WAIT)."""
from pathlib import Path
import argparse
import hashlib
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent/'conformance'/'ca11-z80-timing'))
import build,oracle,adapter

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--z80ex',type=Path)
    p.add_argument('--z80ex-sha256')
    p.add_argument('--out',type=Path,help='new directory for original ROMs and expected cycle CSV')
    a=p.parse_args()
    if bool(a.z80ex)!=bool(a.z80ex_sha256):p.error('both library and checksum required')
    if a.z80ex:
        a.z80ex=a.z80ex.resolve()
        assert hashlib.sha256(a.z80ex.read_bytes()).hexdigest()==a.z80ex_sha256
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    for system in build.SYSTEMS:
        rom=build.make(system)
        want=oracle.expected(system)
        assert rom==build.make(system)
        assert len(rom)==(16384 if system=='msx' else 32768)
        assert rom[:2]==(b'AB' if system=='msx' else b'\x55\xaa')
        assert want[-1][0]+15==oracle.TOTAL[system],(system,want[-1],oracle.TOTAL)
        if a.z80ex:
            trace,ticks,steps=adapter.run(system,rom,a.z80ex)
            assert trace==want,(system,trace,want)
            assert ticks==oracle.TOTAL[system],(system,ticks,oracle.TOTAL)
            print(f'HOST native CPU: {system} {steps} instructions, {ticks} T-states, {len(trace)} timed port writes, 8 exact pulse intervals')
        print(f'HOST fixture: {system} original ROM {hashlib.sha256(rom).hexdigest()}')
        if a.out:
            (a.out/(system+('.rom' if system=='msx' else '.col'))).write_bytes(rom)
            (a.out/(system+'.csv')).write_text('instruction_start_t,port,value\n'+''.join(f'{t},{port},{v}\n' for t,port,v in want))
    print('No full console, WAIT-state, sound-chip, wall-clock or device timing claim.')
    return 0 if a.fixture_only or a.z80ex else 77
if __name__=='__main__':sys.exit(main())
