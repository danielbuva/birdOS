"""Original Atari 2600 4KiB playfield ROM emitter (no assembler input)."""
from pathlib import Path

BASE = 0xF000
SIZE = 4096
CASES = {'repeat': 0, 'reflect': 1, 'score': 2, 'reflect-score': 3}


class Code:
    def __init__(self):
        self.data = bytearray()
        self.labels = {}
        self.patches = []

    def add(self, *values):
        self.data.extend(values)

    def label(self, name):
        assert name not in self.labels
        self.labels[name] = BASE + len(self.data)

    def imm(self, op, value):
        self.add(op, value)

    def sta(self, addr):
        self.add(0x85, addr)

    def jump(self, name):
        self.add(0x4C)
        self.patches.append((len(self.data), name, False))
        self.add(0, 0)

    def branch(self, op, name):
        self.add(op)
        self.patches.append((len(self.data), name, True))
        self.add(0)

    def finish(self):
        for pos, name, relative in self.patches:
            address = self.labels[name]
            if relative:
                displacement = address - (BASE + pos + 1)
                assert -128 <= displacement <= 127
                self.data[pos] = displacement & 255
            else:
                self.data[pos:pos+2] = address.to_bytes(2, 'little')
        return bytes(self.data)


def tables():
    """Pack original geometric playfield into TIA PF0/1/2 bit order."""
    values = [bytearray() for _ in range(3)]
    for y in reversed(range(192)):
        stripe = 2 + (y // 6) % 14
        columns = {0, 19, stripe, stripe+1}
        if y % 24 in (0, 23):
            columns = set(range(20))
        else:
            columns |= {6, 12} if (y // 12) % 2 else {8, 14}
        words = [0, 0, 0]
        for col in columns:
            if col < 4:
                words[0] |= 1 << (4 + col)
            elif col < 12:
                words[1] |= 1 << (11 - col)
            else:
                words[2] |= 1 << (col - 12)
        for table, word in zip(values, words):
            table.append(word)
    return values


def build(mode):
    c = Code()
    # SEI, CLD, LDX #$FF, TXS; clear TIA registers with screen blank.
    c.add(0x78, 0xD8, 0xA2, 0xFF, 0x9A)
    c.imm(0xA9, 0)
    for addr in (0x00, 0x04, 0x05, 0x0D, 0x0E, 0x0F, 0x15, 0x16,
                 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E,
                 0x1F, 0x25, 0x26, 0x27, 0x28, 0x29):
        c.sta(addr)
    # Equal luminance, distinct color chosen for playfield / score halves.
    for addr, val in ((0x06, 0x46), (0x07, 0x86), (0x08, 0xC6), (0x09, 0x00), (0x0A, mode)):
        c.imm(0xA9, val); c.sta(addr)
    c.imm(0xA9, 2); c.sta(0x01); c.sta(0x02)
    c.label('frame')
    c.imm(0xA9, 2); c.sta(0x00)  # VSYNC high
    for _ in range(3): c.sta(0x02)
    c.imm(0xA9, 0); c.sta(0x00)  # VSYNC low
    c.imm(0xA2, 36)
    c.label('blank')
    c.sta(0x02); c.add(0xCA); c.branch(0xD0, 'blank')
    c.imm(0xA2, 191)
    c.imm(0xA9, 0); c.sta(0x02); c.sta(0x01)  # line 37, then visible
    c.label('row')
    # Aligned 192-entry tables; LDA abs,X takes 4 cycles without page crossing.
    # STA zp takes 3 cycles. The PF bytes are all set before their horizontal output.
    for addr, high in ((0x0D, 0xF2), (0x0E, 0xF3), (0x0F, 0xF4)):
        c.add(0xBD, 0x00, high)
        c.sta(addr)
    c.add(0xCA, 0xE0, 0xFF); c.branch(0xF0, 'visible_done')  # DEX; CPX #$FF; BEQ
    c.sta(0x02); c.jump('row')
    c.label('visible_done')
    # Count exactly 192 visible WSYNC boundaries including the last row.
    c.sta(0x02)
    c.imm(0xA9, 2); c.sta(0x01)  # overscan blank
    c.imm(0xA2, 30)
    c.label('overscan')
    c.sta(0x02); c.add(0xCA); c.branch(0xD0, 'overscan')
    c.jump('frame')
    code = c.finish()
    assert len(code) <= 0x200
    rom = bytearray([0xEA]) * SIZE
    rom[:len(code)] = code
    for offset, table in zip((0x200, 0x300, 0x400), tables()):
        rom[offset:offset+len(table)] = table
    rom[-4:] = BASE.to_bytes(2, 'little') * 2
    return rom


def write_roms(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, mode in CASES.items():
        (folder / (name + '.a26')).write_bytes(build(mode))
