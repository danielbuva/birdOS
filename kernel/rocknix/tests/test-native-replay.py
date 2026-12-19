#!/usr/bin/env python3
"""Host-only check of the independent replay recipe's failure reporting."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

RECIPE = Path(__file__).resolve().parents[3] / "tools/system/native-replay.sh"


class ReplayDiagnostics(unittest.TestCase):
    def run_replay(self, fail="", missing_docker_space=False):
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            shutil.copy(RECIPE, d)
            programs = {
                "git": "printf '%s\\n' revision",
                "docker": "printf '%s\\n' /docker-data",
                "df": (
                    'if [[ $3 == /docker-data && $NO_DOCKER_SPACE == 1 ]]; then exit 1; fi\n'
                    "printf '%s\\n' 'Filesystem 1024-blocks Used Available Capacity Mounted' "
                    "'data 1024 512 512 50% /'"
                ),
                "build.sh": 'printf "%s\\n" "$1" >> "$STAGES"\n'
                'if [[ $1 == "$FAIL_STAGE" ]]; then exit 23; fi',
            }
            for name, content in programs.items():
                script = d / name
                script.write_text("#!/usr/bin/env bash\n" + content + "\n")
                script.chmod(0o755)
            env = dict(os.environ, PATH=f"{d}:{os.environ['PATH']}", FAIL_STAGE=fail,
                       NO_DOCKER_SPACE=str(int(missing_docker_space)),
                       RUNNER_TEMP=str(d), STAGES=str(d / "stages"),
                       GITHUB_STEP_SUMMARY=str(d / "summary"))
            result = subprocess.run(["bash", str(d / RECIPE.name)], env=env,
                                    capture_output=True, text=True, check=False)
            return result, (d / "stages").read_text().splitlines(), (d / "summary").read_text()

    def test_reports_both_virtual_checks(self):
        result, stages, summary = self.run_replay()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stages[-2:], ["system-native-test", "native-boot-test"])
        self.assertEqual(summary.count("| 512 | 512 |"), len(stages))
        self.assertIn("revision", summary)

    def test_captures_failure_and_stops_even_if_space_sensor_fails(self):
        result, stages, summary = self.run_replay("early", missing_docker_space=True)
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(stages[-1], "early")
        self.assertNotIn("fetch-cores", summary)
        self.assertRegex(summary, r"\| early \| 23 \| \d+ \| 512 \| unknown \|")
        self.assertIn("::error::Native replay stage early exited 23", result.stdout)


if __name__ == "__main__":
    unittest.main()
