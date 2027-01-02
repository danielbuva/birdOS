#!/usr/bin/env python3
"""Atari Lynx original ordinary button and controller edge diagnostic."""
from pathlib import Path
import argparse
import hashlib
import itertools
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent/'conformance'/'atari-lynx-input'))
import build,oracle,adapter

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--py65-wheel',type=Path)
    p.add_argument('--out',type=Path,help='new directory for original BLL and expected masks')
    a=p.parse_args()
    if a.py65_wheel:assert hashlib.sha256(a.py65_wheel.read_bytes()).hexdigest()==adapter.PIN
    rom=build.make()
    assert rom==build.make() and rom[:4]==b'\x80\x08\x02\x00' and rom[6:10]==b'BS93'
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    lines=[];count=reads=writes=0
    # Use both static values representing the two unrelated inactive lines.
    # No cart access is made; neither signal is decoded as pause.
    for orientation,state,cart_lines in itertools.product(('normal','reversed'),oracle.STATES,(0,6)):
        want=oracle.expected(orientation,state)
        assert len(want)==16
        lines.append(f'{orientation},{state[0]},{cart_lines},{want.hex()}\n')
        if a.py65_wheel:
            frames=((),state[1],state[1],())
            bus=adapter.execute(rom,a.py65_wheel,orientation,frames,cart_lines)
            assert bus.reads==[0xfcb0,0xfcb1]*4,(orientation,state,bus.reads)
            assert bus.writes==[(0x400+i,v) for i,v in enumerate(want)],(orientation,state,bus.writes,want)
            assert bus.idx==4
            reads+=len(bus.reads);writes+=len(bus.writes)
        count+=1
    if a.out:
        (a.out/'controller.o').write_bytes(rom)
        (a.out/'expected.csv').write_text('orientation,state,cart_lines,masks\n'+''.join(lines))
    print(f'HOST fixture: {count} ordinary press/hold/release cases, {count*4} samples; object SHA256 {hashlib.sha256(rom).hexdigest()}')
    if a.py65_wheel:print(f'HOST CPU: {count} original executions, {reads} exact register selections, {writes} exact RAM fields')
    print('Synthetic preselected orientation and inputs only; no full Lynx, BIOS, saved state, timing or hardware.')
    return 0 if a.fixture_only or a.py65_wheel else 77
if __name__=='__main__':sys.exit(main())
