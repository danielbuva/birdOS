#!/usr/bin/env python3
"""A source plan (docs/COMPONENTS.md) through the real checker, pack builder and assembly. No page makes these files."""
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
CHECK = ROOT / "tools/system/build.sh"
VECTORS = {v["name"]: v for v in json.loads((ROOT / "configurator/selection-vectors.json").read_bytes())}


class Selection(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)
        self.saved = self.work / "bird-selection.json"

    def check(self, plan):
        self.saved.write_text(json.dumps(plan))
        return subprocess.run([CHECK, "check-selection", self.saved], capture_output=True, text=True)

    def test_every_choice_names_its_packs(self):
        catalog = json.loads((ROOT / "site/catalog.json").read_text())
        ids, options = catalog["source"]["options"], {o["id"]: o for o in catalog["options"]}
        self.assertEqual(len(ids), len(set(ids)))
        rng = random.Random(80)
        cases = [set(), set(ids)] + [{i} for i in ids] + [{i for i in ids if rng.getrandbits(1)} for _ in range(3)]
        for chosen in cases:
            with self.subTest(sorted(chosen)):
                while more := {n for i in chosen for n in options[i]["requires"]} - chosen:
                    chosen |= more
                plan = dict(schema=catalog["source"]["schema"], profile="packs", options=sorted(chosen), languages="all")
                result = self.check(plan)
                self.assertEqual(result.returncode, 0, result.stderr)
                said = json.loads(result.stdout)
                self.assertEqual(said["plan"], plan)
                self.assertEqual(said["packs"], sorted({p for i in chosen for p in options[i]["packs"]}))

    def test_checker_agrees_with_the_shared_vectors(self):
        for name, vector in VECTORS.items():
            with self.subTest(name):
                self.assertEqual(self.check(vector["plan"]).returncode == 0, vector["valid"])

    @unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"), "squashfs-tools missing")
    def test_plan_to_packs_to_assembly(self):
        checked = json.loads(self.check(VECTORS["shared"]["plan"]).stdout)
        self.assertEqual(checked["packs"], ["core-gambatte", "mpv"])
        system, packs, output = (self.work / n for n in ("system", "packs", "chosen"))
        # Real LZ4/squashfs tooling, disposable bytes, no firmware or ROMs.
        for name in ("usr/bin/mpv", "usr/lib/libretro/gambatte_libretro.so", "usr/lib/libretro/gambatte_libretro.info"):
            leaf = system / name
            leaf.parent.mkdir(parents=True, exist_ok=True)
            leaf.write_bytes(name.encode())
        subprocess.run([sys.executable, "-B", ROOT / "configurator/build-packs.py", "--system-root", system, "--out", packs,
                        "--release", "v6.23-cloud", "--only", *checked["packs"]], stdout=subprocess.PIPE, check=True)

        def assemble(release):
            return subprocess.run([sys.executable, "-B", ROOT / "kernel/rocknix/provision/components.py", packs, output, release,
                                   "--selection", self.saved], capture_output=True)
        self.assertNotEqual(assemble("v6.23-other").returncode, 0)
        self.assertFalse(output.exists())
        result = assemble("v6.23-cloud")
        self.assertEqual(result.returncode, 0, result.stderr)
        staged = json.loads((output / "components.json").read_bytes())
        self.assertEqual((staged["options"], staged["packs"]), (checked["plan"]["options"], checked["packs"]))
        self.assertEqual(len(list((output / "packs").glob("*.birdpack"))), 2)


if __name__ == "__main__":
    unittest.main()
