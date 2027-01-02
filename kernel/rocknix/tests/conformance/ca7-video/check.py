# SPDX-License-Identifier: CC0-1.0
"""Check the literal register writes and data transfer operands in a HuCard.

Only understands the small emitted initialization stream. No CPU cycles, actual
VDC, or emulator functionality is modelled; this is an artifact check only.
"""
import struct


def decode(rom):
    assert len(rom) == 32768 and rom[:8192] * 4 == rom
    assert struct.unpack_from("<5H", rom, 8182) == (0xe000,)*5
    registers, vram, palette, io = {}, [0]*32768, [0]*512, {}
    ip = 0
    a = selected = low = addr = pal = 0
    size = {0x78:1, 0xd8:1, 0xd4:1, 0xa2:2, 0x9a:1, 0x53:2}
    maps = {}
    while ip < 8192:
        op = rom[ip]
        if op in size:
            if op == 0x53:
                maps[rom[ip+1]] = a
            ip += size[op]
        elif op == 0xa9:
            a = rom[ip+1]
            ip += 2
        elif op == 0x8d:
            port = struct.unpack_from("<H", rom, ip+1)[0]
            io[port] = a
            ip += 3
        elif op == 0x03:
            selected = rom[ip+1]
            ip += 2
        elif op == 0x13:
            low = rom[ip+1]
            ip += 2
        elif op == 0x23:
            registers[selected] = low + 256*rom[ip+1]
            if selected == 0:
                addr = registers[0]
            ip += 2
        elif op == 0xe3:
            src, dest, n = struct.unpack_from("<HHH", rom, ip+1)
            assert src >= 0xe000 and src+n <= 0xfff6 and n % 2 == 0
            values = struct.unpack_from("<" + "H"*(n//2), rom, src-0xe000)
            if dest == 0x0404:
                pal = io[0x0402] | (io[0x0403] << 8)
                assert len(values) == 512 and pal == 0
                assert all(v < 512 for v in values)
                palette[pal:pal+len(values)] = values
            else:
                assert dest == 2 and selected == 2
                assert addr + len(values) <= len(vram)
                vram[addr:addr+len(values)] = values
                addr += len(values)
            ip += 7
        elif op == 0x4c:
            assert struct.unpack_from("<H", rom, ip+1)[0] == 0xe000+ip
            break
        else:
            raise AssertionError(f"unrecognized emitted setup opcode {op:02x}")
    else:
        raise AssertionError("no terminal loop")
    assert maps == {1:255, 2:248}
    assert io[0x1402] == 7 and io[0x0c01] == io[0x0400] == 0
    assert registers[5] == 0xc0
    assert registers[15] == 0x10 and registers[19] == 0x7000
    assert (registers[11]&127)+1 == 32 and registers[13]+1 == 224
    return registers, vram, palette


def draw_from_tables(rom):
    regs, ram, palette = decode(rom)
    width = (32, 64, 128, 128)[(regs[9]>>4)&3]
    heights = (32, 64)
    height = heights[(regs[9]>>6)&1]
    objects = [ram[i:i+4] for i in range(regs[19], regs[19]+256, 4)]
    output = []
    for y in range(224):
        for x in range(256):
            xx, yy = (x+regs[7])%(width*8), (y+regs[8])%(height*8)
            attr = ram[(yy//8)*width + xx//8]
            cg = (attr&0x7ff)*16
            bits = (ram[cg + yy%8]&255, ram[cg+yy%8]>>8,
                    ram[cg+8+yy%8]&255, ram[cg+8+yy%8]>>8)
            bg = sum(((v>>(7-xx%8))&1)<<i for i,v in enumerate(bits))
            index = (attr>>12)*16+bg if bg else 0
            for oy, ox, pat, flags in objects:
                lx, ly = x-(ox-32), y-(oy-64)
                if not 0 <= lx < 16 or not 0 <= ly < 16:
                    continue
                if flags & 0x0800:
                    lx = 15-lx
                if flags & 0x8000:
                    ly = 15-ly
                sg = (pat&0x7fe)*32
                pixel = sum(((ram[sg+16*i+ly]>>(15-lx))&1)<<i for i in range(4))
                if pixel:
                    if not bg or flags&0x80:
                        index = 256 + (flags&15)*16 + pixel
                    break
            output.append(palette[index])
    return output
