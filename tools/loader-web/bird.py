# SPDX-License-Identifier: GPL-2.0-or-later
"""Unmodified, standalone bird-boot on a modeled H700. Stop at Linux entry."""

import struct
from pathlib import Path

import secure
from board import Board, X
from linked import Linked
from replay import sd, sha
from traffic import us
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_WRITE
from unicorn import arm64_const as r
from volume import ARCHIVE, KERNEL, TREE, Volume

BASE = secure.PROPER
TARGET = 0x40200000
TREE_AT = 0x4FA00000
CLOCK = 0x03001000
PORT_I = 0x0300B120
MMC = 0x04020000
WATCH = 0x030090A0
COUNT = 0x07000118
REVISION = "d367b012625fc47ea0ae6bee3beaeb2ee6a55f91"
BINARY = "15dfed5c4a9226c5559d30e65b466dca1a4a045e4cb6a227b693654a6cfdb418"
ARTIFACTS = {
    "release/bird-boot.bin": BINARY,
    "debug/bird-boot.bin": BINARY,
    "release/bird-boot.elf": "8dac4e54b4fa6855f78aa0b43865ddfd6da42dcdb7db5f8dcd89797868aa2001",
    "debug/bird-boot.elf": "cca8747e6ed124f5ffc1ff7955f45caaca598c4d8c8d853d2be6f5d9782463cb",
}
ARCHIVE_SHA = "03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654"
CONTROL = "2ca4d633bff028f52b5165ff1058779741fa6bf128ffe2b49521878350947f4b"
SOURCE = "58c17ff448ee909153bbc842f36de83b4289ab60e2f76fa7a126dc6b4e43dc7a"
PAYLOAD = "2ba50dfd063623caaedd7f344522b2110c105f40ff6c0544ae11c0947342ce52"
for prefix in ("release/", "debug/"):
    ARTIFACTS[prefix + "bird-boot.dtb"] = CONTROL
    ARTIFACTS[prefix + "uboot.bin"] = PAYLOAD
GEOMETRY = (10, 15, 2, 1)


# PC of first counter sample and immediate comparison at loop back edge.
# The latter compares delta with (24 ticks per us * requested us) - 1.
def intervals(text):
    cases = (
        ("twi", 0x2C, 0x3C, 1, "two-wire byte completion"),
        ("pmic_read.constprop.0", 0x50, 0x64, 1, "power chip read stop"),
        ("cpu_voltage", 0x44, 0x54, 2, "two-wire clock gate"),
        ("cpu_voltage", 0xF8, 0x10C, 1, "power chip write stop"),
        ("cpu_clock", 0x5C, 0x6C, 1, "processor crystal clock switch"),
        ("cpu_clock", 0xE4, 0xF4, 1, "processor clock lock retry"),
        ("cpu_clock", 0x10C, 0x11C, 20, "processor clock stabilization"),
    )
    return {
        text.sym[name] + begin: (text.sym[name] + end, amount, what)
        for name, begin, end, amount, what in cases
    }


def inputs(build):
    import bl31

    hashes = {name: sha((build / name).read_bytes()) for name in ARTIFACTS}
    if hashes != ARTIFACTS:
        raise ValueError(f"bird-boot SHA-256 mismatch {hashes}")
    manifest = Path(__file__).with_name("inputs") / "bird-boot.sha256"
    if sha(manifest.read_bytes()) != SOURCE:
        raise ValueError("bird-boot source pins changed")
    hashes["inputs/bird-boot.sha256"] = SOURCE
    tools = manifest.with_name("bird-boot-tools.sha256")
    hashes["inputs/bird-boot-tools.sha256"] = sha(tools.read_bytes())
    assert (
        hashes["inputs/bird-boot-tools.sha256"]
        == "2b333ab9a548b57e031c8c3b877324a62a776be684c6bd9a3d19f63857d96e81"
    )
    hashes["u-boot-2026.01.tar.gz"] = ARCHIVE_SHA
    binary = (build / "release/bird-boot.bin").read_bytes()
    for key in ("release", "debug"):
        elf = build / key / "bird-boot.elf"
        if bl31.reference_elf(elf)[0] != binary:
            raise ValueError(f"bird-boot ELF mismatch {elf}")
    assert struct.unpack_from("<QQ", binary, 8) == (BASE, len(binary))
    text = Linked("bird-boot", build / "debug/bird-boot.elf", binary)
    for name, loc in text.loc.items():
        text.loc[name] = loc.replace("/result/debug/source/", "u-boot-2026.01/")
    text.intervals = intervals(text)
    for pc, (compare, delay, _) in text.intervals.items():
        assert text.ins[pc][0] == "mrs" and text.ins[compare][0] == "cmp"
        assert int(text.ins[compare][1].split("#")[-1], 0) + 1 == delay * 24
    text.scenario = "modeled bird-boot"
    text.extra_roots = {"bird-boot:vectors": "Any exception taken through VBAR_EL2."}
    from bird_notes import configure

    configure(text, binary)
    return text, binary, hashes


def preceding(package, experiment=None):
    if sha((package / "loader.bin").read_bytes()) != secure.DIGEST:
        raise ValueError("unexpected loader package for the EL2 comparison")
    prior, hashes = secure.execute(
        package, None, "boot", False, geometry=GEOMETRY, experiment=experiment
    )
    assert int.from_bytes(prior.cpu.mem_read(0x20024, 4), "little") == 2048
    assert prior.sys["elr_el3"] == BASE and prior.sys["spsr_el3"] == 0x3C9
    assert prior.sys["sctlr_el2"] & 0x1005 == 0
    return prior, hashes


class El2(Board):
    def __init__(self, text, prior, volume):
        super().__init__(text, 2)
        self.volume = volume
        self.control_length = len(prior.packed)
        self.cpu.mem_map(0x20000, 0x40000)
        self.cpu.mem_map(0x40000000, 0x10000000)
        self.cpu.mem_map(0x8F000000, 0x1000)
        self.sys.update(prior.sys)
        self.sys["currentel"] = 8
        self.sys["spsel"] = 1
        self.io.update(prior.io)
        self.pmic.update(prior.pmic)
        self.ticks = prior.ticks
        self.bits = 0
        self.marks = struct.unpack("<7Q", prior.cpu.mem_read(0x20068, 56))
        assert self.marks[-1] == 0x31535042 and self.ticks > self.marks[5]

        self.moves = []
        self.handoff = []
        self.first = ("bl31:el3_exit", prior.pc, "entry", BASE)
        self.last = ("handoff", "linux:entry")
        assert prior.pc == 0x4000085C
        self.model = {
            "marks": self.marks,
            "entry_sys": dict(self.sys),
            "entry_x": [],
            "geometry": prior.geometry,
            "spl": prior.spl_count,
            "secure": prior.tape.count,
            "tree": prior.tree,
            "packed": sha(prior.packed),
            "io": dict(self.io),
            "power": dict(self.pmic),
            "counter": self.ticks,
            "files": volume.locations,
        }
        for i, reg in enumerate(X):
            value = prior.x(i)
            self.cpu.reg_write(reg, value)
            self.model["entry_x"].append(value)
        self.cpu.reg_write(r.UC_ARM64_REG_NZCV, prior.sys["spsr_el3"] & 0xF0000000)
        for address, length in (
            (0x20000, 0x40000),
            (0x40000000, 0x40000),
            (BASE, 0x80000),
        ):
            data = bytes(prior.cpu.mem_read(address, length))
            self.model[hex(address)] = sha(data)
            self.cpu.mem_write(address, data)

    def observe(self):
        # Only watch the inherited header and marks, leaving ordinary SRAM
        # stack operations in the native aggregate counter.
        self.model["sram_reads"] = []

        def used(cpu, kind, addr, size, value, _):
            data = int.from_bytes(cpu.mem_read(addr, size), "little")
            self.model["sram_reads"].append(
                (self.tape.count, self.pc, addr, size, data)
            )

        self.cpu.hook_add(UC_HOOK_MEM_READ, used, begin=0x20000, end=0x2009F)

    def device(self, addr):
        if MMC <= addr < MMC + 0x204:
            return "card controller"
        if addr == COUNT:
            return "unfinished start count"
        if WATCH <= addr < WATCH + 0x20:
            return "watchdog"
        if addr in (CLOCK, 0x3001500):
            return "processor clock"
        if 0x07081400 <= addr < 0x07081500 or addr == 0x0701019C:
            return "power bus"
        if PORT_I <= addr < PORT_I + 0x24:
            return "panel and power light pins"
        return "hardware register"

    def pins(self, value):
        assert self.bits < 8
        bit = (0x9C >> (7 - self.bits)) & 1
        self.bits += 1
        return (value & ~(1 << 10)) | (bit << 10)

    def read_port(self, addr, size):
        value = super().read_port(addr, size)
        if addr == CLOCK:
            return (value & ~(1 << 28)) | (((value >> 29) & 1) << 28)
        return value

    def tree_at(self, addr):
        size = int.from_bytes(self.cpu.mem_read(addr + 4, 4), "big")
        assert 32 <= size <= 0x100000
        blob = bytes(self.cpu.mem_read(addr, size))
        return blob, sd.NODES(blob)[0]

    def verify(self):
        assert self.destination == self.pc == TARGET
        self.handoff = [self.x(i) for i in range(4)]
        assert self.handoff[1:] == [0, 0, 0] and self.sys["sctlr_el2"] & 0x1005 == 0
        assert (
            bytes(self.cpu.mem_read(TARGET, len(self.volume.image)))
            == self.volume.image
        )
        self.tree, self.nodes = self.tree_at(self.x(0))
        chosen = self.nodes["/chosen"]
        assert chosen["bootargs"] == self.volume.args
        initrd = self.volume.files[ARCHIVE]
        self.archive = int.from_bytes(chosen["linux,initrd-start"], "big")
        end = int.from_bytes(chosen["linux,initrd-end"], "big")
        assert end - self.archive == len(initrd)
        assert self.cpu.mem_read(self.archive, len(initrd)) == initrd
        self.model.update(
            tree_out=sha(self.tree),
            image_out=sha(self.volume.image),
            archive_out=sha(initrd),
            exit_sys=dict(self.sys),
        )
        assert self.io[COUNT] == 0 and self.io[WATCH + 0x18] == 0xB1
        assert self.io[WATCH + 0x10] == 0x14AF
        self.chosen = chosen
        import handoff

        handoff.inspect(self)


class Bird(El2):
    def __init__(self, text, prior, volume):
        super().__init__(text, prior, volume)
        self.dma = None
        self.pieces = []
        self.polls = 0
        self.model.update(
            pieces=self.pieces,
            progress="one descriptor per four interrupt status reads",
            panel=0x9C,
        )
        self.model["source_revision"] = REVISION
        self.model["control_length"] = self.control_length
        assert self.io[MMC + 0xC] == 1 and self.io[MMC + 4] & 0x10000

    def observe(self):
        super().observe()
        self.model["probes"] = []

        def probe(cpu, kind, addr, size, value, _):
            op = "W" if kind == UC_MEM_WRITE else "R"
            if op == "R":
                value = int.from_bytes(cpu.mem_read(addr, size), "little")
            self.model["probes"].append(
                (self.tape.count, self.pc, op, addr, size, value)
            )

        for base in (self.model["tree"], 0x4F000000, 0x8F000000):
            self.cpu.hook_add(
                UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, probe, begin=base, end=base + 3
            )

        def delay(cpu, pc, size, _):
            self.delays[self.tape.count] = us(self.x(1))

        def moved(cpu, pc, size, _):
            self.moves.append((self.tape.count, self.x(0), self.x(1), self.x(2)))

        self.hook(self.text.sym["wait_ns"], delay)
        self.hook(self.text.sym["memmove"], moved)

    def wait_for(self, fn, site):
        return (
            self.text.intervals[int(site, 16)][2]
            if int(site, 16) in self.text.intervals
            else "panel bus or wake guard"
        )

    def mrs(self, name):
        if name == "cntpct_el0":
            pc = self.pc
            if pc in self.text.intervals:
                self.inline.append(
                    (self.tape.count, pc, self.text.intervals[pc][1] * 1000)
                )
            if self.text.owner[pc] == "bird-boot:wait_ns":
                self.step = 4
            elif self.text.owner[pc] in {
                "bird-boot:twi",
                "bird-boot:pmic_read.constprop.0",
                "bird-boot:cpu_voltage",
                "bird-boot:cpu_clock",
            }:
                self.step = 24
            else:
                self.step = 2400
        return super().mrs(name)

    def read_port(self, addr, size):
        if addr == MMC + 0x38 and self.dma:
            self.polls += 1
            if self.polls % 4 == 0:
                self.arrive()
        value = super().read_port(addr, size)
        if addr == PORT_I + 0x10 and self.text.owner[self.pc] == "bird-boot:get":
            assert not (self.io[PORT_I + 4] & (15 << 8))
            return self.pins(value)
        return value

    def write_port(self, addr, size, val):
        if addr in (MMC + 0x38, MMC + 0x88):
            self.io[addr] = self.io.get(addr, 0) & ~val
            return
        if addr == MMC:
            val &= ~7
        super().write_port(addr, size, val)
        if addr == MMC + 0x18:
            if self.io[MMC] & (1 << 31):
                raise ValueError(
                    f"unexpected fallback at visit {self.tape.count}, last reads {self.requests[-3:]}"
                )
            assert val in (0x80002351, 0x80003352) and self.dma is None
            assert (
                self.io[MMC] & 32
                and self.io[MMC + 0x80] == 0x82
                and self.io[MMC + 16] == 512
            )
            ptr = self.io[MMC + 0x84] * 4
            lba = self.io[MMC + 0x1C]
            length = self.io[MMC + 0x14]
            assert length % 512 == 0 and self.io[MMC + 0x38] == 0
            to = int.from_bytes(self.cpu.mem_read(ptr + 8, 4), "little") * 4
            self.requests.append((self.tape.count, to, lba, length // 512))
            self.dma = (ptr, lba, length, 0, to)
            self.polls = 0

    def arrive(self):
        ptr, lba, length, done, start = self.dma
        flags, n, dst, nxt = struct.unpack("<IIII", self.cpu.mem_read(ptr, 16))
        dst *= 4
        n = n or 65536
        last = n + done == length
        assert n == min(65536, length - done) and dst == start + done
        assert flags == 0x80000010 | (0 if done else 8) | (36 if last else 2)
        assert nxt * 4 == (0 if last else ptr + 16)
        self.cpu.mem_write(dst, self.volume.read(lba, n // 512))
        self.cpu.mem_write(ptr, struct.pack("<I", flags & 0x7FFFFFFF))
        self.pieces.append((self.tape.count, ptr, lba, dst, n))
        if last:
            self.dma = None
            self.io[MMC + 0x38] = 4 | (8 if length == 512 else 1 << 14)
        else:
            self.dma = (nxt * 4, lba + n // 512, length, done + n, start)

    def run(self, log=True):
        self.attach(log)
        self.start(BASE, 600_000_000, TARGET)
        self.detach()
        self.verify()
        assert self.handoff[0] == TREE_AT
        assert self.model["exit_daif"] == 0x3C0
        if log:
            reads = self.model["sram_reads"]
            assert len(reads) == self.tape.current.memory[0] == 13
            assert {r[2] for r in reads} == set(range(0x20068, 0x2009C, 4))
            assert [r[2:] for r in self.model["probes"]] == [
                ("R", self.model["tree"], 4, 0xEDFE0DD0),
                ("W", 0x4F000000, 4, 0x42495244),
                ("W", 0x8F000000, 4, 0x424F4F54),
                ("R", 0x4F000000, 4, 0x42495244),
                ("R", 0x8F000000, 4, 0x424F4F54),
            ]
        assert (
            self.bits == 8
            and int.from_bytes(self.chosen["bird,boot-panel"][:8], "big") == 6
        )
        assert self.nodes["/regulator-gpio-lcd-vdd"]["regulator-boot-on"] == b""
        assert "bird,awake-ms" in self.nodes["/spi/panel@0"]
        assert self.dma is None
        assert sum(x[-1] for x in self.pieces) == sum(
            x[-1] * 512 for x in self.requests
        )
        alias, src, n = self.text.copy
        assert self.cpu.mem_read(src, n) == self.cpu.mem_read(alias, n)
        assert self.nodes["/memory"]["reg"] == struct.pack(
            ">QQ", 0x40000000, 0x80000000
        )
        assert self.chosen["bird,boot-loader"] == b"bird-boot 1\0"
        assert self.chosen["bird,boot-safe"] == struct.pack(">II", 0, 1)
        assert self.chosen["bird,boot-file-bytes"] == struct.pack(
            ">5Q",
            *(
                len(self.volume.files[k])
                for k in ("extlinux/extlinux.conf", KERNEL, ARCHIVE, TREE)
            ),
            0,
        )


def execute(package, build, folder, log):
    text, binary, hashes = inputs(build)
    volume = Volume(folder)
    control = (build / "release/bird-boot.dtb").read_bytes()
    if sha((package / "payload.bin").read_bytes()) != PAYLOAD:
        raise ValueError("bird-boot fallback differs from packaged U-Boot")
    prior, inherited = preceding(package, (binary, control))
    board = Bird(text, prior, volume)
    board.run(log)
    return board, {**inherited, **hashes, **volume.hashes}
