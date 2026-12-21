#!/usr/bin/env python3
"""Read the RAM type strap from Linux, as root. Writes nothing to the card.

Requests PH6 as an input with its pull-up, waits boot0's 5 ms and reads it.
Linux refuses the request if anything owns the pin. The pin has no user in
birdOS. Run on a unit whose RAM type is known before trusting the strap SPL.
"""
import fcntl
import glob
import os
import struct
import sys
import time

GET_CHIPINFO, GET_LINE, GET_VALUES = 0x8044B401, 0xC250B407, 0xC010B40E
INPUT, PULL_UP = 1 << 2, 1 << 8
PH6 = 7 * 32 + 6
# struct gpio_v2_line_request: offsets, consumer, flags, no attributes,
# one line, then the returned descriptor.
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
    request = bytearray(REQUEST.pack(PH6, *[0] * 63, b"ram-strap", INPUT | PULL_UP, 0, 1, 0, 0))
    fcntl.ioctl(chip, GET_LINE, request)
    line = REQUEST.unpack(request)[-1]
    time.sleep(0.005)
    values = bytearray(struct.pack("<2Q", 0, 1))
    fcntl.ioctl(line, GET_VALUES, values)
    high = values[0] & 1
    print(f"PH6 {'high: LPDDR4' if high else 'low: LPDDR3'}")
    for path in glob.glob("/sys/class/regulator/regulator.*/name"):
        with open(path) as name:
            if name.read().strip() == "vdd-dram":
                with open(path[:-4] + "microvolts") as volts:
                    print("vdd-dram", volts.read().strip(), "uV")


if __name__ == "__main__":
    main()
