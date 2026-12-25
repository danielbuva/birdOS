#!/usr/bin/env python3
"""firmware/bird-uboot-flash.sh with the power cut, or a signal, in each of its writes.

The card is a file and dd a stand-in that lands half a write and kills the
script, or only signals it. After a cut, whatever is left must hold no first stage, or a whole loader file.
"""
import os
from pathlib import Path
import random
import shutil
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "firmware/bird-uboot-flash.sh"
AT, AREA = 8192, 1 << 20
CHECK = '[ -b "$DEV" ] || [ -c "$DEV" ] ||'
DD = """#!/bin/sh
case " $* " in *" of=$CARD "*) ;; *) exec {dd} "$@" ;; esac
n=$(($(cat "$COUNT") + 1)); echo $n >"$COUNT"
[ $n = "$CUT" ] || exec {dd} "$@"
for word; do case $word in count=*) sectors=${{word#count=}} ;; esac; done
{dd} "$@" count=$((sectors / 2))
[ -z "$SIGNAL" ] || {{ kill -$SIGNAL $PPID; exec {dd} "$@"; }}
kill -9 $PPID
"""


def loader(seed, size):
    return b"\x16\0\0\xeaeGON.BT0" + random.Random(seed).randbytes(size - 12)


def main():
    old, new = loader(1, 474_169), loader(2, 579_072)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        text = SCRIPT.read_text()
        assert text.count(CHECK) == 1
        (work / "flash.sh").write_text(text.replace(CHECK, '[ -f "$DEV" ] ||'))
        (work / "bin").mkdir()
        (work / "bin/dd").write_text(DD.format(dd=shutil.which("dd")))
        (work / "bin/id").write_text("#!/bin/sh\necho 0\n")
        (work / "bin/uname").write_text("#!/bin/sh\necho Linux\n")
        (work / "bin/sync").write_text("#!/bin/sh\n")
        # The macOS head: the image here is a whole number of sectors, so nothing is left to pad.
        (work / "bin/head").write_text(f'#!/bin/sh\n[ "$2" != 0 ] || exit 1\nexec {shutil.which("head")} "$@"\n')
        for tool in (work / "bin").iterdir():
            tool.chmod(0o755)
        (work / "new").write_bytes(new)
        mbr = bytearray(AT)
        mbr[450], mbr[454:458], mbr[510:512] = 12, (32768).to_bytes(4, "little"), b"\x55\xaa"
        before = bytes(mbr) + old.ljust(AREA, b"\xa5") + b"\x5a" * 4096
        card = work / "card"

        def run(cut, signal="", again=False):
            (work / "count").write_text("0")
            if not again:
                card.write_bytes(before)
                (work / "backup").unlink(missing_ok=True)
            env = dict(os.environ, PATH=f"{work}/bin:{os.environ['PATH']}", CARD=str(card), CUT=str(cut),
                       COUNT=str(work / "count"), SIGNAL=signal, BIRD_UBOOT_BACKUP=str(work / "backup"), TMPDIR=str(work))
            done = subprocess.run(["sh", str(work / "flash.sh"), "write", str(card), str(work / "new")],
                                  env=env, capture_output=True, text=True)
            after = card.read_bytes()
            assert after[:AT] == before[:AT] and after[AT + AREA:] == before[AT + AREA:], "wrote outside the area"
            assert (work / "backup").read_bytes() == before[AT:AT + AREA]
            return done, after[AT:AT + AREA], int((work / "count").read_text())

        done, area, writes = run(0)
        assert done.returncode == 0, done.stderr
        assert area == new + before[AT + len(new):AT + AREA]
        assert writes == 3
        for cut in range(1, writes + 1):
            done, area, _ = run(cut)
            assert done.returncode != 0
            whole = area.startswith(old) or area.startswith(new)
            assert whole or area[4:12] != b"eGON.BT0", f"cut {cut}: a first stage with half its images"
            # Writing again ends it, and the backup is still the loader the card had.
            if not whole:
                done, area, _ = run(0, again=True)
                assert done.returncode == 0 and area.startswith(new), done.stderr
                assert "no new backup" in done.stdout and f"restore /dev/rdiskN {work}/backup" in done.stdout, done.stdout
            for signal in ("INT", "HUP", "TERM"):
                done, area, _ = run(cut, signal)
                assert done.returncode == 0 and area.startswith(new), f"{signal} in write {cut}: {done.stderr}"
    print("ok - a power cut never leaves a first stage with half its images")


if __name__ == "__main__":
    main()
