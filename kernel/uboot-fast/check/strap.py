#!/usr/bin/env python3
"""Read the RAM type strap from Linux, as root. Writes nothing to the card.

Requests PH6, PH7, PH8 and PH10 as inputs with their pull-ups, waits
boot0's 5 ms and reads them. The SPL decides on PH6 alone. Anbernic's boot0
takes set PH6 | PH7 << 1 | PH8 << 2 | PH10 << 3: 14 is its LPDDR3 set, 15 its
LPDDR4 set, 1 to 13 a DDR3 set (docs/LPDDR3.md). Linux refuses the request if
anything owns a pin. None has a user in birdOS. Run on a unit whose RAM type is
known before trusting the strap SPL.
"""
import fcntl
import glob
import os
import struct
import sys
import time

GET_CHIPINFO, GET_LINE, GET_VALUES = 0x8044B401, 0xC250B407, 0xC010B40E
INPUT, PULL_UP = 1 << 2, 1 << 8
PINS = {"PH6": 7 * 32 + 6, "PH7": 7 * 32 + 7, "PH8": 7 * 32 + 8, "PH10": 7 * 32 + 10}
BOOT0_SETS = {14: "LPDDR3", 15: "LPDDR4", 0: "LPDDR4"}  # 0 keeps the header set, LPDDR4
# struct gpio_v2_line_request: offsets, consumer, flags, no attributes,
# up to 64 lines, then the returned descriptor.
REQUEST = struct.Struct("<64I32sQI20x240x2I20xi")


def main():
    for path in sorted(glob.glob("/dev/gpiochip*")):
        chip = os.open(path, os.O_RDWR | os.O_CLOEXEC)
        info = bytearray(68)
        fcntl.ioctl(chip, GET_CHIPINFO, info)
        if info[32:64].startswith(b"300b000.pinctrl\0"):
            break
        os.close(chip)
    else:
        sys.exit("no H700 pin controller here")
    offsets = list(PINS.values())
    request = bytearray(REQUEST.pack(*offsets, *[0] * (64 - len(offsets)), b"ram-strap",
                                     INPUT | PULL_UP, 0, len(offsets), 0, 0))
    fcntl.ioctl(chip, GET_LINE, request)
    line = REQUEST.unpack(request)[-1]
    time.sleep(0.005)
    values = bytearray(struct.pack("<2Q", 0, (1 << len(offsets)) - 1))
    fcntl.ioctl(line, GET_VALUES, values)
    bits = struct.unpack("<2Q", values)[0]
    high = bits & 1
    print(f"PH6 {'high: LPDDR4' if high else 'low: LPDDR3'}")
    pins = ", ".join(f"{name} {'high' if bits >> i & 1 else 'low'}" for i, name in enumerate(PINS))
    kind = BOOT0_SETS.get(bits, "DDR3")
    print(f"boot0 set {bits} ({pins}): {kind}")
    if kind != ("LPDDR4" if high else "LPDDR3"):
        print("STOP: the SPL and Anbernic's boot0 would pick different RAM types")
    for path in glob.glob("/sys/class/regulator/regulator.*/name"):
        with open(path) as name:
            if name.read().strip() == "vdd-dram":
                with open(path[:-4] + "microvolts") as volts:
                    print("vdd-dram", volts.read().strip(), "uV")


if __name__ == "__main__":
    main()
