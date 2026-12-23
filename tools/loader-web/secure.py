# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify the exact post-link image. Do not disassemble the unmodified notice calls."""

from linked import Linked
from replay import Package, sd, sha

BASE, PROPER = 0x40000000, 0x4A000000
DIGEST = "3b970cbb6ebb0bb0aaa7d7e510abffc2ac42d065f474602574c4916d460da448"


def inputs(folder, debug=None):
    from pathlib import Path

    import bl31
    import bl31_restart
    from spl_image import linked

    pins = Path(__file__).with_name("inputs") / "3b970cbb.sha256"
    for line in (
        pins.read_text().splitlines()
        if sha((folder / "loader.bin").read_bytes()) == DIGEST
        else []
    ):
        digest, name = line.split()
        if (folder / name).exists() and sha((folder / name).read_bytes()) != digest:
            raise ValueError(f"SHA-256 mismatch {name}")
    names = ("loader.bin", "spl.elf", "u-boot.elf", "bl31-reference.elf")
    hashes = {name: sha((folder / name).read_bytes()) for name in names}
    # Repacked SPLs may have a different loader digest. Require the
    # reviewed BL31 reference and compare the actual bytes below.
    if hashes["bl31-reference.elf"] != next(
        line.split()[0]
        for line in pins.read_text().splitlines()
        if line.endswith("  bl31-reference.elf")
    ):
        raise ValueError("unreviewed BL31 reference ELF")
    pkg = Package(folder)
    assert (
        not (folder / "u-boot.itb").exists()
        or pkg.fit == (folder / "u-boot.itb").read_bytes()
    )
    images, _ = sd.layout(pkg.fit)
    binary, proper, tree = [images[x][0] for x in ("atf", "uboot", "fdt-1")]
    assert (
        not (folder / "payload.bin").exists()
        or proper + tree == (folder / "payload.bin").read_bytes()
    )
    linked(folder / "u-boot.elf", PROPER, proper)
    elf = folder / "bl31-reference.elf"
    before, symbols = bl31.reference_elf(elf)
    quiet = bl31_restart.PATCH["undo"](binary)
    changes = bl31.compare(before, quiet, symbols["tf_log"][0])
    assert (
        bl31.PATCH["quiet"](before) == quiet
        and bl31_restart.PATCH["restart"](quiet) == binary
    )
    if debug:
        if bl31.reference_elf(debug)[0] != before:
            raise ValueError("debug reference does not match pinned reference")
        if (
            sha(debug.read_bytes())
            != "da7c97f11a423f35cc98ac95d9de3a958e9fe7f88e0f2f60cf5b9fe5912f5cbb"
        ):
            raise ValueError("debug ELF digest changed")
    text = Linked("bl31", elf, binary, debug)
    lines = pins.with_name("bl31-lines.tsv").read_bytes()
    if sha(lines) != "01a5b047420d26e23816906b6a15c28cef503e2cf914bfdf048c54133a6c0381":
        raise ValueError("reference source index changed")
    hashes["bl31-lines.tsv"] = sha(lines)
    hashes["bl31-debug.elf"] = (
        "da7c97f11a423f35cc98ac95d9de3a958e9fe7f88e0f2f60cf5b9fe5912f5cbb"
    )
    rows = lines.decode().splitlines()[1:]
    assert len(rows) == len(text.start)
    for row in rows:
        pc, fn, loc = row.split("\t")
        assert text.by_pc[int(pc, 16)] == fn
        if debug:
            assert text.loc[fn] == loc
        text.loc[fn] = loc
    text.changes = [BASE + off for off in changes] + [
        BASE + bl31_restart.PATCH["SITE"] + 4 * i for i in range(5)
    ]
    assert text.owner[text.changes[-1]] == "bl31:sunxi_system_reset"
    hashes["BL31"] = sha(binary)
    hashes["reference"] = sha(before)
    hashes["quiet"] = sha(quiet)
    hashes["proper"] = sha(proper)
    hashes["tree"] = sha(tree)
    return text, binary, proper, tree, hashes


from board import Board, X
from unicorn import arm64_const as r


class Runtime(Board):
    def __init__(self, text, binary, proper, tree, handoff):
        super().__init__(text, 3)
        self.cpu.mem_map(BASE, 0x40000)
        self.cpu.mem_write(BASE, binary)
        self.cpu.mem_map(PROPER, 0x80000)
        self.cpu.mem_write(PROPER, proper + tree)
        for reg, value in enumerate(handoff):
            self.cpu.reg_write(X[reg], value)
        self.io.update({0x03021004: 0x65, 0x03021800: 0x01010101, 0x03021FE8: 0x20})
        self.mode = "boot"
        self.fed = None
        self.search = []
        self.handoff = []
        self.model = {}
        self.moves = []

    def device(self, addr):
        if 0x3021000 <= addr < 0x3023000:
            return "interrupt controller"
        if 0x9010040 <= addr <= 0x901005C:
            return "warm entry vector"
        if 0x030090B0 <= addr <= 0x030090B8:
            return "watchdog"
        if 0x07081400 <= addr < 0x07081500:
            return "power bus"
        if 0x05000000 <= addr < 0x05000100:
            return "serial"
        if 0x07000400 <= addr < 0x07000600 or 0x9010000 <= addr < 0x9010100:
            return "processor power and reset"
        if addr == 0x03000024:
            return "chip identifier"
        if 0x07022000 <= addr < 0x07022100:
            return "power bus pins"
        if addr == 0x0701019C:
            return "power bus clock"
        return "hardware register"

    def wait_for(self, fn, site):
        if fn == "bl31:mdelay":
            return "watchdog restart deadline"
        if fn == "bl31:sunxi_cpu_enable_power":
            return "core supply"
        return "power bus reset" if site == "0x400045a8" else "power bus"

    def observe(self):
        def delay(cpu, pc, size, _):
            self.delays[self.tape.count] = self.x(0) & 0xFFFFFFFF

        def moved(cpu, pc, size, _):
            self.moves.append((self.tape.count, self.x(0), self.x(1), self.x(2)))

        def find(cpu, pc, size, _):
            key = bytes(cpu.mem_read(self.x(2), 64)).split(b"\0", 1)[0].decode()
            self.search.append([self.x(30) - 4, key])

        def found(cpu, pc, size, _):
            assert self.search[-1][0] == pc - 4
            self.search[-1].append(self.x(0) & 0xFFFFFFFF)

        self.hook(self.text.sym["fdt_node_offset_by_compatible"], find)
        for site, (target, _) in self.text.direct.items():
            if target == self.text.sym["fdt_node_offset_by_compatible"]:
                self.hook(site + 4, found)

        def platform(cpu, pc, size, _):
            values = [self.x(i) for i in range(4)]
            assert values == self.model["x"][:4]
            self.model["platform_args"] = values

        if self.mode == "boot":
            self.hook(self.text.sym["bl31_early_platform_setup2"], platform)
        self.hook(self.text.sym["udelay"], delay)
        self.hook(self.text.sym["memmove"], moved)

    def terminal(self, op):
        if self.mode == "boot" and op == "eret":
            assert self.sys["elr_el3"] == PROPER
            self.stop(PROPER)
        elif self.mode == "off" and op == "wfi":
            self.stop(0)
        else:
            super().terminal(op)

    def boot(self, log=True):
        self.attach(log)
        self.start(BASE, 12_000_000)
        self.detach()

    def request(self, mode, log=True):
        assert self.sys["spsr_el3"] & 15 == 9 and self.sel == 1
        assert self.sys["vbar_el3"] == BASE + 0x8800
        self.mode = mode
        self.function = {"off": 0x84000008, "restart": 0x84000009}[mode]
        # Emit one SMC from a synthetic non-secure caller. No kernel is run.
        self.sender = 0x41000000
        self.cpu.mem_map(self.sender, 4096)
        self.cpu.mem_write(self.sender, bytes.fromhex("030000d4"))  # smc #0
        self.cpu.reg_write(X[0], self.function)
        for n in range(1, 8):
            self.cpu.reg_write(X[n], 0)
        self.smc = None
        self.moves = []
        if mode == "restart":
            # Simulate a running long (16 s) watchdog one second after a
            # previous feed. Keep its current count until a new CTRL write.
            self.io[0x030090B8] = 0xB1
            self.remaining = 15 * 24_000_000
        self.start(self.sender, 2)
        assert self.smc is not None
        self.model = {
            "smc": self.function,
            "sender": self.sender,
            "interrupt": self.interrupt,
            "vector": self.smc,
            "registers": self.sys.copy(),
            "previous_remaining_ticks": self.remaining if mode == "restart" else None,
        }
        self.attach(log)
        self.start(self.smc, 2_000_000)
        self.detach()

    def exception(self, cpu, number, _):
        if self.mode == "boot" or self.pc not in (self.sender, self.sender + 4):
            super().exception(cpu, number, _)
        assert number == 13, number
        self.interrupt = number
        self.sys.update(esr_el3=0x5E000000, elr_el3=self.sender + 4, spsr_el3=0x3C9)
        self.smc = self.sys["vbar_el3"] + 0x400
        self.stop(self.smc)

    def write_port(self, addr, size, val):
        super().write_port(addr, size, val)
        if addr == 0x030090B0:
            assert self.mode == "restart" and val == 0x14AF
            assert self.io[addr + 4] == self.io[addr + 8] == 1
            assert self.remaining > 12_000_000
            self.remaining = 12_000_000
            self.fed = self.ticks

    def mrs(self, name):
        value = super().mrs(name)
        if self.fed is not None and self.ticks - self.fed >= self.remaining:
            self.stop(0)
        return value


def prepare(text, mode):
    # This linked assembly entry sets the width, then falls through into
    # the separately exported bit formatter without a branch instruction.
    width = text.sym["asm_print_hex"]
    assert (
        text.ins[width] == ("mov", "x5, #0x40")
        and text.sym["asm_print_hex_bits"] == width + 4
    )
    text.direct[width] = (width + 4, "tail")
    text.scenario = "secure " + mode
    text.triggers = {}
    for fn in text.start:
        name = fn.split(":")[1]
        if name in (
            "sunxi_system_off",
            "sunxi_power_down",
            "sunxi_cpu_power_off_self",
            "sunxi_cpu_power_off_others",
            "psci_system_off",
        ):
            text.triggers[fn] = "SYSTEM_OFF request 0x84000008, see power-off map"
        elif name in ("sunxi_system_reset", "psci_system_reset", "mdelay"):
            text.triggers[fn] = "SYSTEM_RESET request 0x84000009, see restart map"
        elif name in (
            "psci_cpu_on",
            "sunxi_cpu_on",
            "sunxi_pwr_domain_on",
            "sunxi_cpu_enable_power",
        ):
            text.triggers[fn] = "PSCI CPU_ON for another processor"
        elif name in (
            "bl31_warm_entrypoint",
            "psci_warmboot_entrypoint",
            "sunxi_pwr_domain_on_finish",
        ):
            text.triggers[fn] = "Processor starts or resumes at the warm entry"
        elif name in ("psci_cpu_off", "psci_do_cpu_off", "sunxi_pwr_domain_off"):
            text.triggers[fn] = "Processor power-down request"
        elif name in (
            "psci_cpu_suspend",
            "psci_system_suspend",
            "psci_cpu_suspend_start",
            "psci_cpu_suspend_finish",
        ):
            text.triggers[fn] = "Suspend or resume request, platform support unknown"
        elif name.startswith("rsb_"):
            text.triggers[fn] = (
                "Reduced serial bus path selected in place of two-wire bus"
            )
        elif name.startswith("check_erratum_"):
            text.triggers[fn] = "Processor erratum check selected for this revision"
        elif name.startswith(("asm_print", "plat_crash", "plat_panic")):
            text.triggers[fn] = "Unrecoverable exception or panic"
        elif name in (
            "sync_exception_handler",
            "prepare_el3_entry",
            "save_and_update_ptw_el1_sys_regs",
            "std_svc_smc_handler",
        ):
            text.triggers[fn] = "Secure monitor request, see restart and power-off maps"
        elif name in (
            "putchar",
            "console_16550_core_putc",
            "console_16550_putc",
            "console_putc",
        ):
            text.triggers[fn] = "Diagnostic output on a registered console"

    text.extra_roots = {
        name: "Exception vector selected by class and originating state."
        for pc, name in text.by_pc.items()
        if BASE + 0x8800 <= pc < BASE + 0x9000
    }
    text.extra_roots["bl31:bl31_warm_entrypoint"] = (
        "Warm core starts at the programmed reset vector."
    )
    text.extra_roots["bl31:entry"] = "Cold entry from the first stage."

    def condition(k, ran):
        caller, site, kind, callee, _ = k
        if kind == "return":
            return "return to saved link address"
        if caller == "bl31:asm_print_hex" and callee == "bl31:asm_print_hex_bits":
            return "sets the width to 64 and falls through to the bit formatter"
        if kind == "entry":
            return "SPL jumps to the verified secure image"
        if kind == "smc":
            return f"synthetic {mode} request from non-secure AArch64, exception vector modeled"
        if kind == "eret":
            return "ELR_EL3 selects the non-secure entry at EL2"
        if kind == "watchdog":
            return "modeled watchdog expires inside the requested reset delay"
        if kind == "wfi":
            return "core close requested, wait for interrupt, physical outcome unknown"
        if callee == "bl31:udelay":
            return "requested microseconds in w0"
        if callee == "bl31:mdelay":
            return "requested milliseconds in w0"
        if callee == "bl31:sunxi_system_reset":
            return (
                "native PSCI SYSTEM_RESET handler from the installed operations table"
            )
        if callee == "bl31:sunxi_system_off":
            return "native PSCI SYSTEM_OFF handler from the installed operations table"
        if callee == "bl31:std_svc_smc_handler":
            return "standard service selected from the initialized runtime table"
        if callee == "bl31:sync_exception_handler" and site == "0x40008c38":
            return "exception class 0x17, AArch64 secure monitor call"
        if callee == "bl31:psci_system_reset":
            return "PSCI SYSTEM_RESET selected"
        if callee == "bl31:psci_system_off":
            return "PSCI SYSTEM_OFF selected"
        return None

    text.condition = condition


def execute(folder, debug, mode, log, *, geometry=None, experiment=None):
    import bl31
    from replay import Recorder, Replay

    text, binary, proper, tree, hashes = inputs(folder, debug)
    prepare(text, mode)

    # Re-run the preceding image and transfer its outputs, never infer the
    # power-controller state or enter BL31 with a placeholder argument list.
    class WithGeometry(Replay):
        def instrument(self):
            if geometry:
                self.real = geometry
            super().instrument()

    spl = WithGeometry(Package(folder), Recorder(False))
    for addr, image in ((BASE, binary), (PROPER, proper + tree)):
        assert bytes(spl.uc.mem_read(addr, len(image))) == image
    initial = [spl.x(i) for i in range(31)]
    # A separate EL2 experiment can be staged in modeled RAM only. The
    # packaged path above must be verified even for that experiment.
    if experiment is not None:
        assert mode == "boot" and not log
        proper, tree = experiment
    s = Runtime(text, binary, proper, tree, initial)
    s.spl_count = spl.split
    s.geometry = spl.real
    if geometry:
        # The SPL test's marks are deliberately large order tokens. The
        # two EL2 readers check that every mark precedes their first sample.
        # Continue that sequence into BL31 without rewriting the record.
        s.ticks = spl.marks.record[5]
    s.cpu.mem_map(0x20000, 0x40000)
    s.cpu.mem_write(0x20000, bytes(spl.uc.mem_read(0x20000, 0x40000)))
    s.cpu.reg_write(r.UC_ARM64_REG_SP, spl.uc.reg_read(r.UC_ARM64_REG_SP))
    s.sys["scr_el3"] = spl.scr
    s.pmic.update(spl.pmic)
    for addr, value in spl.regs.items():
        if addr not in (0x3000024, 0x05000014):
            s.io[addr] = value
    s.io.update({0x4020000 + k: v for k, v in spl.host.items()})
    s.io[0x05000014] = 0x60
    s.model = {
        "x": initial,
        "sp": s.cpu.reg_read(r.UC_ARM64_REG_SP),
        "io": dict(s.io),
        "pmic": dict(s.pmic),
        "registers": dict(s.sys),
        "sram": sha(bytes(s.cpu.mem_read(0x20000, 0x40000))),
    }
    s.boot(log and mode == "boot")
    s.first = ("spl:jump_to_image", spl.rec.last_pc, "entry", BASE)
    s.last = ("eret", "proper:entry")
    s.handoff = [s.x(i) for i in range(5)]
    s.model["compatible"] = s.search
    s.tree = PROPER + len(proper)
    s.initial_tree = tree
    length = int.from_bytes(s.cpu.mem_read(s.tree + 4, 4), "big")
    assert 40 <= length <= 65536
    s.packed = bytes(s.cpu.mem_read(s.tree, length))
    assert not s.tx and bytes(s.cpu.mem_read(PROPER, len(proper))) == proper
    if experiment is None:
        bl31.check_tree(sd.NODES(tree)[0], sd.NODES(s.packed)[0])
    else:
        import struct

        before, after = (sd.NODES(blob)[0] for blob in (tree, s.packed))
        pmic = "/i2c@7081400/pmic@34"
        assert before[pmic] == after[pmic]
        assert after[pmic]["reg"] == struct.pack(">I", 0x34)
        assert after[pmic]["compatible"] == b"x-powers,axp717\0"
        for name, props in before.items():
            assert after[name] == props
        reserved = after["/reserved-memory/tf-a@40000000"]
        assert (
            reserved["reg"] == struct.pack(">QQ", BASE, 0x40000)
            and "no-map" in reserved
        )
        s.last = ("eret", "bird-boot:_start")
    assert s.handoff == [0] * 5 and s.sys["spsr_el3"] == 0x3C9
    assert s.sys["sctlr_el2"] & 0x1005 == 0
    assert s.cpu.mem_read(text.sym["pmic"], 4) == bytes([3, 0, 0, 0])
    assert s.cpu.mem_read(text.sym["pmic_bus_addr"], 2) == bytes([0x34, 0])
    if mode != "boot":
        # Keep a checkable link back to the exact state prepared by boot.
        inherited = sha(bytes(s.cpu.mem_read(BASE, 0x40000)))
        s.request(mode, log)
        s.model["inherited_bl31"] = inherited
        s.first = ("request:smc64", s.sender, "smc", s.smc)
        s.last = (
            ("watchdog", "hardware:reset")
            if mode == "restart"
            else ("wfi", "hardware:wait")
        )
        s.handoff = []
        if mode == "restart":
            assert [
                (a, v)
                for _, _, op, a, _, v in s.mmio
                if op == "W" and a >= 0x3009000 and a < 0x300A000
            ] == [(0x30090B4, 1), (0x30090B8, 1), (0x30090B0, 0x14AF)]
            assert s.ticks - s.fed == 12_000_000
        else:
            assert [x[1:] for x in s.chip] == [("R", 39, 0), ("W", 39, 1)]
            assert s.io[0x07000504] == 1
    return s, hashes


def build(folder, debug=None):
    import secure_notes
    from stage import verify_and_publish

    package = sha((folder / "loader.bin").read_bytes())
    for mode, name in (("boot", "bl31"), ("restart", "restart"), ("off", "power-off")):
        verify_and_publish(
            package[:8] + "/" + name,
            lambda log, mode=mode: execute(folder, debug, mode, log),
            secure_notes,
        )
