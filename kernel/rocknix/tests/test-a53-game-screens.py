#!/usr/bin/env python3
"""Game measurements use visible pixels, not pitch or a particular panel."""
import ast
import json
from pathlib import Path
import struct
import tempfile
import threading
from types import SimpleNamespace
import zlib

LAB = Path(__file__).resolve().parents[3] / "tools/a53/gaming-trial"


def definitions(file, *names, **extra):
    # The scripts' top levels drive the handheld. Load only the measurements.
    path = LAB / file
    tree = ast.parse(path.read_text(), str(path))
    tree.body = [n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name in names]
    assert len(tree.body) == len(names)
    ns = dict(globals(), **extra)
    exec(compile(tree, str(path), "exec"), ns)
    return (ns[name] for name in names)


Watch, = definitions("pace2.py", "Watch")
Late, = definitions("late.py", "Watch", p=SimpleNamespace(Watch=Watch))
Planes, png = definitions("visits.py", "Planes", "png")
Panel, = definitions("starts.py", "Panel")
planes = object.__new__(Planes)
panel = Panel(None)
with tempfile.TemporaryDirectory() as folder:
    for w, h in ((640, 480), (720, 480), (720, 720)):
        planes.screen = w, h
        planes.over = lambda: [(w, h, 'RA12'), (232, 48, 'AR24'), (w, h-1, 'AR24')]
        assert not planes.menu()
        planes.over = lambda: [(w, h, 'AR24')]
        assert planes.menu()
        end = w*4
        for pitch in (end, end+64):
            row = b'\x13\x31\x02\xff'*w
            data = (row+b'\xdd'*(pitch-end))*h
            marked = bytearray(pitch*h)
            center = h//2*pitch+w//2*4
            marked[center:center+3] = b'abc'
            panel.maps[17] = memoryview(marked), pitch, h, None, w
            assert panel.center(17) == b'abc'
            fb = memoryview(data), pitch, end, h
            assert Watch().sample(fb) == zlib.crc32(row*len(range(6, h, 6)))
            assert Late().sample(fb) == [zlib.crc32(row)]*len(range(6, h, 36))
        picture = Path(folder)/"shot"
        # A tiny cropped plane does not give the screen size. Place it in
        # the last pixel and also exercise the legacy capture format.
        q = dict(w=1, h=1, pitch=4, sx=0, sy=0, x=w-1, y=h-1,
                 cw=1, ch=1, fourcc="XR24", z=0)
        if (w, h) != (720, 480):
            q["screen"] = planes.screen
        picture.write_bytes(json.dumps([q]).encode()+b'\n\x01\x02\x03\x00')
        png(str(picture))
        raw = picture.with_suffix(".png").read_bytes()
        assert struct.unpack_from(">II", raw, 16) == (w, h)
        size, = struct.unpack_from(">I", raw, 33)
        assert zlib.decompress(raw[41:41+size]) == bytes((w*3+1)*h-3)+b'\x03\x02\x01'
print("game measurements: padded and unpadded rows, overlays, and captures at all three screen sizes")
