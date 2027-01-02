"""Original direct-entry MSX joystick polling cartridge, CC0."""
import struct

BASE = 0x4000
ENTRY = 0x4040
RESULT = 0xc100
# Two different PSG selection orders, including repeated reads of each port.
ORDER = (0, 1, 1, 0, 1, 0)

def make():
    rom = bytearray(0x4000)
    rom[:2] = b'AB'
    struct.pack_into('<H', rom, 2, ENTRY)
    code = bytearray((0xf3,))  # DI
    def out(port, value):
        code.extend((0x3e, value, 0xd3, port))
    # Port A input, port B output; all tone and noise channels disabled.
    out(0xa0, 7)
    out(0xa1, 0xbf)
    for index, selected in enumerate(ORDER):
        out(0xa0, 15)
        # Trigger pins released, pin 8 held low (ordinary joystick).
        out(0xa1, 0x0f | (selected << 6))
        out(0xa0, 14)
        code.extend((0xdb, 0xa2, 0x2f, 0xe6, 0x3f)) # IN A,(a2); CPL; AND 3f
        code.append(0x32) # LD (nn),A
        code.extend(struct.pack('<H', RESULT + index))
    code.extend((0x76, 0x18, 0xfd)) # HALT; JR HALT
    rom[ENTRY-BASE:ENTRY-BASE+len(code)] = code
    return bytes(rom)
