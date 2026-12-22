#!/usr/bin/env python3
"""FEL recovery path: the loader image check and firmware/bird-fel.sh.

Synthetic loaders replay what sunxi-fel does with a loader file. A stand-in
for sunxi-fel models the pin controller and RAM aliasing, so bird-fel.sh runs
end to end without a device. Nothing here proves FEL on an RG34XX-SP.
"""
from importlib import import_module
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "kernel/uboot-fast/check"))
fel_image = import_module("fel-image")

DT = "allwinner/sun50i-h700-anbernic-rg35xx-2024"
SUPPORTED = "fe50103b9e5451875f488a170a6508d8683b6801301a00d545133c8c8c7ebafe"


def fdt(tree):
    """Flatten {name: value or subtree} into an FDT blob."""
    strings, offsets = bytearray(), {}
    body = bytearray()

    def name_off(name):
        if name not in offsets:
            offsets[name] = len(strings)
            strings.extend(name.encode() + b"\0")
        return offsets[name]

    def node(name, items):
        body.extend(struct.pack(">I", 1) + name.encode() + b"\0")
        while len(body) % 4:
            body.append(0)
        for key, value in items.items():
            if isinstance(value, dict):
                continue
            if isinstance(value, int):
                value = struct.pack(">I", value)
            elif isinstance(value, str):
                value = value.encode() + b"\0"
            elif isinstance(value, list):
                value = b"".join(v.encode() + b"\0" for v in value)
            body.extend(struct.pack(">II", 3, len(value)) + struct.pack(">I", name_off(key)) + value)
            while len(body) % 4:
                body.append(0)
        for key, value in items.items():
            if isinstance(value, dict):
                node(key, value)
        body.extend(struct.pack(">I", 2))

    node("", tree)
    body.extend(struct.pack(">I", 9))
    header = 40
    rsv = struct.pack(">QQ", 0, 0)
    off_struct = header + len(rsv)
    off_strings = off_struct + len(body)
    total = off_strings + len(strings)
    head = struct.pack(">10I", 0xD00DFEED, total, off_struct, off_strings, header,
                       17, 16, 0, len(strings), len(body))
    return head + rsv + bytes(body) + bytes(strings)


def loader(*, note="", sector=False, uboot_size=0x8000, description=DT, uboot_entry=False, compression="none",
           spl_len=40960, dt_name=DT, corrupt=False):
    uboot = bytes((i * 7) & 0xFF for i in range(uboot_size))
    atf = b"\x11" * 0x6000
    dtb = fdt({"model": "synthetic", "compatible": "anbernic,rg34xx-sp"})
    data = [("uboot", uboot), ("atf", atf), ("fdt-1", dtb)]
    images, offset = {}, 0
    step = 512 if sector else 4
    for name, blob in data:
        images[name] = {"data-size": len(blob), "data-offset": offset, "compression": compression}
        offset += -(-len(blob) // step) * step
    images["uboot"].update(os="u-boot", arch="arm64", load=0x4A000000)
    if uboot_entry:
        images["uboot"]["entry"] = 0x4A000000
    images["atf"].update(os="arm-trusted-firmware", arch="arm64", load=0x40000000, entry=0x40000000)
    images["fdt-1"]["compression"] = "none"
    tree = {"description": "synthetic loader" + note, "images": images,
            "configurations": {"default": "config-1", "config-1": {
                "description": description, "firmware": "atf", "loadables": ["uboot"], "fdt": "fdt-1"}}}
    fit = bytearray(fdt(tree))
    if sector:  # as mkimage -B 512 pads the header
        fit += bytes(-len(fit) % step)
        struct.pack_into(">I", fit, 4, len(fit))
    fit += bytes(-len(fit) % 4)
    for _, blob in data:
        fit += blob + bytes(-len(blob) % step)

    spl = bytearray(spl_len)
    struct.pack_into("<I", spl, 0, 0xEA000016)
    spl[4:12] = b"eGON.BT0"
    struct.pack_into("<I", spl, 0x0C, 0x5F0A6C39)
    struct.pack_into("<I", spl, 0x10, spl_len)
    if dt_name:
        spl[0x14:0x18] = b"SPL\x02"
        struct.pack_into("<I", spl, 0x20, 0x60)
        spl[0x60:0x60 + len(dt_name) + 1] = dt_name.encode() + b"\0"
    total = sum(struct.unpack_from(f"<{spl_len // 4}I", spl)) & 0xFFFFFFFF
    struct.pack_into("<I", spl, 0x0C, total ^ (1 if corrupt else 0))
    return bytes(spl) + bytes(fit)


class ImageCheck(unittest.TestCase):
    def test_loader_that_fel_places_like_spl(self):
        raw = loader()
        result = fel_image.check(raw)
        self.assertEqual(result["dt_name"], DT)
        self.assertEqual(result["entry"], "0x40000000")
        self.assertEqual(result["dtb_at"], hex(0x4A000000 + 0x8000))

    def test_copy_step_follows_the_alignment(self):
        steps = {fel_image.check(loader(note="+" * n))["spl_copy_step"] for n in (0, 4)}
        self.assertEqual(steps, {1, 8})

    def test_images_on_sectors_are_not_copied(self):
        plain, direct = fel_image.check(loader()), fel_image.check(loader(sector=True))
        self.assertGreater(plain["spl_copied_bytes"], 0x8000 + 0x6000)
        self.assertEqual(direct["spl_copied_bytes"], 0)
        self.assertEqual(plain["proper_payload_sha256"], direct["proper_payload_sha256"])
        # A DTB that does not start on 64 bytes is moved down, 8 bytes at a time.
        moved = fel_image.check(loader(sector=True, uboot_size=0x8008))
        self.assertLess(0, moved["spl_copied_bytes"])
        self.assertLess(moved["spl_copied_bytes"], 0x400)
        self.assertEqual(moved["spl_copy_step"], 8)

    def test_payload_matches_birdjump(self):
        raw = loader()
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp, "loader.bin"), Path(tmp, "proper.bin")
            src.write_bytes(raw)
            subprocess.run([sys.executable, "-B", str(REPO / "kernel/uboot-fast/jump/fit-payload.py"),
                            str(src), str(out)], check=True, capture_output=True)
            self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(),
                             fel_image.check(raw)["proper_payload_sha256"])

    def refused(self, raw, words):
        with self.assertRaises(fel_image.Problem) as caught:
            fel_image.check(raw)
        self.assertIn(words, str(caught.exception))

    def test_unaligned_proper_moves_the_dtb(self):
        self.refused(loader(uboot_size=0x8004), "expect it at load+32776")

    def test_dt_name_must_match_a_configuration(self):
        self.refused(loader(description="sun50i-h616-orangepi-zero2"), "no FIT configuration")

    def test_entry_on_proper_would_skip_bl31(self):
        self.refused(loader(uboot_entry=True), "would skip 'atf'")

    def test_compressed_images_are_refused(self):
        self.refused(loader(compression="lz4"), "compressed")

    def test_bad_checksum(self):
        self.refused(loader(corrupt=True), "checksum")

    def test_spl_over_the_fel_limit(self):
        self.refused(loader(spl_len=fel_image.FEL_SPL_LIMIT + 4), "FEL on the H616 takes at most")

    def test_default_configuration_without_dt_name(self):
        self.assertIsNone(fel_image.check(loader(dt_name=None))["dt_name"])

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = Path(tmp, "good.bin"), Path(tmp, "bad.bin")
            good.write_bytes(loader())
            bad.write_bytes(loader(uboot_size=0x8004))
            script = str(REPO / "kernel/uboot-fast/check/fel-image.py")
            run = subprocess.run([sys.executable, "-B", script, str(good), "--json"],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(run.stdout)["configuration"], "config-1")
            run = subprocess.run([sys.executable, "-B", script, str(bad)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)


FAKE_FEL = r'''#!/usr/bin/env python3
import json, os, sys
state_path = os.environ["FAKE_FEL_STATE"]
state = json.load(open(state_path))
args, out = sys.argv[1:], []
CFG0, CFG1, DAT, PULL = 0x0300b0fc, 0x0300b100, 0x0300b10c, 0x0300b118
PINS = {6: (CFG0, 24), 7: (CFG0, 28), 8: (CFG1, 0), 10: (CFG1, 8)}
def mem_key(addr):
    if addr >= 0x40000000:
        return str(0x40000000 + (addr - 0x40000000) % (state["ram_mib"] << 20))
    return str(addr)
def read(addr):
    if addr == DAT:
        pull, value = state["mem"].get(str(PULL), 0), 0
        for pin, (reg, shift) in PINS.items():
            cfg = state["mem"].get(str(reg), 0)
            if (cfg >> shift) & 15 == 0 and (pull >> (2 * pin)) & 3 == 1:
                value |= state["straps"][str(pin)] << pin
        return value
    return state["mem"].get(mem_key(addr), 0)
while args:
    cmd = args.pop(0)
    state["log"].append(cmd)
    if cmd == "ver":
        out.append("AWUSBFEX soc=%s(H616) 00000001 ver=0001 44 08 scratchpad=00021000" % state["soc"])
    elif cmd == "sid":
        out.append("33806c00:0c004814:01478ab6:3c2b2c0e")
    elif cmd == "readl":
        out.append("0x%08x" % read(int(args.pop(0), 0)))
    elif cmd == "writel":
        addr, value = int(args.pop(0), 0), int(args.pop(0), 0)
        state["mem"][mem_key(addr)] = value
        state["log"][-1] = "writel %#x %#x" % (addr, value)
    elif cmd in ("spl", "uboot"):
        path = args.pop(0)
        state["log"][-1] = cmd + " " + os.path.basename(path)
        if state.get("spl_fails"):
            print("SPL: failure code 'eGON.BT0'", file=sys.stderr)
            json.dump(state, open(state_path, "w"))
            sys.exit(1)
json.dump(state, open(state_path, "w"))
print("\n".join(out))
'''


class Helper(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.fake = tmp / "sunxi-fel"
        self.fake.write_text(FAKE_FEL)
        self.fake.chmod(self.fake.stat().st_mode | stat.S_IXUSR)
        self.state = tmp / "state.json"
        self.loader = tmp / "loader.bin"
        self.loader.write_bytes(loader())

    def tearDown(self):
        self.tmp.cleanup()

    def run_fel(self, *args, soc="00001823", straps=(1, 1, 1, 1), ram_mib=2048, spl_fails=False):
        cfg0, cfg1, pull = 0x7777_7777, 0x7777_7777, 0x0000_5000
        self.state.write_text(json.dumps({
            "soc": soc, "straps": dict(zip(("6", "7", "8", "10"), straps)), "ram_mib": ram_mib,
            "spl_fails": spl_fails, "log": [],
            "mem": {str(0x0300B0FC): cfg0, str(0x0300B100): cfg1, str(0x0300B118): pull}}))
        env = dict(os.environ, SUNXI_FEL=str(self.fake), FAKE_FEL_STATE=str(self.state))
        run = subprocess.run(["sh", str(REPO / "firmware/bird-fel.sh"), *args],
                             capture_output=True, text=True, env=env)
        state = json.loads(self.state.read_text())
        return run, state, (cfg0, cfg1, pull)

    def test_check_reads_soc_and_sid(self):
        run, _, _ = self.run_fel("check")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("SID 33806c00", run.stdout)

    def test_other_soc_is_refused(self):
        run, state, _ = self.run_fel("strap", soc="00001689")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("expected 00001823", run.stderr)
        self.assertFalse([x for x in state["log"] if x.startswith("writel")])

    def test_strap_high_and_registers_restored(self):
        run, state, (cfg0, cfg1, pull) = self.run_fel("strap")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("PH6 high: LPDDR4", run.stdout)
        self.assertIn("boot0 set 15", run.stdout)
        writes = [x for x in state["log"] if x.startswith("writel")]
        up = 1 << 12 | 1 << 14 | 1 << 16 | 1 << 20
        self.assertEqual(writes, [
            "writel 0x300b118 %#x" % ((pull & ~0x33F000) | up),
            "writel 0x300b0fc %#x" % (cfg0 & ~0xFF000000),
            "writel 0x300b100 %#x" % (cfg1 & ~0xF0F),
            "writel 0x300b100 %#x" % cfg1,
            "writel 0x300b0fc %#x" % cfg0,
            "writel 0x300b118 %#x" % pull,
        ])

    def test_strap_low_is_lpddr3_for_both(self):
        run, _, _ = self.run_fel("strap", straps=(0, 1, 1, 1))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("PH6 low: LPDDR3", run.stdout)
        self.assertIn("boot0 set 14", run.stdout)

    def test_spl_stops_when_spl_and_boot0_disagree(self):
        run, state, _ = self.run_fel("spl", str(self.loader), straps=(1, 0, 1, 1))
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("STOP", run.stderr)
        self.assertNotIn("spl loader.bin", state["log"])

    def test_spl_sizes_ram(self):
        for mib, words in ((512, "RAM: 512 MiB"), (1024, "RAM: 1024 MiB"),
                           (2048, "RAM: 2048 MiB"), (4096, "more than 2048 MiB")):
            run, state, _ = self.run_fel("spl", str(self.loader), ram_mib=mib)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn(words, run.stdout)
            self.assertIn("spl loader.bin", state["log"])
            self.assertIn("NOT the supported loader", run.stdout)

    def test_spl_failure_is_reported(self):
        run, _, _ = self.run_fel("spl", str(self.loader), spl_fails=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("did not hand back", run.stderr)

    def test_boot_runs_the_whole_loader(self):
        run, state, _ = self.run_fel("boot", str(self.loader))
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(state["log"][-1], "uboot loader.bin")
        self.assertFalse([x for x in state["log"] if x.startswith("writel")])

    def test_boot_refuses_a_loader_fel_would_misplace(self):
        self.loader.write_bytes(loader(uboot_size=0x8004))
        run, state, _ = self.run_fel("boot", str(self.loader))
        self.assertNotEqual(run.returncode, 0)
        self.assertNotIn("uboot loader.bin", state["log"])

    def test_missing_tool(self):
        env = dict(os.environ, SUNXI_FEL="/nonexistent/sunxi-fel")
        run = subprocess.run(["sh", str(REPO / "firmware/bird-fel.sh"), "check"],
                             capture_output=True, text=True, env=env)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("installs nothing", (REPO / "firmware/bird-fel.sh").read_text())
        self.assertIn("not found", run.stderr)

    def test_supported_digest_matches_loader_readme(self):
        self.assertIn(SUPPORTED, (REPO / "kernel/uboot-fast/README.md").read_text())
        self.assertIn(SUPPORTED, (REPO / "firmware/bird-fel.sh").read_text())


if __name__ == "__main__":
    unittest.main()
