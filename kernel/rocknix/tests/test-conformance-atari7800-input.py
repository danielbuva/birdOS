#!/usr/bin/env python3
"""CA10f Atari 7800 ordinary passive controller fields, original payload."""
from pathlib import Path
import argparse
import hashlib
import itertools
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent/'conformance'/'atari7800-input'))
import build,oracle,adapter

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--py65-wheel',type=Path)
    p.add_argument('--out',type=Path,help='new directory for generated original A78s and expectations')
    a=p.parse_args()
    if a.py65_wheel:
        assert hashlib.sha256(a.py65_wheel.read_bytes()).hexdigest()==adapter.PIN
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    for mode in build.MODES:
        rom=build.make(mode)
        assert rom==build.make(mode) and len(rom)==49280 and rom[1:10]==b'ATARI7800'
        assert rom[-128:-8]==b'\xff'*120
        lines=[];count=0;reads=writes=0
        for x,y in itertools.product(oracle.STATES[mode],repeat=2):
            want=bytes((x[-1],y[-1]))
            assert all(v<64 for v in want)
            lines.append(f'{x[0]},{y[0]},{want.hex()}\n')
            if a.py65_wheel:
                bus=adapter.execute(rom,a.py65_wheel,mode,(x[1:4],y[1:4]))
                assert bytes(bus.mem[0x2200:0x2202])==want,(mode,x,y,bus.writes,want)
                expected_reads=[0x280,0x0c,0x280,0x0d] if mode=='single' else [0x280,0x08,0x09,0x280,0x0a,0x0b]
                assert bus.reads==expected_reads,(mode,x,y,bus.reads)
                reads+=len(bus.reads);writes+=len(bus.writes)
            count+=1
        if a.out:
            (a.out/(mode+'.a78')).write_bytes(rom)
            (a.out/(mode+'.csv')).write_text('player0,player1,logical_masks\n'+''.join(lines))
        print(f'HOST fixture: {mode} {count} normal pairs, {count*2} masks; ROM SHA256 {hashlib.sha256(rom).hexdigest()}')
        if a.py65_wheel:print(f'HOST CPU: {mode} {count} original runs, {reads} matched register reads, {writes} RAM writes, {count*2} final masks exact')
    print('Passive preconfigured input line model only; no full 7800, BIOS, mode selection or hardware timing.')
    return 0 if a.fixture_only or a.py65_wheel else 77
if __name__=='__main__':sys.exit(main())
