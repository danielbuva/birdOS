#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""tools/bench/cards.py against a stand-in handheld: what it sends, what it keeps, how it ranks."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CARDS = Path("tools/bench/cards.py").resolve()
USB = """#!/bin/sh
case $2 in
*rom-facts.py) echo "first stage rom_tick 00054e14 = 0: card identified $WAKE ms after reset"
	echo "first stage rom ticks rise in order"
	echo "first stage entry 88.50 ms after reset" ;;
'/tmp/card-request '*) printf '1 reader    4 KB scattered : each 472, 8.7 MB/s; x\\n'
	printf '1 reader  128 KB in a row  : each 6005, 21.8 MB/s; x\\n' ;;
base64*) cat > /dev/null ;;
*request-poweroff) echo >> "$0.off"; exit 255 ;;
'cat /proc/sys/kernel/random/boot_id') wc -l < "$0.off" 2>/dev/null || echo 0 ;;
'cat /proc/uptime') echo '200.0 1.0' ;;
*) echo card ;;
esac
"""
BENCH = """#!/usr/bin/env python3
import json, os, sys, pathlib
out = pathlib.Path(sys.argv[-1]); out.mkdir(parents=True, exist_ok=True)
(out / "boot.jsonl").write_text(json.dumps({"metrics": {"counter_to_usable": float(os.environ["MENU"]),
    "usable": 100.0, "application_ready": 250.0}}) + "\\n")
"""


class Cards(unittest.TestCase):
    def test_the_link_closing_at_power_off_is_no_fault(self):
        with tempfile.TemporaryDirectory() as tmp:
            usb = Path(tmp) / "usb"
            usb.write_text(USB)
            usb.chmod(0o755)
            code = ("import sys, importlib.util as u; s = u.spec_from_file_location('c', sys.argv[1]); c = u.module_from_spec(s); "
                    "s.loader.exec_module(c); c.ssh('exec /flash/bird/supervisor.sh --request-poweroff', may_drop=True)")
            subprocess.run([sys.executable, "-B", "-c", code, str(CARDS)], check=True,
                           env=dict(os.environ, BIRD_BENCH_USB=str(usb)))

    def test_two_cards_are_ranked(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for name, text in (("usb", USB), ("bench", BENCH)):
                (tmp / name).write_text(text)
                (tmp / name).chmod(0o755)
            (tmp / "card-request").write_bytes(b"binary")

            def cards(*args, **env):
                env = dict(os.environ, BIRD_BENCH_USB=str(tmp / "usb"), BIRD_CARDS_BENCH=str(tmp / "bench"), **env)
                return subprocess.run([sys.executable, "-B", CARDS, *args, "--out", tmp / "out"], check=True,
                                      capture_output=True, text=True, env=env).stdout
            for name, menu, wake in (("slow", "600", "130.5"), ("quick", "500", "29.0")):
                cards("run", name, "--request", tmp / "card-request", "--cycles", "1", MENU=menu, WAKE=wake)
            saved = json.loads((tmp / "out/quick.json").read_text())
            for start in saved["starts"]:
                self.assertIn("T", start.pop("at"))
            self.assertEqual(saved["starts"], [{"menu_ms": 500.0, "apps_ms": 650.0, "wake_ms": 29.0, "entry_ms": 88.5}])
            self.assertEqual(saved["reads"]["128 KB in a row"], [6005, 21.8])
            cards("run", "again", "--request", tmp / "card-request", "--cycles", "2", "--long-off", "600",
                  MENU="700", WAKE="30")
            again = json.loads((tmp / "out/again.json").read_text())
            self.assertEqual((again["starts"][1]["on_s"], again["starts"][1]["off_s"]), (200, 60))
            self.assertEqual(again["long_off"]["off_s"], 600)
            self.assertIn("after 600 s off", cards("table"))
            shown = cards("table").splitlines()
            self.assertTrue(shown[1].startswith("quick"))
            self.assertIn("650", shown[1])
            self.assertIn("21.8", shown[1])


if __name__ == "__main__":
    unittest.main()
