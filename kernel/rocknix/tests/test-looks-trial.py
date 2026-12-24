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
        starts = list(TRIAL["order"](arms, built, 3, {}))
        self.assertEqual(len(set(starts)), len(starts))
        for arm in arms[1:]:
            self.assertEqual(sum(a == arm for a, _ in starts), 3, arm)
        once = [a for a, _ in starts[:23]]
        self.assertTrue(set(built) <= set(once))
        self.assertEqual([i for i, a in enumerate(once) if a == "ours"], [0, 9, 18])
        self.assertIn("starts of 23 arms", TRIAL["plan"](arms, built, 3, 8, .5))

    def test_only_close_pairs_get_more(self):
        start = lambda arm, ms: {"arm": arm, "application_ready": ms}
        starts = [start(a, ms) for a, row in (("a", (100, 110)), ("a-after-apps", (104, 108)),
                                               ("b", (100, 102)), ("b-after-apps", (150, 152)))
                  for ms in row]
        arms = ["ours", "a", "a-after-apps", "b", "b-after-apps"]
        self.assertEqual(TRIAL["close"](starts, arms, ["a", "b"]), ["a", "a-after-apps"])

if __name__ == "__main__":
    unittest.main()
