#!/usr/bin/env python3
"""Deep sleep trial on a handheld, as root (docs/DEEP_SLEEP.md). Never on C.

  sleep-trial.py status          what the loader offers and what the stub last left
  sleep-trial.py run [N] [SECS]  sleep N times (1) for SECS (10), woken by the clock

`run` checks a block of memory over each sleep and times the wake from the
interrupt to userspace. It writes nothing to a card. The cable may stay in: the
charger is stopped first, and the battery must be well under the 70% cap.
"""
import ctypes
import glob
import hashlib
import mmap
import os
import statistics
import struct
import sys
import time

SYS = "/sys"
BATTERY = "/class/power_supply/battery/"
MIB = 64


def path(name):
    found = sorted(glob.glob(SYS + name))
    if not found:
        sys.exit(f"missing {name}")
    return found[0]


def read(name):
    with open(path(name)) as file:
        return file.read().strip()


def write(name, text):
    with open(path(name), "w") as file:
        file.write(text)


def ticks():
    """The 24 MHz ARM counter, which the stub also reads at the wake."""
    code = mmap.mmap(-1, mmap.PAGESIZE, prot=mmap.PROT_READ | mmap.PROT_WRITE | mmap.PROT_EXEC)
    code.write(struct.pack("<3I", 0xD5033FDF, 0xD53BE040, 0xD65F03C0))  # isb; mrs x0, cntvct_el0; ret
    return ctypes.CFUNCTYPE(ctypes.c_uint64)(ctypes.addressof(ctypes.c_char.from_buffer(code))), code


def stub():
    """RTC words at 0x07000100. They outlast a restart, so they also explain a failed wake."""
    with open(path("/class/rtc/rtc0/device/nvmem*/nvmem"), "rb") as file:
        words = struct.unpack("<16I", file.read(64))
    return dict(stage=words[3], irq=words[4], tick=words[5], awaited=words[8], failed=words[13],
                info=words[14], result=words[15])


def show(state):
    return " ".join(f"{name}={value:#x}" for name, value in state.items())


def charging_allowed(text):
    return "[auto]" in text or text == "auto"


def once(seconds, clock):
    block = bytearray(os.urandom(1 << 20) * MIB)
    before = hashlib.sha256(block).digest()
    events = read("/power/wakeup_count")
    write("/power/mem_sleep", "deep")
    write("/class/rtc/rtc0/wakealarm", "0")
    write("/class/rtc/rtc0/wakealarm", f"+{seconds}")
    # If RAM came back damaged, as little as possible should be waiting to reach a card.
    os.sync()
    asleep = time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()
    write("/power/wakeup_count", events)
    write("/power/state", "mem")
    awake = clock()
    asleep = time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic() - asleep
    state = stub()
    if hashlib.sha256(block).digest() != before:
        sys.exit(f"STOP: memory changed over the sleep. {show(state)}")
    if state["stage"] != 0x70:
        sys.exit(f"STOP: the stub did not finish. {show(state)}")
    return ((awake - state["tick"]) & 0xFFFFFFFF) / 24000, asleep, state


def main(arguments):
    command = arguments[0] if arguments else ""
    if command not in ("status", "run") or len(arguments) > 3:
        sys.exit(__doc__)
    modes = read("/power/mem_sleep")
    print("mem_sleep", modes)
    if command == "status":
        print(show(stub()))
        return
    count, seconds = (int(value) for value in (arguments[1:] + ["1", "10"][len(arguments) - 1:]))
    if count < 1 or not 5 <= seconds <= 60:
        sys.exit("count must be at least 1 and seconds 5 to 60")
    if "deep" not in modes:
        sys.exit("this loader offers no deep sleep")
    charger = read(BATTERY + "charge_behaviour")
    clock, _code = ticks()
    wakes = []
    try:
        for index in range(count):
            if not 20 <= int(read(BATTERY + "capacity")) <= 60:
                sys.exit("STOP: keep the battery between 20% and 60%")
            # bird-powerstate may allow charging again between two sleeps.
            write(BATTERY + "charge_behaviour", "inhibit-charge")
            if charging_allowed(read(BATTERY + "charge_behaviour")):
                sys.exit("STOP: the charger did not stop")
            took, asleep, state = once(seconds, clock)
            wakes.append(took)
            print(f"{index + 1}: slept {asleep:.1f} s, wake to userspace {took:.1f} ms, irq {state['irq']}", flush=True)
            time.sleep(2)
    finally:
        write("/class/rtc/rtc0/wakealarm", "0")
        if charging_allowed(charger):
            write(BATTERY + "charge_behaviour", "auto")
    print(f"wake to userspace: median {statistics.median(wakes):.1f} [{min(wakes):.1f}-{max(wakes):.1f}] ms, n={len(wakes)}")


if __name__ == "__main__":
    main(sys.argv[1:])
