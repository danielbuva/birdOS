#!/usr/bin/env python3
"""Fault injection on two disposable directories with a throwaway signer."""
import contextlib
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import offline as u
import packed
import themes
import components
import trial_update
import kernel_trial


def put(root, name, data):
    path = root/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def archive(version):
    """Two parts in a row, as a build's: the common tools, then our scripts and menu."""
    base = themes.packed([themes.entry("usr/bin/busybox", 0o100755, b"busybox"+version.encode())])
    ours = [themes.entry("init", 0o100755, b"#!/bin/sh\n"), themes.entry("opt/bird", 0o40755),
            themes.entry("bird-release-loader.sh", 0o100644, f"BIRD_LOADER_RELEASE={version}\n".encode()),
            themes.entry("opt/bird/bird-launcher", 0o100755, b"our menu"*99),
            themes.entry("opt/bird/launcher-base.xrgb", 0o100644, b"our picture"*99),
            themes.entry("opt/bird/bird-card-keys", 0o100755, b"keys")]
    return base + bytes(-len(base) % 512) + themes.packed(ours)


def with_late(start, front):
    """A KERNEL in two halves that needs a late part, and the start archive with that part behind it, as
    tools/kernel-split/split.py writes both."""
    late = b"late code of "*999
    kernel = u.HALVES+bytes(32)+struct.pack("<2Q", len(late), 0)+front
    return kernel, u.together(start, b"BIRDLATE"+struct.pack("<Q", len(late))+hashlib.sha256(kernel).digest()
                              + hashlib.sha256(late).digest()[:16]+late)


def start_that_knows(*words):
    size = 64 + sum(len(w)+1 for w in words)
    body = struct.pack("<IIQI", 1, size, 0x4a100040, 0).ljust(56, b"\0") + b"".join(w+b"\0" for w in words)
    return struct.pack("<II", 0x54525453, zlib.crc32(body)) + body


def fixture(boot, runtime, version, options, *, kernel=None, system=None, inputs=u.REQUIRED_INPUTS, pack=None,
            panel2=False, start=None, start_archive=None, more=(), speeds=False):
    """start: the build's START file, which its selector then speaks of.
    speeds: a START that knows the memory card's fast mode, and a start file for each speed.
    pack: bird/ as one file. test-packed.py runs the update tests with it for every build but the first."""
    pack = version != "v1" and bool(os.environ.get("BIRD_TEST_PACK")) if pack is None else pack
    root = f"/bird-releases/{version}"
    selector = (f"LABEL BIRD\n  LINUX {root}/KERNEL\n  INITRD {root}/bird-initramfs.cpio.gz\n"
                f"  FDT {root}/dtb.img\n  APPEND bird_release={version}\n")
    if start is not None:
        selector = selector[:-1]+" bird.unfinished=1 bird.start=1\n"
        put(boot, u.START, start)
    if speeds:  # "before": as the builds before the choice, whose one start file asks for the fast mode.
        word = "150" if speeds == "before" else "off"
        selector = selector[:-1]+f" bird.unfinished=1 bird.start=1 bird.card18={word}\n"
        put(boot, u.START, start_that_knows(u.CARD_FAST))
    put(boot, u.SELECTOR, selector.encode())
    if panel2:  # A build for both screens (docs/UNIT_SETUP.md).
        other = u.PANEL2 if panel2 is True else panel2  # or u.RG_SP
        put(boot, other, u.second_panel(selector.encode(), version, other))
        put(boot, u.OTHER_STARTS[other], b"revised"+version.encode())
    for usual, fast in u.FASTER.items() if speeds is True else ():
        if (boot/usual).exists():
            put(boot, fast, u.faster((boot/usual).read_bytes()))
    for path in ("KERNEL", "dtb.img", "bird-initramfs.cpio.gz", "post-flash.sh",
                 "bird/bird-launcher", "bird/run-content.sh"):
        put(boot, path, (path+version).encode())
    if start_archive is None:
        start_archive = archive(version)
    if kernel is not None:
        put(boot, "KERNEL", kernel)
    elif version == "v1":  # So the update tests go from a build with a late part to one without, and back.
        kernel, start_archive = with_late(start_archive, b"KERNELv1")
        put(boot, "KERNEL", kernel)
    put(boot, "bird-initramfs.cpio.gz", start_archive)
    put(boot, "mount-storage.sh", f"# {version}\nSTORAGE_IMAGE=/birddata/{u.STORAGE}\n".encode())
    put(boot, "bird/supervisor.sh", f"RELEASE_ID={version}\n".encode())
    put(boot, "bird/bird-device-contract.tsv",
        b"dtb.compatible\tstring\tanbernic,rg34xx-sp\nkernel.release\tstring\t7.0.11\n"
        b"storage.content_device\tstring\t/dev/mmcblk0p2\n"
        b"storage.root_device\tstring\t/birddata/Bird/runtime/storage.ext4\n")
    put(runtime, u.SYSTEM, version.encode() if system is None else system)
    selected, packs = u.resolve(options)
    put(runtime, "components.json", u.encode(dict(schema=1, release=version, options=selected, packs=packs)))
    for name in packs:
        put(runtime, "packs/"+name+".birdpack", (name+version).encode())
    if pack:
        put(boot, "bird/"+packed.PICTURE, b"background"+version.encode())
    for path in more:
        put(boot, path, more[path] if isinstance(more, dict) else path.encode())
    size, sha = u.record(runtime/u.SYSTEM)
    manifest = f"schema\tbird-deploy-v1\nrelease\t{version}\ninput\t{u.SYSTEM}\t644\t{size}\t{sha}\tfixture\n"
    for name in sorted(set(inputs) - {u.SYSTEM, "KERNEL", "dtb.img"}):
        manifest += f"input\t{name}\t644\t{size}\t{sha}\tfixture\n"
    for path, (size, sha) in u.inventory(boot).items():
        if path in ("KERNEL", "dtb.img"):
            manifest += f"input\t{path}\t644\t{size}\t{sha}\tfixture\n"
        manifest += f"file\t{path}\t644\t{size}\t{sha}\n"
    if pack:
        rows = [line.split("\t") for line in manifest.splitlines()]
        packed.make(boot, rows, u.record)
        manifest = "".join("\t".join(row)+"\n" for row in rows)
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
    def test_storage_image_must_be_the_cards(self):
        # A trial packed by hand once kept the source path. It started to a
        # menu that opened nothing.
        for line in ("STORAGE_IMAGE=/birddata/MUOS/runtime/ROCKNIX-STORAGE", "# none",
                     f"STORAGE_IMAGE=/birddata/{u.STORAGE}\nSTORAGE_IMAGE=/dev/mmcblk0p5"):
            boot = self.bundle/"boot"
            old = u.record(boot/"mount-storage.sh")
            put(boot, "mount-storage.sh", (line + "\n").encode())
            size, sha = u.record(boot/"mount-storage.sh")
            manifest = (boot/"deploy-manifest.tsv").read_text().replace(
                f"mount-storage.sh\t644\t{old[0]}\t{old[1]}", f"mount-storage.sh\t644\t{size}\t{sha}")
            put(boot, "deploy-manifest.tsv", manifest.encode())
            put(boot, ".complete", u.record(boot/"deploy-manifest.tsv")[1].encode())
            with self.assertRaisesRegex(ValueError, "wrong storage image"):
                u.validate(boot, self.bundle/"runtime")

    def test_a_kernel_and_its_late_part(self):
        # Without its own late part Linux restarts before the menu, every time. The card has to refuse it.
        base = archive("v3")
        kernel, whole = with_late(base, b"front")
        other = with_late(base, b"another front")[1]
        for name, front, start, good in (("both", kernel, whole, True), ("neither", b"whole", base, True),
                                         ("no late part", kernel, base, False), ("another's", kernel, other, False),
                                         ("not asked for", b"whole", whole, False)):
            with self.subTest(name):
                self.assertEqual(u.belong(front[:64], hashlib.sha256(front).hexdigest(), u.apart(start)[1]), good)
                boot, runtime = self.bundle/name/"boot", self.bundle/name/"runtime"
                with patch(__name__+".archive", lambda version: start):
                    fixture(boot, runtime, "v3", [], kernel=front)
                triple = tuple(u.record(p)[1] for p in (boot/"KERNEL", boot/"dtb.img", runtime/u.SYSTEM))
                refused = self.assertRaisesRegex(ValueError, "two parts don't belong together")
                with patch.object(u, "PAIRINGS", {triple}), contextlib.nullcontext() if good else refused:
                    u.validate(boot, runtime)

    def test_dependencies(self):
        new = u.verify(self.bundle, self.pub)["target"]
        self.assertIn("wifi", new["options"])
        self.assertNotIn("music", new["options"])
        self.assertEqual(u.resolve([]), ([], []))
        self.assertRaises(ValueError, u.resolve, ["hdmi"])

    def test_native_routes_bind_exact_selected_provider(self):
        import payload
        boot, runtime = self.bundle/"native-boot", self.bundle/"native-runtime"
        release = "v6.23-route-test"
        fixture(boot, runtime, release, ["sys-gb", "sys-gbc"])
        runner = boot/"bird/run-content.sh"
        source = Path(__file__).resolve().parents[1]/"stock-root/run-content.sh"
        shutil.copyfile(source, runner)
        manifest = boot/"deploy-manifest.tsv"
        rows = [line.split("\t") for line in manifest.read_text().splitlines()]
        leaves = {f"usr/lib/libretro/gambatte_libretro.{ext}": ("71", digit*64)
                  for ext, digit in (("so", "1"), ("info", "2"))}
        header = ["birdpack\t1", "id\tcore-gambatte", "release\t"+release] + [
            f"{name}\t{size}\t{sha}" for name, (size, sha) in leaves.items()]
        path = boot/"bird/core-routes.tsv"
        system = runtime/u.SYSTEM
        staged = runtime/"selection"
        staged.mkdir()
        for member in ("components.json", "packs"):
            (runtime/member).rename(staged/member)
        with patch.object(components, "read_core_pack", return_value=(header, leaves)) as read:
            payload.bind_routes(boot, staged, release, native_rows=rows)
        read.assert_called_once()
        for member in ("components.json", "packs"):
            (staged/member).rename(runtime/member)
        staged.rmdir()

        def rebind_manifest():
            for row in rows:
                if row[0] == "file":
                    size, sha = u.record(boot/row[1])
                    row[3:] = [str(size), sha]
            manifest.write_text("".join("\t".join(row)+"\n" for row in rows))
            (boot/".complete").write_text(u.record(manifest)[1]+"\n")

        rebind_manifest()
        triple = tuple(u.record(p)[1] for p in (boot/"KERNEL", boot/"dtb.img", system))
        with patch.object(u, "SPLIT_SHA", triple[2]), patch.object(u, "PAIRINGS", {triple}):
            target = u.validate(boot, runtime)
            self.assertEqual(target["boot"]["bird/core-routes.tsv"], u.record(path))
            table = path.read_text().splitlines(keepends=True)
            self.assertEqual([line.split("\t")[0] for line in table[1:]], ["GB", "GBC"])
            path.write_text("".join(table[:-1]))
            rebind_manifest()
            with self.assertRaisesRegex(ValueError, "native route"):
                u.validate(boot, runtime)
            with self.assertRaisesRegex(ValueError, "altered bundle"):
                u.validate(boot, runtime, expected=target)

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
        leaves = {f"usr/lib/libretro/gambatte_libretro.{ext}": ("2", c*64)
                  for ext, c in (("so", "a"), ("info", "b"))}
        # Keep the host-only inventory double; test-selection reads real images.
        with patch("components.read_core_pack", return_value=(header.replace("v2", "v1").splitlines(), leaves)):
            self.assertRaises(ValueError, components.assemble, src, out, "v2", ["sys-gb"])
        self.assertFalse(out.exists())
        with patch("components.read_core_pack", return_value=(header.splitlines(), leaves)):
            self.assertRaisesRegex(ValueError, "core readback", components.assemble, src, out, "v2", ["sys-gb"])
        self.assertFalse(out.exists())
        entry["files"] = 2
        put(src, "packs-manifest.json", u.encode(manifest))
        rows = header.splitlines()[:3] + ["\t".join((leaf, *pair)) for leaf, pair in leaves.items()]
        with patch("components.read_core_pack", return_value=(rows, leaves)):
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

    def test_read_only_plan_and_revalidation(self):
        boot, runtime = u.paths(self.flash, self.data, "v2")
        target = u.verify(self.bundle, self.pub)["target"]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            u.main(["verify", str(self.bundle), str(self.pub)])
            u.main(["plan", *map(str, self.args)])
        verified, report = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(verified["options"], target["options"])
        self.assertEqual(report["action"], "install")
        self.assertEqual(report["active"], "v1")
        for key in ("runtime", "boot"):
            self.assertEqual(report[key]["payload_bytes"], sum(v[0] for v in target[key].values()))
            self.assertEqual(report[key]["files_to_copy"], len(target[key]))
        # Both fixture roots draw on the same filesystem, not two free-space pools.
        total = sum(report[key]["required_bytes"] for key in ("runtime", "boot"))
        self.assertRaisesRegex(ValueError, "capacity", u.install, *self.args, capacity=lambda _: total-1)
        (self.bundle/"runtime"/u.SYSTEM).write_bytes(b"changed after inspection")
        self.assertRaises(ValueError, u.install, *self.args)
        self.assertFalse(any(p.exists() for p in (runtime, boot, u.staging(runtime), u.staging(boot))))
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_resume_counts_only_missing_payload_not_interrupted_scratch(self):
        boot, runtime = u.paths(self.flash, self.data, "v2")
        partial = u.staging(runtime)
        partial.mkdir()
        with (partial/u.SCRATCH).open("wb") as scratch:
            scratch.truncate(128 << 20)
        shutil.copyfile(self.bundle/"runtime"/u.SYSTEM, partial/u.SYSTEM)
        with patch.object(u, "record", wraps=u.record) as reads:
            report = u.preflight(*self.args)
        self.assertNotIn(partial/u.SCRATCH, [c.args[0] for c in reads.call_args_list])
        files = u.verify(self.bundle, self.pub)["target"]["runtime"]
        self.assertEqual(report["runtime"]["files_to_copy"], len(files)-1)
        self.assertEqual(report["runtime"]["payload_bytes"], sum(v[0] for k, v in files.items() if k != u.SYSTEM))
        self.assertGreaterEqual(u.remaining(runtime, files), (len(files)-1)*u.PER_FILE)
        def stop(step):
            if step == "runtime":
                raise InterruptedError
        self.assertRaises(InterruptedError, u.install, *self.args, checkpoint=stop)
        capacity = lambda parent: 0 if parent == runtime.parent else 2**32
        self.assertEqual(u.preflight(*self.args, capacity=capacity)["runtime"]["required_bytes"], 0)
        u.install(*self.args, capacity=capacity)
        self.assertEqual(u.preflight(*self.args, capacity=lambda _: 0)["action"], "already-active")
        self.assertFalse(u.staging(boot).exists())

    def test_ambiguous_scratch_and_directories_never_become_owned(self):
        boot, runtime = u.paths(self.flash, self.data, "v2")
        selector_dir = self.flash/"extlinux"
        for directory in (selector_dir, boot.parent):
            for alias in (u.SCRATCH.upper(), u.SCRATCH+"."):
                put(directory, alias, b"keep")
                self.assertRaisesRegex(ValueError, "ambiguous", u.install, *self.args)
                self.assertFalse(u.staging(runtime).exists())
                self.assertEqual((directory/alias).read_bytes(), b"keep")
                (directory/alias).unlink()
        (selector_dir/u.SCRATCH).symlink_to(self.data/"ROMS/GB/Test.sav")
        self.assertRaises(ValueError, u.install, *self.args)
        (selector_dir/u.SCRATCH).unlink()
        for dest in (u.staging(boot)/"BIRD", u.staging(runtime)/"unmanaged"):
            dest.mkdir(parents=True)
            self.assertRaisesRegex(ValueError, "directory", u.install, *self.args)
            self.assertTrue(dest.is_dir())
            dest.rmdir()
        self.assertFalse(runtime.exists())
        u.install(*self.args)
        old_boot, old_runtime = u.paths(self.flash, self.data, "v1")
        orphan = old_runtime/"unmanaged"
        orphan.mkdir()
        self.assertRaisesRegex(ValueError, "directory", u.install, *self.args, accept=True)
        self.assertTrue(orphan.is_dir())
        self.assertEqual(u.validate(old_boot, old_runtime), self.base)

    def test_ambiguous_staged_and_partial_after_revert(self):
        u.install(*self.args)
        u.revert(*self.args)
        boot, _ = u.paths(self.flash, self.data, "v2")
        put(u.staging(boot), "unknown", b"preserve")
        self.assertRaisesRegex(ValueError, "both staged and partial", u.install, *self.args)
        self.assertEqual((u.staging(boot)/"unknown").read_bytes(), b"preserve")
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_directory_aliases_are_not_release_or_retirement_authority(self):
        boot, runtime = u.paths(self.flash, self.data, "v2")
        for dest in (boot, runtime, u.staging(boot), u.staging(runtime)):
            alias = dest.with_name(dest.name.upper())
            put(alias, "notes", b"preserve")
            self.assertRaisesRegex(ValueError, "ambiguous", u.install, *self.args)
            self.assertEqual((alias/"notes").read_bytes(), b"preserve")
            (alias/"notes").unlink()
            alias.rmdir()
        u.install(*self.args)
        old, data_root = u.paths(self.flash, self.data, "v1")
        alias = data_root.with_name("V1")
        data_root.rename(alias)
        self.assertRaisesRegex(ValueError, "ambiguous", u.install, *self.args, accept=True)
        self.assertEqual(u.validate(old, alias), self.base)

    def test_copy_errors_read_only_and_stale_source(self):
        boot, runtime = u.paths(self.flash, self.data, "v2")
        if os.geteuid() != 0:
            mode = boot.parent.stat().st_mode
            boot.parent.chmod(0o555)
            try:
                self.assertRaisesRegex(ValueError, "read-only", u.install, *self.args)
                self.assertFalse(u.staging(runtime).exists())
            finally:
                boot.parent.chmod(mode)
        def failed_copy(src, dst):
            dst.write(src.read(1))
            raise OSError(errno.ENOSPC, "volume filled during copy")
        with patch.object(shutil, "copyfileobj", failed_copy):
            for _ in range(2):
                with self.assertRaises(OSError) as error:
                    u.install(*self.args)
                self.assertEqual(error.exception.errno, errno.ENOSPC)
                self.assertFalse((u.staging(runtime)/u.SCRATCH).exists())
                self.assertEqual(u.current(self.flash, self.data), self.base)
        path = self.bundle/"runtime"/u.SYSTEM
        original = path.read_bytes()
        def replace_after_check(step):
            if step == "preflight":
                path.write_bytes(original+b"more")
        self.assertRaisesRegex(ValueError, "source length", u.install, *self.args, checkpoint=replace_after_check)
        self.assertEqual(u.current(self.flash, self.data), self.base)
        path.write_bytes(original)
        u.install(*self.args)
        self.assertEqual(u.current(self.flash, self.data)["release"], "v2")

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

    def test_signed_metadata_types_and_payload_before_decompression(self):
        body = (self.bundle/"update.json").read_bytes()
        signature = (self.bundle/"update.sig").read_bytes()
        for value in (True, 1.0):
            for key in ("contract", "inventory"):
                meta = json.loads(body)
                if key == "contract":
                    meta["contract"]["state"] = value
                else:
                    meta["base"]["boot"]["KERNEL"][0] = value
                altered = u.encode(meta)
                put(self.bundle, "update.json", altered)
                put(self.bundle, "update.sig", subprocess.check_output(
                    ["openssl", "dgst", "-sha256", "-sign", self.key], input=altered))
                self.assertRaisesRegex(ValueError, "incompatible|inventory", u.signed_transition,
                                       self.bundle, self.pub)
        put(self.bundle, "update.json", body)
        put(self.bundle, "update.sig", signature)
        put(self.bundle, "boot/bird-initramfs.cpio.gz", b"corrupt")
        with patch.object(u.gzip, "open") as decompress:
            self.assertRaisesRegex(ValueError, "altered bundle", u.verify, self.bundle, self.pub)
            decompress.assert_not_called()
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_unsigned_empty_directories_cannot_travel_in_an_update(self):
        for name in ("boot/bird/unmanaged", "runtime/packs/unmanaged"):
            extra = self.bundle/name
            extra.mkdir()
            self.assertRaisesRegex(ValueError, "directory", u.verify, self.bundle, self.pub)
            self.assertTrue(extra.is_dir())
            extra.rmdir()
        empty = self.bundle.parent/"minimal"
        fixture(empty/"boot", empty/"runtime", "v2", [])
        extra = empty/"runtime/unmanaged"
        extra.mkdir()
        self.assertRaisesRegex(ValueError, "directory", u.sign, self.flash, self.data, empty, self.key)
        self.assertFalse((empty/"update.json").exists())
        extra.rename(empty/"runtime/packs")
        u.sign(self.flash, self.data, empty, self.key)
        self.assertEqual(u.verify(empty, self.pub)["target"]["options"], [])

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
                u.compatible(files, old["runtime"])
        with patch.object(u, "KERNEL_LIMIT", 1):
            with self.assertRaisesRegex(ValueError, "exceeds loader limit"):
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

    def test_a_bundle_for_another_loader_is_refused(self):
        with patch.dict(u.CONTRACT, bootloader="0"*64):
            self.assertRaisesRegex(ValueError, "incompatible", u.verify, self.bundle, self.pub)

    def test_loader_never_travels_with_os(self):
        put(self.bundle, "uboot.bin", b"unmanaged")
        with self.assertRaisesRegex(ValueError, "bundle member"):
            u.install(*self.args)
        self.assertEqual(u.current(self.flash, self.data), self.base)

    def test_spare_prefix(self):
        sectors = 124000000
        parts = trial_update.geometry("A", sectors)
        disk = bytearray(16 << 20)
        disk[:512] = next(trial_update.tables(parts))[1]
        loader = b"T" * u.LOADER_BYTES
        disk[8192:8192+len(loader)] = loader
        capture = self.data.parent/"prefix"
        capture.write_bytes(disk)
        digest = u.hashlib.sha256(loader).hexdigest()
        with self.assertRaisesRegex(ValueError, "loader"):
            trial_update.spare_prefix(capture)
        with patch.object(u, "LOADER", digest):
            self.assertEqual(trial_update.spare_prefix(capture), (disk, loader, parts))
            for offset, why in [(454, "partition map"), (512, "outside loader"),
                                (8192, "unsupported loader"), (len(disk)-1, "outside loader")]:
                disk[offset] ^= 1
                capture.write_bytes(disk)
                with self.assertRaisesRegex(ValueError, why):
                    trial_update.spare_prefix(capture)
                disk[offset] ^= 1
            capture.write_bytes(disk[:-1])
            with self.assertRaisesRegex(ValueError, "16 MiB"):
                trial_update.spare_prefix(capture)
            link = self.data.parent/"link"
            link.symlink_to(capture)
            with self.assertRaisesRegex(ValueError, "regular file"):
                trial_update.spare_prefix(link)

    def test_trial_identity(self):
        root = self.data.parent/"root"
        put(root, "proc/device-tree/compatible", b"anbernic,rg34xx-sp\0other\0")
        put(root, "sys/block/mmcblk0/size", b"121561088\n")
        put(root, "sys/block/mmcblk0/mmcblk0p2/start", b"294912\n")
        disk = bytearray(16 << 20)
        disk[:512] = next(trial_update.tables(trial_update.geometry("A", 121561088)))[1]
        disk[8192:8192+u.LOADER_BYTES] = b"T"*u.LOADER_BYTES
        put(root, "dev/mmcblk0", disk)
        with self.assertRaisesRegex(ValueError, "loader"):
            trial_update.identify(root, self.data)
        digest = u.hashlib.sha256(disk[8192:8192+u.LOADER_BYTES]).hexdigest()
        with patch.object(u, "LOADER", digest):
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
        loader = sha(disk[8192:8192+u.LOADER_BYTES])
        with patch.object(u, "LOADER", loader):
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
        replace = os.replace

        def interrupted(*names):
            replace(*names)
            raise InterruptedError
        with self.assertRaises(InterruptedError), patch.object(os, "replace", interrupted):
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

    def test_restore_is_not_reconfiguration_with_an_identical_boot_tree(self):
        other = self.bundle.parent/"minimal"
        for name in ("boot", "runtime"):
            shutil.copytree(self.bundle/name, other/name)
        options, packs = u.resolve(["sys-gb"])
        put(other, "runtime/components.json", u.encode(dict(schema=1, release="v2", options=options, packs=packs)))
        for path in (other/"runtime/packs").iterdir():
            if path.stem not in packs:
                path.unlink()
        u.sign(self.flash, self.data, other, self.key)
        minimal = self.flash, self.data, other, self.pub
        u.install(*minimal)
        installed = u.current(self.flash, self.data)
        self.assertEqual(installed["boot"], u.verify(self.bundle, self.pub)["target"]["boot"])
        _, runtime = u.paths(self.flash, self.data, "v2")
        for damaged in (False, True):
            if damaged:
                (runtime/u.SYSTEM).unlink()
            with patch.object(u, "publish") as writes:
                self.assertRaisesRegex(ValueError, "different installed component", u.restore, *self.args, "v2")
                writes.assert_not_called()
        (runtime/"components.json").write_bytes(b"torn")
        u.restore(*minimal, "v2")
        self.assertEqual(u.current(self.flash, self.data), installed)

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

    def test_retirement_requires_write_access_to_both_trees(self):
        u.install(*self.args)
        old, runtime = u.paths(self.flash, self.data, "v1")
        for directory in (runtime, runtime/"packs"):
            mode = directory.stat().st_mode
            try:
                directory.chmod(0o555)
                # A privileged test runner can bypass the mode bit.
                if os.access(directory, os.W_OK):
                    guard = patch.object(os, "access", side_effect=lambda p, mode: p != directory)
                else:
                    guard = contextlib.nullcontext()
                with guard:
                    self.assertRaisesRegex(ValueError, "read-only", u.install, *self.args, accept=True)
                self.assertEqual(u.validate(old, runtime), self.base)
            finally:
                directory.chmod(mode)
        u.install(*self.args, accept=True)

    def test_replaced_retirement_candidate_survives_late_change(self):
        u.install(*self.args)
        _, runtime = u.paths(self.flash, self.data, "v1")
        candidate = runtime/u.SYSTEM
        def replace_during_boot_cleanup(step):
            if step == "cleanup" and not (runtime/"notes").exists():
                put(runtime, "notes", b"keep")
                # Same byte length, different file, after the DATA precheck.
                put(runtime, "replacement", b"XX")
                (runtime/"replacement").replace(candidate)
        with self.assertRaisesRegex(ValueError, "changed after verification"):
            u.install(*self.args, accept=True, checkpoint=replace_during_boot_cleanup)
        self.assertEqual(candidate.read_bytes(), b"XX")
        self.assertEqual((runtime/"notes").read_bytes(), b"keep")
        self.assertEqual(u.current(self.flash, self.data)["release"], "v2")
        self.assertRaises(ValueError, u.install, *self.args, accept=True)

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
