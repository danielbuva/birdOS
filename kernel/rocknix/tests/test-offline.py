#!/usr/bin/env python3
"""Fault injection on two disposable directories with a throwaway signer."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import offline as u
import components
import trial_update


def put(root, name, data):
    path = root/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def fixture(boot, runtime, version, options):
    root = f"/bird-releases/{version}"
    selector = (f"LABEL BIRD\n  LINUX {root}/KERNEL\n  INITRD {root}/bird-initramfs.cpio.gz\n"
                f"  FDT {root}/dtb.img\n  APPEND bird_release={version}\n")
    put(boot, u.SELECTOR, selector.encode())
    for path in ("KERNEL", "dtb.img", "bird-initramfs.cpio.gz", "post-flash.sh", "mount-storage.sh",
                 "bird/bird-launcher", "bird/run-content.sh"):
        put(boot, path, (path+version).encode())
    put(boot, "bird/bird-device-contract.tsv",
        b"dtb.compatible\tstring\tanbernic,rg34xx-sp\nkernel.release\tstring\t7.0.11\n"
        b"storage.content_device\tstring\t/dev/mmcblk0p2\n"
        b"storage.root_device\tstring\t/birddata/Bird/runtime/storage.ext4\n")
    put(runtime, u.SYSTEM, version.encode())
    selected, packs = u.resolve(options)
    put(runtime, "components.json", u.encode(dict(schema=1, release=version, options=selected, packs=packs)))
    for name in packs:
        put(runtime, "packs/"+name+".birdpack", (name+version).encode())
    size, sha = u.record(runtime/u.SYSTEM)
    manifest = f"schema\tbird-deploy-v1\nrelease\t{version}\ninput\t{u.SYSTEM}\t644\t{size}\t{sha}\tfixture\n"
    for path, (size, sha) in u.inventory(boot).items():
        if path in ("KERNEL", "dtb.img"):
            manifest += f"input\t{path}\t644\t{size}\t{sha}\tfixture\n"
        manifest += f"file\t{path}\t644\t{size}\t{sha}\n"
    put(boot, "deploy-manifest.tsv", manifest.encode())
    put(boot, ".complete", u.record(boot/"deploy-manifest.tsv")[1].encode())


class Update(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.key = Path(cls.temp.name)/"private"
        cls.pub = cls.key.with_suffix(".pub")
        subprocess.run(["openssl", "genrsa", "-out", cls.key, "3072"], check=True)
        subprocess.run(["openssl", "pkey", "-in", cls.key, "-pubout", "-out", cls.pub], check=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.flash, self.data, self.bundle = (Path(tmp.name)/f for f in ("boot", "data", "bundle"))
        self.args = self.flash, self.data, self.bundle, self.pub
        old, runtime = u.paths(self.flash, self.data, "v1")
        fixture(old, runtime, "v1", ["music"])
        put(self.flash, u.SELECTOR, (old/u.SELECTOR).read_bytes())
        put(self.data, "Bird/layout", b"bird-layout-v1-A\n")
        with (self.data/u.STORAGE).open("wb") as f:
            f.truncate(256*1024**2)
            f.seek(1080)
            f.write(b"\x53\xefuser settings")
        put(self.data, "ROMS/GB/Test.sav", b"saved")
        fixture(self.bundle/"boot", self.bundle/"runtime", "v2", ["portmaster", "sys-gb"])
        u.sign(self.flash, self.data, self.bundle, self.key)
        self.base = u.current(self.flash, self.data)

    def tearDown(self):
        with (self.data/u.STORAGE).open("rb") as f:
            f.seek(1082)
            self.assertEqual(f.read(13), b"user settings")
        self.assertEqual((self.data/"ROMS/GB/Test.sav").read_bytes(), b"saved")

    def test_dependencies(self):
        new = u.verify(self.bundle, self.pub)["target"]
        self.assertIn("wifi", new["options"])
        self.assertNotIn("music", new["options"])
        self.assertEqual(u.resolve([]), ([], []))
        self.assertRaises(ValueError, u.resolve, ["hdmi"])

    def test_pack_assembly(self):
        src = self.bundle/"runtime/packs"
        out = self.bundle/"new"
        pack = src/"core-gambatte.birdpack"
        size, digest = u.record(pack)
        entry = dict(file=pack.name, bytes=size, sha256=digest, files=1)
        manifest = dict(schema=1, release="v2", packs={"core-gambatte":entry})
        put(src, "packs-manifest.json", u.encode(manifest))
        with self.assertRaisesRegex(ValueError, "missing packs"):
            components.assemble(src, out, "v2", ["music"])
        self.assertRaises(ValueError, components.assemble, src, out, "v1", ["sys-gb"])
        header = "birdpack\t1\nid\tcore-gambatte\nrelease\tv2\nusr/a\t2\t" + "a"*64
        with patch("components.subprocess.check_output", return_value=header.replace("v2", "v1")):
            self.assertRaises(ValueError, components.assemble, src, out, "v2", ["sys-gb"])
        self.assertFalse(out.exists())
        with patch("components.subprocess.check_output", return_value=header):
            plan = components.assemble(src, out, "v2", ["sys-gb", "sys-gb"])
        self.assertEqual(plan["packs"], ["core-gambatte"])
        self.assertEqual(json.loads((out/"components.json").read_bytes()), plan)
        pack.write_bytes(b"x"*size)
        with self.assertRaisesRegex(ValueError, "damaged pack"):
            components.assemble(src, self.bundle/"bad", "v2", ["sys-gb"])

    def test_space(self):
        for volume in (self.flash, self.data):
            with self.assertRaisesRegex(ValueError, "capacity"):
                u.install(*self.args, capacity=lambda p: 0 if volume in p.parents else 2**32)
        self.assertEqual(self.base, u.current(self.flash, self.data))

    def test_integrity(self):
        for name in ("update.json", "update.sig", "boot/deploy-manifest.tsv", "boot/KERNEL",
                     "runtime/ROCKNIX-SYSTEM", "runtime/packs/wifi.birdpack"):
            path = self.bundle/name
            data = path.read_bytes()
            path.write_bytes(data[:-1])
            with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                u.install(*self.args)
            path.write_bytes(data)
        (self.bundle/"runtime/packs/wifi.birdpack").unlink()
        with self.assertRaises(ValueError):
            u.install(*self.args)
        self.assertEqual(self.base, u.current(self.flash, self.data))

    def test_compatibility(self):
        for key in u.CONTRACT:
            before = u.CONTRACT[key]
            try:
                u.CONTRACT[key] = "other"
                with self.assertRaisesRegex(ValueError, "incompatible"):
                    u.install(*self.args)
            finally:
                u.CONTRACT[key] = before
        put(self.flash, u.SELECTOR, b"broken")
        with self.assertRaisesRegex(ValueError, "selector"):
            u.install(*self.args)

    def test_trial_identity(self):
        root = self.data.parent/"root"
        put(root, "proc/device-tree/compatible", b"anbernic,rg34xx-sp\0other\0")
        put(root, "sys/block/mmcblk0/size", b"121561088\n")
        put(root, "sys/block/mmcblk0/mmcblk0p2/start", b"294912\n")
        put(root, "dev/mmcblk0", bytes(8192)+b"test"*102994+b".")
        with self.assertRaisesRegex(ValueError, "loader"):
            trial_update.identify(root, self.data)
        with patch.dict(u.CONTRACT, bootloader=u.hashlib.sha256(b"test"*102994+b".").hexdigest()):
            trial_update.identify(root, self.data)
            put(root, "sys/block/mmcblk0/size", b"1000144896")
            with self.assertRaisesRegex(ValueError, "card"):
                trial_update.identify(root, self.data)

    def test_not_accepted(self):
        with self.assertRaises(ValueError):
            u.install(*self.args, accept=True)
        self.assertEqual(self.base, u.current(self.flash, self.data))

    def test_explicit_repair(self):
        selector = self.flash/u.SELECTOR
        selector.unlink()
        self.assertRaises(ValueError, u.repair, *self.args, "v9")
        u.repair(*self.args, "v1")
        self.assertEqual(u.current(self.flash, self.data), self.base)
        u.install(*self.args)
        self.assertRaises(ValueError, u.repair, *self.args, "v1")
        selector.write_bytes(b"dev-current\n")
        self.assertRaises(ValueError, u.repair, *self.args, "v2")
        selector.write_bytes(b"torn\xff")
        u.repair(*self.args, "v2")
        u.repair(*self.args, "v2")
        self.assertEqual(u.current(self.flash, self.data)["release"], "v2")
        selector.write_bytes(b"broken")
        (u.paths(self.flash, self.data, "v2")[1]/u.SYSTEM).write_bytes(b"bad")
        self.assertRaises(ValueError, u.repair, *self.args, "v2")
        self.assertEqual(selector.read_bytes(), b"broken")

    def test_partial_write_and_resume_space(self):
        boot, runtime = u.paths(self.flash, self.data, "v2")
        partial = u.staging(runtime)
        put(partial, u.SCRATCH, b"unfinished file")
        put(self.flash/"extlinux", u.SCRATCH, b"unfinished selector")
        put(u.staging(boot), "unknown", b"keep")
        with self.assertRaisesRegex(ValueError, "unexpected partial"):
            u.install(*self.args)
        self.assertEqual((partial/u.SCRATCH).read_bytes(), b"unfinished file")
        (u.staging(boot)/"unknown").unlink()
        def stop(point):
            if point == "boot":
                raise InterruptedError
        with self.assertRaises(InterruptedError):
            u.install(*self.args, checkpoint=stop)
        u.install(*self.args, capacity=lambda path: 4*1024**2)
        self.assertEqual(u.current(self.flash, self.data)["release"], "v2")

    def test_link_and_altered_cleanup(self):
        _, runtime = u.paths(self.flash, self.data, "v2")
        partial = u.staging(runtime)
        partial.symlink_to(self.data/"ROMS")
        self.assertRaises(ValueError, u.install, *self.args)
        partial.unlink()
        u.install(*self.args)
        old, _ = u.paths(self.flash, self.data, "v1")
        put(old, "extra", b"preserve")
        self.assertRaises(ValueError, u.install, *self.args, accept=True)
        self.assertEqual((old/"extra").read_bytes(), b"preserve")

    def test_restart(self):
        def stop(point):
            if point == boundary:
                raise InterruptedError
        for boundary in ("preflight", "file", "runtime", "boot", "verified", "activated", "cleanup"):
            with self.assertRaises(InterruptedError):
                u.install(*self.args, checkpoint=stop, accept=boundary=="cleanup")
            active = u.current(self.flash, self.data)
            self.assertEqual(active["release"], "v2" if boundary in ("activated","cleanup") else "v1")
            if boundary != "cleanup":
                self.assertEqual(self.base, u.validate(*u.paths(self.flash,self.data,"v1")))
        u.install(*self.args, accept=True)
        u.install(*self.args, accept=True)
        self.assertTrue(all(not p.exists() for p in u.paths(self.flash,self.data,"v1")))
        self.assertEqual(u.current(self.flash,self.data)["release"], "v2")


if __name__ == "__main__":
    unittest.main()
