# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression checks runnable without any build inputs."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from check import validate
from query import Map, diff, expand


class Queries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = Map("0a16e23f")

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, Path(__file__).with_name("query.py"), *args],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_limit(self):
        result = self.cli("--json", "callees", "spl:board_init_f", "--limit", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        body = json.loads(result.stdout)
        self.assertEqual(len(body["rows"]), 1)
        self.assertEqual(
            body["omitted"], len(self.m.run("callees", ["spl:board_init_f"], 1)) - 1
        )
        self.assertGreater(body["omitted"], 0)
        self.assertIn("rows omitted", self.cli("waits", "--limit", "0").stdout)

    def test_slow(self):
        result = self.cli("slow", "--json", "--limit", "5")
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)["rows"]
        self.assertEqual([r["rank"] for r in rows], list(range(1, 6)))
        self.assertEqual(rows[0]["card_bytes"], 434688)
        reset = next(r for r in rows if r["id"] == "spl:twsi_i2c_init")
        self.assertEqual(reset["wait_us"], "2000")
        self.assertEqual(reset["instructions"], 23)
        self.assertEqual(reset["registers"], 3)
        self.assertEqual(rows[-1]["dram"], 9067)

    def test_names(self):
        self.assertEqual(self.m.check("memcpy"), "spl:memcpy")
        self.assertEqual(self.m.check("console_puts_select.part.0"), "spl:fputs.part.0")
        with self.assertRaisesRegex(ValueError, "ambiguous id.*bl31:entry.*rom:entry"):
            self.m.check("entry")
        self.assertEqual(
            self.cli("cost", "entry", "--loader", "3b970cbb").returncode, 2
        )

    def test_final(self):
        m = Map("3b970cbb")
        self.assertEqual(validate(m), (110845, 7694))
        self.assertEqual(m.nodes["spl:puts"]["state"], "can run")
        self.assertEqual(m.nodes[m.entry]["inclusive_wait_us"], "7754")
        self.assertEqual(m.nodes[m.entry]["inclusive_reg_stores"], "2079")
        self.assertEqual(m.nodes["spl:twsi_i2c_init"]["inclusive_wait_us"], "2010")
        self.assertEqual(len([s for s in m.state if s["type"] == "cache"]), 3)
        m.nodes["spl:memcpy"]["own_dram_stores"] = "0"
        with self.assertRaisesRegex(ValueError, "dram_stores"):
            validate(m)

    def test_diff_overview(self):
        run = self.cli("diff", "0a16e23f", "3b970cbb", "--limit", "12", "--json")
        self.assertEqual(run.returncode, 0, run.stderr)
        rows = json.loads(run.stdout)["rows"]
        self.assertEqual(rows[0]["delta"], "-1587")
        self.assertEqual(rows[1]["delta"], "-167")
        self.assertEqual(len(rows[10]["removed"]), 6)
        self.assertEqual(rows[10]["removed"], rows[11]["added"])

    def test_invalid(self):
        result = self.cli("cost", "spl:not-a-function")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown id", result.stderr)

    def test_path(self):
        chain = self.m.route("rom:entry", "bl31:entry")
        self.assertEqual(chain[0]["id"], "rom:entry")
        self.assertEqual(chain[-2]["id"], "spl:jump_to_image")
        self.assertTrue(all(x["evidence"] == "recorded" for x in chain))
        self.assertEqual(self.m.route("spl:jump_to_image", "spl:board_init_f"), [])

    def test_reachable(self):
        for r in self.m.rows:
            if r["state"] == "boundary":
                continue
            route = self.m.route("rom:entry", r["id"])
            self.assertEqual(bool(route), r["state"] != "not reachable", r["id"])
            if r["state"] == "ran":
                self.assertTrue(all(x["evidence"] == "recorded" for x in route))
        self.assertEqual(
            self.m.check("spl:console_puts_select.part.0"), "spl:fputs.part.0"
        )

    def test_without(self):
        rows = list(self.m.without("spl:board_init_f"))
        self.assertEqual(
            rows[0]["observed_instructions"],
            int(self.m.nodes["spl:board_init_f"]["inclusive"]),
        )
        self.assertIn("spl:sunxi_dram_init", [r.get("disappears") for r in rows])
        self.assertIn("spl:udelay", [r.get("still_used") for r in rows])
        self.assertIn("spl:_main", [r.get("required_by") for r in rows])

    def test_loss(self):
        m = Map("0a16e23f")
        validate(m)
        m.calls.remove(next(r for r in m.calls if r["type"] == "return"))
        with self.assertRaisesRegex(ValueError, "missing link"):
            validate(m)

    def test_diff(self):
        other = Map("0a16e23f")
        self.assertEqual(diff(self.m, other), [])
        other.nodes["spl:reset"]["own"] = "0"
        result = diff(self.m, other)
        self.assertEqual(len(result), 1)
        self.assertIn("own", result[0]["changes"])

    def test_fold(self):
        events = list(expand(self.m.order))
        self.assertGreater(len(events), len(self.m.order))
        self.assertEqual(len(events), sum(int(r["count"]) for r in self.m.calls))
        self.assertEqual(events[-1]["type"], "handoff")

    def test_graph(self):
        for row in self.m.rows:
            if row["state"] == "ran":
                self.assertGreater(int(row["own"]), 0)
        tree = list(self.m.tree("spl:_main", 1))
        self.assertEqual(max(row["depth"] for row in tree), 1)
        self.assertIn("spl:board_init_f", [row["id"] for row in tree])


if __name__ == "__main__":
    unittest.main()
