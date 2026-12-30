#!/usr/bin/env python3
"""Q5: the common Backup/Syncthing display protocol on a discard sink."""
from pathlib import Path
from types import SimpleNamespace
import gc
import os
import sys
import tracemalloc

if sys.platform != "linux":
    print("SKIP: fd/resource sampling needs Linux")
    sys.exit(77)
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools/apps/sync"),
                str(ROOT / "apps/backup"), str(ROOT / "apps/syncthing")]
from sync_screen import Screen
from backup_app import Backup
from syncthing_app import Syncthing


class Sink:
    def __init__(self, title):
        self.title = title
        self.count = 0

    def write(self, data):
        assert data == (f"progress\t{self.title}\tOriginal progress\t"
                        f"{self.count % 100}\t100\n").encode()
        self.count += 1
        return len(data)

    def flush(self):
        pass


def sample():
    gc.collect()
    with open("/proc/self/statm", encoding="ascii") as stat:
        rss = int(stat.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 1024
    return len(os.listdir("/proc/self/fd")), tracemalloc.get_traced_memory()[0], rss


for cls in (Backup, Syncthing):
    # Bypass Screen.__init__ (spawns bird-ask) and every App/engine
    # constructor. The real Screen.show() serializes to the discard sink.
    screen = object.__new__(Screen)
    sink = Sink(cls.TITLE)
    screen.process = SimpleNamespace(stdin=sink)
    tracemalloc.start()
    for _ in range(1000):
        screen.show("progress", cls.TITLE, "Original progress", sink.count % 100, 100)
    base = sample()
    print(cls.TITLE, "warm", base)
    for n in range(10):
        for _ in range(1000):
            screen.show("progress", cls.TITLE, "Original progress", sink.count % 100, 100)
        now = sample()
        print((n + 1) * 1000, now)
        assert now[0] == base[0] and now[1] <= base[1] + 32768
    assert sink.count == 11000
    tracemalloc.stop()
print("PASS exact ordinary display protocol, bounded traced memory and fd counts; no child/engine")
