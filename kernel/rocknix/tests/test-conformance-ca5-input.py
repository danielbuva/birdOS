#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""CA5c: ordinary three-button Mega Drive held/changed/released inputs."""
import argparse,hashlib,struct,sys,tempfile
from pathlib import Path
FIX=Path(__file__).resolve().parent/'conformance/ca5-input';sys.path.insert(0,str(FIX))
from cartridge import build
from adapter import run

# Public controller serial/parallel groups converted to visible left-to-right tiles.
ORDER=('up','down','left','right','b','c','a','start')
STATES=[(),('up',),('down',),(),('left',),('right',),('a',),('b',),('c',),('start',),(),('right','up','a','c'),('left','down','b','start'),('a','b','c','start'),(),('right',),('right',),()]
W,H=256,224

def expected(state):
    return bytes(y<8 and (x//8==9 or x//8<8 and ORDER[x//8] in state) for y in range(H) for x in range(W))

def decode(writes):
    assert tuple(a for a,v in writes)==tuple(range(0xc000,0xc010,2))
    tiles=[v for a,v in writes];assert all(v in (0,1) for v in tiles)
    # Decode only these eight ordinary VRAM nametable writes; static tile and
    # anchor initialization is fixed by this witness's original source.
    return bytes(y<8 and (x//8==9 or x//8<8 and tiles[x//8]) for y in range(H) for x in range(W))

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--fixture-only',action='store_true');ap.add_argument('--unicorn-library',type=Path);ap.add_argument('--unicorn-sha256');ap.add_argument('--output',type=Path,help='optional new directory for original ROM');ns=ap.parse_args()
    (a,loop),(b,loop_b)=build(),build();assert a==b and loop==loop_b and len(a)==131072
    assert struct.unpack_from('>II',a,0)==(0xfffffc,0x200)
    assert struct.unpack_from('>H',a,0x18e)[0]==sum(x[0] for x in struct.iter_unpack('>H',a[0x200:]))&0xffff
    for keys in STATES:assert sum(expected(keys))==64*(1+len(keys))
    print('HOST: original deterministic ROM',hashlib.sha256(a).hexdigest(),'; 18 independently expected input states')
    if ns.output:ns.output.mkdir(exist_ok=False);(ns.output/'input.md').write_bytes(a)
    if ns.fixture_only:return 0
    if not ns.unicorn_library or not ns.unicorn_sha256:print('SKIP: exact independent 68000 CPU facility unavailable');return 77
    library=ns.unicorn_library.resolve(strict=True);assert hashlib.sha256(library.read_bytes()).hexdigest()==ns.unicorn_sha256
    import unicorn
    if sys.platform=='linux':
        # Verify the selected dependency is the one actually mapped by this process.
        mapped=Path('/proc/self/maps').read_text().splitlines()
        assert any(line.endswith(str(library)) for line in mapped),'unexpected Unicorn library loaded'
    count=0;observed=[]
    for trial,rom in enumerate((a,b)):
        rows,pictures,reads=run(rom,loop,STATES);assert len(rows)==len(pictures)==len(STATES)
        for keys,writes,picture in zip(STATES,rows,pictures):
            assert decode(writes)==picture==expected(keys),(trial,keys,writes);count+=W*H
        observed.append((rows,pictures,reads))
    assert observed[0]==observed[1]
    print(f'PASS CPU/bus witness: {count} logical pixel positions, 36 consecutive held/changed/released states, 72 port reads, 288 VRAM writes. No full-console claim.')
    return 0
if __name__=='__main__':raise SystemExit(main())
