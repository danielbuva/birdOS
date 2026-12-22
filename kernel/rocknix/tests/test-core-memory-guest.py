#!/usr/bin/env python3
"""Check the authored memory guest's normal evidence bookkeeping."""
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest

root = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("core_memory_guest",
                                             root / "tools/cloud/check-core-memory-guest.py")
guest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guest)


class Evidence(unittest.TestCase):
    def setUp(self):
        self.rows = [
            "BIRD_CORE_MEMORY_GUEST aarch64 7.0.11 4096",
            "BIRD_CORE_MEMORY_FIXTURE prosystem",
            "BIRD_CORE_MEMORY_EQUAL " + "0" * 64,
            "bird-loaded 0 60.00000000 48000.00000000 0",
            *(f"bird-memory {stage} calls={calls} scope=process-context-unverified "
              "Rss_KiB=300 Pss_KiB=100 Pss_Anon_KiB=NA"
              for stage, calls in zip(guest.STAGES, (0, 0, 0, 2, 600))),
            "bird-memory observation-complete calls=720 target_calls=600 nonzero_audio=no",
            "BIRD_CORE_MEMORY_OK"
        ]

    def test_normal(self):
        for fixture in guest.FIXTURES:
            script = guest.init_for(fixture)
            self.assertNotIn("@", script)
            subprocess.run(["sh", "-n"], input=script, text=True, check=True)
        with redirect_stdout(io.StringIO()) as output:
            guest.verify("\n".join(self.rows))
        self.assertIn("Pss_Anon_KiB=NA", output.getvalue())

    def test_unfinished(self):
        for rows in (self.rows[:-1], self.rows[:4] + self.rows[5:]):
            with self.assertRaises(ValueError):
                guest.verify("\n".join(rows))

    def test_no_guest_memory(self):
        rows = [row.replace("Pss_KiB=100", "Pss_KiB=NA") for row in self.rows]
        with self.assertRaises(ValueError):
            guest.verify("\n".join(rows))

    def test_authored_fantasy_fixtures(self):
        for fixture in ("fake08", "tic80-volatile", "tic80-persistent"):
            with self.subTest(fixture=fixture):
                rows = [row.replace("FIXTURE prosystem", f"FIXTURE {fixture}") for row in self.rows]
                if fixture.startswith("tic80-"):
                    counter = "1 00000000" if fixture.endswith("volatile") else "720 d0020000"
                    rows.insert(2, f"BIRD_CORE_MEMORY_COUNTER {counter}")
                with redirect_stdout(io.StringIO()) as output:
                    guest.verify("\n".join(rows), fixture)
                self.assertIn(f"BIRD_CORE_MEMORY_FIXTURE {fixture}", output.getvalue())
                with self.assertRaises(ValueError):
                    guest.verify("\n".join(rows), "prosystem")

    def test_authored_counter_check(self):
        for fixture, counters, expected in (
                ("tic80-volatile", ("00000000", "00000000"), "1 00000000"),
                ("tic80-persistent", ("01000000", "02000000"), "2 02000000")):
            with self.subTest(fixture=fixture), tempfile.TemporaryDirectory() as folder:
                check = next(line for line in guest.init_for(fixture).splitlines()
                             if line.startswith("awk ") and "BIRD_CORE_MEMORY_COUNTER" in line)
                (Path(folder) / "out").write_text("".join(f"bird-frame {n} {counter}\n"
                                                       for n, counter in enumerate(counters)))
                result = subprocess.run(["sh", "-c", check], cwd=folder, text=True,
                                        capture_output=True, check=True)
                self.assertEqual(result.stdout.strip(), "BIRD_CORE_MEMORY_COUNTER " + expected)


if __name__ == "__main__":
    unittest.main()
