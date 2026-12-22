#!/usr/bin/env python3
"""Check kernel/uboot-fast/check/boot0-dram.py on synthetic boot0 headers.

No Allwinner bytes: each fixture is a zeroed 64 KiB file with only the
eGON.BT0 magic, a header set and a DRAM.ext block laid out as Anbernic's H700
boot0 lays them out (see the tool's docstring and docs/LPDDR3.md).
"""
import pathlib
import struct
import subprocess
import sys
import tempfile

FAST = pathlib.Path(__file__).resolve().parents[2] / "uboot-fast"
TOOL = FAST / "check/boot0-dram.py"
FIELDS = ("clk type dx_odt dx_dri ca_dri odt_en para1 para2 mr0 mr1 mr2 mr3 mr4 mr5 mr6 "
          "mr11 mr12 mr13 mr14 mr16 mr17 mr22 tpr0 tpr1 tpr2 tpr3 tpr6 tpr10 tpr11 tpr12 "
          "tpr13 tpr14").split()

LPDDR4 = dict(clk=672, type=8, dx_odt=0x08080808, dx_dri=0x0E0E0E0E, ca_dri=0x0E0E,
              odt_en=0x7887BBBB, tpr2=1, tpr6=0x40808080, tpr10=0x402F6633,
              tpr11=0x1B1F1E1C, tpr12=0x06060606)
# The values the SPL's lpddr3_para must hold, written out independently.
OURS_LPDDR3 = dict(clk=672, type=7, dx_odt=0x06060606, dx_dri=0x0D0D0D0D, ca_dri=0x1919,
                   odt_en=0x9988EEEE, tpr2=1, tpr6=0x2FB08080, tpr10=0x402F4489,
                   tpr11=0x10121013, tpr12=0x0D0E0D0E)
DDR3 = dict(clk=792, type=3, dx_odt=0x08080808, dx_dri=0x0E0E0E0E, ca_dri=0x0E0E, odt_en=1,
            tpr6=0x33808080, tpr10=0xF83438)


def pack(values):
    return struct.pack("<32I", *(values.get(f, 0) for f in FIELDS))


def boot0(header, sets=None, mode=1, offset=0):
    data = bytearray(offset + 65536)
    base = offset
    data[base + 4:base + 12] = b"eGON.BT0"
    data[base + 0x38:base + 0xB8] = pack(header)
    if sets is not None:
        data[base + 0x348:base + 0x350] = b"DRAM.ext"
        data[base + 0x350] = mode
        for i, pin in enumerate((6, 7, 8, 10)):
            data[base + 0x354 + 8 * i:base + 0x35C + 8 * i] = bytes((8, pin, 0, 1, 0xFF, 0xFF, 0, 0))
        for index, values in sets.items():
            start = base + 0x374 + 128 * (index - 1)
            data[start:start + 128] = pack(values)
    return bytes(data)


def run(tmp, name, data):
    path = tmp / name
    path.write_bytes(data)
    result = subprocess.run([sys.executable, "-B", TOOL, path], capture_output=True, text=True)
    return result.returncode, result.stdout + result.stderr


def expect(condition, message, output):
    if not condition:
        print("FAIL:", message)
        print(output)
        raise SystemExit(1)
    print("ok -", message)


def main():
    with tempfile.TemporaryDirectory() as name:
        tmp = pathlib.Path(name)
        sets = {i: DDR3 for i in range(1, 14)}
        sets[14] = dict(OURS_LPDDR3)
        sets[15] = LPDDR4

        code, out = run(tmp, "same.bin", boot0(LPDDR4, sets))
        expect(code == 0 and "LPDDR3: lpddr3_para (0110) matches boot0 set 14" in out,
               "lpddr3_para in 0110 holds the values written out here", out)
        expect("chosen when PH6 low, PH7 high, PH8 high, PH10 high" in out,
               "set 14 is named with its strap pins", out)
        expect("sets 1-13: DDR3" in out, "identical sets are grouped", out)

        sets[14] = dict(OURS_LPDDR3, tpr11=0x0E0E0F0E, tpr12=0x0F10110F)
        code, out = run(tmp, "seeds.bin", boot0(LPDDR4, sets))
        expect(code == 0 and out.count("boot0 trains this") == 2,
               "different trained delays are reported but do not fail", out)

        sets[14] = dict(OURS_LPDDR3, dx_dri=0x0C0C0C0C)
        code, out = run(tmp, "drive.bin", boot0(LPDDR4, sets))
        expect(code == 1 and "dx_dri" in out, "a different drive strength fails", out)

        code, out = run(tmp, "card.img", boot0(LPDDR4, {15: LPDDR4}, offset=8192))
        expect("boot0 at byte 8192" in out and "LPDDR3: boot0 has no set" in out,
               "a card image is read at 8 KiB", out)

        code, out = run(tmp, "off.bin", boot0(dict(LPDDR4, tpr6=0x42808080), {i: DDR3 for i in range(1, 16)}, mode=0))
        expect(code == 0 and "strap selection is off" in out,
               "a boot0 without strap selection is reported, trained header vref is soft", out)

        code, out = run(tmp, "empty.bin", bytes(65536))
        expect(code != 0 and "no eGON.BT0 header" in out, "a file without boot0 is refused", out)


if __name__ == "__main__":
    main()
