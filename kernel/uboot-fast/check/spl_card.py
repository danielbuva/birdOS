# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the packaged SPL from _main to hang or BL31, with register-level SDHC.

Unlike the QEMU control, this exercises the real legacy Sunxi MMC driver,
including the clock, FIFO, command completion and error cleanup. All limits,
clock divisors and memory windows here are specific to the H700 build.
"""
from collections import defaultdict
import hashlib
from importlib import import_module
import struct

import unicorn
from unicorn import arm64_const as reg

from spl_image import BASE, Package
import bl31
import bl31_program
import bl31_restart
import spl_cache
import spl_idma
import spl_marks
import spl_opening
import spl_session
import spl_waits

dram = import_module("spl-dram")
sd = import_module("spl-read")
MMC, CLOCK = 0x04020000, 0x03001830
OTHER = 496     # sectors from one copy of the loader to the other
ATF, PROPER = 0x40000000, 0x4a000000


class Boot(dram.TwsiBoard):
    def __init__(self, pkg, caps, fail=0, low=False, busy=0, fel=False, fault=None, setup_case="",
                 session=None, copy=None, upper=False, wrong=0):
        self.pkg, self.fel = pkg, fel
        self.sym_atf, self.session_case = ATF, session
        self.session = None
        self.images, blocks = sd.layout(pkg.fit)
        self.fit = pkg.fit + bytes(-len(pkg.fit) % 512)
        self.dtb = PROPER + len(self.images["uboot"][0])
        first = self.base = pkg.sector   # 96, right behind a 40,960-byte SPL
        self.expected = [(first, 1), (first, blocks)]
        self.direct = sd.DIRECT
        self.fixed = "bird_places" in pkg.sym
        if self.fixed:
            # fixed-places: no image format, and the program brings its tree.
            self.expected, self.direct = [], sd.DIRECT[:2]
            tree = self.images["fdt-1"][0]
            assert self.images["uboot"][0].endswith(tree)
            self.dtb -= len(tree)
        for name, _ in self.direct:
            data, sector = self.images[name]
            if sector is None:
                if hashlib.sha256(pkg.spl + pkg.fit).hexdigest() != sd.LOADER:
                    raise ValueError("embedded replay needs the accepted loader")
                break
            self.expected.append((first + sector, (len(data) + 511) // 512))
        self.caps, self.fail, self.busy, self.fault = caps, fail, busy, fault
        # second-copy: what lies 496 sectors on. None: nothing. Or a function on this file's bytes, or "unreadable".
        self.second, self.copy = getattr(pkg, "second", False), copy
        self.asked = 0      # reads of the other copy
        # The ROM took the copy at sector 512: all lies 496 sectors on, and the other copy 496 back.
        self.upper, self.other = upper, -OTHER if upper else OTHER
        if upper:
            self.base += OTHER
            self.expected = [(lba + OTHER, n) for lba, n in self.expected]
        self.lost = False
        # An image that arrives with a wrong bit and no error. Seen only after a start that did not end.
        self.wrong = wrong
        seen = wrong and session and session != "as-the-rom-leaves-it"
        self.part = fail or (wrong if seen else 0)
        if self.second and self.part:
            lba, n = self.expected[self.part - 1]
            self.expected.insert(self.part, (lba + self.other, n))
        self.setup_case = setup_case
        self.landed = getattr(pkg, "landed", False)
        self.app = False
        self.polls = 0
        self.inits = 0
        self.first_inits = None
        self.fifo = []
        self.host = defaultdict(int)
        self.transfers = []
        self.attempts = []
        self.refusals = []
        super().__init__(pkg, low=low)
        if self.result == "blinks":
            return
        assert self.result == "done" and self.pmic[0x85] == (70 if low else 60)
        self.load()

    def instrument(self):
        if self.upper:
            self.uc.mem_write(spl_session.MEDIA, bytes([0x10]))
        self.cache = spl_cache.Trace(self)
        self.dma = spl_idma.Engine(self) if "bird_des" in self.sym else None
        if self.session_case:
            self.session = spl_session.Session(self, self.session_case)
            self.session.words()
        self.setup = (spl_waits.Setup(self, self.setup_case)
                      if "bird_full_waits" in self.sym and not self.session else None)
        self.marks = spl_marks.Marks(self) if "bird_spl_record" in self.sym else None
        if self.fel:
            # The ROM helper replaces eGON.BT0 so sunxi_get_boot_device()
            # selects BOOT_DEVICE_BOARD. Stop before entering the ROM.
            self.uc.mem_write(0x20004, b"FEL     ")

    def load(self):
        # Retain all CPU and peripheral state. Replace the training model
        # only after board_init_f returns. Map just the firmware windows,
        # header, relocated stack, simple allocator and SPL's BSS.
        uc = self.uc
        uc.hook_del(self.count_hook)
        self.cache.events.append(f"{self.end_address:#x} board_init_f returned")
        if self.setup_case == "inherited":
            # Synthetic residual state. The actual ROM handoff is unknown.
            self.regs[CLOCK], self.regs[spl_idma.BGR] = 0x8100000b, 0x10001
            self.host.update({0xc: 1, 0x10: 512, 0x1c: 95, 0x20: 0xabcdef01})
        uc.mem_unmap(ATF, 1 << 32)
        uc.mem_map(ATF, 0x40000)
        uc.mem_map(PROPER - 0x1000, 0x81000)
        uc.mem_map(0x4fd00000, 0x100000)
        bss = self.sym["__bss_start"]
        uc.mem_map(bss, 0x1000)
        # A warm reset must not inherit full waits, PIO recovery or a
        # descriptor from a previous boot. Observe crt0's actual clear.
        self.bss_cleared = False
        uc.mem_write(bss, b"\xa5" * 0x1000)
        ready = self.sym["board_init_r"]
        uc.hook_add(unicorn.UC_HOOK_CODE, self.cleared, begin=ready, end=ready)
        uc.mem_write(self.dtb, self.images["fdt-1"][0][:8])  # stale header
        entry = self.sym["mmc_bread" if self.fixed else "h_spl_load_read"]
        uc.hook_add(unicorn.UC_HOOK_CODE, self.request, begin=entry, end=entry)
        self.calls[self.sym["get_timer"]] = self.timer
        halt = self.sym["return_to_fel" if self.fel else "hang"]
        uc.hook_add(unicorn.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(), begin=halt, end=halt)
        uc.emu_start(self.end_address, ATF, count=6_000_000)
        self.pc = uc.reg_read(reg.UC_ARM64_REG_PC)
        assert self.bss_cleared
        if self.dma and self.dma.unstoppable:
            assert self.pc == self.sym["hang"] and self.dma.hard_resets == 1
            assert not any(self.uc.mem_read(spl_marks.RECORD + 48, 8))
            return
        self.cache.finish(self.fel)
        if self.marks:
            self.marks.check()
        self.cache.events.append(f"{self.pc:#x} stop")

    def cleared(self, uc, pc, size, data):
        base = self.sym["__bss_start"]
        n = self.sym["__bss_end"] - base
        assert 0 < n <= 4096
        assert uc.mem_read(base, 4096) == bytes(n) + b"\xa5" * (4096 - n)
        self.bss_cleared = True

    def request(self, uc, pc, size, data):
        # One call into the block layer may issue two hardware commands.
        if not self.transfers:
            self.first_inits = self.inits
        lba, count = self.expected[len(self.transfers)]
        unit = 1 if self.fixed else 512
        assert (self.x(1), self.x(2)) == (lba * unit, count * unit)
        self.transfers.append((lba, count))
        self.destination = self.x(3)

    def timer(self):
        # Deterministic progress for polling and timeout tests only.
        self.now += 100
        self.leave(self.now // 1000 - self.x(0))

    def udelay(self):
        if self.setup:
            self.setup.delay(self.x(0))
        super().udelay()

    def read(self, uc, offset, size, data):
        r = offset + 0x01000000 - MMC
        if not 0 <= r < 0x1000:
            return super().read(uc, offset, size, data)
        assert size == 4
        self.cache.mmc()
        if r == 0 and self.setup and self.setup.resetting():
            return self.host[0] | 7
        if self.dma and r == 0x38:
            self.dma.progress()
        if r == 0x3c:  # FIFO level in 32-bit words, or empty
            if self.dma:
                status = self.dma.status(len(self.fifo))
                if status is not None:
                    return status
            return min(32, len(self.fifo)) << 17 if self.fifo else 4
        if r == 0x200:
            assert self.host[0] & (1 << 31) and self.fifo
            return self.fifo.pop()
        return self.host[r]

    def write(self, uc, offset, size, value, data):
        r = offset + 0x01000000 - MMC
        if self.dma and offset + 0x01000000 == spl_idma.BGR:
            self.dma.bus_reset(value)
        if self.session and self.session.blinks(uc, offset + 0x01000000):
            return
        if not 0 <= r < 0x1000:
            return super().write(uc, offset, size, value, data)
        assert size == 4
        self.cache.mmc()
        if self.session and r == 0x18 and value & (1 << 21) and self.session.clock():
            self.host[r] = value  # never retires
            return
        if self.setup and self.setup.write(r, value):
            return
        if self.dma and self.dma.write(r, value):
            return
        if r == 0:
            if value & 2:
                assert not self.fifo, "reset with unconsumed FIFO"
            self.host[0] = value & ~7  # reset bits self-clear
        elif r == 0x38:
            self.host[r] &= ~value     # RINT is write-one-to-clear
        elif r == 0x18:
            assert value >> 31
            self.host[r] = value & 0x7fffffff
            if not value & (1 << 21):  # clock-only command
                self.command(value)
        else:
            self.host[r] = value

    @property
    def settings(self):
        return (1, 4, 8)[self.host[0xc]], self.regs[CLOCK]

    def command(self, cmd):
        index = cmd & 63
        arg = self.host[0x1c]
        size = self.host[0x14] if cmd & (1 << 9) else 0
        assert not cmd & (1 << 10), "card write"
        if index == 0:
            self.app = False
        assert self.app == (index in (41, 51) or (index == 6 and not size))
        self.app = index == 55
        assert not self.fifo and not self.host[0x38]
        self.host[0x38] = 4  # command done
        response = [0] * 4
        buf = None
        if index == 0:
            self.inits += 1
            self.lost = bool(self.dma and self.dma.changed("lost-card"))
        if self.lost:
            self.host[0x38] = 0  # from the second identification on no response to anything
        if self.setup and self.setup.intercept(index) or self.lost:
            return
        if self.session and self.session.command(index, cmd):
            return
        if index == 2 and self.dma:
            response = self.dma.cid()
        elif index == 12 and self.dma:
            self.dma.abort(cmd)
        elif index in (0, 2, 7):
            pass
        elif index == 3:
            response[0] = 1 << 16
        elif index == 8:
            response[0] = arg
        elif index == 55:
            response[0] = 0x120
        elif index == 41:
            assert self.settings == (1, 0x8000020e)  # 24 MHz / 4 / 15
            ready = self.setup.ready() if self.setup else self.polls >= self.busy
            response[0] = 0xff8000 | (0xc0000000 if ready else 0)
            self.polls += 1
        elif index == 9:
            # Same synthetic SDHC as the callback control in spl-read.c.
            blocks = 123473920 // 1024 - 1
            response = [0x400e0032, 0x5b590000 | (blocks >> 16), (blocks << 16) & 0xffffffff, 0x02400001]
            if self.dma and self.dma.changed("capacity"):
                response[2] ^= 1 << 16
        elif index == 51:
            buf = bytes([2, 5 if self.caps & sd.WIDE else 1, 0x80]) + bytes(5)
        elif index == 6 and not size:
            assert arg == 0 or (arg == 2 and self.caps & sd.WIDE)
            if arg and self.caps & sd.REFUSE_WIDTH:
                self.refusals.append(sd.W4)
                self.host[0x38] = 0x40  # response CRC error
        elif index == 6:
            buf = bytearray(64)
            buf[13] = 1 | (self.caps & sd.HIGH_SPEED)
            if arg >> 31 and arg & 15 == 1:
                if self.caps & sd.REFUSE_SPEED:
                    self.refusals.append(("refused_speed_at_width", self.settings[0]))
                elif self.caps & sd.HIGH_SPEED:
                    buf[16] = 1
        elif index == 16:
            assert arg == 512
        elif index in (17, 18):
            assert self.host[0x10] == 512 and size and size % 512 == 0
            assert (index == 18) == (size > 512) == bool(cmd & (1 << 12))  # auto-stop
            width, mhz, _ = sd.MODES[self.caps]
            assert self.settings == (width, 0x8100000b if mhz == 50 else 0x8100010b)
            assert (arg, size // 512) == self.transfers[-1]
            using_dma = bool(self.host[0] & 32)
            self.attempts.append((len(self.transfers), using_dma))
            self.cache.events.append(f"LBA {arg}+{size // 512}")
            start = (arg - self.base) * 512
            buf = self.fit[start:start + size]
            if self.second and self.part and len(self.transfers) == self.part + 1:
                self.asked += 1
                buf = self.fit[start - self.other * 512:][:size] if self.copy else bytes(size)
                if callable(self.copy):
                    buf = self.copy(buf)
            if self.wrong and len(self.transfers) == self.wrong:
                buf = buf[:1000] + bytes([buf[1000] ^ 4]) + buf[1001:]
            if using_dma:
                assert self.dma and index == 18
                self.dma.issue(cmd, buf)
                return
            if self.dma:
                self.dma.pio()
            bad = {self.fail, self.fail + 1} if self.copy == "unreadable" else {self.fail}
            if len(self.transfers) in bad and self.fail and not (self.dma and self.dma.mode in spl_idma.BAD_PIO):
                # A late data CRC error, with half an image already present.
                self.host[0x38] |= 0x80
                buf = buf[:size // 2] + bytes(size // 2)
        else:
            raise ValueError(f"unexpected CMD{index}({arg:#x})")
        if buf is not None:
            assert size == len(buf)
            self.host[0x38] |= 1 << (14 if cmd & (1 << 12) else 3)
            self.fifo = list(reversed(struct.unpack(f"<{size // 4}I", buf)))
        for i, value in enumerate(reversed(response) if cmd & 128 else response):
            self.host[0x20 + 4 * i] = value

    def check(self):
        if self.fel:
            assert self.pc == self.sym["return_to_fel"] and not self.host
            return
        refused = list(sd.MODES[self.caps][2])
        if self.setup and not self.setup.check(refused):
            return
        if self.dma:
            self.dma.check()
            if self.dma.unstoppable:
                return
        else:
            assert self.attempts == [(n, False) for n in range(1, len(self.transfers) + 1)]
        if not self.setup:
            setups = self.inits - int(bool(self.dma and self.dma.changed("lost-card")))
            assert self.first_inits == 1 and self.polls == self.busy + setups
            assert self.refusals == refused * setups
        end = self.part or None
        if self.second and self.part:
            assert self.asked == int(not self.lost)
            end = None if self.copy == "same" else self.part + 1
        assert self.transfers == self.expected[:end] and not self.fifo
        if self.second and self.part and self.copy == "same":
            assert self.pc == ATF, hex(self.pc)
            self.check_images()
            return
        if 1 <= self.part <= 4 or self.fixed and self.part:
            assert self.pc == self.sym["hang"], hex(self.pc)
            return
        assert self.pc == ATF, hex(self.pc)
        self.check_images()

    def looked(self):
        """Did this start look at what the wrong read brought, and what came of it?"""
        good = self.part and self.copy == "same"
        assert self.asked == bool(self.part), self.asked
        assert self.transfers == self.expected[:None if good or not self.part else self.part + 1]
        assert self.pc == (ATF if good or not self.part else self.sym["hang"]), hex(self.pc)
        if good:
            self.check_images()

    def check_images(self):
        for name, address in self.direct:
            expected = self.images[name][0]
            if self.fail == 5 and address is None:
                expected = bytes(8)
            assert self.uc.mem_read(address or self.dtb, len(expected)) == expected, name


def previous(folder, reader):
    """Replay fe50103b from _main to BL31 for the old SRAM and proper."""
    pkg = Package(folder)
    if hashlib.sha256(pkg.spl + pkg.fit).hexdigest() != sd.LOADER:
        raise ValueError("--compat requires the accepted fe50103b package")
    parse = spl_marks.previous_reader(reader)
    old = Boot(pkg, sd.BOTH)
    old.check()
    return folder, old.images["uboot"][0], bytes(old.uc.mem_read(BASE, 4096)), parse


def check_linked(folder, linux_dtb=None, compat=None, *, status_retry=False):
    pkg = Package(folder)
    import_module("fel-image").check(pkg.spl.ljust(32768, b"\0") + pkg.fit)
    cache = spl_cache.sites(pkg)
    items = (folder / "items").read_text().strip().split(",")
    assert bool(cache) == ("spl:card-icache" in items)
    assert ("bird_spl_record" in pkg.sym) == ("spl:stage-marks" in items)
    assert ("bird_des" in pkg.sym) == ("spl:card-idma" in items)
    pkg.landed = "spl:card-landed" in items    # the replay sees whether the marks are there
    assert ("bird_full_waits" in pkg.sym) == ("spl:card-waits" in items)
    assert ("bird_session" in pkg.sym) == ("spl:card-session" in items)
    assert any(name.startswith("mmc_startup_v4") for name in pkg.sym) != ("spl:sd-only" in items)
    assert ("bird_opening" in pkg.sym) == ("spl:opening" in items)
    pkg.second = "spl:second-copy" in items
    pkg.fast = "spl:card-25mhz" in items       # the replay sees the clock of every command
    assert (b"U-Boot SPL 20" in pkg.spl) != ("spl:quiet-spl" in items)
    images, _ = sd.layout(pkg.fit)
    atf = images["atf"][0]
    # The packaged power-off handler occupies 32 words. Check the entire
    # delivered image first, then undo only that replacement for the existing
    # checks of its predecessors. Boot still runs against the original FIT.
    off = "e1a85601e39e0128319be7932edacac29f40efec1e8cb7a005c14c309d3acafd"
    assert (hashlib.sha256(atf).hexdigest() == off) == ("off-bl31" in items)
    if "off-bl31" in items:
        assert "program-bl31" in items
        reference, _ = bl31.reference_elf(folder / "bl31-reference.elf")
        atf = atf[:0x7990] + reference[0x7990:0x7a10] + atf[0x7a10:]
    assert (hashlib.sha256(atf).hexdigest() == bl31_program.PATCH["PROGRAM"]) == ("program-bl31" in items)
    if "program-bl31" in items:
        atf = bl31_program.PATCH["undo"](atf)
        bl31_program.check(atf)
    assert (hashlib.sha256(atf).hexdigest() == bl31_restart.PATCH["RESTART"]) == ("restart-bl31" in items)
    if "restart-bl31" in items:
        images = {**images, "atf": (bl31_restart.check(atf), *images["atf"][1:])}
    quiet = hashlib.sha256(images["atf"][0]).hexdigest() == bl31.PATCH["QUIET"]
    assert quiet == ("quiet-bl31" in items)
    if quiet:
        alone = images["uboot"][0]
        if "spl:fixed-places" in items:
            alone = alone.removesuffix(images["fdt-1"][0])
        bl31.check(folder, {**images, "uboot": (alone, None)})
    if "bird_spl_record" in pkg.sym:
        pkg.entry = spl_marks.entry(pkg)
    elif compat:
        raise ValueError("--compat needs a candidate with SPL marks")
    if cache:
        spl_cache.el3(pkg)
    for low in (False, True):
        Boot(pkg, sd.BOTH, low=low, fel=True).check()
    Boot(pkg, sd.BOTH, low=True).check()
    assert ("bird_places" in pkg.sym) == ("spl:fixed-places" in items)
    cases = 3 if "bird_places" in pkg.sym else 6 if sd.layout(pkg.fit)[0]["atf"][1] is not None else 3
    for caps in sd.MODES:
        for fail in range(cases):
            boot = Boot(pkg, caps, fail, low=bool(fail % 2))
            boot.check()
            if caps == sd.BOTH and not fail:
                print(" -> ".join(boot.cache.events))
                if boot.dma:
                    tables = boot.dma.tables
                    print("MMC0 descriptors at", hex(boot.dma.base))
                    for part, n, dest, end in boot.dma.tables:
                        print(f"  read {part}: {n} descriptors -> [{dest:#x}, {end:#x})")
                if boot.marks:
                    if linux_dtb:
                        tree = linux_dtb.read_bytes()
                        print("Linux DTB:", linux_dtb)
                    else:
                        tree = boot.images["fdt-1"][0]
                        print("Using the control DTB as a fixture. Supply --linux-dtb for the Linux tree.")
                    if "bird-boot" in items:
                        print("bird-boot passes the marks on. See tools/cloud/check-bird-boot.py.")
                    else:
                        spl_marks.handoff(folder, boot, tree, compat)
    if cache:
        print("MMC with I only, final code in RAM at IC IALLU, off at BL31 or hang. FEL bypassed both.")
    print(f"PASS {pkg.digest[:8]} from _main to BL31 or hang, {cases * len(sd.MODES)} register replays. "
          "All modes, each partial read, stale tree and final placement. Extra LPDDR3 start and both FEL paths.")
    if pkg.second:
        second_copy(pkg)
    if "bird_des" in pkg.sym:
        spl_idma.faults(Boot, pkg, sd, tables, pkg.landed)
    if "bird_full_waits" in pkg.sym:
        spl_waits.scripts(Boot, pkg, sd)
    if "bird_session" in pkg.sym:
        spl_session.replays(Boot, pkg, sd, status_retry=status_retry)
    elif status_retry:
        raise ValueError("--status-retry needs a card-session loader")
    if "bird_opening" in pkg.sym:
        spl_opening.replays(Boot, pkg, sd)


def second_copy(pkg):
    """An image that can't be read, with every kind of thing in the loader's other copy."""
    def one_bit(at):
        def change(data):
            data = bytearray(data)
            # A shorter proper can end before the old 20,000-byte probe.
            # Put the second fault inside its payload, away from sector fill.
            data[min(at, len(data) // 2)] ^= 1
            return bytes(data)
        return change
    copies = ("same", None, "unreadable", one_bit(0), one_bit(20_000))
    for fail in (1, 2):
        for copy in copies:
            for caps in (sd.BOTH, 0):
                for upper in (False, True):
                    Boot(pkg, caps, fail, copy=copy, upper=upper).check()
    for caps in sd.MODES:
        Boot(pkg, caps, upper=True).check()
    # Wrong bytes and no error: an ordinary start can't know. The one after a start that did not end looks.
    for part in (1, 2):
        Boot(pkg, sd.BOTH, wrong=part, session="as-the-rom-leaves-it").looked()
        for session in ("ended-there-once", "one-start-unfinished"):
            for copy in ("same", None, one_bit(20_000)):
                Boot(pkg, sd.BOTH, wrong=part, copy=copy, session=session).looked()
    print(f"PASS {2 * 2 * 2 * len(copies)} replays, from either copy, with an image that can't be read: taken from the second copy if every byte "
          "is right, and a stop without one, with a damaged one or with another version. 14 more with wrong bytes that no error tells of: the start after one that did not end finds them.")
