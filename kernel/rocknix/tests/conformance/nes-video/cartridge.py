"""Original NROM video fixture; emits only documented 6502 opcodes."""
from dataclasses import dataclass
from struct import pack


@dataclass(frozen=True)
class Scene:
    name: str
    scroll_x: int
    scroll_y: int
    large: bool
    left: bool
    bank: int
    bg_bank: int = 0
    raster: bool = False


SCENES = (
    Scene("8x8", 0, 0, False, True, 1),
    Scene("8x16-scroll", 271, 17, True, True, 0),
    Scene("8x8-mask", 13, 0, False, False, 0),
    Scene("background-bank1", 8, 32, False, True, 0, 1),
    Scene("raster-mask", 0, 0, False, True, 1, raster=True),
)
PALETTE = bytes([15, 1, 2, 3, 15, 4, 5, 6, 15, 7, 8, 9, 15, 10, 11, 12,
                 15, 33, 34, 35, 15, 36, 37, 38, 15, 39, 40, 41, 15, 42, 43, 44])
# OAM Y is one less than the intended top.  Rows have at most six sprites.
OBJECTS = ((47, 2, 0, 40), (47, 3, 1 | 0x40, 44),
           (47, 2, 2 | 0x80, 56), (47, 3, 3 | 0xc0, 68),
           (47, 2, 0 | 0x20, 84), (47, 3, 1, 84),
           (95, 3, 2, 3), (95, 2, 3 | 0x80, 132))


def art():
    # Eight original asymmetric tiles in two banks.  Zero is transparent.
    graphics = bytearray(8192)
    for bank in range(2):
        for tile in range(1, 4):
            for y in range(8):
                low = high = 0
                for x in range(8):
                    value = (x + y * (tile + 1) + tile + bank * (1 + y)) & 3
                    low = (low << 1) | (value & 1)
                    high = (high << 1) | (value >> 1)
                at = bank * 4096 + tile * 16 + y
                graphics[at] = low
                graphics[at + 8] = high
    return graphics


def names(bank):
    return bytes((x + 2 * y + bank) & 3 for y in range(30) for x in range(32)) + bytes(
        sum(((bank + x + y + q % 2 + 2 * (q // 2)) & 3) << (2 * q) for q in range(4))
        for y in range(8) for x in range(8)
    )


class Code:
    """Tiny fixture-specific byte encoder, not a downloaded assembler."""
    def __init__(self):
        self.data = bytearray()
        self.labels = {}
        self.fixups = []

    def emit(self, *data):
        self.data.extend(data)

    def mark(self, name):
        assert name not in self.labels
        self.labels[name] = 0xC000 + len(self.data)

    def instruction_addr(self, op, address):
        self.emit(op, address & 255, address >> 8)

    def reference(self, op, name, relative=False):
        self.emit(op)
        self.fixups.append((len(self.data), name, relative))
        self.emit(0)
        if not relative:
            self.emit(0)

    def finish(self):
        for at, name, relative in self.fixups:
            target = self.labels[name]
            if relative:
                offset = target - (0xC000 + at + 1)
                assert -128 <= offset < 128
                self.data[at] = offset & 255
            else:
                self.data[at:at+2] = pack("<H", target)
        assert len(self.data) <= 0x3ffa
        self.data.extend(bytes(0x3ffa - len(self.data)))
        self.data.extend(pack("<HHH", self.labels["nmi"], 0xc000, self.labels["irq"]))
        return self.data


def cartridge(scene):
    code = Code()
    em, addr = code.emit, code.instruction_addr
    def store(address, value):
        em(0xa9, value)  # LDA #value
        addr(0x8d, address)  # STA absolute

    def wait_vblank(name):
        code.mark(name)
        addr(0x2c, 0x2002)  # BIT PPUSTATUS
        code.reference(0x10, name, True)  # BPL

    def copy(name, size, destination, target):
        # Each block is exactly 256 bytes or shorter.  X wraps at 256.
        if target == "ppu":
            store(0x2006, destination >> 8)
            store(0x2006, destination & 255)
        em(0xa2, 0)  # LDX #0
        code.mark("copy_" + name)
        code.reference(0xbd, name)  # LDA absolute,X
        addr(0x8d if target == "ppu" else 0x9d, 0x2007 if target == "ppu" else destination)
        em(0xe8, 0xe0, size & 255)  # INX; CPX #size
        code.reference(0xd0, "copy_" + name, True)

    em(0x78, 0xd8, 0xa2, 0xff, 0x9a)  # SEI; CLD; LDX #255; TXS
    store(0x4017, 0x40)  # disable APU frame IRQ
    store(0x4010, 0)     # disable DMC IRQ
    store(0x4015, 0)     # silence
    store(0x2000, 0)
    store(0x2001, 0)
    addr(0x2c, 0x2002)
    wait_vblank("first_vblank")
    wait_vblank("second_vblank")
    for bank in range(2):
        for page in range(4):
            copy("nt%d_%d" % (bank, page), 256, 0x2000 + bank * 1024 + page * 256, "ppu")
    copy("palette", 32, 0x3f00, "ppu")
    copy("objects", 256, 0x0200, "ram")
    store(0x2003, 0)
    store(0x4014, 2)
    control = (((scene.scroll_x >> 8) & 1) | (scene.bg_bank << 4) |
               (0x20 if scene.large else (scene.bank << 3)))
    # Wait for vblank and reset t/w with an ordinary scroll update.
    addr(0x2c, 0x2002)  # discard old vblank before enabling rendering
    wait_vblank("ready")
    store(0x2000, control)
    store(0x2005, scene.scroll_x & 255)
    store(0x2005, scene.scroll_y)
    store(0x2001, 0x1e if scene.left else 0x18)
    store(0x2000, control | 0x80)
    code.mark("idle")
    if scene.raster:
        # Wait for old sprite-0 hit to clear, then the next visible hit.
        addr(0x2c, 0x2002)
        code.reference(0x70, "idle", True)  # BVS
        code.mark("hit")
        addr(0x2c, 0x2002)
        code.reference(0x50, "hit", True)  # BVC
        store(0x2001, 0x16)  # sprite-only after the hit
    code.reference(0x4c, "idle")  # JMP
    code.mark("nmi")
    em(0x48)  # PHA
    store(0x2003, 0)
    store(0x4014, 2)
    if scene.raster:
        store(0x2001, 0x1e)  # restore both layers during vblank
    em(0x68, 0x40)  # PLA; RTI
    code.mark("irq")
    em(0x40)
    for bank in range(2):
        table = names(bank)
        for page in range(4):
            code.mark("nt%d_%d" % (bank, page))
            code.emit(*table[page*256:(page+1)*256])
    code.mark("palette")
    code.emit(*PALETTE)
    code.mark("objects")
    code.emit(*(v for item in OBJECTS for v in item))
    code.emit(*(0xff for _ in range(256 - 4 * len(OBJECTS))))
    prg = code.finish()
    # iNES mapper 0, 16 KiB PRG, 8 KiB CHR, vertical mirroring.
    header = b"NES\x1a" + bytes([1, 1, 1, 0]) + bytes(8)
    return header + prg + art(), code.labels
