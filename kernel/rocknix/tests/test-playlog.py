#!/usr/bin/env python3
"""The C half of the playtime recorder, read back by the app (docs/PLAYTIME.md)."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def main():
    if not sys.platform.startswith("linux"):
        print("SKIP: builds against Linux's clocks and headers")
        sys.exit(77)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        apps, log, boot = work / "installed.tsv", work / "play-log", work / "boot"
        boot.write_text("0a1b2c3d-1111-2222-3333-444444444444\n")
        (work / "note.c").write_text(
            f'#define PL_APPS "{apps}"\n#define PL_LOG "{log}"\n#define PL_BOOT "{boot}"\n'
            f'#define PL_BATTERY_LOG "{work}/battery-log"\n#define PL_CAPACITY "{work}/capacity"\n'
            f'#define PL_STATUS "{work}/status"\n'
            '#include "bird-playlog.h"\n'
            "int main(int c, char **v) { bird_playlog(v[1][0], c > 2); return 0; }\n")
        note = work / "note"
        flags = [os.environ.get("CC", "cc"), "-std=c11", "-D_GNU_SOURCE", "-Wall", "-Wextra", "-Werror"]
        subprocess.run(flags + ["-I", str(ROOT / "launcher"), "-o", str(note), str(work / "note.c")], check=True)

        # No apps, or none that asks: nothing is written.
        subprocess.run([note, "s"], check=True)
        apps.write_text("bird-apps 1\napp\tclock\t1\t1.0\t1\tCLOCK\nend\t1\n")
        subprocess.run([note, "s"], check=True)
        assert not log.exists()

        apps.write_text("bird-apps 1\nuse\tplaytime\tplay-log\nend\t1\n")
        for args in (["s", "sync"], ["w"], ["a"]):
            subprocess.run([note, *args], check=True)
        marks = [row.split() for row in log.read_text().splitlines() if row]
        assert [m[0] for m in marks] == ["s", "w", "a"], marks
        assert all(m[1] == "0a1b2c3d" and int(m[2]) >= 0 and int(m[3]) > 1700000000 for m in marks)

        # The battery journal takes the same moments, with the charge and the cable.
        log.unlink()
        (work / "capacity").write_text("63\n")
        (work / "status").write_text("Discharging\n")
        apps.write_text("bird-apps 1\nuse\tbattery\tbattery-log\nend\t1\n")
        subprocess.run([note, "s", "sync"], check=True)
        (work / "capacity").write_text("100\n")
        (work / "status").write_text("Not charging\n")
        subprocess.run([note, "w"], check=True)
        assert not log.exists()
        marks = [row.split() for row in (work / "battery-log").read_text().splitlines() if row]
        assert [(m[0], m[4], m[5]) for m in marks] == [("s", "63", "d"), ("w", "100", "c")], marks

        # Both at once, and a battery that can't be read adds nothing of its own.
        apps.write_text("bird-apps 1\nuse\tbattery\tbattery-log\nuse\tbattery\tplay-log\nend\t2\n")
        (work / "capacity").unlink()
        subprocess.run([note, "a"], check=True)
        assert len(log.read_text().split()) == 4
        assert len((work / "battery-log").read_text().split()) == 12
    print("playlog ok")


if __name__ == "__main__":
    main()
