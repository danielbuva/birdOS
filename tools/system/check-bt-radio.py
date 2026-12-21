#!/usr/bin/env python3
"""Why is there no hci0? Read-only; run on the device over SSH:

  ssh UNIT python3 - <tools/system/check-bt-radio.py
  ssh UNIT python3 - --pulse-enable <tools/system/check-bt-radio.py
  ssh UNIT python3 - --lines <tools/system/check-bt-radio.py

Without an option it only reads: files in /proc and /sys and five kinds of pin,
clock and UART register, none of which changes on a read. --pulse-enable also
writes one pin: it takes the radio's enable (PG19) low for 100 ms while the
driver keeps asking, then puts it back. --lines asks what the chip drives on its
two UART outputs with the enable high and low: it turns PG7 and PG9, both inputs
to the SoC, into plain inputs for a moment, pulls them each way, reads them, and
restores pins and pulls. docs/BLUETOOTH.md explains the answers.
"""
import glob
import mmap
import os
import re
import sys
import time

UART = "/proc/tty/driver/serial"


def register(address, change=None):
    """Read a register, or with CHANGE write change(value) back to it."""
    fd = os.open("/dev/mem", (os.O_RDWR if change else os.O_RDONLY) | os.O_SYNC)
    try:
        protect = mmap.PROT_READ | (mmap.PROT_WRITE if change else 0)
        with mmap.mmap(fd, 4096, mmap.MAP_SHARED, protect, offset=address & ~4095) as m:
            with memoryview(m) as raw, raw.cast("I") as words:
                if change:
                    words[(address & 4095) // 4] = change(words[(address & 4095) // 4])
                return words[(address & 4095) // 4]
    finally:
        os.close(fd)


PG_DATA, ENABLE = 0x0300B0E8, 1 << 19


def pulse_enable():
    """PG18 beside it resets Wi-Fi, so only this bit may change."""
    try:
        register(PG_DATA, lambda v: v & ~ENABLE)
        time.sleep(0.1)
    finally:
        register(PG_DATA, lambda v: v | ENABLE)


CFG0, CFG1, PULL0 = 0x0300B0D8, 0x0300B0DC, 0x0300B0F4
# The chip's TX arrives on PG7 (our RX), its RTS on PG9 (our CTS).
LINES = (("chip TX on PG7", CFG0, 28, 7), ("chip RTS on PG9", CFG1, 4, 9))
UP, DOWN = 1, 2


def field(address, shift, width, value):
    """Change one field and leave its neighbours. Returns what it held."""
    mask = (1 << width) - 1
    old = register(address) >> shift & mask
    register(address, lambda v: v & ~(mask << shift) | value << shift)
    return old


def level(cfg, shift, pin):
    """high or low if the chip holds the line, floating if it follows us."""
    mux = field(cfg, shift, 4, 0)
    bias = None
    try:
        bias = field(PULL0, 2 * pin, 2, UP)
        seen = []
        for pull in (UP, DOWN):
            field(PULL0, 2 * pin, 2, pull)
            time.sleep(0.01)
            seen.append(register(PG_DATA) >> pin & 1)
    finally:
        try:
            if bias is not None:
                field(PULL0, 2 * pin, 2, bias)
        finally:
            field(cfg, shift, 4, mux)
    return {(1, 1): "high", (0, 0): "low", (1, 0): "floating"}.get(tuple(seen), "unsteady")


def lines():
    found = {}
    try:
        for state, value in (("high", ENABLE), ("low", 0)):
            register(PG_DATA, lambda v: v & ~ENABLE | value)
            time.sleep(0.6)
            for name, cfg, shift, pin in LINES:
                found[state, name] = level(cfg, shift, pin)
                print(f"enable {state}: {name} is {found[state, name]}")
    finally:
        register(PG_DATA, lambda v: v | ENABLE)
    high, low = ([found[state, name] for name, *_ in LINES] for state in ("high", "low"))
    if high == low == ["floating"] * 2:
        return "the chip drives neither line: its Bluetooth half is off, or not wired here"
    if high == ["high", "low"] and low != high:
        return "the Bluetooth half is awake and obeys the enable: look at what we send"
    if high == low:
        return "the enable changes nothing: it does not reach the chip"
    return "the chip reacts to the enable but is not ready to talk"


def line_rate(seconds=2):
    """The rate the driver really sends at. Its sync is 8 bytes of 11 bits, so
    time how long the UART's busy flag (USR bit 0) stays up. Reading it changes
    nothing."""
    fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
    try:
        with mmap.mmap(fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ, offset=0x05000000) as m:
            with memoryview(m) as raw, raw.cast("I") as words:
                runs, since, clock = [], None, time.perf_counter
                was = words[0x47C // 4] & 1
                end = clock() + seconds
                while clock() < end:
                    busy, now = words[0x47C // 4] & 1, clock()
                    if busy and not was:
                        since = now
                    elif was and not busy and since is not None:
                        runs.append(now - since)
                    was = busy
    finally:
        os.close(fd)
    if not runs:
        return "never saw one whole send: busy stayed " + ("up" if was else "down")
    middle = sorted(runs)[len(runs) // 2]
    rate = 88 / middle
    return (f"{len(runs)} sends, middle one {middle * 1000:.2f} ms: {rate:.0f} baud, "
            + ("as asked" if 90000 < rate < 140000 else "NOT the 115200 asked for"))


def adapter():
    return os.path.exists("/sys/class/bluetooth/hci0")


def uart():
    line = re.search(r"^1: .*$", open(UART).read(), re.M)[0]
    return line, {k: int(v) for k, v in re.findall(r"\b(tx|rx|fe|pe|brk):(\d+)", line)}


# What the kernel should have set (sun50i-h616 pins, RTC clock, 8250).
REGISTERS = (
    ("PG6-7 are UART1 TX and RX", 0x0300B0D8, 0xFF000000, 0x22000000),
    ("PG8-9 are RTS and CTS, PG10 is the 32 kHz output", 0x0300B0DC, 0xFFF, 0x322),
    ("PG17-19 (wake, Wi-Fi reset, Bluetooth enable) are outputs", 0x0300B0E0, 0xFFF0, 0x1110),
    ("PG17-19 are high", 0x0300B0E8, 0xE0000, 0xE0000),
    ("PG6-9 have pull-ups", 0x0300B0F4, 0xFF000, 0x55000),
    ("PG pins use 1.8 V", 0x0300B340, 0x40, 0x40),
    ("the 32 kHz output is on", 0x07000060, 0x1, 0x1),
    ("UART1 is 8 bits, even parity", 0x0500040C, 0x7F, 0x1B),
)


def watch(seconds):
    """Wait, noting when anything arrives: a glitch comes with the pulse, an
    answer keeps coming."""
    start, (_, last) = time.monotonic(), uart()
    while time.monotonic() - start < seconds:
        time.sleep(0.05)
        _, now = uart()
        new = [f"{k} +{now[k] - last.get(k, 0)}" for k in ("rx", "fe", "pe", "brk")
               if now.get(k, 0) != last.get(k, 0)]
        if new:
            print(f"  {time.monotonic() - start:4.2f} s:", *new)
        last = now


def verdict(seconds, before, after, line):
    """Judge only what arrived while watching. A few bad bytes from power-up
    stay in the counters for the whole boot."""
    sent, got = (after[k] - before[k] for k in ("tx", "rx"))
    print(f"sent {sent} and received {got} bytes in {seconds} s (a chip that never answers: about "
          f"{80 * seconds} and 0)")
    # An answer to one sync is 8 bytes; the pin toggling makes one or two.
    if got >= 8:
        bad = sum(after.get(k, 0) - before.get(k, 0) for k in ("fe", "pe", "brk"))
        return "the chip talks, but the bytes are damaged: baud rate or parity" if bad else \
            "the chip talks: look at the H5 handshake, not at power"
    if got:
        print(f"{got} bytes are too few for an answer: line noise")
    if not sent:
        return "the driver stopped sending: look at the kernel, not at the chip"
    if "CTS" in line:
        return "the chip is silent, though CTS reads asserted (an unpowered line can too)"
    return "the chip is silent and does not hold CTS: probably off, in reset or without a clock"


def main():
    print("hci0:", adapter(),
          " driver:", [os.path.basename(os.readlink(p)) for p in glob.glob("/sys/bus/serial/devices/serial0-0/driver")])
    line, before = uart()
    time.sleep(5)
    line, after = uart()
    print(line)
    print("=>", verdict(5, before, after, line))
    for what, address, mask, want in REGISTERS:
        value = register(address)
        print("ok  " if value & mask == want else "BAD ", f"{what} ({address:#010x} = {value:#010x})")
    # Read-only: what the driver left the UART's clock and control lines at.
    print(f"APB2 {register(0x03001524):#010x}  UART1 MCR {register(0x05000410):#04x}")
    if not adapter():
        print("line:", line_rate())
    try:
        print(open("/sys/kernel/debug/dmaengine/summary").read().strip() or "no DMA channel in use")
    except OSError:
        print("DMA channels unknown (no debugfs)")
    for d in sorted(glob.glob("/sys/class/regulator/*")):
        def get(name):
            try:
                return open(f"{d}/{name}").read().strip()
            except OSError:
                return "-"
        if get("name") in ("vcc-wifi", "avcc", "aldo3"):
            print(get("name"), get("state"), get("microvolts"), "users", get("num_users"))
    if "--lines" in sys.argv[1:]:
        if adapter():
            print("hci0 is there, so the lines are in use")
            return
        print("=>", lines())
    if "--pulse-enable" in sys.argv[1:]:
        if adapter():
            print("hci0 is there, so there is nothing to pulse for")
            return
        _, before = uart()
        pulse_enable()
        watch(5)
        line, after = uart()
        print("after pulsing the enable pin:")
        print("=>", "hci0 appeared: the chip needed a later enable" if adapter()
              else verdict(5, before, after, line))


if __name__ == "__main__":
    main()
