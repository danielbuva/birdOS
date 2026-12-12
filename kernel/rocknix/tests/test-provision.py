#!/usr/bin/env python3
"""Decode actual MBR/EBR bytes, independently of the table generator."""
import struct
import io
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
from layout import geometry, tables, MIB
from slot_trial import transfer, slot


def decode(records, sector=0, base=None):
    buf = records[sector]
    assert len(buf) == 512 and buf[510:] == b"\x55\xaa"
    for i in range(4):
        active, kind, start, length = struct.unpack_from("<B3xB3xII", buf, 446+i*16)
        if not kind:
            continue
        if kind == 15:
            yield from decode(records, (base or 0)+start, base or start)
        else:
            yield (active, kind, sector+start, length)


for sectors in (8*1024*MIB, 121561088, 1000144896, 2**32-1):
    for layout in "ABC":
        parts = geometry(layout, sectors)
        records = dict(tables(parts))
        entries = list(decode(records))
        assert entries[0] == (128, 12, 16*MIB, 128*MIB)
        assert len(entries) == dict(A=2, B=4, C=5)[layout]
        assert entries[-1][1] == 7 and sum(entries[-1][2:]) == sectors
        assert all(a[2]+a[3] <= b[2] for a, b in zip(entries, entries[1:]))
        for _, _, start, length in entries:
            assert not start % MIB
            assert all(not start <= s < start+length for s in records)
        assert parts["DATA"].index == dict(A=2, B=4, C=6)[layout]
        if layout != "A":
            assert entries[1][3] == 512*MIB and entries[-2][3] == (1024 if layout=="C" else 256)*MIB
for size in (-1, 0, 1024*MIB, 2**32):
    for layout in "ABC":
        try:
            geometry(layout, size)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted invalid card size")

with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    target = folder/"inactive"
    target.write_bytes(b"unchanged")
    for stream, size, space in ((b"test", 4, 3), (b"abc", 4, 4)):
        try:
            transfer(io.BytesIO(stream), target, size, space, lambda _: None)
        except ValueError:
            if size > space:
                assert target.read_bytes() == b"unchanged"
        else:
            raise AssertionError("accepted invalid slot payload")
    transfer(io.BytesIO(b"good"), target, 4, 4, lambda _: None)
    assert target.read_bytes() == b"good"
    hook = folder/"post-flash.sh"
    hook.write_text("SYSTEM_SOURCE=/dev/mmcblk0p3\n")
    assert slot(folder) == 3
    hook.write_text(hook.read_text()+"SYSTEM_SOURCE=/dev/mmcblk0p2\n")
    try:
        slot(folder)
    except ValueError:
        pass
    else:
        raise AssertionError("accepted split slot binding")
