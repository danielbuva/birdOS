#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""rom-facts.py against a file that stands for the memory map."""
from pathlib import Path
import subprocess
import sys
import tempfile

TOOL = Path(__file__).resolve().parents[2] / "uboot-fast/check/rom-facts.py"

with tempfile.TemporaryDirectory() as tmp:
    mem, dump = Path(tmp) / "mem", Path(tmp) / "rom"
    with open(mem, "wb") as f:      # sparse: only the pages that are read exist
        for at, data in ((0, b"ROM!"), (0x55198, bytes.fromhex("0080ffc0")),
                         (0x551a4, bytes.fromhex("34120000")), (0x07000160, bytes.fromhex("f6103f88")),
                         (0x070001a0, bytes.fromhex("ff880000")),
                         (0x54e14, (24000 * 9).to_bytes(8, "little")), (0x54ea4, (24000 * 10).to_bytes(8, "little")),
                         (0x54fec, (24000 * 11).to_bytes(8, "little")), (0x5505c, (24000 * 18).to_bytes(8, "little"))):
            f.seek(at)
            f.write(data)
        f.truncate(0x07002000)
    out = subprocess.run([sys.executable, "-B", TOOL, "--mem", mem, "--dump", dump],
                         capture_output=True, text=True, check=True).stdout
    for want in ("883f10f6: a restart now makes the ROM wait", "000088ff", "NOT the ROM",
                 "c0ff8000", "rom_rca 000551a4 = 1234",
                 "card identified 9.00 ms", "first stage read 18.00 ms", "rom ticks rise in order"):
        assert want in out, (want, out)
    assert dump.read_bytes()[:4] == b"ROM!" and dump.stat().st_size == 0xc000
print("ok - rom-facts.py")
