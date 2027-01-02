"""Verified native CPU with limited synthetic MSX joystick-line receiver."""
import ctypes as C
import struct

def run(rom, library, states):
    # Connector line order from MSX Technical Data Book, PSG assignments.
    pins = ('up', 'down', 'left', 'right', 'a', 'b')
    # Cassette/keyboard bits deliberately not used by the diagnostic.
    inputs = [0xc0 | sum((pin not in state) << i for i,pin in enumerate(pins))
              for state in states]
    P,W,B = C.c_void_p,C.c_uint16,C.c_uint8
    mr=C.CFUNCTYPE(B,P,W,C.c_int,P); mw=C.CFUNCTYPE(None,P,W,B,P)
    pr=C.CFUNCTYPE(B,P,W,P); pw=C.CFUNCTYPE(None,P,W,B,P); ir=C.CFUNCTYPE(B,P,P)
    lib=C.CDLL(str(library))
    lib.z80ex_create.argtypes=[mr,P,mw,P,pr,P,pw,P,ir,P]; lib.z80ex_create.restype=P
    lib.z80ex_set_reg.argtypes=[P,C.c_int,W]; lib.z80ex_set_reg.restype=None
    for fn in ('z80ex_step','z80ex_doing_halt'):
        getattr(lib,fn).argtypes=[P]; getattr(lib,fn).restype=C.c_int
    lib.z80ex_destroy.argtypes=[P]; lib.z80ex_destroy.restype=None
    errors=[]; writes=[]; reads=[]; latch=None; ready=False; selection=None
    @mr
    def rd(cpu,addr,m1,u):
        if 0x4000<=addr<0x8000: return rom[addr-0x4000]
        errors.append(('unexpected memory read',addr)); return 0
    @mw
    def wr(cpu,addr,v,u):
        writes.append((addr,v))
    @pr
    def rdport(cpu,port,u):
        if (port&255)==0xa2 and latch==14 and ready and selection is not None:
            reads.append(selection)
            return inputs[selection]
        errors.append(('unexpected read',port,latch)); return 0
    @pw
    def wrport(cpu,port,v,u):
        nonlocal latch,ready,selection
        low=port&255
        if low==0xa0: latch=v
        elif low==0xa1 and latch==7 and v==0xbf: ready=True
        elif low==0xa1 and latch==15 and v in (0x0f,0x4f) and ready:
            selection=int(v==0x4f)
        else: errors.append(('unexpected write',port,latch,v))
    @ir
    def irq(cpu,u):
        errors.append(('unexpected interrupt',0)); return 255
    cpu=lib.z80ex_create(rd,None,wr,None,rdport,None,wrport,None,irq,None); assert cpu
    try:
        lib.z80ex_set_reg(cpu,10,struct.unpack_from('<H',rom,2)[0])
        for _ in range(1000):
            lib.z80ex_step(cpu); assert not errors,errors
            if lib.z80ex_doing_halt(cpu): return reads,writes
        raise AssertionError('HALT missing')
    finally: lib.z80ex_destroy(cpu)
