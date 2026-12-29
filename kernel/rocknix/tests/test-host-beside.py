#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""host_beside.py runs every case once, side by side, and loses no failure."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
if not hasattr(os, "fork"):
    print("SKIP: needs fork")
    sys.exit(77)

CASES = '''import os, sys, time, unittest
sys.path.insert(0, %r)
import host_beside


class One(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ready = 5
        print("up", flush=True)

    @classmethod
    def tearDownClass(cls):
        print("down", flush=True)

    def meets(self, me, other):
        """Only a test that runs beside this one can make the other's file."""
        self.assertEqual(self.ready, 5)
        open(me, "x").close()
        for _ in range(500):
            if os.path.exists(other):
                return
            time.sleep(.01)
        self.fail("alone")

    def test_a(self):
        self.meets("a", "b")

    def test_b(self):
        self.meets("b", "a")

    @unittest.skip("no reason")
    def test_skipped(self):
        pass


class Two(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        %s

    def test_odd(self):
        %s


host_beside.main()
'''


def run(set_up="pass", odd="pass"):
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "cases.py").write_text(CASES % (str(HERE), set_up, odd))
        done = subprocess.run([sys.executable, "-B", "cases.py"], cwd=folder, capture_output=True, text=True, timeout=60)
    assert done.stdout.count("up\n") == done.stdout.count("down\n") == 1, done.stdout + done.stderr
    return done.returncode, done.stdout


status, said = run()
assert status == 0 and "Ran 4 tests\nOK (skipped=1)\n" in said, said
for what, more, wanted in (
        ("a failure", dict(odd="self.fail('wrong')"), "wrong"),
        ("an error", dict(odd="raise ValueError('wrong')"), "wrong"),
        ("a part that fails", dict(odd="\n        with self.subTest(part=2): self.fail('wrong')"), "(part=2)"),
        ("a process that dies", dict(odd="os._exit(3)"), "its process ended"),
        ("a process that leaves as if all were well", dict(odd="os._exit(0)"), "its process ended"),
        ("a failed preparation", dict(set_up="raise ValueError('wrong')"), "wrong")):
    status, said = run(**more)
    assert status == 1 and "FAILED (1)" in said and wanted in said, (what, status, said)
status, said = run(set_up="raise unittest.SkipTest('not here')")
assert status == 0 and "skipped test_odd (__main__.Two.test_odd): not here" in said and "OK (skipped=2)" in said, said
print("ok - every case runs once, beside others, and failures, lost processes and skips are told")
