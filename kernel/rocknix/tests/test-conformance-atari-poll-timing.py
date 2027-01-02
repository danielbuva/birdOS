#!/usr/bin/env python3
"""CA10h original Atari 7800/Lynx polling timing, nominal CPU cycles."""
from pathlib import Path
import argparse
import hashlib
import itertools
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent/'conformance'/'atari-poll-timing'))
import build,oracle,adapter

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--py65-wheel',type=Path)
    p.add_argument('--out',type=Path,help='new directory for original payloads and expected CSV')
    a=p.parse_args()
    if a.py65_wheel:assert hashlib.sha256(a.py65_wheel.read_bytes()).hexdigest()==adapter.PIN
    if a.out:a.out.mkdir(parents=True,exist_ok=False)
    for system,layout in itertools.product(build.SYSTEMS,build.LAYOUTS):
        payload=build.make(system,layout);want=oracle.expected(system,layout)
        assert payload==build.make(system,layout) and want[-1][0]+11==oracle.TOTAL[layout]
        if system=='7800':
            assert len(payload)==49280 and payload[-128:-8]==b'\xff'*120
        else:
            assert payload[6:10]==b'BS93' and int.from_bytes(payload[4:6],'big')==len(payload)
        if a.py65_wheel:
            bus,total,steps=adapter.execute(payload,a.py65_wheel,system)
            assert bus.reads==want,(system,layout,bus.reads,want)
            assert bus.writes==[(bus.result+i,v) for i,(_,v) in enumerate(want)]
            assert total==oracle.TOTAL[layout],(system,layout,total)
            print(f'HOST CPU: {system} {layout} {steps} instructions, {total} cycles, 9 matched reads and RAM bytes')
        print(f'HOST fixture: {system} {layout} original payload {hashlib.sha256(payload).hexdigest()}')
        if a.out:
            stem=system+'-'+layout
            (a.out/(stem+('.a78' if system=='7800' else '.o'))).write_bytes(payload)
            (a.out/(stem+'.csv')).write_text('instruction_start_cycle,value\n'+''.join(f'{t},{v}\n' for t,v in want))
    print('Nominal CPU cycle accounting only; no device, actual I/O timing, BIOS, DMA or contention claim.')
    return 0 if a.fixture_only or a.py65_wheel else 77
if __name__=='__main__':sys.exit(main())
