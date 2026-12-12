#!/usr/bin/env python3
"""Offline C rehearsal. All writes go to a new temporary fixture."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile

from layout import geometry, tables
from offline import (SELECTOR, SYSTEM, publish, regular, require, selected, stage,
                     validate)


def transfer(source, target, length, capacity, checkpoint):
    require(0 < length <= capacity, "SYSTEM exceeds slot")
    with target.open("wb") as out:
        while length:
            block = source.read(min(length, 1048576))
            require(block, "truncated SYSTEM")
            out.write(block)
            length -= len(block)
            checkpoint("write")
        out.flush()
        os.fsync(out.fileno())


def slot(boot):
    lines = regular(boot/"post-flash.sh").read_text().splitlines()
    matches = [n for n in (2,3) if f"SYSTEM_SOURCE=/dev/mmcblk0p{n}" in lines]
    require(len(matches) == 1, "no unique C slot")
    return matches[0]


def trial(image, extracted, target, system):
    size = regular(image).stat().st_size
    parts = geometry("C", size // 512)
    with tempfile.TemporaryDirectory() as work:
        base = Path(work)
        flash = base/"flash"
        shutil.copytree(extracted, flash, symlinks=True)
        selector = flash/SELECTOR
        releases = flash/"bird-releases"
        old = releases/selected(selector)
        require(slot(old) == 2 and slot(target) == 3, "expected C slot transition p2 to p3")
        dest = releases/selected(target/SELECTOR)
        require(not dest.exists(), "release already exists")
        primary, secondary = base/"p2", base/"p3"
        primary.mkdir()
        secondary.mkdir()
        length, = [int(row.split("\t")[3]) for row in (old/"deploy-manifest.tsv").read_text().splitlines()
                   if row.startswith("input\t"+SYSTEM+"\t")]
        with image.open("rb") as f:
            for sector, table in tables(parts):
                f.seek(512*sector)
                require(f.read(512) == table, "wrong layout")
            f.seek(parts["SYSTEM"].start*512)
            transfer(f, primary/SYSTEM, length, parts["SYSTEM"].length*512, lambda _: None)
        before = validate(old, primary, slot=2)
        require((old/SELECTOR).read_bytes() == selector.read_bytes(), "damaged original selector")
        def interrupt(_):
            raise InterruptedError
        capacity = parts["inactive"].length*512
        length = regular(system).stat().st_size
        for stop in (True, False):
            try:
                with system.open("rb") as f:
                    transfer(f, secondary/SYSTEM, length, capacity, interrupt if stop else lambda _: None)
            except InterruptedError:
                require(stop and selected(selector) == before["release"], "lost active selector")
        after = validate(target, secondary, slot=3)
        require(after["release"] == dest.name, "release mismatch")
        try:
            stage(target, dest, after["boot"], interrupt)
        except InterruptedError:
            require(selected(selector) == before["release"], "premature activation")
        stage(target, dest, after["boot"], lambda _: None)
        require(validate(dest, secondary, slot=3) == after and validate(old, primary, slot=2) == before,
                "staging damaged a slot")
        publish(dest/SELECTOR, selector, after["boot"][SELECTOR], selector.parent/".bird-write")
        active = releases/selected(selector)
        require(active == dest and slot(active) == 3 and validate(active, secondary, slot=3) == after,
                "failed selector commit")
        print(f'C p2 {old.name} -> p3 {dest.name}, {length} bytes, {capacity-length} bytes spare')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("image", "extracted", "target", "system"):
        parser.add_argument(name, type=Path)
    trial(**vars(parser.parse_args()))
