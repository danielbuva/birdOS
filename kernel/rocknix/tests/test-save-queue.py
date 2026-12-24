#!/usr/bin/env python3
"""Saves handed over by a closed game: order, retry, failure and waiting."""
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from systemd_fixture import systemd_flags

ROOT = Path(__file__).resolve().parents[3]
CC, SYSTEMD_CFLAGS, SYSTEMD_LIBS = systemd_flags()

WRITER = r'''#!/bin/sh
[ "$1" = --bird-write-save ] || exit 99
claim=@RUN@/unsaved-$2
echo "$2" >>@RUN@/calls
case $(cat "$claim/job") in
slow) sleep .4 ;;
crash-once) echo ok >"$claim/job.new"; mv "$claim/job.new" "$claim/job"; kill -9 $$ ;;
crash) kill -9 $$ ;;
hang) sleep 60 ;;
full) mv "$claim/job" "$claim/failed"; exit 74 ;;
esac
mv "$claim" @RUN@/done-$2 && rm -r @RUN@/done-$2
'''

with tempfile.TemporaryDirectory() as tmp:
    run = Path(tmp) / "run"
    run.mkdir()
    writer = Path(tmp) / "writer"
    writer.write_text(WRITER.replace("@RUN@", str(run)))
    writer.chmod(0o755)
    psp = Path(tmp) / "psp"
    psp.write_text(f'#!/bin/sh\necho 99 >>{run}/calls\nexec {writer} "$@"\n')
    psp.chmod(0o755)
    client = Path(tmp) / "bird-scope"
    # The launch table does not matter here. Build with an empty one.
    (Path(tmp) / "content-tuples.h").write_text('{"GB", "gb", "gambatte", "retroarch", "gambatte_p2", "gambatte_p2_s1"},\n')
    subprocess.run([CC, *SYSTEMD_CFLAGS, "-O1", "-Wall", "-Wextra",
                    "-Werror", "-Wno-format-truncation", f'-DBIRD_RUN="{run}"', f'-DSAVE_PROGRAM="{writer}"',
                    f'-DSAVE_PSP="{psp}"', "-DSAVE_SECONDS=1",
                    f"-I{tmp}", "-o", client, ROOT / "tools/system/bird-scope.c", *SYSTEMD_LIBS], check=True)

    def claim(number, job):
        path = run / f"unsaved-{number:032x}"
        path.mkdir()
        (path / "0.data").write_text("state")
        if job:
            (path / "job").write_text(job)
        time.sleep(.02)
        return path

    def calls():
        path = run / "calls"
        got = [int(x, 16) for x in path.read_text().split()] if path.exists() else []
        path.unlink(missing_ok=True)
        return got

    def save(expected=0):
        assert subprocess.run([client, "save"], timeout=20).returncode == expected

    save()
    assert not calls() and not list(run.iterdir())

    # Oldest first, whatever the names. A game still playing is left alone.
    playing = claim(1, None)
    claim(9, "ok"), claim(3, "ok"), claim(5, "crash-once")
    save()
    assert calls() == [9, 3, 5, 5]
    assert [p for p in run.iterdir() if p.is_dir()] == [playing]

    # PPSSPP writes what PPSSPP left.
    claim(2, "BIRDPSP1" + "\1" * 16), claim(3, "ok")
    save()
    assert calls() == [0x99, 2, 3]

    # A failed save keeps its files, ends the wait and does not stop the next.
    for number, job, tries in ((4, "crash", 2), (6, "hang", 2), (7, "full", 1)):
        path = claim(number, job)
        claim(8, "ok")
        save(74)
        assert calls() == [number] * tries + [8]
        assert (path / "failed").exists() and (path / "0.data").read_text() == "state"
        assert not (path / "job").exists()
        shutil.rmtree(path)

    # A second caller waits for the running writer and does not repeat it.
    claim(10, "slow"), claim(11, "slow")
    first = subprocess.Popen([client, "save"])
    time.sleep(.1)
    save()
    assert not [p for p in run.glob("unsaved-*") if p != playing]
    assert first.wait(5) == 0 and calls() == [10, 11]
    # Out of memory, the game goes first and the writer behind the menu last.
    # Raising the score needs no privilege, so read that one back.
    source = (ROOT / "tools/system/bird-save-queue.h").read_text()
    helper = source[source.index("#define OOM_GAME"):source.index("/* The claim whose game closed first")]
    probe = Path(tmp) / "oom.c"
    probe.write_text("#include <fcntl.h>\n#include <stdio.h>\n#include <string.h>\n#include <unistd.h>\n"
                     + helper + "int main(void) { oom_score(OOM_GAME);\n"
                     'execl("/bin/cat", "cat", "/proc/self/oom_score_adj", (char *)0); return 1; }\n')
    subprocess.run([CC, "-Wall", "-Werror",
                    "-o", Path(tmp) / "oom", probe], check=True)
    assert subprocess.check_output([Path(tmp) / "oom"], text=True) == "500\n"
    writer_start = source[source.index("static void start_saves(void)"):]
    assert writer_start.index("oom_score(OOM_SAVE);") < writer_start.index("_exit(drain_saves());")
    assert "oom_score(OOM_GAME);" in (ROOT / "tools/system/bird-run.h").read_text()
print("PASS background save queue")
