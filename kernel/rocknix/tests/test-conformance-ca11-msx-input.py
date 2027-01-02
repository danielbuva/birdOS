#!/usr/bin/env python3
"""Original MSX normal joystick input diagnostic and native CPU witness."""
from pathlib import Path
import argparse
import hashlib
import itertools
import sys

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent / 'conformance' / 'ca11-msx-input'))
import build,oracle,adapter

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only', action='store_true')
    p.add_argument('--z80ex', type=Path)
    p.add_argument('--z80ex-sha256')
    p.add_argument('--out', type=Path, help='new directory for original ROM and expected masks')
    a=p.parse_args()
    if bool(a.z80ex)!=bool(a.z80ex_sha256): p.error('both CPU library and checksum required')
    if a.z80ex:
        a.z80ex=a.z80ex.resolve()
        assert hashlib.sha256(a.z80ex.read_bytes()).hexdigest()==a.z80ex_sha256
    rom=build.make()
    assert rom==build.make() and len(rom)==16384 and rom[:4]==b'AB@\x40'
    if a.out: a.out.mkdir(parents=True,exist_ok=False)
    expected_lines=[]
    count=0
    for x,y in itertools.product(oracle.STATES,repeat=2):
        want=oracle.expected(x,y)
        assert len(want)==6 and all(v<64 for v in want)
        expected_lines.append(f'{x[0]},{y[0]},{want.hex()}\n')
        if a.z80ex:
            reads,writes=adapter.run(rom,a.z80ex,(x[1],y[1]))
            assert reads==[0,1,1,0,1,0],(x,y,reads)
            assert writes==[(0xc100+i,v) for i,v in enumerate(want)],(x,y,writes,want)
        count+=1
    if a.out:
        (a.out/'joystick.rom').write_bytes(rom)
        (a.out/'expected.csv').write_text('port1,port2,masks\n'+''.join(expected_lines))
    print(f'HOST fixture: {count} ordinary state pairs, {count*6} logical mask expectations; ROM SHA256 {hashlib.sha256(rom).hexdigest()}')
    if a.z80ex:
        print(f'HOST CPU witness: {count} original Z80 runs, {6*count} matched port selections and RAM masks; synthetic controller-line receiver only')
    print('No full MSX system, BIOS, actual controller device or timing claims.')
    return 0 if a.fixture_only or a.z80ex else 77

if __name__=='__main__': sys.exit(main())
