#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""CE: ordinary sorted-catalog dedupe alternative (host analysis, not a gate).

Run python3 -B tools/large-library/compare-dedupe.py. The candidate avoids
allocating the full address set for unique entries, lazily copying only
when adjacent repeated addresses occur. It preserves the current function's
exact output/order/ordinary duplicate notes, including nonadjacent same
addresses. No card scanning, file mutation, save handling or hardware.

Jan 2 2027 cloud x86-64 Python 3.12, median of five 100-call samples:
500 entries 11.0 vs 25.1 us, 2,000 48.8 vs 121.7 us, 5,000 166.2 vs
337.9 us, 20,000 1336.1 vs 1361.9 us (current vs prototype). Traced
peak additional allocations 41,272/164,152/655,672/2,621,752 bytes for
current vs 176 each for candidate. Rejected: smaller libraries take
substantially more work/time, so a memory-only gain does not justify it
under latency-first priorities. This isn't a whole-index or device result.
"""
import importlib.util
import operator
from pathlib import Path
import statistics
import sys
import timeit
import tracemalloc

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('bird_index',ROOT/'bird-library-index.py')
index=importlib.util.module_from_spec(spec);sys.modules[spec.name]=index;spec.loader.exec_module(index)
address=operator.itemgetter(1)


def candidate(entries, address, note, directory):
    out=None;previous=None
    for i,entry in enumerate(entries):
        current=address(entry)
        if i and current==previous:
            if out is None:out=entries[:i]
            if note is not None:note[directory,current]=f"{current.split('/',3)[3]} (this card has it twice)"
        elif out is not None:out.append(entry)
        previous=current
    return entries if out is None else out


def main():
    for n in (500,2000,5000,20000):
        entries=[(f'TITLE {i:05}',f'/storage/roms/GBA/title {i:05}.gba',f'GBA/title {i:05}.gba') for i in range(n)]
        for fixture in (entries,entries[:3]+[entries[2]]+entries[3:],entries[:3]+[('OTHER TITLE',entries[1][1],entries[1][2])]+entries[3:]):
            old_notes={};new_notes={}
            assert index.once(fixture,address,old_notes,'GBA')==candidate(fixture,address,new_notes,'GBA') and old_notes==new_notes
        for label,fn in (('current',index.once),('prototype',candidate)):
            run=lambda:fn(entries,address,None,'GBA')
            samples=timeit.repeat(run,number=100,repeat=5)
            tracemalloc.start();run();_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
            print(n,label,f'{statistics.median(samples)*1e4:.1f} us/call',peak,'peak allocated bytes')
if __name__=='__main__':main()
