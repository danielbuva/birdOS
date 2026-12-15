#!/usr/bin/env python3
"""Host contract and signed selection round-trip; no downloaded or device data."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from selection_fixture import fixture, split_fixture
import components
import offline as update
import selection

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"
sys.path.insert(0, str(SYSTEM))
import languages
import packs

CATALOG = json.loads(components.CATALOG.read_bytes())
VECTORS = json.loads((ROOT/"configurator/selection-vectors.json").read_bytes())


def choice(options=(), profile="packs", tags="all"):
    return dict(schema="bird-selection-v1", profile=profile, options=list(options), languages=tags)


class Contract(unittest.TestCase):
    def test_shared_vectors(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"bird-selection.json"
            for row in VECTORS:
                with self.subTest(name=row["name"]):
                    path.write_text(json.dumps(row["plan"]))
                    if not row["valid"]:
                        self.assertRaises(ValueError, selection.read, path)
                        continue
                    result = json.loads(subprocess.check_output([SYSTEM/"build.sh", "check-selection", path]))
                    self.assertEqual(result["plan"], row["plan"])
                    self.assertEqual(result["sha256"], selection.digest(row["plan"]))
                    self.assertEqual(result["packs"], components.resolve(row["plan"]["options"])[1])
            for raw in (b'{"schema":"other",' + update.encode(choice())[1:], b" " * 8192 + update.encode(choice()),
                        b"[" * 3000 + b"]" * 3000, b"\xff", b"null"):
                path.write_bytes(raw)
                self.assertRaises(ValueError, selection.read, path)
            path.write_bytes(update.encode(choice()))
            link = path.with_name("alias")
            link.symlink_to(path)
            self.assertRaises(ValueError, selection.read, link)

    def test_shared_and_excluded_providers(self):
        supported = CATALOG["source"]["options"]
        todos = {o["id"] for o in CATALOG["options"]} - set(supported)
        for name in todos:
            self.assertRaises(ValueError, selection.validate, choice([name]))
        for pair in itertools.chain(itertools.combinations(supported, 2), [supported, []]):
            plan = selection.validate(choice(pair))
            options, ids = components.resolve(plan["options"])
            self.assertEqual(options, list(pair))
            self.assertEqual(ids, sorted({p for o in CATALOG["options"] if o["id"] in pair for p in o["packs"]}))
            self.assertEqual(len(components.routes(options, {p: "a"*64 for p in ids}).splitlines()), len(pair))

    def test_language_cross_product(self):
        for profile, tag in itertools.product(("native", "full", "multilib"), languages.CATALOGS):
            tags = ",".join(sorted({"en", tag}))
            plan = selection.validate(choice(profile=profile, tags=tags))
            reader, psp = languages.selection(plan["languages"])
            self.assertIn("C", reader)
            self.assertIn("en_US", psp)
            r, p = languages.CATALOGS[tag]
            self.assertTrue(not r or r in reader)
            self.assertTrue(set(p.split()) <= psp)
            self.assertRaises(ValueError, selection.split_options, plan)
        # A matching release name or a legacy full-image hash cannot bind
        # source languages. Refuse even an unmodified "all" request.
        for profile in ("native", "full", "multilib"):
            self.assertRaises(ValueError, selection.match, choice(profile=profile),
                              {"runtime": {update.SYSTEM: [1, update.FULL_SHA]}})

    def test_dispatch(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, clear=True):
            path = Path(d)/"plan"
            for plan, command, names in (
                    (choice(["music", "sys-gb"]), ["select-packs", "travel", "music", "sys-gb"], ["travel"]),
                    (choice(profile="native", tags="en,tl"), ["system-native"], []),
                    (choice(profile="full"), ["system-full"], []),
                    (choice(profile="multilib", tags="ar,en"), ["system-multilib"], [])):
                path.write_bytes(update.encode(plan))
                with patch.object(packs.subprocess, "run") as run:
                    packs.from_plan(["--compose-selection", str(path), *names])
                    run.assert_called_once_with([SYSTEM/"build.sh", *command], check=True,
                                                env={"BIRD_LANGUAGES": plan["languages"]})
            for name in ("../old", "--providers", "a;false", ""):
                path.write_bytes(update.encode(choice()))
                result = subprocess.run([SYSTEM/"build.sh", "compose-selection", path, name],
                                        stderr=subprocess.PIPE, env={"PATH": os.defpath})
                self.assertEqual(result.returncode, 2)


class SourceRehearsal(unittest.TestCase):
    def test_source_update_driver_with_synthetic_build_inputs(self):
        # Run the actual source update/recovery driver, including its negative
        # checks. Substitute fixture builds, kernel checks and guest boot.
        # Never change the reference pins.
        import updates
        runner = ROOT/"kernel/rocknix/stock-root/run-content.sh"
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        source = Path(temp.name)
        for profile, name in (("full", updates.FULL), ("native", updates.NATIVE), ("packs", updates.SPLIT)):
            fixture.put(source, f"console-{profile}/SYSTEM", name.encode())
        fixture.put(source, "fixture/card/bird/run-content.sh", runner.read_bytes())
        seed = source/"console-full/STORAGE"
        with seed.open("xb") as out:
            out.truncate(256 << 20)
            out.seek(1080)
            out.write(b"\x53\xef")
        reference = update.PAIRINGS.copy()

        def compose(root, scratch, release, boot, runtime):
            options = ["music", "sys-gb"] if release == updates.SPLIT else []
            fixture.fixture(boot, runtime, release, options)
            dest = boot/"bird/run-content.sh"
            shutil.copyfile(root/"fixture/card/bird/run-content.sh", dest)
            if release == updates.SPLIT:
                # As in specialize(), bind routes before adding the base SYSTEM.
                (runtime/update.SYSTEM).rename(scratch)
                updates.payload.bind_routes(boot, runtime, release)
                scratch.rename(runtime/update.SYSTEM)
            else:
                (runtime/"components.json").unlink()
                if release == updates.NATIVE:
                    updates.bind_native(dest)
            system = runtime/update.SYSTEM
            manifest = boot/"deploy-manifest.tsv"
            rows = ["schema\tbird-deploy-v1", "release\t" + release]
            for name in updates.INPUT_PATHS:
                size, digest = update.record(boot/name if name in ("KERNEL", "dtb.img") else system)
                rows.append(f"input\t{name}\t644\t{size}\t{digest}\tfixture")
            for name, (size, digest) in update.inventory(boot).items():
                if name not in (manifest.name, ".complete"):
                    rows.append(f"file\t{name}\t644\t{size}\t{digest}")
            manifest.write_text("\n".join(rows)+"\n")
            (boot/".complete").write_text(update.record(manifest)[1])

        for target in (updates.NATIVE, updates.SPLIT):
            lab = updates.laboratory(source, target)
            # Pin the two fixture versions independently of the installed trees.
            lab.PAIRINGS = {
                tuple(hashlib.sha256((part + version).encode()).hexdigest()
                      for part in ("KERNEL", "dtb.img", ""))
                for version in (updates.FULL, target)
            }
            work = source/target
            work.mkdir()
            with self.subTest(target=target), patch.object(updates, "runpy"), \
                    patch.object(updates, "specialize", compose), patch.object(updates, "boot_target") as boot, \
                    patch.object(updates, "SEED", update.record(seed)[1]), \
                    patch.object(updates, "laboratory", return_value=lab):
                updates.rehearse(source, work, target)
                boot.assert_called_once()
                self.assertEqual(update.PAIRINGS, reference)
                signed = work/"bundle", work/"pub"
                self.assertRaisesRegex(ValueError, "incompatible update", update.verify, *signed)
                if target == updates.SPLIT:
                    wanted = choice(["music", "sys-gb"])
                    self.assertNotEqual(update.SPLIT_SHA, lab.SPLIT_SHA)
                    meta = lab.verify(*signed, plan=wanted)
                    self.assertEqual(meta["target"]["runtime"][lab.SYSTEM][1], lab.SPLIT_SHA)
                    self.assertRaisesRegex(ValueError, "requested provider", lab.verify,
                                           *signed, plan=choice(["movies", "sys-gb"]))
                    self.assertRaisesRegex(ValueError, "no verified selection", selection.match,
                                           wanted, meta["target"])


class Transition(fixture.UpdateFixture):
    def test_pack_plan_through_real_signed_install(self):
        if not (shutil.which("mksquashfs") and shutil.which("unsquashfs")):
            print("skip - install squashfs-tools for the signed source selection round trip")
            return
        root = self.bundle.parent
        source = root/"packs"
        source.mkdir()
        writer = runpy.run_path(str(ROOT/"configurator/build-packs.py"))["build_pack"]
        release = "v6.23-cloud"
        manifest = dict(schema=1, release=release, packs={})
        plan = choice(["movies", "music", "sys-gb", "sys-gbc"])
        path = root/"plan.json"
        path.write_bytes(update.encode(plan))
        for name, entries in (("core-gambatte", ["usr/lib/libretro/gambatte_libretro.so",
                                                   "usr/lib/libretro/gambatte_libretro.info"]),
                              ("mpv", ["usr/bin/mpv"])):
            for entry in entries:
                fixture.put(root/"system", entry, entry.encode())
            manifest["packs"][name] = writer(name, entries, root/"system", {}, release, source, "mksquashfs")
        index = source/"packs-manifest.json"
        index.write_bytes(update.encode(manifest))
        providers = root/"components"
        result = subprocess.check_output([sys.executable, "-B", components.__file__, source,
                                          providers, release, "--selection", path])
        self.assertEqual(json.loads(result)["packs"], ["core-gambatte", "mpv"])
        packs.select(source, root/"shared", release, plan["options"])
        packs.select(source, root/"bare", release, [])
        packs.select(source, root/"again", release, plan["options"])
        self.assertEqual(update.inventory(root/"shared"), update.inventory(root/"again"))
        self.assertEqual(update.inventory(providers), update.inventory(root/"shared/selection"))
        self.assertEqual(list((root/"bare/selection/packs").iterdir()), [])

        # The release path may be atomically replaced between reads. A route
        # must reference the copied and checked bytes, never a stale first hash.
        alternate = root/"alternate"
        alternate.mkdir()
        fixture.put(root/"system", "usr/bin/mpv", b"second build")
        replacement = writer("mpv", ["usr/bin/mpv"], root/"system", {}, release, alternate, "mksquashfs")
        (alternate/index.name).write_bytes(update.encode(dict(schema=1, release=release, packs={"mpv": replacement})))
        assemble = components.assemble

        def swap(before, *args, **kwargs):
            return assemble(alternate, *args, **kwargs)

        with patch.object(components, "assemble", swap):
            packs.select(source, root/"swapped", release, ["music"])
        self.assertIn(replacement["sha256"], (root/"swapped/route.sh").read_text())
        self.assertEqual(replacement["sha256"], update.record(root/"swapped/selection/packs/mpv.birdpack")[1])

        # Replacing a good selection or publishing a damaged one is never implicit.
        self.assertRaises(ValueError, packs.select, source, root/"shared", release, [])
        damaged = source/"mpv.birdpack"
        damaged.write_bytes(b"x" * damaged.stat().st_size)
        self.assertRaises(ValueError, packs.select, source, root/"reject", release, ["music"])
        self.assertFalse((root/"reject").exists())

        bundle = root/"split"
        pins = split_fixture(bundle, plan["options"], providers=providers)
        args = self.flash, self.data, bundle, self.pub
        with patch.object(update, "PAIRINGS", update.PAIRINGS | {pins}), patch.object(update, "SPLIT_SHA", pins[-1]):
            update.sign(*args[:3], self.key)
            selection_file = selection.read(path)
            report = update.preflight(*args, plan=selection_file)
            self.assertEqual(report["options"], plan["options"])
            # Same physical packs, different authorized routes.
            wrong = choice(["music", "sys-gb"])
            self.assertRaisesRegex(ValueError, "requested provider", update.install, *args, plan=wrong)
            self.assertEqual(update.current(self.flash, self.data), self.base)
            for dest in update.paths(self.flash, self.data, release):
                self.assertFalse(dest.exists() or update.staging(dest).exists())
            update.install(*args, plan=selection_file)
            update.revert(*args)
            self.assertEqual(update.current(self.flash, self.data), self.base)
            update.install(*args, plan=selection_file)
            update.install(*args, accept=True)
            self.assertEqual(update.current(self.flash, self.data)["options"], plan["options"])


if __name__ == "__main__":
    unittest.main()
