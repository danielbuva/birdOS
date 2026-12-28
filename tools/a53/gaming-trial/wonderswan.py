#!/usr/bin/env python3
"""python3 wonderswan.py OUT.ws: a WonderSwan cartridge of our own, 128 KiB. One flat gray that steps every 32 pictures, so
that a trial has a game at 75.47 pictures a second (docs/RETURN_PATH.md). It saves nothing."""
import sys
code = bytes([
    0xFA,                   # cli
    0xB0, 0x01, 0xE6, 0x14, # LCD on
    0xB0, 0x10, 0xE6, 0x1C, # shades 0 and 1 of the pool
    0xB0, 0x32, 0xE6, 0x1D, # 2 and 3
    0xB0, 0x54, 0xE6, 0x1E, # 4 and 5
    0xB0, 0x76, 0xE6, 0x1F, # 6 and 7
    0xB0, 0x00, 0xE6, 0x00, # no layers: the backdrop alone
    0x31, 0xDB,             # xor bx,bx
    # next:
    0xE4, 0x02,             # in al,line
    0x3C, 0x90,             # cmp al,144
    0x75, 0xFA,             # jne next
    0x43,                   # inc bx
    0x89, 0xD8,             # mov ax,bx
    0xB1, 0x05,             # mov cl,5
    0xD3, 0xE8,             # shr ax,cl
    0x24, 0x07,             # and al,7
    0xE6, 0x01,             # out backdrop,al
    # leave:
    0xE4, 0x02,             # in al,line
    0x3C, 0x90,             # cmp al,144
    0x74, 0xFA,             # je leave
])
code += bytes([0xEB, 0x100 - (len(code) + 2 - code.index(b"\xE4\x02"))])   # jmp next
rom = bytearray(b"\xFF" * 0x20000)
rom[0x10000:0x10000 + len(code)] = code
rom[-16:] = bytes([0xEA, 0x00, 0x00, 0x00, 0xF0, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x04, 0x00, 0x00, 0x00])
rom[-2:] = (sum(rom[:-2]) & 0xFFFF).to_bytes(2, "little")
open(sys.argv[1], "wb").write(rom)
