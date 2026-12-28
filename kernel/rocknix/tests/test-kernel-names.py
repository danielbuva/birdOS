#!/usr/bin/env python3
"""Names from System.map and the modules' lists in a kernel message without them."""
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
PROGRAM = ROOT / "tools/system/kernel-names.py"
TOOL = runpy.run_path(str(PROGRAM))
MAP = """ffff800080000000 T _text
ffff800080010000 T _stext
ffff800080010000 t first
ffff800080010040 T vfs_read
ffff800080010040 t $x
ffff800080020000 D some_data
ffff800080030000 t late_init
ffff800080030100 T _einittext
ffff800080040000 D table
"""

OLD, NEW = "v0.1.0-alpha.1-i1111111", "v0.1.0-alpha.1-i2222222"


def module():
    """A module as the kernel's build makes it: data, code, more code, code only for the start, the jump table."""
    sections = [("", 0, 0, b""), (".rodata", 1, 2, bytes(5)), (".text", 1, 6, bytes(0x40)), (".exit.text", 1, 6, bytes(8)),
                (".init.text", 1, 6, bytes(0x10)), (".plt", 1, 6, bytes(1))]
    strings, symbols = b"\0", bytes(24)
    for name, kind, section, value in (("$x", 0, 2, 0), (".L1", 0, 2, 4), ("first", 2, 2, 0), ("second", 2, 2, 0x20), ("label", 0, 2, 0x20),
                                       ("cleanup_module", 2, 3, 0), ("a_init", 2, 4, 0), ("init_module", 2, 4, 0),
                                       ("table", 1, 1, 0), ("printk", 0, 0, 0)):
        symbols += struct.pack("<IBBHQQ", len(strings), kind, 0, section, value, 0)
        strings += name.encode() + b"\0"
    sections += [(".symtab", 2, 0, symbols), (".strtab", 3, 0, strings)]
    names = b"".join(name.encode() + b"\0" for name, *_ in sections) + b".shstrtab\0"
    sections.append((".shstrtab", 3, 0, names))
    body, heads = b"", b""
    for name, kind, flags, data in sections:
        heads += struct.pack("<IIQQQQIIQQ", names.index(name.encode() + b"\0") if name else 0, kind, flags, 0, 64 + len(body), len(data),
                             7 if name == ".symtab" else 0, 0, 1, 0)
        body += data
    return (b"\x7fELF\x02\x01\x01" + bytes(9) + struct.pack("<HHIQQQIHHHHHH", 1, 183, 1, 0, 0, 64 + len(body), 0, 64, 0, 0, 64,
                                                            len(sections), len(sections) - 1) + body + heads)


class Names(unittest.TestCase):
    def test_names(self):
        table = TOOL["read_map"](MAP)
        for text, want in (
                ("pc : 0xffff800080010096\n", "pc : 0xffff800080010096 [vfs_read+0x56]\n"),
                (" ffff80008001003c x", " ffff80008001003c [first+0x3c] x"),
                ("lr : 0xffff800080030004", "lr : 0xffff800080030004 [late_init+0x4]"),
                # Data, a module, a stack and a longer number keep their form.
                ("x0 : ffff800080040010 x1 : ffff80007a001000", None),
                ("sp : ffff8000815a3d00", None), ("0xffff80008001009612", None)):
            self.assertEqual(TOOL["name"](text, table), want or text)

    def test_wrong_map(self):
        for text in ("", "ffff800080000000 D x\n"):
            with self.assertRaises(ValueError):
                TOOL["read_map"](text)

    def test_modules(self):
        """Only what lies where Linux puts it at every start is named."""
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "kernel").mkdir()
            (folder / "kernel/a-b.ko").write_bytes(module())
            text = TOOL["write_modules"](folder)
        self.assertEqual(sorted(text.splitlines()), sorted([
            "a_b\t0\tfirst", "a_b\t20\tsecond", "a_b\t40\t", "a_b init\t0\ta_init", "a_b init\t10\t"]))
        table, modules = TOOL["read_map"](MAP), TOOL["read_modules"](text)
        for text, want in (
                ("pc : 0xffff80007a001024 [a_b+0x24]", "pc : 0xffff80007a001024 [a_b+0x24 second+0x4]"),
                ("0xffff80007a001000 [a_b+0x0] (P)", "0xffff80007a001000 [a_b+0x0 first+0x0] (P)"),
                (" 0xffff80007a001008 [a_b init+0x8]", " 0xffff80007a001008 [a_b init+0x8 a_init+0x8]"),
                # After the first section, a module of another build, and a kernel that names its functions itself.
                ("[a_b+0x44]", None), ("[other+0x4]", None), ("a_probe+0x4/0x20 [a_b]", None),
                ("lr : 0xffff800080010096", "lr : 0xffff800080010096 [vfs_read+0x56]")):
            self.assertEqual(TOOL["name"](text, table, modules), want or text)
        for data in (b"", b"\x7fELF\x02\x01" + bytes(60)):
            with self.assertRaises(ValueError):
                TOOL["module_code"](data)

    def test_folder(self):
        """A crash is read with the names of the build that crashed, not of the one that started after it."""
        with tempfile.TemporaryDirectory() as folder:
            names, crash = Path(folder, "names"), Path(folder, "crash")
            names.mkdir()
            crash.mkdir()
            (names / "System.map").write_text(MAP)
            (names / "modules.map").write_text("a_b\t0\tfirst\na_b\t40\t\n")
            (crash / "dmesg-ramoops-0").write_text("pc : 0xffff800080010096\n")
            (crash / "summary").write_text(f"birdOS {NEW}\nkind kernel-oops\nbefore running 1234 {OLD}\n")
            for build, fine in ((OLD, True), (NEW, False)):
                (names / "build.txt").write_text(f"birdOS {build}\nbuild 7\n")
                done = subprocess.run([sys.executable, "-B", PROGRAM, names, crash], capture_output=True, text=True)
                self.assertEqual(done.returncode == 0, fine, done.stderr)
                self.assertEqual("[vfs_read+0x56]" in done.stdout, fine)

    def test_recipe(self):
        """The build keeps the lists, and what starts trials from memory finds what it needs."""
        kernel = (ROOT / "tools/system/kernel.sh").read_text()
        release = (ROOT / "tools/system/release.sh").read_text()
        for text in ('kernel-names.py" --modules', "(cd names && sha256sum $(printf '%s\\n' KERNEL \"$fast\" | sort -u) >KERNEL.sha256)", "UNUSED_KSYMS_WHITELIST bird-kept-symbols"):
            self.assertIn(text, kernel)
        self.assertIn('shasum -a 256 -c "$out/scratch/names/KERNEL.sha256"', release)
        kept = [line.split("#")[0].strip() for line in (ROOT / "tools/system/kept-symbols.txt").read_text().splitlines()]
        kept = [name for name in kept if name]
        self.assertEqual(len(kept), len(set(kept)))
        jump = (ROOT / "kernel/uboot-fast/jump/main.c").read_text()
        for call in ("register_restart_handler", "unregister_restart_handler", "register_reboot_notifier", "unregister_reboot_notifier"):
            self.assertIn(call + "(", jump)
            self.assertIn(call, kept)


if __name__ == "__main__":
    unittest.main()
