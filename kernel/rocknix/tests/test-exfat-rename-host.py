#!/usr/bin/env python3
"""Marker contract and tiny normal host-directory operations, not an exFAT run."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CLOUD = ROOT / "tools/cloud"
SCRIPT = CLOUD / "check-exfat-rename.sh"

if sys.platform != "linux":
    print("SKIP: UML fixture uses Linux mount interfaces")
    sys.exit(77)
cc = shutil.which("cc")
if not cc:
    print("SKIP: needs a host C compiler")
    sys.exit(77)

subprocess.run(["bash", "-n", SCRIPT], check=True)
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    log = work / "log"
    cases = (
        ("kernel boot\nBIRD_EXFAT_READY\n", True, True),
        ("BIRD_EXFAT_READY\r\n", True, True),
        ("kernel says BIRD_EXFAT_READY is an option\n", False, False),
        ("BIRD_EXFAT_FAIL write\n", True, False),
        ("BIRD_EXFAT_FAIL write\nBIRD_EXFAT_READY\n", True, False),
        ("BIRD_EXFAT_READY\nBIRD_EXFAT_FAIL read\n", True, False),
        ("BIRD_EXFAT_READY\nBIRD_EXFAT_READY\n", True, False),
        ("BIRD_EXFAT_READY\nKernel panic - not syncing\n", True, False),
        ("panic: fixture\nBIRD_EXFAT_READY\n", True, False),
        ("", False, False),
    )
    for content, seen, ready in cases:
        log.write_text(content)
        for name, expected in (("terminal_seen", seen), ("terminal_ready", ready)):
            result = subprocess.run(["bash", "-ec", f'source "$1"; {name} "$2"',
                                     "fixture", SCRIPT, log], timeout=5)
            assert (result.returncode == 0) == expected, (content, name, result.returncode)

    # Compile the same C helpers, then exercise only the normal small
    # directory operations. No guest, mount, whole-volume fill or cut.
    entry = work / "entry.c"
    entry.write_text("""
#define main guest_init
#include "check-exfat-rename.c"
#undef main
int main(int argc, char **argv)
{
    if (argc != 2 || chdir(argv[1]))
        return 1;
    ordinary_operations();
    return 0;
}
""")
    probe = work / "probe"
    subprocess.run([cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", CLOUD, entry, "-o", probe], check=True)
    target = work / "normal"
    target.mkdir()
    subprocess.run([probe, target], check=True, timeout=10)
    assert (target / "keep.txt").read_bytes() == b"unrelated"
    assert (target / "archive/caf\u00e9.txt").read_bytes() == b"committed"
    assert not (target / "library/first.txt").exists()
    assert not (target / "library/renamed.txt").exists()
    assert not (target / "library/item-0.txt").exists()
    assert (target / "library/item-23.txt").read_bytes() == b"item-23"

print("PASS strict terminal markers and ordinary small host-directory operations (not exFAT/guest)")
