#!/usr/bin/env python3
"""bird-init's input_scan_time (off, tools/system/console.sh): a /dev/input
that was made in second 0 of 1970 gets another time, and the shipped build
doesn't hold the call. SDL without libudev skips a folder whose time is 0."""
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SOURCE = REPO / "tools/system/bird-init.c"
CALLER = """
#define main bird_main
#include "%s"
#undef main
int main(int argc, char **argv)
{
    (void)argc;
    input_scan_time(argv[1]);
    return 0;
}
"""

if platform.system() != "Linux":
    print("SKIP: bird-init needs Linux")
    sys.exit(77)

cc = os.environ.get("CC", "cc")
with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    folder = tmp / "input"
    folder.mkdir()
    (tmp / "caller.c").write_text(CALLER % SOURCE)
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-missing-field-initializers",
                    "-DINPUT_SCAN_TIME", "-o", tmp / "caller", tmp / "caller.c"], check=True)
    os.utime(folder, (0, 0))
    assert int(folder.stat().st_mtime) == 0
    subprocess.run([tmp / "caller", folder], check=True)
    assert int(folder.stat().st_mtime) == 1
    # A controller added later moves the time on, so SDL's next look sees it.
    (folder / "event9").touch()
    assert int(folder.stat().st_mtime) > 1

    for flags, there in (([], False), (["-DINPUT_SCAN_TIME"], True)):
        subprocess.run([cc, "-std=gnu11", "-O2", "-w", *flags, "-c", "-o", tmp / "init.o", SOURCE], check=True)
        symbols = subprocess.run(["nm", tmp / "init.o"], check=True, capture_output=True, text=True).stdout
        assert ("utimensat" in symbols) is there, flags

assert "\ninput_scan_time=0\n" in (REPO / "tools/system/console.sh").read_text()
print("test-input-scan-time: ok")
