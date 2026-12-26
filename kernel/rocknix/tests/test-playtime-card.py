#!/usr/bin/env python3
"""What Playtime leaves on the card after an error."""
# SPDX-License-Identifier: GPL-2.0-or-later
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
GAME = "/storage/roms/GBA/Test.gba"


def main():
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        program = folder / "playtime"
        subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror", "-O1",
                        HERE / "playtime-card.c", "-o", program], check=True)
        env = dict(os.environ, BIRD_PLAYTIME_STATE=work, BIRD_HOME=work, BIRD_PLAYTIME_BOOT="ffffffff",
                   BIRD_PLAYTIME_UPTIME="100", BIRD_PLAYTIME_EPOCH="1797940800", TZ="UTC")

        def run(**fault):
            return subprocess.run([program, "report"], env={**env, **fault}, capture_output=True, text=True)

        log, totals = folder / "play-log", folder / "playtime-totals"
        log.write_text(f"g 11111111 0 0 {GAME}\ne 11111111 70 70 0\n")
        assert run().returncode == 0
        log.write_text(f"g 22222222 0 0 {GAME}\ne 22222222 30 30 0\n")
        before = totals.read_bytes(), log.read_bytes()
        for name in ("playtime-totals", "play-log"):
            result = run(FAIL_OPEN=name)
            assert (totals.read_bytes(), log.read_bytes()) == before, (name, result)
            assert result.returncode == 1, (name, result)
        for _ in range(2):
            result = run()
            assert result.returncode == 0 and "game\t100\t0\t0\t2\t" in result.stdout, result
    print("playtime card ok")


if __name__ == "__main__":
    main()
