#!/usr/bin/env python3
"""Read-only proof for our matched authored Frame.md ARM64 diagnostic states.
Not an import tool, state converter or relaxation of the raw-byte release gate.
Use the exact e48a3717 prepared core and corresponding unstripped ELF for each.
"""
import argparse
import pathlib
import struct
import subprocess

# Source-derived serializer layout, not a search for address-like values.
# state_save: header + work_ram + zram + zstate + zbank + io_reg
# vdp_context_save: each save_param in exact source order, then sound flag.
SOUND = 16 + 65536 + 8192 + 1 + 4 + 16 + sum((1024,65536,128,128,32,2,2,1,1,2,4,4,8,1,1,1,4,1,2,4))
YM = SOUND + 1
# Actual ARM64 sizeof/offsetof, measured from pinned declarations; each channel
# has four FM_SLOT objects followed by ALGO and the five pointer members.
SLOT, CH, SIZE, DT_TAB, ALGO = 80, 400, 3576, 2444, 320
CONNECTIONS = (("connect1",336), ("connect3",344), ("connect2",352), ("connect4",360), ("mem_connect",368))
# Exact setup_connection table, in member order above. "out" is out_fm[ch].
TARGETS = (("c1","c2","mem","out","m2"), ("mem","c2","mem","out","m2"),
           ("c2","c2","mem","out","m2"), ("c1","c2","mem","out","c2"),
           ("c1","c2","out","out","mem"), ("null","out","out","out","m2"),
           ("c1","out","out","out","mem"), ("out","out","out","out","mem"))

def symbols(elf, nm):
    wanted = {"ym2612", "m2", "c1", "c2", "mem", "out_fm"}
    res = {}
    for line in subprocess.check_output([nm,"-n",str(elf)],text=True).splitlines():
        col=line.split()
        if len(col)==3 and col[2] in wanted and col[1] in ('b','B','d','D'):
            if col[2] in res: raise ValueError('ambiguous ELF symbol')
            res[col[2]]=int(col[0],16)
    if set(res)!=wanted: raise ValueError('missing exact unstripped ELF symbols')
    return res

def verify(data, syms):
    if len(data)!=0xfd000 or not data.startswith(b'GENPLUS-GX 1.7.6') or data[SOUND]!=0:
        raise ValueError('not the measured MD YM2612-format state')
    fields = {}
    # Infer a single actual ELF load bias from the first DT field and its explicit
    # index, then require every other pointer to encode the precise source target.
    def word(off): return struct.unpack_from('<Q',data,off)[0]
    def detune(ch, sl):
        i=data[YM+SIZE+ch*4+sl]
        if i>7: raise ValueError('noncanonical DT index')
        return syms['ym2612'] + DT_TAB + i*128
    bias=word(YM)-detune(0,0)
    def check(name,offset,target):
        actual=word(offset)
        expect=0 if target is None else target+bias
        if actual!=expect: raise ValueError(f'{name}: unexpected pointer (no exclusion)')
        fields[name]=(offset,actual)
    for ch in range(6):
        off=YM+ch*CH
        for sl in range(4): check(f'YM2612.CH[{ch}].SLOT[{sl}].DT',off+sl*SLOT,detune(ch,sl))
        algo=data[off+ALGO]
        if algo>=8: raise ValueError('unknown algorithm')
        for (member,relative),target in zip(CONNECTIONS,TARGETS[algo]):
            address = None if target=='null' else syms['out_fm']+ch*4 if target=='out' else syms[target]
            check(f'YM2612.CH[{ch}].{member}',off+relative,address)
    if len(fields)!=54: raise AssertionError('field list incomplete')
    return fields,bias

def compare(a,b,sa,sb):
    fa,ba=verify(a,sa); fb,bb=verify(b,sb)
    permitted=set(); changed=[]
    for name,(off,av) in fa.items():
        off2,bv=fb[name]
        if off!=off2: raise AssertionError('schema mismatch')
        permitted.update(range(off,off+8))
        if av!=bv: changed.append((name,bv-av))
    diff={i for i,(x,y) in enumerate(zip(a,b)) if x!=y}
    if diff-permitted: raise ValueError(f'{len(diff-permitted)} nonpointer bytes differ')
    print('raw bytes differing:',len(diff),'named pointer words differing:',len(changed),'nonpointer differences: 0')
    print('ELF biases:',ba,bb)
    for name,delta in changed: print(name, f'{delta:+#x}')
    return len(diff),len(changed)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('state_a','elf_a','state_b','elf_b'): p.add_argument(key,type=pathlib.Path)
    p.add_argument('--nm',default='aarch64-linux-gnu-nm')
    arg=p.parse_args(); a=arg.state_a.read_bytes(); b=arg.state_b.read_bytes(); sa=symbols(arg.elf_a,arg.nm); sb=symbols(arg.elf_b,arg.nm)
    compare(a,b,sa,sb)
    # Negative control on a copy of our own test artifact only; ordinary state
    # bytes must remain strictly compared, including emulated RAM. No data saved.
    bad=bytearray(b); bad[16]^=1
    try: compare(a,bad,sa,sb)
    except ValueError as e: print('nonpointer change correctly refused:',e)
    else: raise AssertionError('nonpointer change accepted')

if __name__=='__main__': main()
