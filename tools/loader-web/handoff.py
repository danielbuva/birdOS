# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare both EL2 exits against the input files and the resident secure image."""

import struct
from collections import Counter

from replay import sd, sha
from volume import ARCHIVE, FIRST, RESERVED, START, TREE

RESERVES = {
    "/reserved-memory/secmon@40000000": (0x40000000, 0x40000),
    "/reserved-memory/ramoops@58000000": (0x58000000, 0x20000),
}
WORD = ">QQ"


def reservations(blob):
    at = struct.unpack_from(">I", blob, 16)[0]
    while True:
        start, length = struct.unpack_from(WORD, blob, at)
        if not length:
            return
        yield start, length
        at += 16


def inspect(s):
    """No Linux instructions. Compare the bytes in memory just before entry."""
    incoming = sd.NODES(s.volume.files[TREE])[0]
    for path, (start, size) in RESERVES.items():
        reg = struct.pack(WORD, start, size)
        assert incoming[path]["reg"] == s.nodes[path]["reg"] == reg
    b = s.model
    assert sha(bytes(s.cpu.mem_read(0x40000000, 0x40000))) == b["0x40000000"]
    assert s.nodes["/memory"]["reg"] == struct.pack(WORD, 0x40000000, 0x80000000)
    assert s.handoff == [0x4FA00000, 0, 0, 0]
    assert s.chosen["bird,spl-ticks"] == struct.pack(">6Q", *s.marks[:6])
    entry = struct.unpack_from(">Q", s.chosen["bird,boot-ticks"], 8)[0]
    assert all(a < z for a, z in zip((0, *s.marks[:6]), (*s.marks[:6], entry)))
    assert s.chosen["bird,boot-safe"] == struct.pack(">II", 0, 1)
    assert s.chosen["bird,boot-cpu"][:16] == struct.pack(">IIII", 0, 40, 60, 0xB0003A00)
    assert s.pmic[0x83] == 60 and s.io[0x03001000] == 0xB8003A00
    assert s.io[0x030090B4] == 1
    assert b["entry_x"] == [0] * 31
    b["exit_x"] = [s.x(i) for i in range(31)]
    mask = (b["entry_sys"]["spsr_el3"] >> 6) & 15
    for _, _, reg, arg in s.control:
        if reg == "daifclr":
            mask &= ~arg
        elif reg == "daifset":
            mask |= arg
        else:
            assert reg != "daif"
    b["exit_daif"] = mask << 6
    reserve = list(reservations(s.tree))
    assert (s.archive, len(s.volume.files[ARCHIVE])) in reserve, reserve
    assert s.nodes["/soc/i2c@7081400/pmic@34"]["reg"] == struct.pack(">I", 0x34)
    # Hold the whole changed property value in the private log. The public
    # rows keep exact hashes even for synthetic counter vectors.
    diff = {}
    for path in sorted(set(incoming) | set(s.nodes)):
        before = incoming.get(path, {})
        after = s.nodes.get(path, {})
        for key in sorted(set(before) | set(after)):
            if before.get(key) != after.get(key):
                diff[path + "/" + key] = after[key].hex() if key in after else None
    b.update(
        reserve=reserve,
        changed=diff,
        tree_bytes=len(s.tree),
        control_tree_after=sha(bytes(s.cpu.mem_read(b["tree"], s.control_length))),
        io_out=dict(s.io),
        power_out=dict(s.pmic),
    )


def scalar(data, size=8):
    return [
        int.from_bytes(data[j : j + size], "big") for j in range(0, len(data), size)
    ]


def state(s, bird):
    from bird import COUNT, MMC, TARGET, WATCH

    def fn(name):
        return "bird-boot:" + name if bird else "proper:_start"

    exit = fn("leave")
    entry = "bl31:el3_exit"
    main = fn("boot")
    b = s.model

    def row(item, writer, reader, detail, site="", kind="data", n=1):
        return [kind, item, writer, reader, site, n, "", "recorded", detail]

    yield row(
        "EL2 entry",
        entry,
        fn("_start"),
        f"EL3 returned to {s.first[-1]:#x} in EL2h. Saved status {b['entry_sys']['spsr_el3']:#x}, secure control {b['entry_sys']['scr_el3']:#x}. Initial x0 through x30 all zero in the model.",
        hex(s.first[1]),
    )
    if bird:
        alias, source, length = s.text.copy
        yield row(
            "executed copy",
            fn("go"),
            exit,
            f"Only the {length} byte exit routine runs from its copy at {alias:#x}. Linked at {source:#x}.",
            hex(alias),
            kind="handoff",
        )
        amount = sum(n * 512 for _, _, _, n in s.requests)
        yield row(
            "card reader",
            fn("card_read"),
            "linux:entry",
            f"{len(s.requests)} card commands, {amount} sector bytes, {len(s.pieces)} DMA descriptors. No card identification in EL2.",
            hex(MMC),
            kind="handoff",
            n=len(s.requests),
        )

    sectors = Counter()
    for _, _, lba, count in s.requests:
        sectors.update(range(lba, lba + count))
    expected = Counter()
    for origin, size in s.volume.locations.values():
        expected.update(range(origin, origin + size))
    assert not expected - sectors
    extra = sectors - expected
    kernel_start = s.volume.locations["KERNEL"][0]
    boot = sum(n for lba, n in extra.items() if lba < FIRST + RESERVED)
    fat = sum(n for lba, n in extra.items() if FIRST + RESERVED <= lba < START)
    directories = sum(n for lba, n in extra.items() if START <= lba < START + 8)
    duplicate = extra[kernel_start]
    assert sum(extra.values()) == boot + fat + directories + duplicate
    assert (boot, fat, directories, duplicate) == (
        (8, 56, 8, 1) if bird else (2, 54, 8, 0)
    )
    yield row(
        "card sectors",
        fn("card_read"),
        "hardware:card",
        f"{sum(sectors.values())} sectors in {len(s.requests)} reads. {sum(expected.values())} file sectors, {boot} partition or boot area, {fat} allocation table, {directories} directory, {duplicate} duplicate kernel sector. Each sector is 512 bytes.",
        hex(MMC),
        kind="handoff",
        n=len(s.requests),
    )
    if "sram_reads" in b:
        reads = b["sram_reads"]
        marks = [r for r in reads if 0x20068 <= r[2] < 0x200A0]
        assert marks
        yield row(
            "first-stage marks",
            entry,
            s.text.owner[marks[0][1]] if bird else main,
            "Six 64-bit samples and the completion word. Reported as /chosen/bird,spl-ticks. First read at "
            + hex(marks[0][1])
            + ".",
            "0x20068",
            n=len(marks),
        )
        size = [r for r in reads if r[2] <= 0x20024 < r[2] + r[3]]
        if size:
            value = size[0][-1] >> ((0x20024 - size[0][2]) * 8) & 0xFFFFFFFF
            yield row(
                "RAM size word",
                entry,
                main,
                f"SPL header says {value} MiB. First read at {size[0][1]:#x}.",
                "0x20024",
                n=len(size),
            )
        else:
            yield row(
                "RAM size word",
                entry,
                "unknown",
                "No EL2 read of SPL's 0x20024 word in this run."
                + (
                    " Two writes then two reads at 0x4f000000 and 0x8f000000 returned distinct words."
                    if bird
                    else ""
                ),
                "0x20024",
                kind="unread",
                n=0,
            )
    yield row(
        "secure memory",
        entry,
        "bl31:entry",
        f"0x40000000..0x40040000 unchanged across EL2. SHA-256 {b['0x40000000']}. No EL2 call back into BL31.",
        "0x40000000",
    )
    yield row(
        "control tree",
        entry,
        fn("_start"),
        f"BL31 packed {s.control_length} bytes at {b['tree']:#x}, SHA-256 {b['packed']}. Hash at Linux entry {b['control_tree_after']}. Linux gets a separate tree.",
        hex(b["tree"]),
    )
    yield row(
        "Linux entry",
        exit,
        "linux:entry",
        f"Branch to {TARGET:#x} at EL2h, x0 = {s.x(0):#x}, x1 through x3 = 0. DAIF = {b['exit_daif']:#x}. SCTLR_EL2 = {s.sys['sctlr_el2']:#x}. No Linux instruction run.",
        "0x4bff00f4" if bird else hex(s.branch[1]),
    )
    yield row(
        "Linux entry scratch registers",
        exit,
        "linux:entry",
        "Model snapshot only. No use by Linux assumed. "
        + ", ".join(f"x{i} = {b['exit_x'][i]:#x}" for i in range(4, 31))
        + ".",
    )
    yield row(
        "EL2 system controls",
        exit,
        "linux:entry",
        "Exit values in the model. "
        + ", ".join(
            k + " = " + (hex(s.sys[k]) if k in s.sys else "unknown")
            for k in (
                "hcr_el2",
                "cptr_el2",
                "vbar_el2",
                "ttbr0_el2",
                "tcr_el2",
                "mair_el2",
            )
        )
        + ".",
    )
    yield row(
        "Image",
        fn("unpack"),
        "linux:entry",
        f"{len(s.volume.image)} bytes match the independently decoded kernel. SHA-256 {b['image_out']}.",
        hex(TARGET),
    )
    init = len(s.volume.files[ARCHIVE])
    yield row(
        "initramfs",
        fn("file_read"),
        "linux:entry",
        f"{s.archive:#x}..{s.archive + init:#x}, {init} bytes match the input. SHA-256 {b['archive_out']}.",
        hex(s.archive),
    )
    yield row(
        "device tree",
        main,
        "linux:entry",
        f"Build 15 dtb.img with changes listed below. {len(s.tree)} bytes, SHA-256 {b['tree_out']}. End addresses exclusive.",
        hex(s.x(0)),
    )
    for start, length in b["reserve"]:
        yield row(
            "tree reservation",
            main,
            "linux:entry",
            f"Reserve {length} bytes, end {start + length:#x}.",
            hex(start),
        )
    for path, (start, size) in RESERVES.items():
        yield row(
            path,
            main,
            "linux:entry",
            f"Unchanged. Range {start:#x}..{start + size:#x}.",
            hex(start),
        )
    for path, value in b["changed"].items():
        writer = main
        if value is None:
            yield row(path, writer, "linux:entry", "Deleted.", kind="tree")
            continue
        data = bytes.fromhex(value)
        key = path.rsplit("/", 1)[-1]
        if key in ("bird,boot-panel", "bird,awake-ms", "regulator-boot-on"):
            writer = fn(
                "bird_panel_fdt" if key == "bird,boot-panel" else "bird_panel_mark"
            )
        if key == "bird,boot-cpu":
            writer = fn("cpu_report")
        if key in ("bootargs", "device_type", "bird,boot-loader", "u-boot,version"):
            note = data.rstrip(b"\0").decode()
        elif key == "bird,boot-cpu":
            note = f"Status, old and new voltage codes and loop register {scalar(data[:16], 4)} plus four model counter samples."
        elif key == "bird,boot-panel":
            note = f"Panel state {scalar(data)[0]}, four model counter fields, {scalar(data)[-1]} steps."
        elif key == "bird,boot-safe":
            note = "Safe mode and unfinished count " + str(scalar(data, 4)) + "."
        elif key == "bird,boot-file-bytes":
            note = (
                "Selector, kernel, archive, tree, extra file "
                + str(scalar(data))
                + " bytes."
            )
        elif key == "bird,spl-ticks":
            note = "Six ordered SRAM marks at 0x20068, all before the EL2 sample. Synthetic tokens."
        elif key == "bird,boot-ticks":
            note = (
                f"Frequency {scalar(data)[0]} Hz plus {len(data) // 8 - 1} model slots."
            )
        elif key == "bird,awake-ms":
            note = "Synthetic counter field only. No device time established."
        elif not data:
            note = "Boolean present."
        elif len(data) <= 16:
            note = ", ".join(hex(q) for q in scalar(data)) + "."
        else:
            note = "Diagnostic vector in the model."
        yield row(
            path,
            writer,
            "linux:entry",
            f"{note} {len(data)} bytes, SHA-256 {sha(data)}.",
            kind="tree",
        )
    for addr, item, writer in (
        (COUNT, "unfinished count", "boot"),
        (WATCH + 0x14, "watchdog reset scope", "boot"),
        (WATCH + 0x18, "watchdog mode", "boot"),
        (WATCH + 0x10, "watchdog reload", "boot"),
        (0x03001000, "processor loop", "cpu_clock"),
        (0x03001500, "processor source", "cpu_clock"),
        (0x03001830, "card clock", "card_read"),
        (MMC, "card control", "card_read"),
        (MMC + 4, "card clock gate", "card_read"),
        (MMC + 12, "card width", "card_read"),
        (MMC + 0x80, "card DMA", "card_read"),
        (0x0300B124, "port I mode", "boot"),
        (0x0300B130, "port I data", "boot"),
    ):
        changes = [(pc, v) for _, pc, op, a, _, v in s.mmio if op == "W" and addr == a]
        key = fn(writer) if changes else entry
        if changes and bird:
            key = s.text.owner[changes[-1][0]]
        if addr not in s.io:
            continue
        first = hex(b["io"][addr]) if addr in b["io"] else "unknown"
        detail = f"Register {addr:#x}. Entry {first}, exit {s.io[addr]:#x}."
        if changes:
            detail += f" Last write {changes[-1][1]:#x} at {changes[-1][0]:#x}."
        else:
            detail += " Inherited without an EL2 write."
        yield row(
            item, key, "linux:entry", detail, hex(addr), kind="handoff", n=len(changes)
        )
    yield row(
        "processor supply",
        fn("cpu_voltage"),
        "linux:entry",
        f"AXP717 register 0x83 from {b['power'][0x83]} to {s.pmic[0x83]}. Model acknowledged readback.",
        "0x83",
        kind="handoff",
    )
