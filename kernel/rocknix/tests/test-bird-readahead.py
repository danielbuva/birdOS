#!/usr/bin/env python3
"""Optional boot readahead bounds and launch cancellation, no device or timing claim."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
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
