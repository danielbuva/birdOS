#!/usr/bin/env python3
"""Power a core down and up through the real BL31 (docs/IDLE_POWER.md).

QEMU runs the linked BL31 on one Cortex-A53 with EL3, from its cold start. The
chip's registers are plain memory, so this script plays the hardware: it stops
at the WFI, checks what BL31 asked for, takes the core's state away and starts
it at the address BL31 left in the reset vector register. Checks, for both
generations of the power controller and for cores 0 and 1:

* CPU_SUSPEND is offered and takes only the one state;
* at the WFI the core has left coherency, its data cache is off, its interrupt
  interface is off and only its own close request is set;
* after the wake Linux gets its entry point, its argument and its exception
  level, and the interrupt interface is back;
* a system suspend still ends in the deep sleep stub, with no close request.

Nothing here proves that a real core loses power or comes back, or how long
that takes. The instruction counts are BL31's own share.

  cpu-idle.py OUT     OUT is the directory idle/build.sh made
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import socket
import struct
import subprocess
import tempfile
import time

CROSS = os.environ.get("CROSS_COMPILE", "aarch64-linux-gnu-")
QEMU = os.environ.get("QEMU_AARCH64", "qemu-system-aarch64")
BL31, KERNEL, CODE, RESUME = 0x40000000, 0x4A000000, 0x48000000, 0x48001000
STUB = 0x20000
SYSCON_VER, UART_LSR = 0x03000024, 0x05000014
MSTR, PLL_DDR0 = 0x047FB000, 0x03001010
GICC_CTLR = 0x03022000
R_CPUCFG, CPUSUBSYS, CPUCFG = 0x07000400, 0x08100000, 0x09010000
IDLE_EN, CORE_CLOSE, V1_CTRL, PWR_DELAY, CFG_DELAY = (R_CPUCFG + o for o in (0x100, 0x104, 0x10C, 0x140, 0x144))
CPU_SUSPEND, SYSTEM_SUSPEND, FEATURES = 0xC4000001, 0xC400000E, 0x8400000A
STATE = 0x00010000
NOT_SUPPORTED, INVALID = -1 & 0xFFFFFFFF, -2 & 0xFFFFFFFF
WFI, SMC, SPIN = 0xD503207F, 0xD4000003, 0x14000000


def core_reg(n):
    return R_CPUCFG + 0x70 + 4 * n


class Core:
    """One stopped Cortex-A53 behind QEMU's debugger port."""

    def __init__(self, image, number, version, directory):
        port = Path(directory) / "gdb"
        port.unlink(missing_ok=True)
        # The machine called none is a CPU and memory from address 0, nothing else.
        self.qemu = subprocess.Popen(
            [QEMU, "-M", "none", "-cpu", f"cortex-a53,mp-affinity={number}", "-m", "2G", "-S", "-display", "none",
             "-nodefaults", "-chardev", f"socket,path={port},server=on,wait=off,id=g", "-gdb", "chardev:g"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.socket = socket.socket(socket.AF_UNIX)
        for _ in range(200):
            try:
                self.socket.connect(str(port))
                break
            except OSError:
                time.sleep(.02)
        self.number = number
        self.ask("qSupported:xmlRegisters=aarch64")
        assert self.ask("Qqemu.PhyMemMode:1") == "OK"
        self.names = self.registers()
        self.write(BL31, image)
        for address, value in ((SYSCON_VER, 0x1823 << 16 | version), (UART_LSR, 0x60), (MSTR, 0x20),
                               (PLL_DDR0, (672 * 2 // 24 - 1) << 8)):
            self.word(address, value)
        # U-Boot's place: BL31 starts it, and finds its tree by this address and size.
        self.write(KERNEL, struct.pack("<2I2Q", SPIN, SPIN, KERNEL, 0x1000))
        self.write(KERNEL + 0x1000, empty_tree())
        self.write(CODE, struct.pack("<2I", SMC, SPIN))
        self.write(RESUME, struct.pack("<I", SPIN))

    def close(self):
        self.socket.close()
        self.qemu.kill()
        self.qemu.wait()

    def ask(self, text):
        self.socket.sendall(b"$" + text.encode() + b"#%02x" % (sum(text.encode()) & 0xFF))
        data = b""
        while True:
            data += self.socket.recv(65536)
            start = data.find(b"$")
            end = data.find(b"#", start)
            if start >= 0 and end >= 0 and len(data) >= end + 3:
                self.socket.sendall(b"+")
                return data[start + 1:end].decode()

    def registers(self):
        """Register numbers by name, from the descriptions QEMU serves."""
        import re
        found, at = {}, 0
        top = self.xml("target.xml")
        for part in re.findall(r'href="([^"]+)"', top):
            for tag in re.findall(r"<reg [^>]*>", self.xml(part)):
                name = re.search(r'name="([^"]+)"', tag)[1]
                number = re.search(r'regnum="(\d+)"', tag)
                at = int(number[1]) if number else at
                found.setdefault(name, at)
                at += 1
        return found

    def xml(self, name):
        text, offset = "", 0
        while True:
            part = self.ask(f"qXfer:features:read:{name}:{offset:x},ffb")
            text += part[1:]
            offset += len(part) - 1
            if part[0] == "l":
                return text

    def get(self, name):
        raw = bytes.fromhex(self.ask(f"p{self.names[name]:x}"))
        return int.from_bytes(raw, "little")

    def set(self, name, value):
        width = 4 if name == "cpsr" else 8
        assert self.ask(f"P{self.names[name]:x}={value.to_bytes(width, 'little').hex()}") == "OK", name

    def read(self, address, size=4):
        return int.from_bytes(bytes.fromhex(self.ask(f"m{address:x},{size:x}")), "little")

    def word(self, address, value):
        self.write(address, value.to_bytes(4, "little"))

    def write(self, address, data):
        for at in range(0, len(data), 1024):
            part = data[at:at + 1024]
            assert self.ask(f"M{address + at:x},{len(part):x}:{part.hex()}") == "OK"

    def run_to(self, address):
        assert self.ask(f"Z1,{address:x},4") == "OK"
        self.socket.settimeout(60)
        self.ask("vCont;c")
        assert self.ask(f"z1,{address:x},4") == "OK"
        assert self.get("pc") == address, f"stopped at {self.get('pc'):#x}, not {address:#x}"

    def step_to(self, stops, limit=200_000):
        """Single steps, so every instruction counts. Returns how many ran."""
        count = 0
        while (pc := self.get("pc")) not in stops:
            assert count < limit, f"lost at {pc:#x}"
            self.ask("vCont;s")
            count += 1
        return count

    def level(self):
        return self.get("cpsr") >> 2 & 3

    def smc(self, *args, until=None):
        """One firmware call as Linux makes it. Stops at Linux, the WFI or the stub."""
        for index, value in enumerate(args):
            self.set(f"x{index}", value)
        self.set("pc", CODE)
        if until:
            return self.run_to(until)
        return self.step_to({CODE + 4, self.wfi, STUB})


def empty_tree():
    """The smallest device tree. BL31 looks for U-Boot's and wants to read it."""
    body = struct.pack(">4I", 1, 0, 2, 9)
    return struct.pack(">10I", 0xD00DFEED, 56 + len(body), 56, 56 + len(body), 40, 17, 16, 0, 0,
                       len(body)) + bytes(16) + body


def symbols(elf):
    lines = subprocess.check_output([CROSS + "nm", elf], text=True).splitlines()
    return {f[2]: int(f[0], 16) for f in map(str.split, lines) if len(f) == 3}


def boot(image, elf, number, version, directory):
    core = Core(image, number, version, directory)
    names = symbols(elf)
    down = names["psci_power_down_wfi"]
    code = image[down - BL31:down - BL31 + 64]
    core.wfi = down + next(i for i in range(0, 64, 4) if struct.unpack_from("<I", code, i)[0] == WFI)
    core.set("pc", BL31)
    core.run_to(KERNEL)
    assert core.level() in (1, 2), "BL31 did not hand over"
    return core


def restart(core, image):
    """Take the core's state away and start it where the reset vector says."""
    alt = core.version == 2
    base = (CPUSUBSYS if alt else CPUCFG) + 0x40 + 8 * core.number
    vector = core.read(base) | core.read(base + 4) << 32
    assert BL31 <= vector < BL31 + len(image), f"reset vector {vector:#x}"
    # Reset values: MMU and caches off. Everything else is left as rubbish.
    code = [0xD51E1000, 0xD5033FDF, 0xD51E1101, 0xD51EC001, 0xD51E2001, 0xD51E4001,  # sctlr, isb, scr, vbar, ttbr0, spsr_el3
            0xD61F0040]                                                              # br x2
    code = struct.pack(f"<{len(code)}I", *code)
    # BL31's own code is the only place it may run from while its MMU is on.
    spot = core.wfi & ~63
    core.write(spot, code)
    core.set("cpsr", 0x3CD)
    for index in range(31):
        core.set(f"x{index}", 0xDEAD0000DEAD0000 + index)
    core.set("x0", 0x00C50838)
    core.set("x1", 0)
    core.set("x2", vector)
    core.set("pc", spot)
    core.step_to({vector})
    core.write(spot, image[spot - BL31:spot - BL31 + len(code)])


def check(built, version, number, directory, deep):
    name = "both" if deep else "idle"
    image, elf = (built / f"bl31-{name}.bin").read_bytes(), built / f"bl31-{name}.elf"
    core = boot(image, elf, number, version, directory)
    core.version = version
    v1 = version == 0
    try:
        assert (core.read(IDLE_EN), core.read(PWR_DELAY), core.read(CFG_DELAY)) == (0xAA160001, 0x18, 0x18)
        enabled = [core.read(core_reg(n)) for n in range(4)]
        assert enabled == ([0] * 4 if v1 else [0x10] * 4) and core.read(V1_CTRL) == (0xF if v1 else 0)
        level = core.level()

        core.smc(FEATURES, CPU_SUSPEND)
        assert core.get("x0") & 0xFFFFFFFF == 0, "CPU_SUSPEND is not offered"
        core.smc(FEATURES, SYSTEM_SUSPEND)
        assert core.get("x0") & 0xFFFFFFFF == (0 if deep else NOT_SUPPORTED)
        for bad in (0, 1, STATE | 1, 0x01010000, 0x02010000):
            core.smc(CPU_SUSPEND, bad, RESUME, 7)
            assert core.get("pc") == CODE + 4 and core.get("x0") & 0xFFFFFFFF == INVALID, hex(bad)

        core.word(GICC_CTLR, core.read(GICC_CTLR) | 1)
        for turn in range(3):  # every time, not only the first, which is counted
            if turn:
                core.smc(CPU_SUSPEND, STATE, RESUME, 0x1234, until=core.wfi)
            else:
                down = core.smc(CPU_SUSPEND, STATE, RESUME, 0x1234)
            assert core.get("pc") == core.wfi and core.level() == 3, "no WFI"
            assert not core.get("SCTLR_EL3") & 1 << 2, "the data cache is still on"
            assert not core.get("CPUECTLR_EL1") & 1 << 6 if "CPUECTLR_EL1" in core.names else True
            assert not core.read(GICC_CTLR) & 3, "the interrupt interface is still on"
            requests = [core.read(core_reg(n)) >> 8 & 1 for n in range(4)]
            own = [int(n == number) for n in range(4)]
            if v1:
                assert core.read(CORE_CLOSE) == 1 << number and not any(requests)
            else:
                assert requests == own and core.read(CORE_CLOSE) == 0
            core.word(CORE_CLOSE, 0)  # the controller takes the request
            core.word(core_reg(number), core.read(core_reg(number)) & ~0x100)
            restart(core, image)
            if turn:
                core.run_to(RESUME)
            else:
                cold = 0
                while not core.get("SCTLR_EL3") & 1 << 2:
                    core.ask("vCont;s")
                    cold += 1
                up = cold + core.step_to({RESUME})
            assert core.get("x0") == 0x1234 and core.level() == level, "Linux did not get its state back"
            assert core.read(GICC_CTLR) & 1, "the interrupt interface stayed off"
        if deep:
            core.smc(SYSTEM_SUSPEND, RESUME, 0x99, until=STUB)
            assert core.get("pc") == STUB and core.read(STUB, 4) != 0, "deep sleep did not reach its stub"
            assert core.read(CORE_CLOSE) == 0 and not core.read(core_reg(number)) & 0x100
        return (f"controller {'v1' if v1 else 'v2'}, core {number}{', with deep sleep' if deep else ''}: down in {down} "
              f"instructions, up in {up}, {cold} of them with the data cache off")
    finally:
        core.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("built", type=Path)
    built = parser.parse_args().built
    cases = (0, 1, True), (2, 1, True), (2, 0, True), (2, 3, False)

    def run(case):
        with tempfile.TemporaryDirectory() as directory:
            return check(built, case[0], case[1], directory, case[2])

    with ThreadPoolExecutor() as pool:
        for line in pool.map(run, cases):
            print(line)


if __name__ == "__main__":
    main()
