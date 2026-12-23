# SPDX-License-Identifier: GPL-2.0-or-later
"""Regression checks runnable without any build inputs."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

from check import validate
from query import METRICS, Map, diff, expand, handoffs, proper_totals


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
        result = self.cli("slow", "--loader", "spl", "--json", "--limit", "5")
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

    def test_bird(self):
        m = Map("bird-boot")
        self.assertEqual(validate(m), (236835945, 606613))
        root = m.nodes[m.entry]
        self.assertEqual(m.root, "bl31:el3_exit")
        self.assertEqual(root["id"], "bird-boot:_start")
        self.assertEqual(
            [root["inclusive_" + k] for k in METRICS],
            ["13", "0", "55770025", "31722937", "16980", "16633", "6854656", "939.48"],
        )
        self.assertEqual(
            [r["target"] for r in m.order[-2:]], ["0x4bff0000", "0x40200000"]
        )
        self.assertEqual(m.order[-1]["site"], "0x4bff00f4")
        self.assertEqual(m.order[-1]["callee"], "linux:entry")
        self.assertEqual(m.order[-1]["type"], "handoff")
        self.assertEqual(m.nodes["bird-boot:place"]["state"], "can run")
        self.assertEqual(m.nodes["bird-boot:uboot"]["called"], "0")
        self.assertEqual(m.nodes["bird-boot:ZSTD_decompressContinue"]["called"], "463")
        self.assertFalse(
            any(r["state"] != "boundary" and r["source"] == "unknown" for r in m.rows)
        )
        self.assertEqual(
            [r["site"] for r in m.state if r["item"] == "sctlr_el2"],
            ["0x4a000074", "0x4bff0024"],
        )

    def test_cross_stage(self):
        result = self.cli("path", "rom:entry", "linux:entry", "--limit", "80", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        path = json.loads(result.stdout)["rows"]
        self.assertEqual(path[0]["id"], "rom:entry")
        self.assertEqual(
            [r["id"] for r in path[-6:]],
            [
                "bl31:el3_exit",
                "bird-boot:_start",
                "bird-boot:boot",
                "bird-boot:go",
                "bird-boot:leave",
                "linux:entry",
            ],
        )
        self.assertEqual(path[-5]["join"], "inferred")
        self.assertIn("separate 2 GiB", path[-5]["scenario"])
        self.assertIn("bird-boot:memcpy", self.cli("cost", "memcpy").stderr)
        source = json.loads(self.cli("source", "card_read", "--json").stdout)["rows"][0]
        self.assertEqual(source["source"], "kernel/bird-boot/card.c:80")
        self.assertEqual(source["revision"], "d367b012625fc47ea0ae6bee3beaeb2ee6a55f91")
        rows = json.loads(self.cli("slow", "--json", "--limit", "10").stdout)["rows"]
        self.assertEqual([r["card_bytes"] for r in rows[:2]], [6854656, 434688])
        self.assertEqual(rows[2]["dram"], 74632268)
        self.assertEqual(
            next(r["wait_us"] for r in rows if r["id"] == "spl:twsi_i2c_init"), "2000"
        )

    def test_read_callbacks(self):
        m = Map("bird-boot")
        part = m.run("callees", ["part"], 1)
        targets = {
            r["callee"]: r["count"] for r in part if r["type"] == "indirect-tail"
        }
        self.assertEqual(targets["bird-boot:arriving"], "91")
        self.assertEqual(targets["bird-boot:behind"], "13")
        sources = {r["caller"]: r["count"] for r in m.run("callers", ["unpack"], 1)}
        self.assertEqual(
            sources,
            {
                "bird-boot:arriving": "90",
                "bird-boot:unpack_behind": "12",
                "bird-boot:unpack_end": "1",
            },
        )
        self.assertEqual(m.nodes["bird-boot:unpack_end"]["inclusive"], "55")

    def test_vary(self):
        m = Map("bird-boot")
        i = next(i for i, r in enumerate(m.order) if r["type"] == "vary")
        rows = m.order[: i + 1]
        r = rows[-1]
        events = list(expand(rows))
        start, target = int(r["first"]) - 1, int(r["target"]) - 1
        self.assertNotEqual(events[start]["own"], events[target]["own"])
        self.assertEqual(events[start]["own"], "955")
        self.assertEqual(events[start]["inclusive"], "1103")
        self.assertEqual(events[start + 1]["site"], events[target + 1]["site"])
        for bad in ("-1=4", "1=7 1=8", "2=4 1=5", r["span"] + "=1", "0=-7"):
            with self.assertRaisesRegex(ValueError, "invalid instruction override"):
                list(expand([*rows[:-1], dict(r, own=bad)]))
        with self.assertRaisesRegex(ValueError, "missing instruction overrides"):
            list(expand([*rows[:-1], dict(r, own="", inclusive="")]))

    def test_cut_by_site(self):
        result = self.cli("without", "card_read", "--site", "0x4a0012a4", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)["rows"]
        self.assertEqual(
            [
                rows[0][k]
                for k in (
                    "entries",
                    "invocations",
                    "observed_instructions",
                    "card_bytes",
                    "shared",
                    "exclusive",
                )
            ],
            [1, 4, 395, 512, 2, 0],
        )
        self.assertEqual(rows[1]["remaining_calls"], 13)
        self.assertEqual(rows[2]["id"], "bird-boot:bird_panel_poll")
        self.assertEqual(rows[2]["removed_calls"], 3)
        result = self.cli("without", "spl:udelay", "--site", "0x25db0", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        reset = json.loads(result.stdout)["rows"][0]
        self.assertEqual(
            (reset["wait_us"], reset["invocations"], reset["shared"]), ("2000", 27, 6)
        )
        self.assertIn(
            "unknown site", self.cli("without", "card_read", "--site", "0x1").stderr
        )

    def test_comparison(self):
        rows = proper_totals()
        self.assertEqual(len(rows), 203)
        self.assertEqual(rows[0]["instructions"], "274613943")
        self.assertEqual(rows[0]["card_bytes"], "6850048")
        self.assertEqual(rows[-1]["outcome"], "Linux entry")
        entries = {r["item"]: r for r in handoffs()}
        for field in (
            "Image",
            "/chosen/bootargs",
            "/reserved-memory/secmon@40000000",
            "processor supply",
        ):
            self.assertEqual(
                entries[field]["proper"], entries[field]["bird-boot"], field
            )
        # The EL2 stages preserve different, already initialized BL31 memory.
        self.assertNotEqual(
            entries["secure memory"]["proper"], entries["secure memory"]["bird-boot"]
        )
        for stage in ("proper", "bird-boot"):
            self.assertIn("unchanged across EL2", entries["secure memory"][stage])
            self.assertIn("exit 0xb1.", entries["watchdog mode"][stage])
        self.assertIn("13379 sectors in 22 reads", entries["card sectors"]["proper"])
        self.assertIn("13388 sectors in 14 reads", entries["card sectors"]["bird-boot"])
        self.assertEqual(entries["card sectors"]["bird_writer"], "bird-boot:card_read")
        self.assertEqual(entries["Linux entry"]["bird_writer"], "bird-boot:leave")
        for key in ("proper", "bird-boot"):
            self.assertIn("x30 =", entries["Linux entry scratch registers"][key])
        self.assertIn("0x2c0", entries["Linux entry"]["proper"])
        self.assertIn("0x3c0", entries["Linux entry"]["bird-boot"])
        self.assertIn("0x4ff00000", entries["initramfs"]["proper"])
        self.assertIn("0x4f900000", entries["initramfs"]["bird-boot"])
        self.assertIn("2048 MiB", entries["RAM size word"]["proper"])
        self.assertIn("No EL2 read", entries["RAM size word"]["bird-boot"])
        self.assertEqual(
            entries["/chosen/bird,boot-panel"]["proper"], "unchanged from input"
        )

    def test_bad_replay(self):
        m = Map("restart")
        r = next(r for r in m.order if r["type"] == "replay")
        r["target"] = r["first"]
        with self.assertRaisesRegex(ValueError, "invalid replay source"):
            validate(m)


if __name__ == "__main__":
    unittest.main()
