"""Actual Z80Ex CPU instruction timing; write sink is not a sound chip."""
import ctypes as C
import struct

def run(system,rom,library):
    P,W,B=C.c_void_p,C.c_uint16,C.c_uint8
    mr=C.CFUNCTYPE(B,P,W,C.c_int,P); mw=C.CFUNCTYPE(None,P,W,B,P)
    pr=C.CFUNCTYPE(B,P,W,P); pw=C.CFUNCTYPE(None,P,W,B,P); ir=C.CFUNCTYPE(B,P,P)
    lib=C.CDLL(str(library))
    lib.z80ex_create.argtypes=[mr,P,mw,P,pr,P,pw,P,ir,P];lib.z80ex_create.restype=P
    lib.z80ex_set_reg.argtypes=[P,C.c_int,W];lib.z80ex_set_reg.restype=None
    for fn in ('z80ex_step','z80ex_doing_halt'):
        getattr(lib,fn).argtypes=[P];getattr(lib,fn).restype=C.c_int
    lib.z80ex_destroy.argtypes=[P];lib.z80ex_destroy.restype=None
    trace=[];errors=[];ticks=0
    base=0x4000 if system=='msx' else 0x8000
    @mr
    def rd(cpu,addr,m1,u):
        if base<=addr<base+len(rom):return rom[addr-base]
        errors.append(('unexpected memory read',addr));return 0
    @mw
    def wr(cpu,addr,v,u):errors.append(('unexpected write',addr,v))
    @pr
    def rdport(cpu,port,u):errors.append(('unexpected read',port));return 0
    @pw
    def wrport(cpu,port,v,u):
        # ticks is the CPU-reported total at the current instruction start,
        # not the waveform or physical bus strobe phase.
        trace.append((ticks,port&255,v))
    @ir
    def irq(cpu,u):errors.append(('unexpected interrupt',0));return 255
    cpu=lib.z80ex_create(rd,None,wr,None,rdport,None,wrport,None,irq,None);assert cpu
    try:
        lib.z80ex_set_reg(cpu,10,struct.unpack_from('<H',rom,2 if system=='msx' else 10)[0])
        for step in range(2000):
            timing=lib.z80ex_step(cpu)
            assert timing>0
            ticks+=timing
            assert not errors,errors
            if lib.z80ex_doing_halt(cpu):return trace,ticks,step+1
        raise AssertionError('HALT missing')
    finally:lib.z80ex_destroy(cpu)
