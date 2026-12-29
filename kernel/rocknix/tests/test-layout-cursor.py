#!/usr/bin/env python3
"""A theme chosen from another layout takes over with the cursor on its own row,
also when the list of apps is not the one the menu before it had read."""
import importlib.util
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/look"))
spec = importlib.util.spec_from_file_location("look_demo", ROOT / "tools/look/demo.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


def rows(*names):
    text = "".join(f"row\t{name}\tmanage.appearance.themes\t{name.upper()}\n" for name in names)
    return f"bird-apps 1\n{text}end\t{len(names)}\n"


class LayoutCursor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.tmp)
        cls.programs = {}
        for look in ("wheelbird", "amber"):
            (cls.tmp / look).mkdir()
            cls.programs[look] = demo.build_film(look, cls.tmp / look)

    def run_menu(self, look, card, script):
        (card / "script").write_text("\n".join(script) + "\n")
        done = subprocess.run([self.programs[look], card, card / "script"], check=True,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        return done.stderr

    def chosen_from_wheelbird(self, before, after):
        card = pathlib.Path(tempfile.mkdtemp(dir=self.tmp))
        demo.make_card(card / "storage")
        apps = card / "storage/bird-data/Bird/apps"
        apps.mkdir(parents=True, exist_ok=True)
        (card / "run/bird").mkdir(parents=True)
        (card / "run/bird/application-contract-ready").touch()
        (apps / "installed.tsv").write_text(rows(*before))
        # Home > Settings > Appearance > Layout, down to amber's row, A.
        keys = ["1500 .", *["300 d"] * 6, "600 a", "300 d", "300 d", "600 a", "600 a",
                *["300 d"] * before.index("amber"), "900 a"]
        log = self.run_menu("wheelbird", card, keys)
        self.assertIn("exit reason=app boot_ms=", log)
        self.assertIn("menu left with", log)
        (apps / "installed.tsv").write_text(rows(*after))
        said = self.run_menu("amber", card, ["2500 ."])
        found = re.search(r"ui_resume_load .* selection=(\d+) result=ready", said)
        self.assertIsNotNone(found, said)
        return int(found[1])

    def test_the_same_list(self):
        names = ["albatross", "amber", "avocet", "bellbird"]
        self.assertEqual(self.chosen_from_wheelbird(names, names), 1)

    def test_a_list_that_changed_in_between(self):
        before = ["albatross", "amber", "avocet", "bellbird"]
        after = ["albatross", "abacus", "amber", "avocet", "bellbird"]
        self.assertEqual(self.chosen_from_wheelbird(before, after), 2)


if __name__ == "__main__":
    if not shutil.which("clang"):
        print("SKIP: clang is needed")
        sys.exit(77)
    unittest.main()
