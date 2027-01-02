"""Original ColecoVision joystick/keypad polling cartridge, CC0."""
import struct

BASE = 0x8000
ENTRY = 0x8040
RESULT = 0x7200

def make():
    rom = bytearray(0x8000)
    rom[:2] = b'\x55\xaa'
    struct.pack_into('<5H',rom,2,0x7000,0x7080,0x7100,0x7128,ENTRY)
    for i in range(7):
        rom[12+3*i:15+3*i]=bytes((0xc3,0x30,0x80))
    rom[33:36]=bytes((0xc3,0x31,0x80))
    rom[0x30:0x33]=bytes((0xc9,0xed,0x45))
    code=bytearray((0xf3,0x31,0xff,0x73)) # DI; LD SP,73ff
    index=0
    for mode,ports in ((0xc0,(0xfc,0xff)),(0x80,(0xff,0xfc)),
                       (0xc0,(0xff,0xfc)),(0x80,(0xfc,0xff))):
        code.extend((0xaf,0xd3,mode,0,0,0,0)) # XOR A; OUT (mode),A; settle
        for port in ports:
            # IN A,(port); CPL; AND 4f; LD (nn),A (active bits only)
            code.extend((0xdb,port,0x2f,0xe6,0x4f,0x32))
            code.extend(struct.pack('<H',RESULT+index))
            index+=1
    code.extend((0x76,0x18,0xfd))
    rom[ENTRY-BASE:ENTRY-BASE+len(code)]=code
    return bytes(rom)
