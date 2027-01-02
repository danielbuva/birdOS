# SPDX-License-Identifier: GPL-2.0-or-later
"""Direct Z80 CPU and PSG-chip-renderer witnesses; not full console emulation."""
import ctypes as C
import struct
from oracle import CLOCK,RATE


def cpu_trace(rom,library):
    cpu_t,word,byte=C.c_void_p,C.c_uint16,C.c_uint8
    mr=C.CFUNCTYPE(byte,cpu_t,word,C.c_int,C.c_void_p)
    mw=C.CFUNCTYPE(None,cpu_t,word,byte,C.c_void_p)
    pr=C.CFUNCTYPE(byte,cpu_t,word,C.c_void_p)
    pw=C.CFUNCTYPE(None,cpu_t,word,byte,C.c_void_p)
    ir=C.CFUNCTYPE(byte,cpu_t,C.c_void_p)
    lib=C.CDLL(str(library))
    lib.z80ex_create.argtypes=[mr,C.c_void_p,mw,C.c_void_p,pr,C.c_void_p,pw,C.c_void_p,ir,C.c_void_p]
    lib.z80ex_create.restype=cpu_t
    lib.z80ex_set_reg.argtypes=[cpu_t,C.c_int,word];lib.z80ex_set_reg.restype=None
    lib.z80ex_step.argtypes=[cpu_t];lib.z80ex_step.restype=C.c_int
    lib.z80ex_doing_halt.argtypes=[cpu_t];lib.z80ex_doing_halt.restype=C.c_int
    lib.z80ex_destroy.argtypes=[cpu_t];lib.z80ex_destroy.restype=None
    errors=[];writes=[];ticks=0
    @mr
    def read(cpu,address,m1,unused):
        if address>=0x8000:return rom[address-0x8000]
        errors.append(('unexpected read',address));return 0
    @mw
    def write(cpu,address,value,unused):errors.append(('unexpected RAM write',address))
    @pr
    def portread(cpu,port,unused):errors.append(('unexpected port read',port));return 0
    @pw
    def portwrite(cpu,port,value,unused):
        if port&255!=255:errors.append(('unexpected port write',port))
        else:writes.append((ticks,value)) # beginning of OUT instruction, not bus-edge timing
    @ir
    def interrupt(cpu,unused):errors.append(('unexpected interrupt',0));return 255
    cpu=lib.z80ex_create(read,None,write,None,portread,None,portwrite,None,interrupt,None);assert cpu
    try:
        lib.z80ex_set_reg(cpu,10,struct.unpack_from('<H',rom,10)[0])
        for _ in range(1000):
            ticks+=lib.z80ex_step(cpu);assert not errors,errors
            if lib.z80ex_doing_halt(cpu):return writes
        raise AssertionError('CPU failed to reach stable PSG setup')
    finally:lib.z80ex_destroy(cpu)


def vgm(writes):
    """Encode only our own observed ordinary PSG register writes, not a song."""
    commands=bytearray();previous=0
    for tick,value in writes:
        index=(tick*44100+CLOCK//2)//CLOCK
        assert index>=previous
        if index>previous:commands.extend(b'\x61'+struct.pack('<H',index-previous))
        commands.extend((0x50,value));previous=index
    end=44100*2
    remaining=end-previous
    while remaining:
        part=min(remaining,65535);commands.extend(b'\x61'+struct.pack('<H',part));remaining-=part
    commands.append(0x66)
    h=bytearray(64);h[:4]=b'Vgm '
    for off,num in ((4,len(h)+len(commands)-4),(8,0x160),(12,CLOCK),(0x18,end),(0x34,12)):
        struct.pack_into('<I',h,off,num)
    # VGM 1.60 header declares a 76489A-style feedback/width explicitly.
    struct.pack_into('<H',h,0x28,0x000c);h[0x2a]=17;h[0x2b]=5
    return bytes(h+commands)


def render(trace,library):
    """Run Game Music Emu's native PSG chip renderer on the generated trace."""
    lib=C.CDLL(str(library));p=C.c_void_p
    lib.gme_open_data.argtypes=[p,C.c_long,C.POINTER(p),C.c_int];lib.gme_open_data.restype=C.c_char_p
    lib.gme_start_track.argtypes=[p,C.c_int];lib.gme_start_track.restype=C.c_char_p
    lib.gme_play.argtypes=[p,C.c_int,C.POINTER(C.c_short)];lib.gme_play.restype=C.c_char_p
    lib.gme_ignore_silence.argtypes=[p,C.c_int];lib.gme_ignore_silence.restype=None
    lib.gme_delete.argtypes=[p];lib.gme_delete.restype=None
    emu=p();raw=vgm(trace);buffer=C.create_string_buffer(raw)
    def check(error):assert not error,error
    check(lib.gme_open_data(buffer,len(raw),C.byref(emu),RATE));assert emu
    try:
        lib.gme_ignore_silence(emu,1);check(lib.gme_start_track(emu,0))
        samples=(C.c_short*(RATE*2))();check(lib.gme_play(emu,len(samples),samples));return list(samples)
    finally:lib.gme_delete(emu)
