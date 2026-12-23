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

    def test_boot_scope(self):
        self.assertIn("bl31:memcpy", self.cli("cost", "memcpy").stderr)
        self.assertIn("spl:memcpy", self.cli("cost", "memcpy").stderr)
        result = self.cli("cost", "memcpy", "--loader", "bl31", "--json")
        self.assertEqual(json.loads(result.stdout)["rows"][0]["id"], "bl31:memcpy")
        result = self.cli("path", "rom:entry", "sunxi_pmic_setup", "--json")
        path = json.loads(result.stdout)["rows"]
        self.assertEqual(
            [r["id"] for r in path[-5:]],
            [
                "spl:jump_to_image",
                "bl31:entry",
                "bl31:bl31_main",
                "bl31:bl31_platform_setup",
                "bl31:sunxi_pmic_setup",
            ],
        )
        self.assertTrue(all(r["evidence"] == "recorded" for r in path))

    def test_secure(self):
        m = Map("bl31")
        self.assertEqual(validate(m), (5393808, 575710))
        self.assertEqual(m.nodes[m.entry]["inclusive_wait_us"], "220")
        self.assertEqual(m.nodes["bl31:memmove"]["called"], "14")
        self.assertEqual(m.nodes["bl31:asm_print_hex_bits"]["state"], "can run")
        self.assertEqual(sum(1 for r in m.state if r["type"] == "binary"), 9)
        self.assertEqual(
            [
                r["count"]
                for r in m.state
                if r["type"] == "repeat" and r["item"].startswith("equal-address move")
            ],
            ["1"] * 7,
        )
        self.assertEqual(len([r for r in m.rows if r["state"] == "ran"]), 191)
        self.assertEqual(m.nodes["bl31:sunxi_system_reset"]["state"], "can run")
        self.assertEqual(m.nodes["bl31:sunxi_system_off"]["state"], "can run")
        self.assertEqual(
            len(
                [
                    r
                    for r in m.rows
                    if r["state"] != "boundary" and r["source"] == "unknown"
                ]
            ),
            0,
        )

    def test_requests(self):
        for name, count, events, wait, op, end in (
            ("restart", 45187, 10018, "1000000", "reset", "watchdog"),
            ("power-off", 3713, 245, "226", "off", "wfi"),
        ):
            m = Map(name)
            self.assertEqual(validate(m), (count, events))
            self.assertEqual(m.nodes[m.entry]["inclusive_wait_us"], wait)
            self.assertEqual(m.order[0]["type"], "smc")
            self.assertEqual(m.order[-1]["type"], end)
            self.assertEqual(m.order[0]["target"], "0x40008c00")
            self.assertEqual(m.nodes["bl31:sunxi_system_" + op]["called"], "1")
            self.assertEqual(len([x for x in m.state if x["type"] == "exception"]), 1)
            self.assertTrue(
                all(
                    x["evidence"] == "recorded"
                    for x in m.route(m.root, "bl31:sunxi_system_" + op)
                )
            )

    def test_bad_replay(self):
        m = Map("restart")
        r = next(r for r in m.order if r["type"] == "replay")
        r["target"] = r["first"]
        with self.assertRaisesRegex(ValueError, "invalid replay source"):
            validate(m)


if __name__ == "__main__":
    unittest.main()
