#!/usr/bin/env python3
"""Talk to the Bluetooth chip without the kernel driver. Run on the device over
SSH after a restart with hci_uart blacklisted (docs/BLUETOOTH.md):

  ssh UNIT python3 - <tools/system/check-bt-uart.py

It programs UART1 and the radio's pins itself, so it refuses to run while a
driver holds the port, and it leaves them changed: restart afterwards. The chip
answers it and not the kernel driver, so it repeats the driver's start-up and
changes one difference at a time, at 115200 8E1.
"""
import mmap
import os
import sys
import time

UART1 = 0x05000400
RBR, DLH, FCR, LCR, MCR, LSR = 0x00, 0x04, 0x08, 0x0C, 0x10, 0x14
APB2, GATES = 0x03001524, 0x0300190C
PG_CFG2, PG_DATA = 0x0300B0E0, 0x0300B0E8
WAKE, ENABLE = 1 << 17, 1 << 19
SYNC = bytes.fromhex("c0002f00d0017ec0")
ANSWER = bytes.fromhex("002f00d0027d")
EVEN = 0x1B
# Name, seconds the enable stays low, wake low with it, syncs sent meanwhile.
VARIANTS = (("as this script did", 0.2, False, False),
            ("as the kernel driver", 0.1, True, False),
            ("driver, wake held high", 0.1, False, False),
            ("driver, enable low longer", 0.2, True, False),
            ("syncs while it starts", 0.2, False, True),
            ("as this script did, again", 0.2, False, False))


class Registers:
    def __init__(self):
        self.fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
        self.pages = {}

    def word(self, address):
        page = address & ~4095
        if page not in self.pages:
            m = mmap.mmap(self.fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=page)
            self.pages[page] = memoryview(m).cast("I")
        return self.pages[page], (address & 4095) // 4

    def read(self, address):
        words, i = self.word(address)
        return words[i]

    def write(self, address, value):
        words, i = self.word(address)
        words[i] = value & 0xFFFFFFFF


def setup(regs, divisor, parity, loop=False):
    regs.write(UART1 + DLH, 0)          # no interrupts
    regs.write(UART1 + LCR, 0x80)       # divisor latch
    regs.write(UART1 + RBR, divisor)
    regs.write(UART1 + DLH, 0)
    regs.write(UART1 + LCR, parity)
    regs.write(UART1 + FCR, 0x07)       # FIFOs on and empty
    regs.write(UART1 + MCR, 0x12 if loop else 0x02)     # RTS asserted


def receive(regs, seconds):
    """Bytes and error bits that arrive within SECONDS."""
    got, errors, end = bytearray(), 0, time.monotonic() + seconds
    while True:
        status = regs.read(UART1 + LSR)
        errors |= status & 0x1E
        if status & 1:
            got.append(regs.read(UART1 + RBR) & 0xFF)
        elif time.monotonic() >= end:
            return bytes(got), errors
        if len(got) >= 256:
            return bytes(got), errors


def send(regs, data):
    """Feed the 16-byte FIFO and return once the last bit has left."""
    for i in range(0, len(data), 16):
        while not regs.read(UART1 + LSR) & 0x20:
            pass
        for byte in data[i:i + 16]:
            regs.write(UART1 + RBR, byte)
    while not regs.read(UART1 + LSR) & 0x40:
        pass


def pins(regs, enable=None, wake=None):
    value = regs.read(PG_DATA)
    for bit, on in ((ENABLE, enable), (WAKE, wake)):
        if on is not None:
            value = value & ~bit | (bit if on else 0)
    regs.write(PG_DATA, value)


def syncs(regs, count):
    """The sync every 0.1 s, and what came back."""
    heard = bytearray()
    for _ in range(count):
        send(regs, SYNC)
        heard += receive(regs, 0.1)[0]
    return bytes(heard)


def offer(regs, low, wake_low, early):
    """One enable, then two seconds of syncs. Returns the answers counted."""
    pins(regs, enable=False, wake=not wake_low)
    heard = b""
    if early:
        syncs(regs, round(low * 10))
    else:
        time.sleep(low)
    pins(regs, enable=True, wake=True)
    if early:
        heard += syncs(regs, 5)
    else:
        time.sleep(0.5)
        receive(regs, 0)
    heard += syncs(regs, 20)
    return heard.count(ANSWER)


def check(regs):
    print(f"APB2 clock register {regs.read(APB2):#010x} (0 means the 24 MHz crystal)")
    regs.write(GATES, regs.read(GATES) | 1 << 17 | 1 << 1)     # UART1 out of reset, clocked
    # Wake and enable are outputs; the driver that would claim them is absent.
    pins(regs, enable=False, wake=True)
    regs.write(PG_CFG2, regs.read(PG_CFG2) & ~0xF0F0 | 0x1010)
    setup(regs, 13, EVEN, loop=True)
    send(regs, SYNC)
    if receive(regs, 0.05)[0] != SYNC:
        return "the script's own loopback failed: nothing below would mean anything"
    setup(regs, 13, EVEN)
    heard = {}
    for name, *how in VARIANTS:
        heard[name] = offer(regs, *how)
        print(f"{name}: {heard[name]} answers")
    script, driver, wake, longer = [bool(heard[v[0]]) for v in VARIANTS[:4]]
    if not (script and heard[VARIANTS[-1][0]]):
        return "it did not answer as it did before: compare with the earlier run"
    if driver:
        return "the driver's start-up works from here: look at how the kernel sets up the port"
    if wake:
        return "the wake line low at enable silences it: hold PG17 high"
    if longer:
        return "the enable is not low for long enough in the driver"
    return "neither change alone helps the driver's start-up: try both"


def main():
    if os.path.exists("/sys/bus/serial/devices/serial0-0/driver"):
        sys.exit("a driver holds the port: blacklist hci_uart and restart first")
    regs = Registers()
    try:
        print("=>", check(regs))
    finally:
        pins(regs, enable=False)
    print("restart the unit now")


if __name__ == "__main__":
    main()
