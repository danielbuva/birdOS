#!/usr/bin/env python3
"""Host contract and signed selection round-trip; no downloaded or device data."""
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
