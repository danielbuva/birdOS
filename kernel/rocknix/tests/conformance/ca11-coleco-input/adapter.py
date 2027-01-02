"""Native Z80Ex CPU and synthetic ordinary controller wire receiver."""
import ctypes as C
import struct

# Hardware matrix of closed data lines, from Coleco's controller figure.
KEY_LINES={None:(), '0':(0,2), '1':(1,), '2':(3,), '3':(0,1),
           '4':(0,2,3), '5':(2,3), '6':(0,), '7':(1,3),
           '8':(1,2,3), '9':(2,), '*':(1,2), '#':(0,3)}
def run(rom,library,states):
    inputs=[]
    for directions,fire,key,arm in states:
        # Independent active-low input levels; untested bits left high.
        j=sum((name not in directions)<<i for i,name in enumerate(('up','right','down','left')))
        k=sum((line not in KEY_LINES[key])<<line for line in range(4))
        inputs.append({'joy':0xb0|j|(not fire)<<6,'keys':0xb0|k|(not arm)<<6})
    P,W,B=C.c_void_p,C.c_uint16,C.c_uint8
    mr=C.CFUNCTYPE(B,P,W,C.c_int,P); mw=C.CFUNCTYPE(None,P,W,B,P)
    pr=C.CFUNCTYPE(B,P,W,P); pw=C.CFUNCTYPE(None,P,W,B,P); ir=C.CFUNCTYPE(B,P,P)
    lib=C.CDLL(str(library))
    lib.z80ex_create.argtypes=[mr,P,mw,P,pr,P,pw,P,ir,P]; lib.z80ex_create.restype=P
    lib.z80ex_set_reg.argtypes=[P,C.c_int,W]; lib.z80ex_set_reg.restype=None
    for fn in ('z80ex_step','z80ex_doing_halt'):
        getattr(lib,fn).argtypes=[P]; getattr(lib,fn).restype=C.c_int
    lib.z80ex_destroy.argtypes=[P]; lib.z80ex_destroy.restype=None
    errors=[]; writes=[]; reads=[]; transitions=[]; mode=None
    @mr
    def rd(cpu,addr,m1,u):
        if 0x8000<=addr<=0xffff: return rom[addr-0x8000]
        errors.append(('unexpected memory read',addr));return 0
    @mw
    def wr(cpu,addr,v,u):
        writes.append((addr,v))
    @pr
    def rdport(cpu,port,u):
        low=port&255
        if low in (0xfc,0xff) and mode is not None:
            connector=int(bool(low&2))
            reads.append((mode,connector))
            return inputs[connector][mode]
        errors.append(('unexpected port read',port,mode));return 0
    @pw
    def wrport(cpu,port,v,u):
        nonlocal mode
        low=port&255
        if low in (0x80,0xc0):
            mode='keys' if low==0x80 else 'joy'
            transitions.append(mode)
        else: errors.append(('unexpected port write',port,v))
    @ir
    def irq(cpu,u):
        errors.append(('unexpected interrupt',0));return 255
    cpu=lib.z80ex_create(rd,None,wr,None,rdport,None,wrport,None,irq,None);assert cpu
    try:
        lib.z80ex_set_reg(cpu,10,struct.unpack_from('<H',rom,10)[0])
        for _ in range(1000):
            lib.z80ex_step(cpu);assert not errors,errors
            if lib.z80ex_doing_halt(cpu):return transitions,reads,writes
        raise AssertionError('HALT missing')
    finally:lib.z80ex_destroy(cpu)
