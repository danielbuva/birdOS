# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the ordinary, positive workload results from the documented run."""
import array
import csv
import pathlib
import re
import struct
import sys

N = 1810
PROGRAMS = ("cpu", "geometry", "graphics2d", "capture", "blend", "audio")
selected = sys.argv[2:] or PROGRAMS
assert set(selected) <= set(PROGRAMS), "unknown program"
folder = pathlib.Path(sys.argv[1])

def rows(program, mode):
    with (folder / f"{program}.{mode}.sweep").open() as f:
        return list(csv.DictReader(f, delimiter="\t"))

def pixel(data, screen, x, y):
    return data[(screen * 192 + y) * 256 + x]

def raw(program, mode, ext):
    return (folder / f"{program}.{mode}.{ext}").read_bytes()

for name in selected:
    assert raw(name, "jit", "hash") == raw(name, "interp", "hash"), name
    assert len(raw(name, "jit", "hash").splitlines()) == N, name
    for mode in ("jit", "interp"):
        r = rows(name, mode)
        assert len(r) == N and all(int(x["frame"]) == i for i,x in enumerate(r)), name
        assert all(int(x["faults9"]) == int(x["faults7"]) == 0 for x in r), name
        assert len(set((x["top"],x["bot"]) for x in r)) > 1, name
        # Hold the last image after completion, not just two identical black screens.
        assert len(set((x["top"],x["bot"]) for x in r[-3:])) == 1, name
        if name == "geometry":
            assert sum(int(x["polys"]) == 1600 for x in r) == 1800
        f = struct.unpack("<98304I", raw(name, mode, "frame"))
        assert raw(name, mode, "frame") == raw(name, "jit", "frame"), name
        if name == "cpu":
            assert all(x == 0xff00fb00 for x in f)
        elif name == "geometry":
            assert f[0] == 0xff00ff45
        elif name == "graphics2d":
            assert len(set(f[:49152])) > 16
        elif name == "capture":
            screen = next(s for s in (0,1) if pixel(f,s,10,188) == 0xff00fb00)
            count = sum((pixel(f,screen,50+20*b,188) == 0xfffbfbfb) << b for b in range(10))
            assert count == 448
        elif name == "blend":
            green = 0xff00fb00
            counts = [sum((pixel(f,s,42+18*b,190)==0xfffbfbfb)<<b for b in range(11))
                      for s in (0,1)]
            assert counts.count(1800) == 1
            screen = counts.index(1800)
            assert pixel(f,screen,8,190) == green
            assert all(x == green for x in f[(1-screen)*49152:(2-screen)*49152])
            profile = (folder / f"{name}.{mode}.log").read_text()
            m = re.search(r"^\[profile\] capture\s+[0-9.]+\s+([0-9.]+)%\s+(\d+)$", profile, re.M)
            assert m and int(m[2]) == 1800*192, "capture line count"
            print(f"blend/{mode}: {m[2]} real capture lines, {m[1]}% measured stage share")
        elif name == "audio":
            green = 0xff28d351
            assert pixel(f,0,15,175) == green
            assert all(pixel(f,0,12+n%10*24,81+n//10*12) == green for n in range(60))
            assert all(pixel(f,0,12+(c&7)*30,22+(c>>3)*25) == green for c in range(16))
            pcm = array.array("h", raw(name,mode,"pcm"))
            if sys.byteorder != "little":
                pcm.byteswap()
            assert len(pcm) >= 32768
            assert any(pcm[::2]) and any(pcm[1::2])
            assert not any(pcm[-32768:])  # last 0.5 seconds silent
    print(f"{name}: {N} identical picture hashes and final workload witness")
# Audio differences are observable but not a bit-exact audio claim.
if "audio" in selected:
    a, b = (raw("audio", mode, "pcm") for mode in ("jit","interp"))
    assert len(a) == len(b)
    print(f"audio: {len(a)//4} stereo frames; raw PCM byte-exact={a == b}")
