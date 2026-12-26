# SPDX-License-Identifier: GPL-2.0-or-later
"""H616 MMC0 descriptor and completion model for linked SPL replay."""
import struct

BGR = 0x0300184c
AHB, ENABLE, RESET = 1 << 31, 1 << 5, 1 << 2
OWN, ERROR, CHAIN, FIRST, LAST, NO_IRQ = 1 << 31, 1 << 30, 16, 8, 4, 2
CMD, AUTO, RX = 4, 1 << 14, 2
BL31, PROPER = 0x40000000, 0x4a000000
STALL = {"stuck", "no-cmd", "no-auto", "no-rx", "no-owner"}
SETUP = {"host-reset", "engine-reset"}
SHUTDOWN = {"stop-reset", "bus-reset", "permanent"}
CLEAN = {"early-rx", "early-auto", "early-owners", "pause"}
NO_RETRY = {"cid", "capacity", "lost-card"}
DELAYED_PIO = {"pio-slow": 1_400_000, "pio-budget": 1_650_000}
BAD_PIO = {"pio-empty", "pio-zero", "pio-overflow", *DELAYED_PIO}
IDST_ERRORS = {"bus": 4, "unavailable": 16, "card": 32, "abnormal": 512}
RINT_ERRORS = {f"rint-{bit}": 1 << bit for bit in (1, 6, 8, 9, 10, 11, 12, 13, 15)}
RINT_ERRORS["crc"] = 1 << 7


MARK = struct.pack("<I", 0xdeadb12d)    # card-landed, in each piece's last word before the transfer


def chain(read, base, dlba, dest, length):
    """Decode word addresses. Check each buffer and link *before* writing RAM."""
    assert base == dlba << 2 and base % 64 == 0
    assert dest % 64 == 0 and 4096 <= length <= 12 * 32768 and length % 512 == 0
    assert ((dest == BL31 and length <= 0x40000) or
            PROPER <= dest < dest + length <= PROPER + 0x80000)
    offset, desc = 0, base
    entries = []
    while offset < length:
        assert desc == base + len(entries) * 16 and len(entries) < 12
        flags, size, addr, link = struct.unpack("<4I", read(desc, 16))
        last = offset + size == length
        assert size == min(32768, length - offset)
        assert addr << 2 == dest + offset
        assert flags == OWN | CHAIN | (FIRST if not offset else 0) | (LAST if last else NO_IRQ)
        assert link << 2 == (0 if last else desc + 16)
        entries.append((desc, addr << 2, size))
        desc = link << 2
        offset += size
    return entries


class Engine:
    """Feed the actual IDMA table one descriptor at a time."""

    def __init__(self, boot):
        import unicorn

        self.b, self.h = boot, boot.host
        self.base = boot.sym["bird_des"]
        assert 0x4ff80000 == boot.sym["__bss_start"] <= self.base
        assert self.base + 12 * 16 <= boot.sym["__bss_end"] <= 0x4ff81000
        self.landed = boot.landed
        # card-idma leaves anything below 4 KiB to the CPU, such as bird-boot's tree.
        self.bulk = {part for part, (_, blocks) in enumerate(boot.expected, 1) if (part >= 3 or boot.fixed) and blocks >= 8}
        self.target, self.mode = boot.fault or ((boot.fail, "crc") if boot.fail in self.bulk else (0, ""))
        self.current = ""
        self.active = self.stopping = self.unstoppable = self.may_write = False
        self.hard_resets = self.aborts = self.retry = self.bytes = 0
        self.tables = []
        self.part = 0
        self.started = None
        self.stopped = None
        self.address = None
        boot.uc.hook_add(unicorn.UC_HOOK_MEM_WRITE, self.desc_write,
                         begin=self.base, end=self.base + 12 * 16 - 1)
        for start, size in ((BL31, 0x40000), (PROPER, 0x80000)):
            boot.uc.hook_add(unicorn.UC_HOOK_MEM_READ | unicorn.UC_HOOK_MEM_WRITE, self.cpu,
                             begin=start, end=start + size - 1)

    def desc_write(self, uc, access, address, size, value, data):
        assert not self.may_write, "CPU changed a live descriptor"

    def cpu(self, uc, access, address, size, value, data):
        if self.may_write:
            assert address + size <= self.b.destination or address >= self.b.destination + len(self.buf)

    def changed(self, field):
        return (self.mode == field and self.b.first_inits is not None and
                self.b.inits == self.b.first_inits + 1)

    def cid(self):
        return [0x11223344, 0x55667788, 0xabcdef01, 0x12345678 ^ int(self.changed("cid"))]

    def bus_reset(self, value):
        if self.current not in ("bus-reset", "permanent") or not self.stopping:
            return
        # Preserve the clock gate and every other controller.
        assert (self.b.regs[BGR] ^ value) == (1 << 16)
        if not value & (1 << 16):
            self.hard_resets += 1
        else:
            assert self.hard_resets == 1
            self.unstoppable = self.current == "permanent"
            if not self.unstoppable:
                self.h[0] = self.h[0x80] = 0
                self.stopping = False
                self.may_write = False

    def write(self, r, value):
        b, h = self.b, self.h
        if r == 0:
            if value & 1:  # full controller reset clears sticky DMA reset
                if self.retry and self.mode in BAD_PIO:
                    self.b.fifo.clear()
                if self.stopping and self.current in ("bus-reset", "permanent"):
                    h[0] = RESET
                    return True
                self.stopping = False
                h[0x80] = h[0x88] = h[0x8c] = 0
                self.may_write = False
            elif value & ENABLE and not h[0] & ENABLE:
                assert not self.active and not value & AHB and not self.retry
                self.part = len(b.transfers)
                assert self.part in self.bulk
                self.current = self.mode if self.target == self.part else ""
                self.started, self.stopped = b.now, None
                self.stopping = False
                self.address = None
            elif value & RESET:
                if ((not self.stopping and self.current == "host-reset") or
                        (self.stopping and self.current in SHUTDOWN)):
                    h[0] = value & ~3
                    return True
                if not h[0x80]:
                    self.may_write = False
            return False
        if r == 0x80:
            if value == 1:
                assert h[0] & ENABLE and not h[0] & (RESET | AHB)
                h[r] = int(self.current == "engine-reset")
                # Stale RX and error status from the preceding transaction.
                h[0x88] = 0x337
            elif value == 0x82:
                assert not h[r] and self.address == self.base and not h[0x88]
                assert h[0x8c] == RX and not self.active
                h[r] = value
            else:
                assert value == 0 and h[0x8c] == 0
                self.stop()
                if self.current != "sticky-enable":
                    h[r] = 0
        elif r == 0x84:
            assert not h[0x80] and h[0] & ENABLE
            self.address = value << 2
            h[r] = value
        elif r == 0x88:
            h[r] &= ~value
        else:
            return False
        return True

    def issue(self, cmd, buf):
        b, h = self.b, self.h
        assert not self.active and not self.stopping and h[0x80] == 0x82
        assert h[0] & ENABLE and not h[0] & (AHB | RESET)
        assert cmd == 0x80003352 and h[0x10] == 512 and h[0x14] == len(buf)
        self.active = self.may_write = True
        self.buf = buf
        self.closed = self.offset = 0
        self.finished = False
        again = bool(b.part) and self.part > b.part     # second-copy: one image was read twice
        dest = (BL31, PROPER, (b.dtb + 63) & ~63)[self.part - again - (1 if b.fixed else 3)]
        assert b.destination == dest and dest % 64 == 0
        end = dest + len(buf)
        if dest == BL31:
            assert end <= BL31 + 0x40000
        else:
            assert PROPER <= dest < end <= PROPER + 0x80000
            # Proper's last sector may cover the top of its own padding.
            # The next transfer must leave the code and zero header intact.
            if self.part == 5:
                assert dest >= b.dtb + 8
                assert not any(b.uc.mem_read(b.dtb, 8))
        self.desc = chain(b.uc.mem_read, self.base, h[0x84], dest, len(buf))
        self.tables.append((self.part, len(self.desc), dest, end))
        # Avoid accidental reliance on zero-filled or already correct data.
        ends = [addr + size - 4 for _, addr, size in self.desc]
        words = [bytes(b.uc.mem_read(at, 4)) for at in ends]
        assert (words == [MARK] * len(ends)) == self.landed
        b.uc.mem_write(dest, bytes([0xa5]) * len(buf))
        for at, word in zip(ends, words):
            b.uc.mem_write(at, word)
        h[0x20] = 0
        h[0x38] = 0 if self.current == "no-cmd" else CMD
        if self.current == "early-auto":
            h[0x38] |= AUTO
        if self.current == "early-rx":
            h[0x88] = RX

    def progress(self):
        if not self.active or self.finished:
            return
        mode, h, uc = self.current, self.h, self.b.uc
        if mode == "pause" and self.b.now - self.started < 246000:
            return
        if self.closed:
            if mode in ("stuck", "abort-timeout"):
                return
            if mode in RINT_ERRORS or mode in NO_RETRY or mode in BAD_PIO:
                h[0x38] |= RINT_ERRORS.get(mode, 0x80)
                return
            if mode in IDST_ERRORS:
                h[0x88] |= IDST_ERRORS[mode]
                return
        if self.closed < len(self.desc):
            desc, dest, size = self.desc[self.closed]
            flags, = struct.unpack("<I", uc.mem_read(desc, 4))
            assert flags & OWN
            if mode != f"vanished-{self.closed}":    # reported as done, never in RAM
                uc.mem_write(dest, self.buf[self.offset:self.offset + size])
                self.bytes += size
            self.offset += size
            self.closed += 1
            if mode != "no-owner" or self.closed != 1:
                flags &= ~OWN
            if mode == "descriptor":
                flags |= ERROR
            uc.mem_write(desc, struct.pack("<I", flags))
            # An image of one piece, as the locked part is: the error comes after it, not instead of it.
            fails = mode in ("stuck", "abort-timeout") or any(mode in kind for kind in (RINT_ERRORS, IDST_ERRORS, NO_RETRY, BAD_PIO))
            if self.closed < len(self.desc) or mode == "early-owners" or fails:
                return
        if mode != "no-auto":
            h[0x38] |= AUTO
        if mode != "no-rx":
            h[0x88] |= RX
        if mode == "r1":
            h[0x20] |= 1 << 19
        self.finished = True

    def stop(self):
        mode, h = self.current, self.h
        self.stopped = self.b.now
        assert self.started is not None and self.stopped - self.started <= 1_525_000
        if not mode or mode in CLEAN or mode.startswith("vanished-"):
            assert self.active and self.finished and self.offset == len(self.buf)
        elif mode in SETUP:
            assert not self.active and 9000 <= self.stopped - self.started <= 11000
        elif mode in STALL or mode == "abort-timeout":
            assert self.stopped - self.started >= 1499000
        if mode == "late-idst":
            h[0x88] |= 4
        if mode == "late-rint":
            h[0x38] |= 128
        self.stopping = True
        self.active = False

    def abort(self, cmd):
        assert cmd == 0x8000414c and self.h[0x1c] == 0
        assert self.stopping and not self.active
        assert self.h[0x80] == (0x82 if self.current == "sticky-enable" else 0)
        self.aborts += 1
        if self.current == "abort-timeout":
            self.h[0x38] = 0

    def status(self, remaining):
        if self.current == "abort-timeout" and self.aborts and self.stopping:
            return 1 << 9  # stuck DAT0 after the manual stop
        if self.retry:
            if self.b.now - self.pio_start < DELAYED_PIO.get(self.mode, 0):
                return 4  # one empty FIFO interval per command
            if self.mode == "pio-empty":
                return 4
            if self.mode == "pio-zero":
                return 0
            if self.mode == "pio-overflow" and remaining <= 32:
                return (remaining + 1) << 17
        return None

    def pio(self):
        assert not self.may_write and self.h[0] & AHB and not self.h[0] & (ENABLE | RESET)
        assert not self.h[0x80] and not self.h[0x8c]
        self.pio_start = self.b.now
        if self.target == len(self.b.transfers):
            self.retry += 1
            assert self.b.inits == self.b.first_inits + 1 and not self.stopping
            assert self.b.now - self.started <= 2_300_000

    def check(self):
        b = self.b
        n = self.target
        failed = bool(n) and self.mode not in CLEAN
        assert not self.active and self.aborts == int(failed and self.mode not in SETUP)
        assert self.hard_resets == int(self.mode in ("bus-reset", "permanent"))
        if self.unstoppable:
            assert self.mode == "permanent" and not self.retry and self.may_write
            return
        assert not self.may_write
        assert not self.h[0x80] and not self.h[0] & (RESET | ENABLE) and not self.h[0x8c]
        assert b.inits == b.first_inits + failed
        expected = []
        # second-copy: a lost card never sees the read of the other copy.
        for part in range(1, len(b.transfers) + 1 - (b.lost and b.second)):
            engine = part in self.bulk and (not failed or part <= n)
            if not (part == n and self.mode in SETUP):
                expected.append((part, engine))
            if part == n and failed and self.mode not in NO_RETRY:
                expected.append((part, False))
        assert b.attempts == expected, (self.mode, b.attempts, expected)
        assert self.retry == int(failed and self.mode not in NO_RETRY)


def faults(Boot, pkg, sd, tables, landed):
    """Every payload in every card mode, plus individual fault bits and orderings."""
    parts = tuple(part for part, *_ in tables)
    last = max(tables, key=lambda table: table[1])[0]       # the one in the most pieces
    cases = [(mode, part, caps) for mode in ("crc", "bus", "stuck", "no-owner")
             for part in parts for caps in sd.MODES]
    special = (CLEAN | SETUP | SHUTDOWN | STALL | NO_RETRY | BAD_PIO | set(IDST_ERRORS) |
               {"descriptor", "r1", "abort-timeout", "late-idst", "late-rint", "sticky-enable"})
    cases += [(mode, last, sd.BOTH) for mode in RINT_ERRORS if mode != "crc"]
    cases += [(mode, part, sd.BOTH) for mode in sorted(special - {"bus", "stuck", "no-owner", *DELAYED_PIO})
              for part in parts]
    if landed:
        cases += [(f"vanished-{piece}", part, sd.BOTH) for part, pieces, *_ in tables for piece in range(pieces)]
    for i, (mode, part, caps) in enumerate(cases):
        try:
            boot = Boot(pkg, caps, fail=part if mode in NO_RETRY or mode in BAD_PIO else 0, low=bool(i % 2),
                        fault=(part, mode))
            boot.check()
        except Exception as e:
            raise AssertionError(f"IDMA {mode=}, {part=}, {caps=}") from e
    # Start recovery at BL31. Each individual FIFO delay fits inside the
    # two-second command limit. Only a shared deadline can expire on the DTB.
    for mode, fail in (("pio-slow", 0), ("pio-budget", 5)):
        if fail and len(tables) < 3:
            continue    # the shared deadline needs a third slow read, and a tree of one sector is none
        boot = Boot(pkg, sd.BOTH, fail=fail, fault=(parts[0], mode))
        boot.check()
        start, = struct.unpack("<Q", boot.uc.mem_read(pkg.sym["bird_failed"], 8))
        elapsed = boot.now // 1000 - start
        if fail:
            assert 5000 <= elapsed <= 5001 and boot.now - boot.dma.pio_start < DELAYED_PIO[mode]
        else:
            slow = len(boot.transfers) - parts[0] + 1
            assert 1400 * slow <= elapsed < 5000
    print(f"PASS {len(cases) + len(tables) - 1} IDMA replays. Descriptor bounds, completion order, "
          "errors, timeouts, reset escalation, card identity and a single bounded CPU recovery."
          + (f" A piece that never reached RAM is noticed in all {sum(n for _, n, *_ in tables)} places." if landed else ""))
