#!/usr/bin/env python3
"""firmware/bird-uboot-flash.sh with the power cut, or a signal, in each of its writes.

The card is a file and dd a stand-in that lands half a write and kills the
script, or only signals it. After a cut, whatever is left must hold no first stage, or a whole loader file.
Between loaders of which one has a second copy at sector 512, something must start at every moment.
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
FORGET = "/proc/sys/vm/drop_caches"
DD = """#!/bin/sh
case " $* " in *" of=$CARD "*) ;; *) exec {dd} "$@" ;; esac
n=$(($(cat "$COUNT") + 1)); echo $n >"$COUNT"
[ $n != "$LOST" ] || exit 0
[ $n = "$CUT" ] || exec {dd} "$@"
for word; do case $word in count=*) sectors=${{word#count=}} ;; esac; done
{dd} "$@" count=$((sectors / 2))
[ -z "$SIGNAL" ] || {{ kill -$SIGNAL $PPID; exec {dd} "$@"; }}
kill -9 $PPID
"""


def loader(seed, size):
    return b"\x16\0\0\xeaeGON.BT0" + random.Random(seed).randbytes(size - 12)


FRONT, COPY, BEHIND = 180 * 512, 496 * 512, 1008 * 512


def alone(seed, copy):
    """bird-boot with U-Boot behind it. Today's has it right behind, over sector 512. The next has a copy there."""
    front = bytearray(loader(seed, FRONT))
    front[9000:9012] = b"bird.start=1" if copy else b"bird-boot 1\0"
    if copy:
        return bytes(front).ljust(COPY, b"\0") + bytes(front).ljust(BEHIND - COPY, b"\0") + random.Random(seed + 50).randbytes(420_000 // 512 * 512)
    return bytes(front).ljust(368 * 512, b"\0") + random.Random(seed + 50).randbytes(420_000 // 512 * 512)


def starts(area, files):
    """The file whose first stage and images the boot ROM finds, or None for a dark handheld."""
    for at in (0, COPY):
        if area[at + 4:at + 12] == b"eGON.BT0":
            return next((n for n, file in enumerate(files) if area[at:at + FRONT] == file[:FRONT]), None)
    return None


def whole_copy(area, files):
    """The boot ROM checks the header's own sectors only: a header at sector 512 has to have its file behind it."""
    return area[COPY + 4:COPY + 12] != b"eGON.BT0" or any(area[COPY:BEHIND] == file[COPY:BEHIND] for file in files)


def copies(run, card, work):
    today, next1, next2 = alone(11, False), alone(12, True), alone(13, True)
    whole = lambda file: file + b"\xa5" * (AREA - len(file))
    for name, old, new, action in (("to the first with a copy", today, next1, "write"), ("to a newer one", next1, next2, "write"),
                                   ("back", next1, today, "restore"), ("back without a backup", next1, today, "write")):
        done, area, writes = run(0, old=whole(old), new=whole(new) if action == "restore" else new, action=action)
        assert done.returncode == 0 and area[:len(new)] == new, (name, done.stderr)
        assert writes >= 4, name
        for cut in range(1, writes + 1):
            done, area, _ = run(cut, old=whole(old), new=whole(new) if action == "restore" else new, action=action)
            assert done.returncode != 0 and starts(area, (old, new)) is not None, f"{name}, cut {cut}: dark"
            assert whole_copy(area, (old, new)), f"{name}, cut {cut}: half a copy"
            # Again, also with a cut in each write of the second try.
            left, (_, _, more) = area, run(0, old=area, new=whole(new) if action == "restore" else new, action=action)
            for second in range(1, more + 1):
                done, area, _ = run(second, old=left, new=whole(new) if action == "restore" else new, action=action)
                assert starts(area, (old, new)) is not None, f"{name}, cut {cut}, then {second}: dark"
                assert whole_copy(area, (old, new)), f"{name}, cut {cut}, then {second}: half a copy"
            done, area, _ = run(0, old=left, new=whole(new) if action == "restore" else new, action=action)
            assert done.returncode == 0 and area[:len(new)] == new, (name, cut, done.stderr)
    # A start that has not said that it is fine: U-Boot must stay. Any other word is not a count.
    for word, fine in (("0x42534601", False), ("0x42534600", True), ("0x00000000", True)):
        (work / "bin/devmem").write_text(f"#!/bin/sh\necho {word}\n")
        (work / "bin/devmem").chmod(0o755)
        done, area, writes = run(0, old=whole(today), new=next1)
        assert (done.returncode == 0) is fine and (writes > 0) is fine, (word, done.stderr)
        done, area, _ = run(0, old=whole(next1), new=whole(today), action="restore")    # the way back only warns
        assert done.returncode == 0 and area.startswith(today) and ("warning" in done.stdout) is not fine, (word, done.stdout)
    (work / "bin/devmem").unlink()


def lost(run):
    """The card drops one write and says nothing. The script stops there, and no first stage has another file's images."""
    today, next1, next2 = alone(11, False), alone(12, True), alone(13, True)
    whole = lambda file: file + b"\xa5" * (AREA - len(file))
    for old, new, action in ((today, next1, "write"), (next1, next2, "write"), (next1, today, "restore")):
        file = whole(new) if action == "restore" else new
        _, _, writes = run(0, old=whole(old), new=file, action=action)
        for at in range(1, writes + 1):
            done, area, seen = run(0, old=whole(old), new=file, action=action, lost=at)
            assert done.returncode != 0 and "readback differs" in done.stderr and seen == at, (action, at, seen, done.stderr)
            assert starts(area, (old, new)) is not None, f"{action}, write {at} lost: dark"


def main():
    old, new = loader(1, 474_169), loader(2, 579_072)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        text = SCRIPT.read_text()
        assert text.count(CHECK) == 1 and text.count(FORGET) == 2
        # As root it would empty this computer's own file cache after every write, for every other program too.
        (work / "flash.sh").write_text(text.replace(CHECK, '[ -f "$DEV" ] ||').replace(FORGET, str(work / "forget")))
        (work / "forget").touch()
        # The files here are no real loaders: test-uboot-check.py has the real check.
        (work / "bin").mkdir()
        (work / "bin/python3").write_text('#!/bin/sh\n[ "$1 ${2##*/}" = "-B bird-uboot-check.py" ] || exit 9\n! grep -aq BROKEN "$3" || { echo "broken: a test" >&2; exit 1; }\n')
        (work / "bin/dd").write_text(DD.format(dd=shutil.which("dd")))
        (work / "bin/id").write_text("#!/bin/sh\necho 0\n")
        (work / "bin/uname").write_text("#!/bin/sh\necho Linux\n")
        (work / "bin/sync").write_text("#!/bin/sh\n")
        # The macOS head: the image here is a whole number of sectors, so nothing is left to pad.
        (work / "bin/head").write_text(f'#!/bin/sh\n[ "$2" != 0 ] || exit 1\nexec {shutil.which("head")} "$@"\n')
        for tool in (work / "bin").iterdir():
            tool.chmod(0o755)
        mbr = bytearray(AT)
        mbr[450], mbr[454:458], mbr[510:512] = 12, (32768).to_bytes(4, "little"), b"\x55\xaa"
        before = card_before = bytes(mbr) + old.ljust(AREA, b"\xa5") + b"\x5a" * 4096
        card = work / "card"

        def run(cut, signal="", again=False, old=None, new=new, action="write", lost=0, **more):
            (work / "count").write_text("0")
            (work / "new").write_bytes(new)
            before = card_before if old is None else card_before[:AT] + old + card_before[AT + AREA:]
            if not again:
                card.write_bytes(before)
                (work / "backup").unlink(missing_ok=True)
            env = dict(os.environ, PATH=f"{work}/bin:{os.environ['PATH']}", CARD=str(card), CUT=str(cut),
                       COUNT=str(work / "count"), SIGNAL=signal, BIRD_UBOOT_BACKUP=str(work / "backup"), TMPDIR=str(work), LOST=str(lost), **more)
            done = subprocess.run(["sh", str(work / "flash.sh"), action, str(card), str(work / "new")],
                                  env=env, capture_output=True, text=True)
            after = card.read_bytes()
            assert after[:AT] == before[:AT] and after[AT + AREA:] == before[AT + AREA:], "wrote outside the area"
            if old is None and (work / "backup").exists():
                assert (work / "backup").read_bytes() == before[AT:AT + AREA]
            return done, after[AT:AT + AREA], int((work / "count").read_text())

        done, area, writes = run(0)
        assert done.returncode == 0, done.stderr
        assert area == new + before[AT + len(new):AT + AREA]
        assert writes == 3
        assert (work / "forget").read_text() == "3\n", "what was written is read back from the memory, not from the card"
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
        # A loader of the kind before bird-boot covers sector 512 itself. A moment without a loader stays, never a broken one.
        after = alone(12, True)
        _, area, writes = run(0, new=after)
        assert area.startswith(after)
        for cut in range(1, writes + 1):
            _, area, _ = run(cut, new=after)
            assert area.startswith(old) or starts(area, (after,)) == 0 or area[4:12] != b"eGON.BT0" and area[COPY + 4:COPY + 12] != b"eGON.BT0", cut
        # And back to such a loader.
        _, area, writes = run(0, old=after.ljust(AREA, b"\xa5"))
        assert area.startswith(new)
        for cut in range(1, writes + 1):
            _, area, _ = run(cut, old=after.ljust(AREA, b"\xa5"))
            assert whole_copy(area, (after,)) and (starts(area, (after, new)) is not None or area[4:12] != b"eGON.BT0"), cut
        copies(run, card, work)
        lost(run)
        # A file that is not whole is not written, unless somebody insists.
        broken = new[:-6] + b"BROKEN"
        for action, file in (("write", broken), ("restore", broken.ljust(AREA, b"\xa5"))):
            done, area, writes = run(0, new=file, action=action)
            assert done.returncode == 1 and writes == 0 and "a test; nothing written" in done.stderr, done.stderr
            done, area, writes = run(0, new=file, action=action, BIRD_UBOOT_BROKEN="yes")
            assert done.returncode == 0 and area.startswith(broken) and "written nevertheless" in done.stdout, done.stderr
        # A backup of a loader that is not whole is made, and said to be no way back.
        done, area, _ = run(0, old=broken.ljust(AREA, b"\xa5"), new=old)
        assert done.returncode == 0 and area.startswith(old) and "neither is this backup" in done.stdout, done.stdout
    print("ok - a power cut never leaves a first stage with half its images")


if __name__ == "__main__":
    main()
