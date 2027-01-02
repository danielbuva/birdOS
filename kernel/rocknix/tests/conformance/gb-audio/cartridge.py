# SPDX-License-Identifier: GPL-2.0-or-later
"""Original constant APU diagnostic tones; no game or music content."""
import struct

SYSTEMS = ("dmg", "cgb")
TONES = ("silent", "pulse1", "pulse2", "wave", "noise7", "noise15")
ROUTES = ("left", "right", "both")
# Public cartridge-identification field also used by CA2a's original fixtures.
HEADER_ID = bytes.fromhex(
    "CE ED 66 66 CC 0D 00 0B 03 73 00 83 00 0C 00 0D "
    "00 08 11 1F 88 89 00 0E DC CC 6E E6 DD DD D9 99 "
    "BB BB 67 63 6E 0E EC CC DD DC 99 9F BB B9 33 3E"
)
WAVE = tuple(range(16)) + tuple(reversed(range(16)))
WAVE_BYTES = bytes((WAVE[i] << 4) | WAVE[i+1] for i in range(0, 32, 2))
CASES = tuple((system, tone, route) for system in SYSTEMS for tone in TONES
              for route in (("both",) if tone == "silent" else ROUTES))


def build(system, tone, route):
    if (system, tone, route) not in CASES:
        raise ValueError((system, tone, route))
    code = bytearray((0xF3, 0x31, 0xFE, 0xFF))  # DI; LD SP,FFFE
    code.extend((0xAF, 0xEA, 0xFF, 0xFF))  # XOR A; LD [FFFF],A
    def write(address, value):
        code.extend((0x3E, value, 0xE0, address))  # LD A,n; LDH [FF00+n],A

    write(0x26, 0)     # reset APU state through its normal power control
    write(0x26, 0x80)
    write(0x24, 0x77)  # equal maximum left/right, no external VIN
    number = {"silent": 0, "pulse1": 1, "pulse2": 2,
              "wave": 4, "noise7": 8, "noise15": 8}[tone]
    write(0x25, number * {"left": 16, "right": 1, "both": 17}[route])
    if tone == "pulse1" or tone == "pulse2":
        if tone == "pulse1":
            write(0x10, 0)  # disable channel 1 sweep
        base = 0x11 if tone == "pulse1" else 0x16
        write(base, 0x80)    # 50% duty, length timer disabled at trigger
        write(base+1, 0xF0)  # max initial amplitude, constant envelope
        write(base+2, 0 if tone == "pulse1" else 0x40)
        write(base+3, 0x86)  # period 0x600 or 0x640, trigger
    elif tone == "wave":
        write(0x1A, 0)  # wave DAC off before writing initial wave RAM
        for i, value in enumerate(WAVE_BYTES):
            write(0x30+i, value)
        write(0x1A, 0x80)
        write(0x1B, 0)
        write(0x1C, 0x20)
        write(0x1D, 0)
        write(0x1E, 0x87)  # period 0x700, trigger
    elif tone.startswith("noise"):
        write(0x20, 0)
        write(0x21, 0xF0)
        write(0x22, 0x2A if tone == "noise7" else 0x14)
        write(0x23, 0x80)  # trigger only once, after width selected
    # The original test runs indefinitely, with LCD/CPU cadence left intact.
    idle = 0x150 + len(code)
    code.extend((0xC3, idle & 255, idle >> 8))
    rom = bytearray(32768)
    rom[0x100:0x104] = bytes((0, 0xC3, 0x50, 1))
    rom[0x104:0x134] = HEADER_ID
    rom[0x134:0x13A] = b"BIRDAP"
    rom[0x143] = 0xC0 if system == "cgb" else 0
    rom[0x144:0x146] = b"00"
    rom[0x14A] = 1
    rom[0x14B] = 0x33
    rom[0x14D] = (-sum(rom[0x134:0x14D])-25) & 255
    rom[0x150:0x150+len(code)] = code
    rom[0x14E:0x150] = struct.pack(">H", sum(rom) & 65535)
    return bytes(rom)
