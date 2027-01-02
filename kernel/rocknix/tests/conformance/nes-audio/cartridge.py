"""Original steady APU test signals; no music or samples from any other work."""
from struct import pack
from dataclasses import dataclass


@dataclass(frozen=True)
class Tone:
    name: str
    channel: int
    timer: int


TONES = (Tone("silent", 0, 0), Tone("pulse1", 1, 253),
         Tone("pulse2", 2, 169), Tone("triangle", 4, 253),
         Tone("noise-short", 8, 8), Tone("dmc", 16, 0))


def cartridge(tone):
    program = bytearray([0x78, 0xd8, 0xa2, 0xff, 0x9a])  # SEI, CLD, LDX, TXS

    def store(address, value):
        program.extend((0xa9, value, 0x8d, address & 255, address >> 8))

    for address, value in ((0x2000, 0), (0x2001, 0), (0x4017, 0x40),
                           (0x4010, 0), (0x4015, 0), (0x4011, 64)):
        store(address, value)
    if tone.channel in (1, 2):
        base = 0x4000 if tone.channel == 1 else 0x4004
        store(base, 0xbf)  # 50% duty, constant volume, length halt
        store(base+1, 0)  # sweep disabled
        store(0x4015, tone.channel)
        store(base+2, tone.timer & 255)
        store(base+3, tone.timer >> 8)
    elif tone.channel == 4:
        store(0x4008, 0xff)  # control + maximum linear reload
        store(0x4015, 4)
        store(0x400a, tone.timer & 255)
        store(0x400b, tone.timer >> 8)
        store(0x4017, 0xc0)  # immediate frame clocks, inhibit IRQ
    elif tone.channel == 8:
        store(0x400c, 0x3f)  # constant volume, length halt
        store(0x400e, 0x80 | tone.timer)
        store(0x4015, 8)
        store(0x400f, 0)
    elif tone.channel == 16:
        store(0x4010, 0x40 | tone.timer)  # DMC loop, no IRQ
        store(0x4012, 0x80)  # $e000
        store(0x4013, 1)  # 17 bytes
        store(0x4015, 16)
    idle = 0xc000 + len(program)
    program.extend((0x4c, idle & 255, idle >> 8))
    irq = 0xc000 + len(program)
    program.append(0x40)
    assert len(program) <= 8192
    program.extend(bytes(8192 - len(program)))
    # The original pattern is 4 up steps then 4 down steps, LSB first.
    program.extend(bytes([0x0f]) * 17)
    program.extend(bytes(0x3ffa - len(program)))
    program.extend(pack("<HHH", irq, 0xc000, irq))
    return b"NES\x1a" + bytes([1, 1, 1, 0]) + bytes(8) + program + bytes(8192)
