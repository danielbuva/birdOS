#!/usr/bin/env python3
"""Compare our frames with the original's, picture by picture.

usage: compare.py ORIGINAL_DIR OURS.bgrx [first last]
Prints, per part of the script, the mean difference and the share of pixels off by more than 24
of 255, and lists the worst frames.
"""
import sys
import numpy as np

W, H = 720, 480
ref = np.memmap(sys.argv[1] + "/frames.rgba", np.uint8, "r").reshape(-1, H, W, 4)
our = np.memmap(sys.argv[2], np.uint8, "r").reshape(-1, H, W, 4)
n = min(len(ref), len(our))
marks = []
name = None
for line in open(sys.argv[1] + "/draws.txt"):
    if line[0] == "M":
        name = line.split()[1]
    elif line[0] == "F" and name:
        marks.append((name, int(line.split()[1])))
        name = None
marks.append(("end", n + 1))
bad = []
for (name, a), (_, b) in zip(marks, marks[1:]):
    mean, off = [], []
    for f in range(a, min(b, n + 1)):
        x = ref[f - 1][:, :, 2::-1].astype(np.int16)
        d = np.abs(x - our[f - 1][:, :, :3]).max(axis=2)
        mean.append(d.mean())
        off.append((d > 24).mean() * 100)
        bad.append((off[-1], f))
    print(f"{name:9} frames {a:5}-{b - 1:5}  mean {np.mean(mean):6.2f}  off {np.mean(off):6.2f}%  worst {max(off):6.2f}% at {a + int(np.argmax(off))}")
bad.sort(reverse=True)
print("worst:", ", ".join(f"{f} ({o:.1f}%)" for o, f in bad[:12]))
