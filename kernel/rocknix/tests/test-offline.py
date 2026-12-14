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
import kernel_trial
import maintenance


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
    put(boot, "bird-initramfs.cpio.gz", u.gzip.compress(f"BIRD_LOADER_RELEASE={version}\n".encode()))
    put(boot, "bird/supervisor.sh", f"RELEASE_ID={version}\n".encode())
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
    for name in sorted(u.REQUIRED_INPUTS - {u.SYSTEM, "KERNEL", "dtb.img"}):
        manifest += f"input\t{name}\t644\t{size}\t{sha}\tfixture\n"
    for path, (size, sha) in u.inventory(boot).items():
        if path in ("KERNEL", "dtb.img"):
            manifest += f"input\t{path}\t644\t{size}\t{sha}\tfixture\n"
        manifest += f"file\t{path}\t644\t{size}\t{sha}\n"
    put(boot, "deploy-manifest.tsv", manifest.encode())
    put(boot, ".complete", u.record(boot/"deploy-manifest.tsv")[1].encode())


class UpdateFixture(unittest.TestCase):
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
        # Only these two synthetic triples stand in for tested build inputs.
        pairs = {(u.record(b/"KERNEL")[1], u.record(b/"dtb.img")[1], u.record(r/u.SYSTEM)[1])
                 for b, r in ((old, runtime), (self.bundle/"boot", self.bundle/"runtime"))}
        fake = patch.object(u, "PAIRINGS", pairs)
        fake.start()
        self.addCleanup(fake.stop)
        u.sign(self.flash, self.data, self.bundle, self.key)
        self.base = u.current(self.flash, self.data)

    def tearDown(self):
        with (self.data/u.STORAGE).open("rb") as f:
            f.seek(1082)
            self.assertEqual(f.read(13), b"user settings")
        self.assertEqual((self.data/"ROMS/GB/Test.sav").read_bytes(), b"saved")


class Update(UpdateFixture):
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

    def test_loader_limits_and_pairings_before_staging(self):
        old = self.base
        for field in ("KERNEL", "dtb.img", "bird-initramfs.cpio.gz"):
            files = dict(old["boot"])
            files[field] = [0, "bad"]
            with self.assertRaises(ValueError):
                u.compatible(files, old["runtime"], u.CONTROL)
        with patch.dict(u.LOADERS, {u.CONTROL: 1}):
            with self.assertRaisesRegex(ValueError, "exceeds installed loader"):
                u.install(*self.args)
        with patch.object(u, "PAIRINGS", set()):
            with self.assertRaisesRegex(ValueError, "unverified kernel"):
                u.install(*self.args)
        self.assertEqual(u.current(self.flash, self.data), old)

    def test_trial_binding_and_hook_inputs(self):
        self.assertEqual(kernel_trial.replace(b"v6.23-full", 1), b"v6.23-slab")
        self.assertRaises(ValueError, kernel_trial.replace, b"v6.23-full", 2)
        boot = self.bundle/"boot"
        path = boot/"deploy-manifest.tsv"
        path.write_bytes(path.read_bytes().replace(b"PortMaster.zip", b"modules.tar.xz"))
        put(boot, ".complete", u.record(path)[1].encode())
        with self.assertRaisesRegex(ValueError, "incompatible with boot hook"):
            u.validate(boot, self.bundle/"runtime")

    def test_lab_limit_is_separate_from_normal_updates(self):
        files = dict(self.base["boot"], KERNEL=[62 << 20, u.LIMIT_SLAB])
        files["dtb.img"] = [49010, u.BOARD_DTB]
        managed = {u.SYSTEM: [414867456, u.FULL_SHA]}
        for loader in u.LOADERS.keys() - {u.CONTROL}:
            with self.assertRaisesRegex(ValueError, "explicit boundary"):
                u.compatible(files, managed, loader, release="v6.23-size")
            with patch.dict(u.CONTRACT, boundary_trial=True):
                u.compatible(files, managed, loader, release="v6.23-size")
                with self.assertRaisesRegex(ValueError, "exceeds installed"):
                    u.compatible(files, managed, u.CONTROL, release="v6.23-size")
                with self.assertRaisesRegex(ValueError, "explicit boundary"):
                    u.compatible(files, managed, loader, release="v6.23-slab")
                with self.assertRaisesRegex(ValueError, "explicit boundary"):
                    u.compatible(dict(files, KERNEL=[62 << 20, u.SLAB]), managed, loader,
                                 release="v6.23-size")
                self.assertRaisesRegex(ValueError, "incompatible", u.verify, self.bundle, self.pub)

    def test_loader_specific_signature(self):
        for digest in u.LOADERS.keys() - {u.CONTROL}:
            with patch.dict(u.CONTRACT, bootloader=digest):
                self.assertRaisesRegex(ValueError, "incompatible", u.verify, self.bundle, self.pub)
                for name in ("update.json", "update.sig"):
                    (self.bundle/name).unlink()
                u.sign(self.flash, self.data, self.bundle, self.key)
                self.assertEqual(u.verify(self.bundle, self.pub)["contract"]["bootloader"], digest)
            self.assertRaisesRegex(ValueError, "incompatible", u.verify, self.bundle, self.pub)

    def test_loader_never_travels_with_os(self):
        put(self.bundle, "uboot.bin", b"unmanaged")
        with self.assertRaisesRegex(ValueError, "bundle member"):
            u.install(*self.args)
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_trial_identity(self):
        root = self.data.parent/"root"
        put(root, "proc/device-tree/compatible", b"anbernic,rg34xx-sp\0other\0")
        put(root, "sys/block/mmcblk0/size", b"121561088\n")
        put(root, "sys/block/mmcblk0/mmcblk0p2/start", b"294912\n")
        disk = bytearray(16 << 20)
        disk[:512] = next(trial_update.tables(trial_update.geometry("A", 121561088)))[1]
        disk[8192:8192+411977] = b"test"*102994+b"."
        put(root, "dev/mmcblk0", disk)
        with self.assertRaisesRegex(ValueError, "loader"):
            trial_update.identify(root, self.data)
        digest = u.hashlib.sha256(disk[8192:8192+411977]).hexdigest()
        with patch.dict(u.CONTRACT, bootloader=digest), patch.dict(u.LOADERS, {digest: 17_563_981}):
            self.assertEqual(trial_update.identify(root, self.data), u.hashlib.sha256(disk).digest())
            disk[454] ^= 1
            put(root, "dev/mmcblk0", disk)
            with self.assertRaisesRegex(ValueError, "partition map"):
                trial_update.identify(root, self.data)
            put(root, "sys/block/mmcblk0/size", b"1000144896")
            with self.assertRaisesRegex(ValueError, "card"):
                trial_update.identify(root, self.data)

    def test_independently_pinned_trial_card(self):
        root = self.data.parent/"root"
        put(root, "proc/device-tree/compatible", b"anbernic,rg34xx-sp\0")
        card, board = bytes(range(16)), bytes(range(16, 32))
        put(root, "sys/block/mmcblk0/device/cid", card.hex().encode())
        put(root, "sys/bus/nvmem/devices/sunxi-sid0/nvmem", board+b"unused")
        put(root, "sys/block/mmcblk0/mmcblk0p2/start", b"294912")
        sectors = 123473920
        put(root, "sys/block/mmcblk0/size", str(sectors).encode())
        disk = bytearray(16 << 20)
        disk[:512] = next(trial_update.tables(trial_update.geometry("A", sectors)))[1]
        put(root, "dev/mmcblk0", disk)
        def sha(value):
            return u.hashlib.sha256(value).hexdigest()
        pin = dict(sectors=sectors, card=sha(card), board=sha(board), prefix=sha(disk))
        loader = sha(disk[8192:8192+411977])
        with patch.dict(u.CONTRACT, bootloader=loader), patch.dict(u.LOADERS, {loader: 1}):
            self.assertRaises(ValueError, trial_update.identify, root, self.data)
            self.assertEqual(trial_update.identify(root, self.data, pin).hex(), pin["prefix"])
            for field in pin:
                self.assertRaises(ValueError, trial_update.identify, root, self.data,
                                  {**pin, field: "wrong"})
            disk[454] ^= 1
            put(root, "dev/mmcblk0", disk)
            pin["prefix"] = sha(disk)
            self.assertRaisesRegex(ValueError, "partition map", trial_update.identify, root,
                                   self.data, pin)
            # The wider image needs an independent geometry pin, the kernel's
            # matching p2 start, a matching MBR and the complete prefix digest.
            disk[:512] = next(trial_update.tables(trial_update.geometry("A", sectors, boot_mib=192)))[1]
            put(root, "dev/mmcblk0", disk)
            pin["prefix"] = sha(disk)
            self.assertRaisesRegex(ValueError, "partition map", trial_update.identify, root, self.data, pin)
            pin["boot_mib"] = 192
            self.assertRaisesRegex(ValueError, "wrong p2", trial_update.identify, root, self.data, pin)
            put(root, "sys/block/mmcblk0/mmcblk0p2/start", b"425984")
            self.assertEqual(trial_update.identify(root, self.data, pin).hex(), pin["prefix"])
            disk[-1] ^= 1
            put(root, "dev/mmcblk0", disk)
            self.assertRaisesRegex(ValueError, "boot prefix", trial_update.identify, root, self.data, pin)

    def test_maintenance_requires_exact_image_and_untouched_surroundings(self):
        prefix = bytearray(16 << 20)
        prefix[:512] = next(trial_update.tables(trial_update.geometry("A", 121561088)))[1]
        prefix[8192:] = b"a" * (len(prefix)-8192)
        prefix = bytes(prefix)
        area = prefix[8192:8192+(1 << 20)]
        image = b"b"*411977
        control, new = (u.hashlib.sha256(data).hexdigest() for data in (area[:len(image)], image))
        with patch.object(u, "CONTROL", control), patch.dict(u.LOADERS, {control: 1, new: 2}):
            trial = maintenance.expected_trial(prefix, area, image, new)
            self.assertEqual(trial[8192+len(image):], prefix[8192+len(image):])
            sectors = 123473920
            other = next(trial_update.tables(trial_update.geometry("A", sectors)))[1] + prefix[512:]
            self.assertRaisesRegex(ValueError, "partition map", maintenance.expected_trial,
                                   other, area, image, new)
            self.assertRaisesRegex(ValueError, "partition map", maintenance.expected_trial,
                                   prefix, area, image, new, sectors=sectors)
            self.assertEqual(maintenance.expected_trial(other, area, image, new, sectors=sectors),
                             other[:512] + trial[512:])
            self.assertRaisesRegex(ValueError, "backup", maintenance.expected_trial,
                                   prefix, area[:-1]+b"x", image, new)
            self.assertRaisesRegex(ValueError, "loader", maintenance.expected_trial,
                                   prefix, area, image[:-1]+b"x", new)
        for state, exact in (("original", prefix), ("trial", trial)):
            maintenance.check_capture(prefix, trial, exact, state)
            for pos in (0, 8192, 8192+len(image), len(prefix)-1):
                bad = bytearray(exact)
                bad[pos] ^= 1
                self.assertRaises(ValueError, maintenance.check_capture, prefix, trial, bad, state)
            torn = trial[:65536]+prefix[65536:]
            self.assertRaises(ValueError, maintenance.check_capture, prefix, trial, torn, state)

    def test_not_accepted(self):
        with self.assertRaises(ValueError):
            u.install(*self.args, accept=True)
        self.assertEqual(self.base, u.current(self.flash, self.data))

    def test_volume_failure_never_advances_to_the_next_phase(self):
        boot, runtime = u.paths(self.flash, self.data, "v2")
        old, old_runtime = u.paths(self.flash, self.data, "v1")
        selector = self.flash/u.SELECTOR
        def stop_on_parent(path):
            if path == stop:
                raise OSError("volume flush failed")

        for stop in (runtime.parent, boot.parent, selector.parent):
            with patch.object(u, "sync_volume", side_effect=stop_on_parent):
                self.assertRaisesRegex(OSError, "flush", u.install, *self.args)
            self.assertEqual(u.current(self.flash, self.data), self.base)
            if stop == runtime.parent:
                self.assertFalse(boot.exists())
                self.assertFalse(u.staging(boot).exists())

        # A rename that succeeded in cache may still fail the volume flush.
        def fail_after_activation(path):
            if path == selector.parent and u.selected(selector) == "v2":
                raise OSError("final flush failed")
        with patch.object(u, "sync_volume", side_effect=fail_after_activation):
            self.assertRaisesRegex(OSError, "final flush", u.install, *self.args)
        self.assertEqual(u.selected(selector), "v2")
        for stop in (self.data, self.flash):
            with patch.object(u, "sync_volume", side_effect=stop_on_parent):
                self.assertRaisesRegex(OSError, "flush", u.install, *self.args)
                self.assertRaisesRegex(OSError, "flush", u.install, *self.args, accept=True)
            self.assertEqual(u.validate(old, old_runtime), self.base)
        u.install(*self.args, accept=True)

    def test_recover_unbootable_target_with_only_signed_metadata(self):
        u.install(*self.args)
        for name in ("boot", "runtime"):
            shutil.rmtree(self.bundle/name)
        target, runtime = u.paths(self.flash, self.data, "v2")
        (target/"KERNEL").unlink()
        (runtime/u.SYSTEM).write_bytes(b"damaged")
        selector = self.flash/u.SELECTOR
        active = selector.read_bytes()
        selector.write_bytes(b"other")
        self.assertRaisesRegex(ValueError, "signed target", u.revert, *self.args)
        self.assertEqual(selector.read_bytes(), b"other")
        selector.write_bytes(active)
        with self.assertRaises(InterruptedError), patch.object(u, "sync_dir", side_effect=InterruptedError):
            u.revert(*self.args)
        u.revert(*self.args)
        self.assertEqual(u.current(self.flash, self.data), self.base)
        self.assertEqual((runtime/u.SYSTEM).read_bytes(), b"damaged")
        selector.unlink()
        u.repair(*self.args, "v1")
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_revert_requires_signed_intact_base(self):
        u.install(*self.args)
        selector = (self.flash/u.SELECTOR).read_bytes()
        sig = self.bundle/"update.sig"
        saved = sig.read_bytes()
        sig.write_bytes(saved[::-1])
        self.assertRaises(subprocess.CalledProcessError, u.revert, *self.args)
        sig.write_bytes(saved)
        old, runtime = u.paths(self.flash, self.data, "v1")
        (runtime/u.SYSTEM).write_bytes(b"changed")
        self.assertRaises(ValueError, u.revert, *self.args)
        self.assertRaises(ValueError, u.install, *self.args, accept=True)
        self.assertEqual(u.inventory(old), self.base["boot"])
        self.assertEqual((self.flash/u.SELECTOR).read_bytes(), selector)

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

    def test_restore_after_retirement(self):
        u.install(*self.args)
        u.install(*self.args, accept=True)
        boot, runtime = u.paths(self.flash, self.data, "v2")
        first = u.inventory(self.flash), u.inventory(self.data)
        for path in (boot/"KERNEL", runtime/u.SYSTEM, boot/"deploy-manifest.tsv",
                     self.flash/u.SELECTOR):
            path.write_bytes(b"damaged")
        shutil.rmtree(runtime/"packs")
        (boot/u.SELECTOR).unlink()
        (boot/"bird/bird-launcher").unlink()
        (runtime/u.SCRATCH).write_bytes(b"partial")
        with patch.object(u, "publish", wraps=u.publish) as writes:
            u.restore(*self.args, "v2")
            self.assertEqual(writes.call_args_list[-1].args[1], self.flash/u.SELECTOR)
            self.assertNotIn(boot/"dtb.img", [call.args[1] for call in writes.call_args_list])
            writes.reset_mock()
            u.restore(*self.args, "v2", capacity=lambda _: 0)
            writes.assert_not_called()
        self.assertEqual((u.inventory(self.flash), u.inventory(self.data)), first)
        (boot/".complete").unlink()
        shutil.rmtree(runtime)
        (self.flash/u.SELECTOR).unlink()
        u.restore(*self.args, "v2")
        self.assertEqual((u.inventory(self.flash), u.inventory(self.data)), first)

    def test_restore_refuses_other_installations_and_damage_outside_the_os(self):
        initial = (self.flash/u.SELECTOR).read_bytes()
        u.install(*self.args)
        boot, runtime = u.paths(self.flash, self.data, "v2")
        (runtime/u.SYSTEM).write_bytes(b"damaged")
        (boot/"KERNEL").unlink()
        selector = self.flash/u.SELECTOR
        with patch.object(u, "publish") as writes:
            self.assertRaisesRegex(ValueError, "signed target", u.restore, *self.args, "v1")
            for volume in (self.flash, self.data):
                with self.assertRaisesRegex(ValueError, "capacity"):
                    u.restore(*self.args, "v2", capacity=lambda p: 0 if volume in p.parents else 2**32)
            for bad in (initial, b"dev-current"):
                selector.write_bytes(bad)
                self.assertRaisesRegex(ValueError, "selected|development", u.restore, *self.args, "v2")
            selector.write_bytes((boot/u.SELECTOR).read_bytes())
            put(boot, "unexpected", b"keep")
            self.assertRaisesRegex(ValueError, "unexpected", u.restore, *self.args, "v2")
            (boot/"unexpected").unlink()
            (boot/"KERNEL").mkdir()
            self.assertRaisesRegex(ValueError, "directory", u.restore, *self.args, "v2")
            (boot/"KERNEL").rmdir()
            (boot/"KERNEL").symlink_to(self.data/"ROMS/GB/Test.sav")
            self.assertRaisesRegex(ValueError, "unsafe", u.restore, *self.args, "v2")
            (boot/"KERNEL").unlink()
            for name in ("deploy-manifest.tsv", ".complete"):
                (boot/name).write_bytes(b"wrong variant")
            self.assertRaisesRegex(ValueError, "installed manifest", u.restore, *self.args, "v2")
            (self.bundle/"runtime"/u.SYSTEM).write_bytes(b"bad")
            self.assertRaises(ValueError, u.restore, *self.args, "v2")
            writes.assert_not_called()
        self.assertEqual((runtime/u.SYSTEM).read_bytes(), b"damaged")
        self.assertEqual(u.validate(*u.paths(self.flash, self.data, "v1")), self.base)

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
