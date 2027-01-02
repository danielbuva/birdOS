# SPDX-License-Identifier: GPL-2.0-or-later
"""Native direct-entry CPU witness and independent AY-chip renderer."""
import ctypes as C
import struct
from oracle import CLOCK,CPU,RATE

def cpu_trace(rom,library):
    P,W,B=C.c_void_p,C.c_uint16,C.c_uint8
    mr=C.CFUNCTYPE(B,P,W,C.c_int,P);mw=C.CFUNCTYPE(None,P,W,B,P)
    pr=C.CFUNCTYPE(B,P,W,P);pw=C.CFUNCTYPE(None,P,W,B,P);ir=C.CFUNCTYPE(B,P,P)
    lib=C.CDLL(str(library));lib.z80ex_create.argtypes=[mr,P,mw,P,pr,P,pw,P,ir,P];lib.z80ex_create.restype=P
    lib.z80ex_set_reg.argtypes=[P,C.c_int,W];lib.z80ex_set_reg.restype=None
    for fn in ('z80ex_step','z80ex_doing_halt'):getattr(lib,fn).argtypes=[P];getattr(lib,fn).restype=C.c_int
    lib.z80ex_destroy.argtypes=[P];lib.z80ex_destroy.restype=None
    errors=[];trace=[];ticks=0
    @mr
    def rd(cpu,addr,m1,u):
        if 0x4000<=addr<0x8000:return rom[addr-0x4000]
        errors.append(('read',addr));return 0
    @mw
    def wr(cpu,addr,v,u):errors.append(('unexpected memory write',addr))
    @pr
    def rdport(cpu,port,u):errors.append(('unexpected port read',port));return 0
    @pw
    def wrport(cpu,port,v,u):
        low=port&255
        if low not in (0xa0,0xa1):errors.append(('unexpected port',port))
        else:trace.append((ticks,low,v))
    @ir
    def irq(cpu,u):errors.append(('unexpected interrupt',0));return 255
    cpu=lib.z80ex_create(rd,None,wr,None,rdport,None,wrport,None,irq,None);assert cpu
    try:
        lib.z80ex_set_reg(cpu,10,struct.unpack_from('<H',rom,2)[0])
        for _ in range(1000):
            ticks+=lib.z80ex_step(cpu);assert not errors,errors
            if lib.z80ex_doing_halt(cpu):return trace
        raise AssertionError('HALT missing')
    finally:lib.z80ex_destroy(cpu)

def render(trace,library):
    P=C.c_void_p;lib=C.CDLL(str(library));lib.PSG_new.argtypes=[C.c_uint32,C.c_uint32];lib.PSG_new.restype=P
    lib.PSG_reset.argtypes=[P];lib.PSG_delete.argtypes=[P];lib.PSG_setVolumeMode.argtypes=[P,C.c_int];lib.PSG_setQuality.argtypes=[P,C.c_uint8];lib.PSG_setClockDivider.argtypes=[P,C.c_uint8]
    lib.PSG_writeReg.argtypes=[P,C.c_uint32,C.c_uint32];lib.PSG_calc.argtypes=[P];lib.PSG_calc.restype=C.c_int16
    chip=lib.PSG_new(CLOCK,RATE);assert chip
    try:
        lib.PSG_setVolumeMode(chip,2);lib.PSG_setClockDivider(chip,0);lib.PSG_setQuality(chip,0);lib.PSG_reset(chip)
        position=0;latch=None
        for tick,port,value in trace:
            target=(tick*RATE+CPU//2)//CPU
            while position<target:lib.PSG_calc(chip);position+=1
            if port==0xa0:latch=value
            else:lib.PSG_writeReg(chip,latch,value);latch=None
        for _ in range(RATE//4):lib.PSG_calc(chip)
        return [lib.PSG_calc(chip) for _ in range(RATE//2)]
    finally:lib.PSG_delete(chip)
