'''Original Virtual Boy direct framebuffer diagnostic. No external assembler.'''
from struct import pack

WIDTH, HEIGHT = 384, 224
FB_BYTES = WIDTH * 64
ROM_BYTES = 128 * 1024
DATA = (0x1000, 0x7000)
FB_BASES = ((0, 0x8000), (0x10000, 0x18000))


def packed_image(eye):
    # Fill the 2-bit column storage by drawing original rectangles.  Vertical
    # marker offsets differ between eyes, and the striped border has all 4 shades.
    fb = bytearray(FB_BYTES)
    def rect(x0, y0, x1, y1, shade):
        for x in range(x0, x1):
            for y in range(y0, y1):
                i = x * 64 + y // 4
                shift = (y % 4) * 2
                fb[i] = (fb[i] & ~(3 << shift)) | (shade << shift)
    for x in range(0, WIDTH, 24):
        rect(x, 0, x + 24, 24, (x // 24) % 4)
    rect(0, 24, 8, HEIGHT, 3)
    rect(WIDTH - 8, 24, WIDTH, HEIGHT, 1)
    for y in range(24, HEIGHT, 8):
        rect(8, y, 40, y + 8, ((y - 24)//8 + eye) % 4)
    dx = -11 if eye == 0 else 11
    rect(100 + dx, 62, 211 + dx, 137, 1)
    rect(120 + dx, 80, 191 + dx, 119, 2)
    rect(146 + dx, 94, 165 + dx, 105, 3)
    rect(250, 166 + 4*eye, 337, 184 + 4*eye, 3)
    return bytes(fb)


class Emit:
    def __init__(self):
        self.code = bytearray()

    def word(self, value):
        self.code.extend(pack('<H', value & 0xffff))

    def reg(self, op, r1, r2):
        self.word(op << 10 | r2 << 5 | r1)

    def wide(self, op, r1, r2, immediate):
        self.reg(op, r1, r2)
        self.word(immediate)

    def const(self, r, value):
        self.wide(0x2f, 0, r, value >> 16)
        self.wide(0x2c, r, r, value & 0xffff)

    def add5(self, r, amount):
        assert -16 <= amount <= 15
        self.reg(0x11, amount & 31, r)

    def branch(self, cond, target):
        disp = target - len(self.code)
        assert -256 <= disp < 256 and disp % 2 == 0
        self.word(0x8000 | cond << 9 | (disp & 511))

    def set_half(self, address, value):
        self.const(1, address)
        self.const(2, value)
        self.wide(0x35, 1, 2, 0)  # ST.H

    def copy_words(self, source, dest, count):
        self.const(1, source)
        self.const(2, dest)
        self.const(3, count)
        loop = len(self.code)
        self.wide(0x33, 1, 4, 0)  # LD.W
        self.wide(0x37, 2, 4, 0)  # ST.W
        self.add5(1, 4)
        self.add5(2, 4)
        self.add5(3, -1)
        self.branch(10, loop)  # BNE


def cartridge(program=None):
    e = Emit()
    # Normal initialization: wait for RAM readiness, no interrupts enabled.
    e.const(3, 12000)
    delay = len(e.code)
    e.add5(3, -1)
    e.branch(10, delay)
    e.set_half(0x5f822, 0)  # DPCTRL off while writing
    e.set_half(0x5f842, 1)  # XPCTRL reset, leave drawing disabled
    e.set_half(0x5f802, 0)  # INTENB
    e.set_half(0x5f804, 0xffff)  # clear pending flags
    for eye, offset in enumerate(DATA):
        for dest in FB_BASES[eye]:
            e.copy_words(0x07000000 + offset, dest, FB_BYTES // 4)
    # Uniform nonzero column duration and one brightness repeat per group.
    e.copy_words(0x0700d000, 0x3dc00, 256)
    for addr, value in ((0x5f824, 24), (0x5f826, 48), (0x5f828, 32),
                        (0x5f82a, 0), (0x5f82e, 0)):
        e.set_half(addr, value)
    e.set_half(0x5f822, 0x0302)  # enable DP, refresh and sync
    if program is None:
        e.branch(5, len(e.code))  # BR to self, stationary image
    else:
        program(e)
    rom = bytearray(ROM_BYTES)
    assert len(e.code) < DATA[0]
    rom[:len(e.code)] = e.code
    for eye, offset in enumerate(DATA):
        rom[offset:offset + FB_BYTES] = packed_image(eye)
    rom[0xd000:0xd400] = b'\x7f\x00' * 512
    # Standard power-of-two cartridge with an original header and reset vector.
    rom[-0x220:-0x220+20] = b'BIRD STEREO WITNESS '
    rom[-0x207:-0x203] = b'VBIR'
    reset = Emit()
    reset.const(1, 0x07000000)
    reset.reg(6, 1, 0)  # JMP [r1]
    rom[-16:-16+len(reset.code)] = reset.code
    assert len(rom) == ROM_BYTES
    return bytes(rom)
