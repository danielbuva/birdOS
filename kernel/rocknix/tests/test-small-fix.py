#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""small-fix.py builds only what changed, beside the host tests, and hands nothing on that they
did not pass. Git, Docker, GitHub and release.sh are stand-ins that write down what they were asked."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
STUBS = {
    "git": '''case $1 in
rev-parse) [[ $2 = HEAD ]] && echo one || echo "${MAIN:-one}" ;;
status) echo -n "${DIRTY:-}" ;;
esac''',
    "docker": '''[[ $1 != run ]] || for step in base boot cores apps providers dsperate; do
    [[ $step = "${LOST:-}" ]] && echo "$step " || echo "$step old"; done''',
    # The run is there once it was asked for. It is at work for two looks and then ends as END says.
    "gh": '''if [[ $* = *dispatches* ]]; then touch "$STATE/asked"; exit; fi
[[ $* = *head_sha=one* ]] || exit 1
[[ -e $STATE/asked || -n ${BEFORE:-} ]] || { echo "{\\"workflow_runs\\": [$HOURLY]}"; exit; }
echo look >>"$STATE/looks"; status=in_progress end=null
if [[ -n ${BEFORE:-} || $(wc -l <"$STATE/looks") -gt 3 ]]; then status=completed end="\\"${BEFORE:-$END}\\""; fi
echo "{\\"workflow_runs\\": [$HOURLY, {\\"id\\": 5, \\"head_sha\\": \\"one\\", \\"event\\": \\"workflow_dispatch\\",
    \\"status\\": \\"$status\\", \\"conclusion\\": $end, \\"html_url\\": \\"https://run\\"}]}"''',
}
HOURLY = '{"id": 9, "head_sha": "one", "event": "schedule", "status": "completed", "conclusion": "success", "html_url": "x"}'
RELEASE = '''#!/bin/bash
echo "release $5 $6" >>"$CALLS"
[[ $5 != "${FAIL:-}" ]] || exit 1
[[ $6 != sign ]] || { mkdir -p "$1"; echo signed >"$1/birdOS-0.1.0-build$2.birdupdate"; }
'''
STEPS = '''import os
STEPS = ["base", "boot", "cores", "apps", "providers", "dsperate"]
def changed(built, now):
    assert (built, now) == ("old", "one")
    return {step: ["some/file"] for step in os.environ.get("CHANGED", "").split()}
'''


class SmallFix(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work)
        self.tools = self.work/"repo/tools/system"
        self.tools.mkdir(parents=True)
        (self.work/"bin").mkdir()
        shutil.copy(ROOT/"tools/system/small-fix.py", self.tools)
        (self.tools/"changed-steps.py").write_text(STEPS)
        (self.tools/"release.sh").write_text(RELEASE)
        for name, body in STUBS.items():
            path = self.work/"bin"/name
            path.write_text(f'#!/bin/bash\necho "{name} $*" >>"$CALLS"\n{body}\n')
            path.chmod(0o755)

    def run_it(self, *args, **more):
        self.calls = self.work/"calls"
        self.calls.write_text("")
        done = subprocess.run(
            ["python3", "-B", self.tools/"small-fix.py", *(args or (self.work/"out", "46", "44", self.work/"keys"))],
            capture_output=True, text=True, timeout=60,
            env={**os.environ, "PATH": f"{self.work/'bin'}:{os.environ['PATH']}", "CALLS": str(self.calls),
                 "STATE": str(self.work), "HOURLY": HOURLY, "END": "success", "BIRD_SOURCE_VOLUME": "pair",
                 "BIRD_SMALL_FIX_WAIT": "0.01", **more})
        self.asked = self.calls.read_text().splitlines()
        self.built = [line for line in self.asked if line.startswith("release")]
        return done

    def files(self):
        return sorted(p.name for p in (self.work/"out").glob("*")) if (self.work/"out").exists() else []

    def test_a_text_builds_the_system_alone(self):
        done = self.run_it()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.built, ["release fetch fetch", "release system sign"])
        tests, = [i for i, line in enumerate(self.asked) if "dispatches" in line]
        self.assertLess(tests, self.asked.index("release fetch fetch"), "the tests have to run beside the build")
        self.assertEqual(self.files(), ["birdOS-0.1.0-build46.birdupdate"])

    def test_changed_steps_go_first(self):
        self.assertEqual(self.run_it(CHANGED="apps boot", LOST="dsperate").returncode, 0)
        self.assertEqual(self.built, ["release fetch fetch", "release boot boot", "release apps apps",
                                      "release dsperate dsperate", "release system sign"])

    def test_failed_tests_hold_the_build_back(self):
        for more in ({"END": "failure"}, {"END": "cancelled"}, {"BEFORE": "failure"}):
            with self.subTest(more):
                shutil.rmtree(self.work/"out", ignore_errors=True)
                done = self.run_it(**more)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("don't hand this build on", done.stderr)
                self.assertEqual(self.files(), ["birdOS-0.1.0-build46.birdupdate.untested"])

    def test_an_earlier_run_is_not_repeated(self):
        self.assertEqual(self.run_it(BEFORE="success").returncode, 0)
        self.assertFalse([line for line in self.asked if "dispatches" in line])

    def test_a_failed_step_ends_it(self):
        self.assertNotEqual(self.run_it(CHANGED="boot", FAIL="boot").returncode, 0)
        self.assertEqual(self.built, ["release fetch fetch", "release boot boot"])
        self.assertEqual(self.files(), [])

    def test_what_is_refused_starts_nothing(self):
        for more in ({"CHANGED": "base"}, {"LOST": "base"}, {"MAIN": "two"}, {"DIRTY": " M file"}, {"BIRD_SOURCE_VOLUME": ""}):
            with self.subTest(more):
                self.assertNotEqual(self.run_it(**more).returncode, 0)
                self.assertFalse(self.built or [line for line in self.asked if "dispatches" in line])
        (self.work/"out").mkdir()
        (self.work/"out/birdOS-0.1.0-build46.birdupdate.untested").touch()
        self.assertNotEqual(self.run_it().returncode, 0)
        self.assertFalse(self.built)

    def test_the_plan_only_says(self):
        done = self.run_it("--plan", CHANGED="boot")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("boot", done.stdout)
        self.assertFalse(self.built or [line for line in self.asked if "dispatches" in line])

    def test_it_changes_no_step(self):
        """An edit of it alone sends nothing round again."""
        spec = importlib.util.spec_from_file_location("changed_steps", ROOT/"tools/system/changed-steps.py")
        steps = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(steps)
        self.assertTrue(steps.HOST.fullmatch("tools/system/small-fix.py"))


if __name__ == "__main__":
    unittest.main()
