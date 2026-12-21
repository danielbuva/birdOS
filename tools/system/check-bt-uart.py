#!/usr/bin/env python3
"""Talk to the Bluetooth chip without the kernel driver. Run on the device over
SSH after a restart with hci_uart blacklisted (docs/BLUETOOTH.md):

  ssh UNIT python3 - <tools/system/check-bt-uart.py

It programs UART1 and the radio's pins itself, so it refuses to run while a
driver holds the port, and it leaves them changed: restart afterwards. It checks
its own UART in loopback, times what the UART really sends, then offers the chip
the H5 sync at each rate and parity it might expect, enabling it anew each time.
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
EVEN, NONE = 0x1B, 0x03
# 24 MHz / 16 / divisor.
SETTINGS = (("115200 8E1", 13, EVEN), ("115200 8N1", 13, NONE),
            ("1500000 8E1", 1, EVEN), ("1500000 8N1", 1, NONE))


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


def baud(regs, count=2000):
    start = time.monotonic()
    send(regs, bytes(count))
    return count * 11 / (time.monotonic() - start)     # start, 8 data, parity, stop


def enable(regs, on):
    regs.write(PG_DATA, regs.read(PG_DATA) & ~ENABLE | (ENABLE if on else 0))


def offer(regs, divisor, parity):
    """A fresh enable, then the sync ten times a second for two seconds."""
    enable(regs, False)
    time.sleep(0.2)
    setup(regs, divisor, parity)
    enable(regs, True)
    time.sleep(0.5)
    heard, errors = bytearray(), 0
    for _ in range(20):
        send(regs, SYNC)
        got, bad = receive(regs, 0.1)
        heard += got
        errors |= bad
    return bytes(heard), errors


def check(regs):
    print(f"APB2 clock register {regs.read(APB2):#010x} (0 means the 24 MHz crystal)")
    print("pins {:#010x} {:#010x} (want 22...... and .....322), 32 kHz gate {:#x}".format(
        regs.read(0x0300B0D8), regs.read(0x0300B0DC), regs.read(0x07000060)))
    regs.write(GATES, regs.read(GATES) | 1 << 17 | 1 << 1)     # UART1 out of reset, clocked
    # Wake and enable are outputs; the driver that would claim them is absent.
    regs.write(PG_DATA, regs.read(PG_DATA) & ~ENABLE | WAKE)
    regs.write(PG_CFG2, regs.read(PG_CFG2) & ~0xF0F0 | 0x1010)
    setup(regs, 13, EVEN, loop=True)
    send(regs, SYNC)
    if receive(regs, 0.05)[0] != SYNC:
        return "the script's own loopback failed: nothing below would mean anything"
    print("loopback ok")
    setup(regs, 13, EVEN)
    rate = baud(regs)           # the chip is held disabled
    print(f"asked for 115385 baud, sent at {rate:.0f}")
    answered = []
    for name, divisor, parity in SETTINGS:
        heard, errors = offer(regs, divisor, parity)
        print(f"{name}: {len(heard)} bytes, errors {errors:#04x}: {heard[:24].hex(' ')}")
        if ANSWER in heard:
            answered.append(name)
    if answered:
        return f"the chip answers at {', '.join(answered)}: wiring and chip are fine, look at the driver"
    if not 110000 < rate < 120000:
        return "the UART does not run at the rate we ask for: fix the clock"
    return "no answer at any setting: our bytes do not reach the chip, or it needs something at power-up"


def main():
    if os.path.exists("/sys/bus/serial/devices/serial0-0/driver"):
        sys.exit("a driver holds the port: blacklist hci_uart and restart first")
    regs = Registers()
    try:
        print("=>", check(regs))
    finally:
        enable(regs, False)
    print("restart the unit now")


if __name__ == "__main__":
    main()
