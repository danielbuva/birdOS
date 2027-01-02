#!/usr/bin/env python3
"""CA11f: original ColecoVision ordinary controller-line diagnostic."""
from pathlib import Path
import argparse
import hashlib
import itertools
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent/'conformance'/'ca11-coleco-input'))
import build,oracle,adapter

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--z80ex',type=Path)
    p.add_argument('--z80ex-sha256')
    p.add_argument('--out',type=Path,help='new directory for original ROM and expected masks')
    a=p.parse_args()
    if bool(a.z80ex)!=bool(a.z80ex_sha256):p.error('both CPU library and checksum required')
    if a.z80ex:
        a.z80ex=a.z80ex.resolve()
        assert hashlib.sha256(a.z80ex.read_bytes()).hexdigest()==a.z80ex_sha256
    rom=build.make()
    assert rom==build.make() and len(rom)==32768 and rom[:2]==b'\x55\xaa' and rom[10:12]==b'\x40\x80'
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    lines=[]
    count=0
    for x,y in itertools.product(oracle.STATES,repeat=2):
        want=oracle.expected(x,y)
        assert len(want)==8 and all(v&0x4f==v for v in want)
        lines.append(f'{x[0]},{y[0]},{want.hex()}\n')
        if a.z80ex:
            changes,reads,writes=adapter.run(rom,a.z80ex,(x[1:5],y[1:5]))
            assert changes==['joy','keys','joy','keys'],(x,y,changes)
            assert reads==[('joy',0),('joy',1),('keys',1),('keys',0),
                           ('joy',1),('joy',0),('keys',0),('keys',1)],(x,y,reads)
            assert writes==[(0x7200+i,v) for i,v in enumerate(want)],(x,y,writes,want)
        count+=1
    if a.out:
        (a.out/'controller.col').write_bytes(rom)
        (a.out/'expected.csv').write_text('controller1,controller2,masks\n'+''.join(lines))
    print(f'HOST fixture: {count} ordinary state pairs, {count*8} line-mask expectations; ROM SHA256 {hashlib.sha256(rom).hexdigest()}')
    if a.z80ex:
        print(f'HOST CPU witness: {count} original Z80 runs, {count*4} mode switches, {count*8} port and RAM-mask comparisons')
    print('Synthetic controller lines only; full ColecoVision, BIOS, device and timing not verified.')
    return 0 if a.fixture_only or a.z80ex else 77
if __name__=='__main__':sys.exit(main())
