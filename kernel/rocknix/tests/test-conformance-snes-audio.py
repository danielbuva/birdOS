#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Original SNES APU diagnostic with optional pinned native stand-in."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import sys
import tempfile

CONFORMANCE=Path(__file__).resolve().parent/'conformance'
sys.path.insert(0,str(CONFORMANCE/'snes-audio'))
from build import CASES,apu,build
from oracle import PERIODS,measure
sys.path.insert(0,str(CONFORMANCE/'nes-audio'))
from adapter import run


def check(case, rom):
    assert len(rom)==32768
    chk,=struct.unpack_from('<H',rom,0x7fde)
    assert chk==sum(rom)&65535 and struct.unpack_from('<H',rom,0x7fdc)[0]==chk^65535
    assert rom[0x7ffc:0x7ffe]==bytes((0,0x80))
    data=rom[0x1000:0x1219]
    assert data==apu(case)
    assert data[0x200:0x204]==bytes((0x10,4,0x10,4))
    # Independent expected BRR waveform and header.
    assert data[0x210:0x219]==bytes.fromhex('a3035676530dba9abd')
    # Read ordinary DSP write instructions from the emitted original payload.
    assert data[0]==0x20
    regs={}
    for off in range(1,0x200,6):
        if data[off:off+2]==bytes((0x2f,0xfe)):
            break
        opcode,address,dp,op2,value,dp2=data[off:off+6]
        assert (opcode,dp,op2,dp2)==(0x8f,0xf2,0x8f,0xf3)
        regs[address]=value
    else: raise AssertionError('no stable loop')
    assert regs[0x5d]==4 and regs[0x6c]==0x20 and regs[0x4d]==0 and regs[0x3d]==0 and regs[0x2d]==0
    if case=='silent': assert regs[0x4c]==0
    else:
        voice=int(case[5]); channel,period=PERIODS[case]; base=voice*16
        assert regs[0x4c]==1<<voice
        assert regs[base+channel]==0x60 and regs[base+(1-channel)]==0
        assert (regs[base+2]+(regs[base+3]<<8))*period==65536
        assert all(regs[16*v]==regs[16*v+1]==0 for v in range(8) if v!=voice)
        assert regs[base+4]==0 and regs[base+5]==0 and regs[base+7]==127


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture-only',action='store_true')
    p.add_argument('--core',type=Path,help='approved native libretro core')
    p.add_argument('--core-sha256',help='required SHA-256 of exact core')
    args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='snes-audio-first-') as a,tempfile.TemporaryDirectory(prefix='snes-audio-second-') as b:
        for case in CASES:
            rom=build(case);check(case,rom)
            paths=[Path(d)/(case+'.sfc') for d in (a,b)]
            paths[0].write_bytes(rom);paths[1].write_bytes(build(case))
            assert paths[0].read_bytes()==paths[1].read_bytes()
            print(case,sha256(rom).hexdigest(),flush=True)
    print(f'HOST: {len(CASES)} byte-identical pairs, independent BRR and DSP register checks',flush=True)
    if args.fixture_only:return 0
    if not args.core or not args.core_sha256:
        print('SKIP native audio: approved SHA-pinned core absent');return 77
    if sha256(args.core.read_bytes()).hexdigest()!=args.core_sha256:p.error('core SHA mismatch')
    total=0
    for case in CASES:
        rate,fps,samples=run(args.core,build(case),suffix='.sfc',warmup_frames=60)
        total+=len(samples)//2
        print(case,len(samples)//2,'stereo frames',f'{rate:g} Hz reported',measure(case,samples,rate),flush=True)
    print(f'PASS native host stand-in: {total} stereo frames captured; no device or matched-core claim')
    return 0

if __name__=='__main__':sys.exit(main())
