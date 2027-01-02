"""Independent real Z80Ex CPU execution, with a limited positive VDP I/O witness.

This is not a console emulator: no firmware, interrupt scheduling, timing,
analog colour or video driver modeled. Decode the actual final VRAM contents.
"""
import ctypes as C
import struct


def decode(reg, vram):
    mode = ('text' if reg[1] & 0x10 else 'mc' if reg[1] & 8 else
            'g2' if reg[0] & 2 else 'g1')
    text = mode == 'text'
    width = 240 if text else 256
    unit = 6 if text else 8
    cols = 40 if text else 32
    nt = (reg[2] & 15)*0x400
    pt = ((reg[4] & 4) if mode == 'g2' else (reg[4] & 7))*0x800
    ct = ((reg[3] & 0x80) if mode == 'g2' else reg[3])*0x40
    backdrop = reg[7] & 15
    image = bytearray()
    assert reg[1] & 0x40 and not reg[1] & 0x20
    for y in range(192):
        for x in range(width):
            name = vram[nt+(y//8)*cols+x//unit]
            if mode == 'mc':
                entry = vram[pt+name*8+(y//4 % 8)]
                color = entry >> 4 if x%8 < 4 else entry & 15
            else:
                offset = name*8+y%8+(y//64*2048 if mode == 'g2' else 0)
                set_bit = bool(vram[pt+offset] & (128 >> (x%unit)))
                pair = (reg[7] if text else vram[ct+offset] if mode == 'g2'
                        else vram[ct+name//8])
                color = pair >> 4 if set_bit else pair & 15
            image.append(color or backdrop)
    if not text:
        sat, sg = (reg[5] & 127)*128, (reg[6] & 7)*2048
        size = 16 if reg[1] & 2 else 8
        mag = 2 if reg[1] & 1 else 1
        sprites = []
        for i in range(32):
            raw_y, x, n, color = vram[sat+i*4:sat+i*4+4]
            if raw_y == 0xd0:
                break
            y = (raw_y+1) & 255
            if y >= 224:
                y -= 256
            x -= 32 if color & 0x80 else 0
            pattern = n & (0xfc if size == 16 else 0xff)
            sprites.append((x,y,pattern,color & 15))
        for y in range(192):
            active = [s for s in sprites if s[1] <= y < s[1]+size*mag][:4]
            # Back to front makes the smaller SAT index win at opaque pixels.
            for left, top, pattern, color in reversed(active):
                if color == 0:
                    continue
                sy = (y-top)//mag
                for x in range(max(0,left), min(256,left+size*mag)):
                    sx = (x-left)//mag
                    entry = sg+pattern*8+(sx//8)*16+sy
                    if vram[entry] & (128 >> (sx%8)):
                        image[y*256+x] = color
    return width, 192, bytes(image)


def run(rom, library, platform='coleco'):
    # The two platforms share the VDP protocol, but Carts/CPU ports differ.
    if platform == 'coleco':
        base, entry, ram_base, ram_end, ram_size = 0x8000, 10, 0x6000, 0x8000, 1024
        read_data = write_data = 0xbe
        metadata = {}
    elif platform == 'msx':
        base, entry, ram_base, ram_end, ram_size = 0x4000, 2, 0xe000, 0x10000, 8192
        read_data = write_data = 0x98
        # Documented MSX MAIN-ROM port descriptor values, not firmware.
        metadata = {6: read_data, 7: write_data}
    else:
        raise ValueError(platform)
    assert len(rom) == (0x8000 if platform == 'coleco' else 0x4000)
    cpu_t, word, byte = C.c_void_p, C.c_uint16, C.c_uint8
    mr = C.CFUNCTYPE(byte, cpu_t, word, C.c_int, C.c_void_p)
    mw = C.CFUNCTYPE(None, cpu_t, word, byte, C.c_void_p)
    pr = C.CFUNCTYPE(byte, cpu_t, word, C.c_void_p)
    pw = C.CFUNCTYPE(None, cpu_t, word, byte, C.c_void_p)
    ir = C.CFUNCTYPE(byte, cpu_t, C.c_void_p)
    lib = C.CDLL(str(library))
    lib.z80ex_create.argtypes = [mr,C.c_void_p,mw,C.c_void_p,pr,C.c_void_p,pw,C.c_void_p,ir,C.c_void_p]
    lib.z80ex_create.restype = cpu_t
    lib.z80ex_set_reg.argtypes = [cpu_t,C.c_int,word]
    lib.z80ex_set_reg.restype = None
    lib.z80ex_step.argtypes = [cpu_t]
    lib.z80ex_step.restype = C.c_int
    lib.z80ex_doing_halt.argtypes = [cpu_t]
    lib.z80ex_doing_halt.restype = C.c_int
    lib.z80ex_destroy.argtypes = [cpu_t]
    lib.z80ex_destroy.restype = None
    ram = bytearray(ram_size)
    vram = bytearray([0x9d])*0x4000
    reg = bytearray(8)
    latch, address, count = None, 0, 0
    errors = []
    metadata_reads = set()

    @mr
    def read(cpu, addr, m1, unused):
        if base <= addr < base + len(rom):
            return rom[addr-base]
        if addr in metadata:
            metadata_reads.add(addr)
            return metadata[addr]
        if ram_base <= addr < ram_end:
            return ram[(addr-ram_base) % ram_size]
        errors.append(('outside cartridge/RAM read',addr))
        return 0

    @mw
    def write(cpu, addr, value, unused):
        if ram_base <= addr < ram_end:
            ram[(addr-ram_base) % ram_size] = value
        else:
            errors.append(('outside RAM write',addr))

    @pr
    def portread(cpu, port, unused):
        nonlocal latch
        if port & 255 == read_data + 1:
            latch = None
        else:
            errors.append(('unexpected port read',port))
        return 0

    @pw
    def portwrite(cpu, port, value, unused):
        nonlocal latch, address, count
        port &= 255
        if port == write_data + 1:
            if latch is None:
                latch = value
            else:
                if value & 0x80:
                    reg[value & 7] = latch
                elif value & 0x40:
                    address = ((value & 63)<<8) | latch
                else:
                    errors.append(('unexpected VRAM read command',value))
                latch = None
        elif port == write_data:
            vram[address] = value
            address = (address+1)&0x3fff
            count += 1
        else:
            errors.append(('unexpected port write',port))

    @ir
    def interrupt(cpu, unused):
        errors.append(('unexpected interrupt',0))
        return 0xff

    cpu = lib.z80ex_create(read,None,write,None,portread,None,portwrite,None,interrupt,None)
    assert cpu
    try:
        # Explicit cartridge entry, not commercial startup firmware execution.
        lib.z80ex_set_reg(cpu, 10, struct.unpack_from('<H',rom,entry)[0])
        for _ in range(1_000_000):
            lib.z80ex_step(cpu)
            assert not errors, errors[:3]
            if lib.z80ex_doing_halt(cpu):
                break
        else:
            raise AssertionError('original cartridge did not reach its stable scene')
    finally:
        lib.z80ex_destroy(cpu)
    assert latch is None and count > 0
    assert metadata_reads == set(metadata)
    return bytes(reg), bytes(vram), count
