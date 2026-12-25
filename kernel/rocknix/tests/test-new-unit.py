#!/usr/bin/env python3
"""The two readers for a handheld nobody here has opened yet: right answers, and nothing written."""
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

TOOLS = Path(__file__).resolve().parents[3]/"tools/device"


def tree(model, screen):
    """A small device tree, as dtc would lay it out."""
    names, body = b"", b""

    def begin(name):
        text = name.encode() + b"\0"
        return struct.pack(">I", 1) + text + bytes(-len(text) % 4)

    def prop(name, value):
        nonlocal names
        at = len(names)
        names += name.encode() + b"\0"
        return struct.pack(">3I", 3, len(value), at) + value + bytes(-len(value) % 4)
    end = struct.pack(">I", 2)
    body = begin("") + prop("model", model.encode() + b"\0") + begin("lcd0@1") + prop("lcd_driver_name", screen.encode() + b"\0")
    body += prop("lcd_x", struct.pack(">I", 720)) + end + begin("timer") + prop("quiet", b"") + end + end + struct.pack(">I", 9)
    head = 40 + 16
    size = head + len(body) + len(names)
    return struct.pack(">10I", 0xd00dfeed, size, head, head + len(body), 40, 17, 16, 0, len(names), len(body)) + bytes(16) + body + names


def main():
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        card, out = work/"card", work/"out"
        first, second = tree("one", "rg34xxsp_v1"), tree("two", "other")
        image = bytearray(40 << 20)
        entry = b"\1"*16 + b"\2"*16 + struct.pack("<3Q", 2048, 4095, 0) + "boot".encode("utf-16-le").ljust(72, b"\0")
        image[512:520] = b"EFI PART"
        struct.pack_into("<QII", image, 512 + 72, 2, 128, 128)
        image[1024:1152] = entry
        for at, data in ((40960 + 12, first), ((16 << 20) - 2, second), (30 << 20, first)):  # the second lies across two reads
            image[at:at + len(data)] = data
        image[8 << 20:(8 << 20) + 4] = b"\xd0\x0d\xfe\xed"  # only looks like one
        card.write_bytes(image)
        card.chmod(0o400)
        said = subprocess.run([sys.executable, "-B", TOOLS/"read-original.py", card, out], check=True, capture_output=True, text=True).stdout
        assert "2048       1.0  boot" in said, said
        assert said.count("Tree at") == 3 and said.count("the same again") == 1, said
        assert '/lcd0@1: lcd_driver_name = "rg34xxsp_v1"' in said and "lcd_x = <0x2d0>" in said and '"other"' in said
        assert "quiet" not in said  # only the parts that differ between handhelds
        assert sorted(p.read_bytes() for p in out.glob("*.dtb")) == sorted([first, second])
        assert any("/timer: quiet" in p.read_text() for p in out.glob("*.txt"))
        assert card.read_bytes() == image

        script = (TOOLS/"read-unit.sh").read_text()
        # No redirection but to /dev/null or another stream, and no tool that changes anything.
        code = "\n".join(line for line in script.splitlines() if not line.startswith("#"))
        assert set(re.findall(r"(?<![0-9&])[0-9]?>>?\s*([^\s;)]+)", code)) <= {"/dev/null", "&1"}, code
        assert not re.search(r"\b(mount|dd|tee|rm|mv|cp|touch|mkdir|kill|reboot|modprobe|insmod|gpioset|i2cset|i2cget)\b", code)
        assert not re.search(r"devmem\S* \"\$1\" 32 \S*[0-9$]", code)  # a third argument would write
        ran = subprocess.run(["sh"], input=script, capture_output=True, text=True, check=True, cwd=work)
        assert "== System ==" in ran.stdout and "== Interrupts and drivers ==" in ran.stdout and not ran.stderr, ran
        hide = re.search(r"^hide\(\).*$", script, re.M)[0]
        line = "root=/dev/x androidboot.serialno=ab12 mac_addr=11:22:33:44:55:66 wifi_mac=a snum=9 quiet 0a:1b:2c:3d:4e:5f end"
        shown = subprocess.run(["sh"], input=f"{hide}\necho '{line}' | hide\n", capture_output=True, text=True, check=True).stdout
        assert shown.split() == "root=/dev/x androidboot.serialno=... mac_addr=... wifi_mac=... snum=... quiet ... end".split(), shown
        print("PASS")


if __name__ == "__main__":
    main()
