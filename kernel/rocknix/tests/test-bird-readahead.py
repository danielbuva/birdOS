#!/usr/bin/env python3
"""Optional boot readahead bounds and launch cancellation, no device or timing claim."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
# Existing guest fixture's new late three-arm scenario is tested on the
# host without launching QEMU or touching any block device.
import runpy
harness = runpy.run_path(str(ROOT / "tools/cloud/check-first-game-prefetch.py"))
cohorts, parse = harness["cohorts"], harness["parse_serial"]
rows = list(cohorts("late-cancel", 6))
assert len(rows) == 72
for delay in ("queued", "0", "0.5", "none"):
    arms = [variant for d, variant in rows if d == delay]
    assert all(arms.count(x) == 6 for x in ("late", "late-dd128", "late-cancel"))
    assert all(set(arms[i:i+3]) == {"late", "late-dd128", "late-cancel"} for i in range(0, 18, 3))
    assert all(arms[i::3].count(x) == 2 for i in range(3) for x in ("late", "late-dd128", "late-cancel"))
assert list(cohorts("early", 1)) == [("0", "late"), ("0", "early"), ("0.5", "late"), ("0.5", "early")]
selected = "P1 ready 0.10\nP1 boot_files 0.30\nP1 request 0.30\nP1 provider_files 0.50\nP1 warm_done 0.60\n"
idle = "P1 ready 0.10\nP1 boot_files 0.30\nP1 warm_done 0.90\n"
queued = selected + "bird-readahead status=cancelled bytes=0\n"
complete = idle + f"bird-readahead status=complete bytes={20 << 20}\n"
assert parse(queued, "late-cancel", "queued")["provider_read_ms"] == 200
assert parse(complete, "late-cancel", "none")["total_ms"] is None
assert parse(complete, "late-cancel", "none")["late_wait_observed_ms"] == 600
assert parse(selected, "late-dd128", "0")["provider_read_ms"] == 200
assert parse(selected, "late", "0")["warming"] == "baseline-dd"
assert parse(selected + "bird-readahead status=cancelled bytes=131072\n", "early", "0")["warm_bytes"] == 131072
for bad, variant, delay in ((queued.replace("bytes=0", "bytes=1"), "late-cancel", "queued"),
                            (complete.replace("complete", "cancelled"), "late-cancel", "none"),
                            (complete.replace(str(20 << 20), str((20 << 20)+1)), "late-cancel", "none"),
                            (queued + "P1 ready 0.10\n", "late-cancel", "queued"),
                            (selected.replace("0.50", "0.20"), "late", "0"),
                            (selected, "late-cancel", "0"),
                            (queued, "late", "0")):
    try:
        parse(bad, variant, delay)
    except RuntimeError:
        pass
    else:
        raise AssertionError((bad, variant, delay))
subprocess.run(["sh", "-n"], input=harness["INIT"], text=True, check=True)
print("ok - late guest cohort balance and strict synthetic serial acceptance")
if not sys.platform.startswith("linux"):
    print("SKIP: requires Linux inotify")
    raise SystemExit(77)
cc = shutil.which("cc") or shutil.which("clang")
if not cc:
    print("SKIP: C compiler unavailable")
    raise SystemExit(77)
source = r'''
#define _GNU_SOURCE
#include <stdio.h>
#include "first-game-readahead.h"
int main(int argc, char **argv) {
    if (argc != 4) return 2;
    if (!strcmp(argv[1], "probe")) {
        int fd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
        if (fd < 0) return 77;
        int wd = inotify_add_watch(fd, argv[3], IN_CREATE | IN_MOVED_TO | IN_CLOSE_WRITE);
        if (wd < 0) return 77;
        close(fd);
        return 0;
    }
    if (!strcmp(argv[1], "event")) {
        int fd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
        if (fd < 0 || inotify_add_watch(fd, argv[3], IN_CREATE | IN_MOVED_TO | IN_CLOSE_WRITE) < 0)
            return 3;
        char file[4096];
        if (snprintf(file, sizeof file, "%s/bird-launch-request", argv[3]) >= (int)sizeof file)
            return 4;
        int request = open(file, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
        if (request < 0 || close(request) || unlink(file)) return 5;
        if (prefetch_active(argv[3]) || !prefetch_event(fd)) return 6;
        close(fd);
        puts("short-lived launch event retained");
        return 0;
    }
    size_t bytes;
    enum bird_prefetch_result result = bird_prefetch(argv[2], argv[3], &bytes);
    printf("%d %zu\n", result, bytes);
    return 0;
}
'''
with tempfile.TemporaryDirectory() as scratch:
    root = Path(scratch)
    run = root / "run"
    run.mkdir()
    image = root / "SYSTEM"
    with image.open("wb") as f:
        f.truncate(24 << 20)
    worker = root / "probe"
    subprocess.run([cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", str(ROOT / "tools/cloud"), "-x", "c", "-", "-o", worker],
                   input=source, text=True, check=True)
    probe = subprocess.run([worker, "probe", image, run]).returncode
    if probe == 77:
        print("SKIP: host cannot watch a directory with inotify")
        raise SystemExit(77)
    assert probe == 0
    def invoke(mode="read", path=image):
        return subprocess.check_output([worker, mode, path, run], text=True).strip()
    assert invoke() == f"0 {20 << 20}"
    for name in ("bird-launch-request", "bird-launch-action", "content-session.pid", "content-runner-fixture.state"):
        marker = run / name
        marker.touch()
        assert invoke() == "1 0", name
        marker.unlink()
    (run / "unrelated.state").touch()
    assert invoke() == f"0 {20 << 20}"
    assert invoke("event") == "short-lived launch event retained"
    small = root / "short"
    small.write_bytes(b"bird")
    assert invoke(path=small) == "0 4"
    assert invoke(path=root / "missing") == "2 0"
    assert invoke(path=run) == "2 0"
print("ok - 20 MiB cap, EOF, four existing markers, short-lived launch, unrelated state, missing/non-regular image")
