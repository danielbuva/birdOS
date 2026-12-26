#!/usr/bin/env python3
"""HDMI-off DTB tool: round trip on a synthetic tree, and on the real DTB during boot-test."""

from __future__ import annotations

import hashlib
import importlib.util
import struct
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "kernel/rocknix/trim/make-hdmi-off-dtb.py"
spec = importlib.util.spec_from_file_location("hdmi_dtb", TOOL)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def build_fdt() -> bytes:
    strings = b"compatible\0status\0"
    off = {b"compatible": 0, b"status": 11}

    def prop(name: bytes, value: bytes) -> bytes:
        return struct.pack(">III", 3, len(value), off[name]) + tool.pad4(value)

    def node(name: str, props: list[bytes], children: list[bytes] = ()) -> bytes:
        return (struct.pack(">I", 1) + tool.pad4(name.encode() + b"\0") +
                b"".join(props) + b"".join(children) + struct.pack(">I", 2))

    def plain(name: str) -> bytes:
        return node(name, [prop(b"compatible", b"x\0")])

    def okay(name: str) -> bytes:
        return node(name, [prop(b"compatible", b"x\0"), prop(b"status", b"okay\0")])

    soc = node("soc", [], [okay("hdmi@6000000"), plain("hdmi-phy@6010000"),
                           plain("lcd-controller@6515000"), okay("ahub1_mach_hdmi"),
                           okay("panel")])
    struct_block = node("", [], [soc, plain("connector")]) + struct.pack(">I", 9)
    rsv = b"\0" * 16
    off_struct = 40 + len(rsv)
    off_strings = off_struct + len(struct_block)
    total = off_strings + len(strings)
    header = struct.pack(">10I", 0xD00DFEED, total, off_struct, off_strings, 40,
                         17, 16, 0, len(strings), len(struct_block))
    return header + rsv + struct_block + strings


def main() -> int:
    sd = runpy.run_path(str(TOOL.with_name("make-sd-only-dtb.py")))
    blob = build_fdt()
    try:
        sd["transform"](blob)
    except SystemExit as error:
        assert "unknown boot-slot" in str(error)
    else:
        raise AssertionError("unverified SD candidate input")
    off = tool.transform(blob, restore=False)
    assert off != blob
    assert off.count(b"disabled\0") == 5, "every HDMI node must be disabled"
    assert off.count(b"okay\0") == 1, "the panel must stay enabled"
    assert tool.transform(off, restore=True) == blob, "restore is not exact"
    try:
        tool.transform(blob, restore=True)
    except SystemExit:
        pass
    else:
        raise AssertionError("restore accepted a DTB that is not HDMI-off")
    print("ok - synthetic HDMI-off DTB round trip")

    if len(sys.argv) == 1:
        return 0
    guest, = sys.argv[1:]
    real = Path(guest) / "linux/sun50i-h700-anbernic-rg34xx-sp.dtb"
    with tempfile.TemporaryDirectory() as tmp:
        off_path, on_path = Path(tmp, "off.dtb"), Path(tmp, "on.dtb")
        subprocess.run([sys.executable, str(TOOL), str(real), str(off_path)], check=True)
        subprocess.run([sys.executable, str(TOOL), "--restore", str(off_path), str(on_path)],
                       check=True)
        assert hashlib.sha256(off_path.read_bytes()).hexdigest() == tool.RESULT_SHA256
        assert on_path.read_bytes() == real.read_bytes()
        for source in (on_path, off_path):
            before = source.read_bytes()
            after = sd["transform"](before)
            offset = before.index(sd["SLOT"]) + len(sd["SLOT"])
            strings = struct.unpack_from(">I", before, 32)[0]
            assert after[40:offset] == before[40:offset]
            assert after[offset:offset + 24] == struct.pack(">6I", 3, 0, strings + 8, 3, 0, strings)
            assert after[offset + 24:] == before[offset:] + b"no-sdio\0no-mmc\0"
    print("ok - only the SD slot gains two protocol exclusions on both DTBs")
    print("ok - shipping DTB round trip")
    for name in ("anbernic-rg34xx-sp-v2-panel", "bird-rg-sp"):
        revised = Path(guest) / f"linux/sun50i-h700-{name}.dtb"
        if not revised.exists():
            continue
        with tempfile.TemporaryDirectory() as tmp:
            off_path, on_path = Path(tmp, "off.dtb"), Path(tmp, "on.dtb")
            subprocess.run([sys.executable, str(TOOL), str(revised), str(off_path)], check=True)
            subprocess.run([sys.executable, str(TOOL), "--restore", str(off_path), str(on_path)], check=True)
            assert on_path.read_bytes() == revised.read_bytes()
        print(f"ok - {name} DTB round trip")
    return 0


if __name__ == "__main__":
    sys.exit(main())
