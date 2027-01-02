# SPDX-License-Identifier: CC0-1.0
"""Build original keypad witness, with no cartridge RAM or RTC."""
from pathlib import Path
import subprocess


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).with_name("input.s").resolve()
    paths = []
    for model, mode in (("ws", 0), ("wsc", 0x80)):
        obj = output / ("input-" + model + ".o")
        raw = output / ("input-" + model + ".bin")
        subprocess.run(["as", "--32", "--defsym", f"MODE={mode}", str(source),
                        "-o", str(obj)], check=True)
        subprocess.run(["objcopy", "-O", "binary", "-j", ".text", str(obj),
                        str(raw)], check=True)
        data = raw.read_bytes()
        assert len(data) == 65536 and data[-16:-11] == bytes.fromhex("ea000000f0")
        rom = bytes(65536) + data[:-2]
        rom += (sum(rom) & 65535).to_bytes(2, "little")
        path = output / ("input." + model)
        path.write_bytes(rom)
        obj.unlink()
        raw.unlink()
        paths.append(path)
    return paths
