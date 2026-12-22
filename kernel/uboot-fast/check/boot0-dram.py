#!/usr/bin/env python3
"""Compare the DRAM settings in an Anbernic boot0 with the loader's.

    boot0-dram.py BOOT0_OR_CARD [--patch 0110-lpddr3-strap.patch] [--config base.config]

Reads a boot0 file, a card image or a card in a reader. Finds the eGON.BT0
header at byte 0, 8 KiB, 128 KiB or 256 KiB, prints the header set and the
DRAM.ext strap sets, then compares the LPDDR3 (type 7) and LPDDR4 (type 8)
sets with the SPL's `lpddr3_para` (from 0110) and base.config. Reads only.

Layout (Anbernic's H700 boot0, libdram V0.651): 32 words of dram_para at
header + 0x38; "DRAM.ext" at + 0x348 with a mode byte (1 = GPIO), four pin
records from + 0x354 and 15 sets of 32 words from + 0x374. With mode 1 boot0
reads PH6, PH7, PH8 and PH10 with the pull-up and takes set
PH6 | PH7 << 1 | PH8 << 2 | PH10 << 3; 0 keeps the header set. Exit status 1
when a field that mainline uses differs, other than the ones boot0 trains
(tpr11 and tpr12, and tpr6 in the header).
"""
import argparse
import pathlib
import re
import struct
import sys

HERE = pathlib.Path(__file__).resolve().parent
FIELDS = ("clk type dx_odt dx_dri ca_dri odt_en para1 para2 mr0 mr1 mr2 mr3 mr4 mr5 mr6 "
          "mr11 mr12 mr13 mr14 mr16 mr17 mr22 tpr0 tpr1 tpr2 tpr3 tpr6 tpr10 tpr11 tpr12 "
          "tpr13 tpr14").split()
# The fields of U-Boot's struct dram_para (H616). Geometry and mode registers
# are not among them: mainline detects the first and hardcodes the second.
MAINLINE = ("clk", "type", "dx_odt", "dx_dri", "ca_dri", "odt_en",
            "tpr0", "tpr1", "tpr2", "tpr3", "tpr6", "tpr10", "tpr11", "tpr12")
# Static bit delays in mainline. boot0 trains them on every cold start and
# writes the result back to its header, so a set holds only starting values.
SEEDS = ("tpr11", "tpr12")
# Also trained and written back: a header's PHY vref.
HEADER_SEEDS = SEEDS + ("tpr6",)
TYPES = {3: "DDR3", 4: "DDR4", 7: "LPDDR3", 8: "LPDDR4"}
OFFSETS = (0, 8192, 128 * 1024, 256 * 1024)


def find_boot0(path):
    with open(path, "rb") as card:
        for offset in OFFSETS:
            card.seek(offset)
            data = card.read(65536)
            if data[4:12] == b"eGON.BT0" and len(data) >= 0x374 + 15 * 128:
                return offset, data
    sys.exit(f"{path}: no eGON.BT0 header at {', '.join(map(str, OFFSETS))}")


def words(data, offset):
    return dict(zip(FIELDS, struct.unpack_from("<32I", data, offset)))


def boot0_sets(data):
    header = words(data, 0x38)
    ext = {"mode": None, "pins": [], "sets": {}}
    if data[0x348:0x350] == b"DRAM.ext":
        ext["mode"] = data[0x350]
        for i in range(4):
            port, pin, _, pull = data[0x354 + 8 * i:0x358 + 8 * i]
            if port:
                ext["pins"].append((f"P{chr(ord('A') + port - 1)}{pin}", pull))
        for i in range(15):
            values = words(data, 0x374 + 128 * i)
            if values["clk"]:
                ext["sets"][i + 1] = values
    return header, ext


def loader_sets(patch, config):
    cfg = {}
    for line in pathlib.Path(config).read_text().splitlines():
        match = re.match(r"CONFIG_(DRAM_SUNXI_\w+|DRAM_CLK)=(0x[0-9a-fA-F]+|\d+)$", line)
        if match:
            cfg[match.group(1)] = int(match.group(2), 0)
    lpddr4 = {"clk": cfg["DRAM_CLK"], "type": 8}
    for field in MAINLINE[2:]:
        lpddr4[field] = cfg.get("DRAM_SUNXI_" + field.upper(), 0)
    text = pathlib.Path(patch).read_text()
    body = re.search(r"lpddr3_para = \{\n(.*?)\n\+\};", text, re.S)
    if not body:
        sys.exit(f"{patch}: no lpddr3_para")
    lpddr3 = {field: 0 for field in MAINLINE}
    lpddr3.update(clk=cfg["DRAM_CLK"], type=7)
    for field, value in re.findall(r"\.(\w+) = (0x[0-9a-fA-F]+|\d+),", body.group(1)):
        lpddr3[field] = int(value, 0)
    return {7: lpddr3, 8: lpddr4}


def show(name, values):
    kind = TYPES.get(values["type"], f"type {values['type']}")
    used = " ".join(f"{f}={values[f]:#x}" for f in MAINLINE[2:])
    print(f"{name}: {kind} {values['clk']} MHz {used} "
          f"para1={values['para1']:#x} para2={values['para2']:#x} "
          f"mr1={values['mr1']:#x} mr2={values['mr2']:#x} mr3={values['mr3']:#x} "
          f"tpr13={values['tpr13']:#x}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("source")
    parser.add_argument("--patch", default=HERE.parent / "optional/0110-lpddr3-strap.patch")
    parser.add_argument("--config", default=HERE.parent / "base.config")
    args = parser.parse_args()

    offset, data = find_boot0(args.source)
    header, ext = boot0_sets(data)
    print(f"boot0 at byte {offset}")
    show("header", header)
    if ext["mode"] is None:
        print("no DRAM.ext: boot0 always uses the header set")
    else:
        pins = ", ".join(f"{name}{' pull-up' if pull == 1 else ''}" for name, pull in ext["pins"])
        print(f"DRAM.ext mode {ext['mode']}{' (GPIO)' if ext['mode'] == 1 else ''}: {pins or 'no pins'}")
        if ext["mode"] != 1:
            print("strap selection is off: boot0 always uses the header set")
        names = [name for name, _ in ext["pins"]]
        groups = []
        for index, values in ext["sets"].items():
            if groups and groups[-1][1] == values and groups[-1][0][-1] == index - 1:
                groups[-1][0].append(index)
            else:
                groups.append(([index], values))
        for indexes, values in groups:
            label = f"set {indexes[0]}" if len(indexes) == 1 else f"sets {indexes[0]}-{indexes[-1]}"
            show(label, values)
            if len(indexes) == 1 and len(names) == 4:
                pins = ", ".join(f"{n} {'high' if indexes[0] >> i & 1 else 'low'}"
                                 for i, n in enumerate(names))
                print(f"  chosen when {pins}")

    candidates = {7: [], 8: []}
    if ext["mode"] == 1:
        for index, values in ext["sets"].items():
            if values["type"] in candidates:
                candidates[values["type"]].append((f"set {index}", values))
    if header["type"] in candidates:
        candidates[header["type"]].append(("header", header))

    status = 0
    for kind, ours in loader_sets(args.patch, args.config).items():
        name = "lpddr3_para (0110)" if kind == 7 else "base.config"
        if not candidates[kind]:
            print(f"{TYPES[kind]}: boot0 has no set to compare with {name}")
            continue
        label, theirs = candidates[kind][0]
        soft = HEADER_SEEDS if label == "header" else SEEDS
        diffs = [f for f in MAINLINE if ours[f] != theirs[f]]
        hard = [f for f in diffs if f not in soft]
        if not diffs:
            print(f"{TYPES[kind]}: {name} matches boot0 {label}")
        for f in diffs:
            note = " (boot0 trains this; mainline uses it as given)" if f in soft else ""
            print(f"{TYPES[kind]}: {f} {name} {ours[f]:#x}, boot0 {label} {theirs[f]:#x}{note}")
        if hard:
            status = 1
    sys.exit(status)


if __name__ == "__main__":
    main()
