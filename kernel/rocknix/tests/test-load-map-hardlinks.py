#!/usr/bin/env python3
"""Ordinary selected file bodies: hardlinks can belong to different consumers."""
import importlib.util
import os
from pathlib import Path
import tempfile

root = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("load_map", root / "tools/system/load-map.py")
lm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lm)

def rule(name, path):
    return lm.Rule("fixture", [name, "-", "keep", "fixture", "fixture", path])

known = [rule("first", "usr/lib/first.so"), rule("second", "usr/lib/second.so"),
         rule("copy", "usr/lib/copy.so"), rule("app", "usr/bin/app")]
with tempfile.TemporaryDirectory() as temp:
    image = Path(temp) / "SYSTEM"
    (image / "usr/lib").mkdir(parents=True)
    (image / "usr/bin").mkdir()
    a, b, c, app = ("usr/lib/first.so", "usr/lib/second.so", "usr/lib/copy.so", "usr/bin/app")
    data = b"original ordinary fixture" * 128
    (image / a).write_bytes(data)
    os.link(image / a, image / b)
    (image / c).write_bytes(data)
    (image / app).write_bytes(b"original app")
    files, elfs, mentions, unclaimed = lm.scan(image, known)
    assert not unclaimed
    for selection, count in [([a], 1), ([b], 1), ([a,b], 1), ([c], 1), ([a,b,c], 2)]:
        assert lm.body_bytes(files, selection) == count * len(data), selection
    # The closure's second path may be the only name selected. Its body still exists.
    graph = {app: {b}, a: set(), b: set(), c: set()}
    assert lm.report(files, dict.fromkeys(graph), graph, {}, {})["opened_at_start"][app] == [1, len(data)]
    # A full image still counts one shared body, with deterministic attribution.
    lm.SIZES = Path(temp) / "sizes.tsv"
    lm.write_sizes(known, files, "build", "ordinary fixture")
    rows = {row[0]: tuple(map(int, row[1:3])) for row in lm.table(lm.SIZES)}
    assert rows == {"first": (1, len(data)), "second": (1, 0),
                    "copy": (1, len(data)), "app": (1, len(b"original app"))}, rows
print("PASS five selections, one dependency closure, full inventory; equal separate bytes count separately")
