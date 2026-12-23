# SPDX-License-Identifier: GPL-2.0-or-later
"""Comparison only. Bracket the outer U-Boot calls, including relocation."""

import struct
from collections import defaultdict

from bird import BASE, MMC, TARGET, El2, Volume, preceding
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from elftools.elf.elffile import ELFFile

SCOPES = (
    "_main",
    "board_init_f",
    "board_init_r",
    "main_loop",
    "do_sysboot",
    "label_boot",
    "do_booti",
    "boot_jump_linux",
)


class Scope:
    """Only identify the dispatcher sites and the privileged instructions."""

    base = BASE
    copy = (0, 0, 0)

    def __init__(self, path):
        self.index = {"proper:_start": 1}
        self.sym = {}
        self.names = {}
        self.ins = {}
        self.sites = {}
        # Add just the top-level decoder boundary for the BOOT_AUDIT
        # comparison. No tracing inside the filesystem, drivers or decoder.
        ranges = [(BASE, BASE + 0x1D8, "_start"), (BASE + 0x37E8, BASE + 0x37EC, "run")]
        md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
        md.skipdata = True
        with path.open("rb") as f:
            elf = ELFFile(f)
            # U-Boot's discarded dynamic symbol table leaves .hash unlinked.
            # Visit only the headers and sections needed for this comparison.
            sections = {
                elf.get_section(i).name: elf.get_section(i)
                for i in range(elf.num_sections())
                if elf._get_section_header(i)["sh_type"]
                in ("SHT_SYMTAB", "SHT_PROGBITS")
            }
            for s in sections[".symtab"].iter_symbols():
                n, a = s.name, s["st_value"]
                if n.startswith("$") or not n or not a:
                    continue
                self.sym[n] = a
                if a not in self.names or s["st_info"]["type"] == "STT_FUNC":
                    self.names[a] = n
                if n in SCOPES:
                    ranges.append((a, a + s["st_size"], n))
            assert len(ranges) == len(SCOPES) + 2
            for name in (".text", ".text_rest"):
                sec = sections[name]
                self.end = sec["sh_addr"] + sec["sh_size"]
                for pc, size, op, args in md.disasm_lite(sec.data(), sec["sh_addr"]):
                    assert size == 4
                    if op in (
                        "msr",
                        "mrs",
                        "dc",
                        "ic",
                        "tlbi",
                        "eret",
                        "wfi",
                        "wfe",
                        "sevl",
                        "smc",
                    ):
                        self.ins[pc] = (op, args)
                    if op not in ("bl", "blr") and pc not in (
                        BASE + 0x27F0,
                        BASE + 0x281C,
                    ):
                        continue
                    for lo, hi, scope in ranges:
                        if lo <= pc < hi:
                            self.sites[pc] = (scope, op, args)
        assert self.sites[BASE + 0x37E8][2] == "#0x4a033da0"
        assert self.sym["ZSTD_decompressContinue"] == BASE + 0x33DA0
        assert self.sym["armv8_switch_to_el2"] == BASE + 0x23D8
        self.owner = {pc: "proper:_start" for pc in self.ins}


class Proper(El2):
    def __init__(self, text, prior, volume):
        super().__init__(text, prior, volume)
        self.cpu.mem_map(0xB0000000, 0x10000000)
        self.offset = 0
        self.fifo = []
        self.dma = None
        self.app = False
        self.polls = 0
        self.commands = []
        self.pieces = []
        self.active = {}
        self.windows = []
        self.waits = []
        self.wait_total = 0
        self.bytes = 0
        self.branch = None

    def configure(self):
        def relocate(cpu, pc, size, _):
            dst = self.x(0)
            assert self.offset == 0 and 0xB0000000 <= dst < 0xC0000000
            self.offset = dst - BASE
            self.filter.alias = dst
            self.filter.copy = BASE
            self.filter.size = self.text.end - BASE

        def hang(cpu, pc, size, _):
            raise ValueError(f"hang from {self.x(30) - self.offset:#x}")

        def branch(cpu, pc, size, _):
            self.branch = (self.tape.count, pc, self.x(4))

        self.hook(self.text.sym["relocate_code"], relocate)
        self.hook(self.text.sym["hang"], hang)
        self.hook(BASE + 0x2400, branch)
        for pc, (op, args) in self.text.ins.items():
            if op == "smc":
                self.hook(pc, self.terminal_smc)

    def terminal_smc(self, cpu, pc, size, _):
        raise ValueError(f"unexpected SMC {self.x(0):#x} from {pc:#x}")

    def snapshot(self):
        return (self.tape.count, *self.tape.current.memory, self.bytes, self.wait_total)

    def linked(self, addr):
        if self.offset and BASE + self.offset <= addr < self.text.end + self.offset:
            return addr - self.offset
        return addr

    def close(self, site, reason):
        if site not in self.active:
            return
        name, pc, dst, start = self.active.pop(site)
        delta = [x - y for x, y in zip(self.snapshot(), start)]
        delta[0] -= int(reason == "return")
        assert min(delta) >= 0
        self.windows.append((start[0], name, pc, dst, reason, *delta))

    def observe(self):
        super().observe()

        def request(cpu, pc, size, _):
            self.waits.append((self.tape.count, self.x(30), self.x(0)))
            self.wait_total += self.x(0)

        def before(cpu, pc, size, info):
            site, (name, op, args) = info
            assert site not in self.active
            if op == "blr":
                dest = self.reg(args)
            else:
                dest = pc + int(args.lstrip("#"), 0) - site
            self.active[site] = (name, pc, dest, self.snapshot())

        def after(cpu, pc, size, site):
            self.close(site, "return")

        self.hook(self.text.sym["udelay"], request)
        for site in self.text.sites:
            self.hook(site + 4, after, site)
        for site, info in self.text.sites.items():
            self.hook(site, before, (site, info))

    def read_port(self, addr, size):
        if len(self.mmio) > 500000:
            raise ValueError(f"too many register reads {addr:#x}")
        if addr == 0x0300B0C4:
            return 0xFFFFFFBF
        if addr == MMC + 0x200:
            return self.fifo.pop()
        if addr == MMC + 0x3C:
            return (min(len(self.fifo), 32) << 17) if self.fifo else 4
        if addr in (MMC + 0x38, MMC + 0x88) and self.dma:
            self.polls += 1
            if self.polls % 4 == 0:
                self.arrive()
        value = super().read_port(addr, size)
        if 0x03001000 <= addr < 0x03001100 and value & 1 << 31:
            value |= 1 << 28
        return value

    def write_port(self, addr, size, val):
        if addr in (MMC + 0x38, MMC + 0x88):
            self.io[addr] = self.io.get(addr, 0) & ~val
            return
        if addr == MMC:
            val &= ~7
        if addr == MMC + 0x80:
            val &= ~1
        super().write_port(addr, size, val)
        if addr == MMC + 0x18:
            self.io[addr] &= 0x7FFFFFFF
            if not val & (1 << 21):
                self.command(val)

    def command(self, cmd):
        idx = cmd & 63
        arg = self.io[MMC + 0x1C]
        n = self.io[MMC + 0x14] if cmd & 512 else 0
        dma = bool(self.io[MMC] & 32)
        self.commands.append((self.tape.count, cmd, arg, n, dma))
        assert not cmd & 1024 and not self.fifo and not self.dma
        assert self.app == (
            idx in (41, 51) or idx == 13 and n > 0 or idx == 6 and not n
        )
        self.app = idx == 55
        response = [0] * 4
        data = None
        self.io[MMC + 0x38] = 4
        if idx in (0, 2, 7, 12, 16) or (idx == 6 and not n):
            pass
        elif idx == 13 and n:
            data = b"\x80" + bytes(63)  # four-bit bus, other SD status fields zero
        elif idx in (3, 8, 55, 41, 13):
            response[0] = {3: 1 << 16, 8: arg, 55: 0x120, 41: 0xC0FF8000, 13: 0x900}[
                idx
            ]
        elif idx == 9:
            blocks = 123473920 // 1024 - 1
            response = [
                0x400E0032,
                0x5B590000 | (blocks >> 16),
                (blocks << 16) & 0xFFFFFFFF,
                0x02400001,
            ]
        elif idx == 51:
            data = bytes([2, 5, 128]) + bytes(5)
        elif idx == 6:
            data = bytearray(64)
            data[13] = 3
            if arg >> 31 and arg & 15 == 1:
                data[16] = 1
        elif idx in (17, 18):
            assert n % 512 == 0 and n > 0 and self.io[MMC + 16] == 512
            ptr = self.io[MMC + 0x84] * 4
            dst = (
                int.from_bytes(self.cpu.mem_read(ptr + 8, 4), "little") * 4
                if dma
                else 0
            )
            self.requests.append((self.tape.count, dst, arg, n // 512))
            self.bytes += n
            if dma:
                self.dma = ptr, arg, n, cmd
                self.polls = 0
            else:
                data = self.volume.read(arg, n // 512)
        else:
            raise ValueError(f"unexpected CMD{idx} {arg:#x}")
        if data is not None:
            assert len(data) == n
            self.fifo = list(reversed(struct.unpack(f"<{n // 4}I", data)))
            self.io[MMC + 0x38] |= 1 << (14 if cmd & 4096 else 3)
        for i, value in enumerate(reversed(response) if cmd & 128 else response):
            self.io[MMC + 0x20 + i * 4] = value

    def arrive(self):
        ptr, lba, remain, cmd = self.dma
        flags, n, dst, nxt = struct.unpack("<IIII", self.cpu.mem_read(ptr, 16))
        dst *= 4
        n = n or 65536
        assert n <= remain and n % 512 == 0 and flags >> 31, (
            hex(ptr),
            hex(flags),
            n,
            remain,
            hex(dst),
            hex(nxt),
        )
        self.pieces.append((self.tape.count, ptr, lba, dst, n))
        self.cpu.mem_write(dst, self.volume.read(lba, n // 512))
        self.cpu.mem_write(ptr, struct.pack("<I", flags & 0x7FFFFFFF))
        if n == remain:
            self.dma = None
            self.io[MMC + 0x38] |= 1 << (14 if cmd & 4096 else 3)
            self.io[MMC + 0x88] = 0x102
        else:
            self.dma = nxt * 4, lba + n // 512, remain - n, cmd

    def run(self, log):
        self.attach("totals" if log else False)
        self.start(BASE, 600_000_000, TARGET)
        for site in list(self.active):
            self.close(site, "Linux entry")
        self.detach()
        assert self.branch == (self.tape.count, BASE + 0x2400 + self.offset, TARGET)
        self.verify()
        assert self.bytes == sum(n * 512 for _, _, _, n in self.requests)
        assert not self.dma and not self.fifo
        assert self.model["exit_daif"] == 0x2C0
        assert self.model["control_tree_after"] == self.model["packed"]
        assert not self.tx
        assert not log or len(self.mmio) == sum(self.tape.current.memory[4:])


def rows(s):
    """Each measured site is a whole call. Parent intervals overlap children."""
    yield [
        "bl31:el3_exit",
        hex(s.first[1]),
        "proper:_start",
        hex(BASE),
        1,
        1,
        "Linux entry",
        *s.snapshot(),
    ]
    groups = defaultdict(list)
    for at, name, pc, dst, result, *counts in sorted(s.windows):
        groups[name, pc, dst, result].append((at, counts))
    for (name, pc, dst, reason), parts in groups.items():
        callee = s.text.names[s.linked(dst)]
        yield [
            "proper:" + name,
            hex(pc),
            "proper:" + callee,
            hex(dst),
            len(parts),
            parts[0][0],
            reason,
            *map(sum, zip(*(x[1] for x in parts))),
        ]


def state(s):
    import handoff
    from stage import cache

    yield from handoff.state(s, False)
    for i, pc, reg, value in [
        (0, BASE, "sctlr_el2", s.model["entry_sys"]["sctlr_el2"]),
        *s.control,
    ]:
        if reg == "sctlr_el2":
            yield [
                "cache",
                "sctlr_el2",
                "proper:_start",
                "hardware:processor",
                hex(pc),
                1,
                "",
                "recorded",
                f"Visit {i}. " + cache(reg, value),
            ]
    for i, ret, n in s.waits:
        yield [
            "delay",
            "fixed request",
            "proper:_start",
            "proper:udelay",
            hex(ret - 4),
            1,
            n,
            "recorded",
            f"Visit {i}. Requested {n} us.",
        ]
    yield [
        "handoff",
        "executed copy",
        "proper:_main",
        "proper:board_init_r",
        hex(BASE + s.offset),
        1,
        "",
        "recorded",
        f"U-Boot relocates to {BASE + s.offset:#x}. Subtract {s.offset:#x} from relocated code addresses for the ELF.",
    ]
    yield [
        "handoff",
        "card reader",
        "proper:_start",
        "linux:entry",
        hex(MMC),
        len(s.requests),
        "",
        "recorded",
        f"{len(s.commands)} card commands, {s.bytes} sector bytes, {len(s.pieces)} DMA descriptors. Card identification repeated.",
    ]


def summary(s, hashes, raw, table):
    from bird import TARGET
    from query import NAMES

    entry = "proper:_start"
    z = next(r for r in table if r[2] == "proper:ZSTD_decompressContinue")
    r = table[0]
    out = [
        "# proper:_start · packaged U-Boot comparison · 3b970cbb",
        "",
        "- bl31:el3_exit → proper:_start · Unmodified payload at 0x4a000000. Cold 2 GiB model, build 15 files, zero unfinished count. This is the packaged alternative to [bird-boot](../../"
        + NAMES["bird-boot"]
        + "/SUMMARY.md).",
        f"- {entry} → linux:entry · {s.tape.count:,} visits up to the branch at {s.branch[1]:#x} to {TARGET:#x}. No Linux instructions. {len(table) - 1} top-level site totals in [totals.tsv](totals.tsv).",
        f"- {entry} · SRAM loads / stores {r[8]:,} / {r[9]:,}, DRAM {r[10]:,} / {r[11]:,}, registers {r[12]:,} / {r[13]:,}, {r[14]:,} sector bytes across {len(s.requests)} reads and {r[15]:,} us requested through proper:udelay.",
        "- proper:_main · Both caches and address translation start off. Enabled, disabled before relocation, enabled again and disabled at Linux entry. All transitions in [state.tsv](state.tsv).",
        "- proper:relocate_code · Copies its own program to "
        + hex(BASE + s.offset)
        + ". The addresses in totals.tsv are observed addresses. Subtract "
        + hex(s.offset)
        + " for relocated sites in the ELF.",
        "- proper:board_init_f → proper:board_init_r · The rows cover calls directly from the named dispatchers. Each includes its descendants. A parent can contain many other rows. Never sum across levels.",
        "",
        "## proper:main_loop · main work in execution order",
        "",
    ]
    for scope, site, callee, target, count, at, outcome, ins, *metrics in table[1:]:
        if ins >= 400000 or callee in (
            "proper:relocate_code",
            "proper:armv8_switch_to_el2",
        ):
            out.append(
                f"- {scope} → {callee} at {site} · {count:,} {'call' if count == 1 else 'calls'}, {ins:,} instructions, {metrics[6]:,} card bytes, {metrics[7]:,} us requested. {'Returned' if outcome == 'return' else outcome}."
            )
    out.extend(
        [
            "",
            "## proper:_start · what survives",
            "",
            "- proper:_start → bl31:entry · Resident 256 KiB unchanged, no secure call. The AXP717 on bus address 0x34 remains in the Linux tree. Processor rail code ends at 60.",
            f"- proper:boot_jump_linux → linux:entry · x0 = {s.handoff[0]:#x}, x1 through x3 zero, DAIF = {s.model['exit_daif']:#x}. Unfinished count cleared. Watchdog armed, register 0x030090b8 = 0xb1.",
            f"- proper:label_boot → linux:entry · Decoded Image verified at {TARGET:#x}, initramfs at {s.archive:#x}. Its reservation and chosen range match. The original crash-log and secure memory reservations remain.",
            "- proper:boot_jump_linux → linux:entry · proper:_start clears the asynchronous error mask at 0x4a000188. The six synthetic SPL marks at 0x20068 remain ordered before the first EL2 sample and reach /chosen/bird,spl-ticks.",
            "- proper:do_booti → linux:entry · See state.tsv for every changed device tree property, card registers, panel pins and final controls. Counters are synthetic. Physical cache behavior, real delays and Linux consumption are unknown.",
            "",
            "## proper:_start · audit and verification",
            "",
            f"- proper:run → proper:ZSTD_decompressContinue · {z[4]} requests, {z[7]:,} instructions versus about 231 million for unpacking in [BOOT_AUDIT](../../../BOOT_AUDIT.md). The decoder boundary here excludes its caller. The audit used broader, rounded buckets.",
            f"- {entry} · {s.tape.count - z[7]:,} remaining visits include all card handling versus about 54 million waiting and 42 million other in the 328 million audit. The earlier audit used a different model and QEMU. This model releases one descriptor per four status reads and answers identification immediately. A loop count is model-dependent. The old trace cannot establish an exact split here.",
            f"- {entry} · SHA-256 of uncompressed raw JSON outside Git · `{raw}`. Two identical runs and an independent count-only pass. Rebuild with `python3 tools/loader-web/build.py PACKAGE --stage proper --boot-folder BOOT`.",
        ]
    )
    out.extend(
        f"- {entry} · {name} SHA-256 · `{digest}`."
        for name, digest in sorted(hashes.items())
    )
    return "\n".join(out) + "\n"


def execute(package, folder, log):
    prior, hashes = preceding(package)
    volume = Volume(folder)
    board = Proper(Scope(package / "u-boot.elf"), prior, volume)
    board.run(log)
    return board, {**hashes, **volume.hashes}


def generate(s, hashes):
    import json

    from build import table
    from query import METRICS
    from replay import sha

    raw = {
        k: getattr(s, k)
        for k in (
            "first",
            "handoff",
            "windows",
            "waits",
            "control",
            "mmio",
            "model",
            "chip",
            "requests",
            "pieces",
            "commands",
            "branch",
            "offset",
        )
    }
    raw.update(inputs=hashes, totals=s.snapshot())
    data = (json.dumps(raw, sort_keys=True, separators=(",", ":")) + "\n").encode()
    calls = list(rows(s))
    files = {
        "totals.tsv": table(
            "caller site callee target count first_visit outcome instructions "
            + " ".join(METRICS),
            calls,
        ),
        "state.tsv": table(
            "type item writer reader site count wait_us evidence detail",
            sorted(state(s)),
        ),
        "SUMMARY.md": summary(s, hashes, sha(data), calls).encode(),
    }
    assert files["SUMMARY.md"].count(b"\n") <= 200
    files["SHA256SUMS"] = "".join(
        f"{sha(v)}  {k}\n" for k, v in sorted(files.items())
    ).encode()
    return files, data, s.tape.count


def build(package, folder):
    import gzip

    from build import WORK
    from check import check_proper
    from query import PROPER
    from replay import sha

    print("proper · repeating top-level totals and state", flush=True)
    files, data, count = generate(*execute(package, folder, True))
    if generate(*execute(package, folder, True)) != (files, data, count):
        raise ValueError("U-Boot comparison changed between runs")
    independent, _ = execute(package, folder, False)
    if independent.tape.count != count:
        raise ValueError("independent U-Boot count differs")
    PROPER.mkdir(parents=True, exist_ok=True)
    for name, value in files.items():
        (PROPER / name).write_bytes(value)
    check_proper()
    (WORK / "3b970cbb-proper.json.gz").write_bytes(
        gzip.compress(data, compresslevel=3, mtime=0)
    )
    print(
        f"PASS identical U-Boot comparison, independent count {count}, raw SHA-256 {sha(data)}",
        flush=True,
    )
