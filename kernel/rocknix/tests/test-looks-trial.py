#!/usr/bin/env python3
"""The joint trial takes every look from apps/ by itself and, cut short, has
still started every one of them."""
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[3]
TRIAL = runpy.run_path(str(ROOT / "tools/look/trial.py"), run_name="trial")


class Looks(unittest.TestCase):
    def test_every_look_is_in_apps_with_a_build_and_a_test(self):
        names = TRIAL["looks"]()
        self.assertEqual(names, sorted(p.parent.name for p in (ROOT / "launcher").glob("*/look.h")))
        for name in names:
            self.assertTrue((ROOT / "apps" / name / "build.sh").is_file(), name)
            self.assertTrue(list((ROOT / "kernel/rocknix/tests").glob(f"test-{name}.*")), name)

    def test_the_order(self):
        built = [f"look{n}" for n in range(20)]
        arms = ["ours", *built, "look0-after-apps", "look1-still"]
        starts = list(TRIAL["order"](arms, built, 8))
        self.assertEqual(len(set(starts)), len(starts))
        for arm in arms[1:]:
            self.assertEqual(sum(a == arm for a, _ in starts), 8, arm)
        once = [a for a, _ in starts[:23]]
        self.assertTrue(set(built) <= set(once))
        self.assertEqual([i for i, a in enumerate(once) if a == "ours"], [0, 9, 18])
        first_variant = next(i for i, (a, _) in enumerate(starts) if "-" in a)
        for arm in built:
            self.assertEqual(sum(a == arm for a, _ in starts[:first_variant]), 3, arm)
        self.assertIn("starts of 23 arms", TRIAL["plan"](arms, built, 8, 1.5))


if __name__ == "__main__":
    unittest.main()
