#!/usr/bin/env python3
"""Matched original diagnostic replay of two Gearsystem cores. No install."""
import argparse
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/a53"))
import frame_roms  # existing original cartridges


def fixtures(directory):
    (directory / "Frame.sms").write_bytes(frame_roms.rom("sms"))
    sega = runpy.run_path(str(ROOT / "tools/system/check-continuity.py"))["sega"]
    for ext, gg in (("sms", False), ("gg", True)):
        data = sega(gg)
        (directory / f"Check.{ext}").write_bytes(data)
        (directory / f"Header.{ext}").write_bytes(bytes(512) + data)
        (directory / f"Padded48.{ext}").write_bytes(data + bytes(16 * 1024))


def check(control, trial, observer, root, qemu=None, sysroot=None):
    roms = root / "roms"
    roms.mkdir()
    fixtures(roms)
    arms = {"control": control, "trial": trial}
    env = dict(os.environ, BIRD_CORE_RAM="0", BIRD_CORE_SAVE="0")
    prefix = ([str(qemu), "-L", str(sysroot), "-E", "LD_LIBRARY_PATH=/lib",
               "-E", "BIRD_CORE_RAM=0", "-E", "BIRD_CORE_SAVE=0"] if qemu else [])

    def run(arm, fixture, mode, warm, count, label, state=None):
        work = root / fixture / label / arm
        work.mkdir(parents=True)
        command = prefix + [str(observer), str(arms[arm]), str(roms / fixture),
                            mode, str(warm), str(count), "pulse"]
        if state is not None:
            command.append(str(state))
        result = subprocess.run(command, cwd=work, env=env,
                                capture_output=True, timeout=120, check=False)
        if result.returncode:
            raise RuntimeError((fixture, label, arm, result.returncode,
                                result.stderr[-1000:]))
        rows = [line.split() for line in result.stdout.decode().splitlines()
                if line.startswith("bird-frame ")]
        assert len(rows) == count, (fixture, label, arm, len(rows))
        return result.stdout, rows

    def paired(fixture, mode, warm, count):
        a, rows = run("control", fixture, mode, warm, count, mode)
        b, _ = run("trial", fixture, mode, warm, count, mode)
        assert a == b, (fixture, mode)
        pictures = len(set(x[5] for x in rows))
        audible = sum(int(x[7]) > 0 for x in rows)
        pressed = sum(int(x[3]) > 0 for x in rows)
        assert pictures > 1 and audible and pressed, (fixture, mode)
        print(f"{fixture:15} {mode:7} {count:3} matched; "
              f"picture={pictures} audible={audible} pad={pressed} "
              f"ram={len(set(x[-2] for x in rows))}", flush=True)

    for fixture in ("Frame.sms", "Check.sms", "Check.gg", "Header.sms",
                    "Header.gg", "Padded48.sms", "Padded48.gg"):
        paired(fixture, "play", 0, 720)

    for fixture in ("Frame.sms", "Header.gg", "Padded48.sms"):
        for mode in ("reset", "reload"):
            paired(fixture, mode, 120, 240)
        state_dir = root / fixture / "states"
        state_dir.mkdir()
        states = {a: state_dir / (a + ".bin") for a in arms}
        written = {a: run(a, fixture, "write", 120, 240, "write", states[a])[0]
                   for a in arms}
        assert written["control"] == written["trial"], (fixture, "write")
        assert states["control"].read_bytes() == states["trial"].read_bytes(), fixture
        for writer in arms:
            aa, _ = run("control", fixture, "read", 120, 240, "read-"+writer, states[writer])
            bb, _ = run("trial", fixture, "read", 120, 240, "read-"+writer, states[writer])
            assert aa == bb, (fixture, "read", writer)
        print(f"{fixture:15} fresh state write/read both directions: matched, "
              f"state bytes equal, size={states['control'].stat().st_size}", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("control", "trial", "observer"):
        p.add_argument(name, type=lambda x: Path(x).resolve())
    p.add_argument("--qemu", type=lambda x: Path(x).resolve())
    p.add_argument("--sysroot", type=lambda x: Path(x).resolve())
    a = p.parse_args()
    if bool(a.qemu) != bool(a.sysroot):
        p.error("--qemu and --sysroot must be given together")
    with tempfile.TemporaryDirectory(prefix="bird-gearsystem-startup-") as tmp:
        check(a.control, a.trial, a.observer, Path(tmp), a.qemu, a.sysroot)


if __name__ == "__main__":
    main()
