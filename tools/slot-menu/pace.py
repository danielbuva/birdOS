#!/usr/bin/env python3
"""On the handheld, while a SLOT_PACE build of the shelf menu is on the panel: press, then report.

Send it over bird-usb.sh: bird-usb.sh ssh 'python3 -B -' <tools/slot-menu/pace.py
It never starts a game. Every line covers one part, see row "behind" and "answer" in slot-menu.c.
"""
import os
import struct
import time
from pathlib import Path

CODES = dict(U=544, D=545, L=546, R=547, A=305, B=304, X=307, Y=308, l=310, r=311, S=315, M=316)
PACE = Path("/run/bird/slot-pace")
name, = [p.parts[-3] for p in Path("/sys/class/input").glob("event*/device/name")
         if p.read_text().strip() == "H700 Gamepad"]
pad = open("/dev/input/" + name, "wb", buffering=0)


def key(k, down):
    pad.write(struct.pack("<qqHHi", 0, 0, 1, CODES[k], down) + bytes(24))


def play(what):
    """Letters press for 50 ms, a number waits that many ms, +R and -R hold and release."""
    for word in what.split():
        if word[0] in "+-":
            key(word[1], word[0] == "+")
        elif word.isdigit():
            time.sleep(int(word) / 1000)
        else:
            key(word, 1), time.sleep(.05), key(word, 0)


PARTS = {
    "single steps": "R 700 " * 8,
    "fast steps": "R 60 " * 14,
    "hold for 3 s": "+R 3000 -R 900",
    "steps against the movement": "R 70 L 70 R 70 R 70 L 70 R 70 L 70 R 70 " * 2,
    "picker, chips, back": "S 700 R 350 L 350 B 700",
    "presses inside the picker's opening and closing": "S 90 B 60 R 60 S 120 R 60 B 60 R 700",
    "letters": "D 500 D 500 U 700",
    "other shelves": "r 600 r 600 r 600 l 600 l 600 l 700",
    "settings": "M 350 A 350 D 80 D 80 D 300 B 200 D 80 A 300 B 100 B 700",
}
PACE.unlink(missing_ok=True)
for part, what in PARTS.items():
    before = PACE.read_text().count("\n") if PACE.exists() else 0
    play(what)
    time.sleep(2.5)
    lines = PACE.read_text().splitlines()[before:] if PACE.exists() else []
    rows = [dict((k, int(v)) for k, v in (w.split("=") for w in line.split())) for line in lines]
    if not rows:
        print(f"{part}: no movement seen", flush=True)
        continue
    n, p = sum(r["frames"] for r in rows), sum(r["presses"] for r in rows)
    print(f"{part}: {n} frames, {sum(r['missed'] for r in rows)} missed, longest gap "
          f"{max(r['longest_gap_us'] for r in rows) / 1000:.1f} ms, drawing {sum(r['draw_mean_us'] * r['frames'] for r in rows) / n / 1000:.2f} ms "
          f"mean {max(r['draw_worst_us'] for r in rows) / 1000:.2f} worst, behind {max(r['behind_us'] for r in rows)} us, press to drawn "
          f"{sum(r['answer_mean_us'] * r['presses'] for r in rows) / max(p, 1) / 1000:.1f} ms mean {max(r['answer_worst_us'] for r in rows) / 1000:.1f} worst ({p})", flush=True)
os.sync()
