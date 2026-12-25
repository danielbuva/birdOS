#!/usr/bin/env python3
"""The longest time the card had requests waiting and finished none.

    BIRD_USB_SLOT=1 ./bird-usb.sh ssh 'python3 -B - 600' <tools/system/card-pause.py

Runs on the handheld for that many seconds and only reads the kernel's counters
(/sys/block/mmcblk*/stat, 100 times a second). It makes no load of its own, so
let the card work meanwhile: copy games to it, install an app, save and leave
games, and once with the card nearly full. bird-init's CARD_STUCK_MS has to be
well above the longest pause of any of our cards.
"""
# SPDX-License-Identifier: GPL-2.0-or-later
import glob
import sys
import time

FINISHED = 0, 4, 11, 15  # reads, writes, discards, flushes
WAITING = 8


def watch(paths, seconds, clock=time.monotonic, sleep=time.sleep):
    """{path: (its longest pauses in s, requests finished, longest time between two looks)}"""
    last, since, pauses, first, gap = {}, {}, {p: [] for p in paths}, {}, 0
    end = before = clock()
    end += seconds
    while (t := clock()) < end:
        gap, before = max(gap, t - before), t
        for p in paths:
            with open(p) as f:
                v = [int(x) for x in f.read().split()]
            done = sum(v[k] for k in FINISHED if k < len(v))
            first.setdefault(p, done)
            if done != last.get(p) or not v[WAITING]:
                if p in since:
                    pauses[p].append(t - since.pop(p))
                if v[WAITING]:
                    since[p] = t
            last[p] = done
        sleep(0.01)
    for p, begun in since.items():
        pauses[p].append(clock() - begun)
    return {p: (sorted(pauses[p], reverse=True)[:5], last.get(p, 0) - first.get(p, 0), gap) for p in paths}


def main():
    paths = sorted(p for p in glob.glob("/sys/block/mmcblk*/stat") if "boot" not in p)
    for p, (longest, finished, gap) in watch(paths, float(sys.argv[1])).items():
        print(f"{p.split('/')[3]}: {finished} requests finished, longest pauses in ms: "
              f"{' '.join(f'{1000 * x:.0f}' for x in longest) or 'none'} (looked at least every {1000 * gap:.0f} ms)")


if __name__ == "__main__":
    main()
