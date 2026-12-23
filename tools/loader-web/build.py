#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify a loader package and rebuild the maps for the requested stages."""

import argparse
import csv
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check import check
from graph import UNKNOWN, Text, Trace, links, reachability
from query import COLUMNS, MAPS, Map
from replay import ROOT, Package, Recorder, Replay, compare_reference, sha
from traffic import Traffic, spl_snapshots

WORK = ROOT / "kernel/work/loader-web"
KNOWN = {
    "0a16e23f51cd4efda67ddf63b04b5ab25ffe56ea47eb0aef2328a00e931ef1d4": "cca62faa6ebbdc7e6630d473eeb3b41eee7a0625454fc927114eba8b63c5b48f",
    "3b970cbb6ebb0bb0aaa7d7e510abffc2ac42d065f474602574c4916d460da448": "150444ac23d80d92f06b68915965b2a08d00d838939e74b8719cb75eb829dd67",
}


def table(header, rows):
    stream = io.StringIO()
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    header = header.split()
    writer.writerow(header)
    for row in rows:
        assert len(row) == len(header), row
        writer.writerow([*row[:-1], row[-1] if row[-1] != "" else "none"])
    result = stream.getvalue().encode()
    if len(result) > 1_000_000:
        raise ValueError(f"{header}: fold more before publishing {len(result)} bytes")
    return result


def verified(folder, hashes):
    pkg = Package(folder)
    if (
        sha(pkg.spl + pkg.fit) != hashes["loader.bin"]
        or sha((folder / "spl.elf").read_bytes()) != hashes["spl.elf"]
    ):
        raise ValueError("inputs changed during replay")
    if KNOWN.get(hashes["loader.bin"], hashes["spl.elf"]) != hashes["spl.elf"]:
        raise ValueError("unexpected debug ELF digest for pinned loader")
    return pkg


def collect(folder, hashes):
    pkg = verified(folder, hashes)
    text = Text(folder / "spl.elf", pkg)
    rec = Recorder(True)
    rec.property_returns = [
        pc + 4
        for pc, (dest, kind) in text.direct.items()
        if kind == "call" and dest == pkg.sym["fdt_getprop"]
    ]
    boot = Replay(pkg, rec)
    trace = Trace(text, rec)
    trace.traffic = Traffic(trace, spl_snapshots(boot, trace))
    calls = list(links(trace))
    raw = (
        json.dumps(
            {
                "inputs": hashes,
                "pcs": list(rec.pcs),
                "memory": rec.memory,
                "delays": rec.args,
                "handoff": boot.handoff,
                "requests": boot.requests,
                "moves": boot.moves,
                "properties": rec.properties,
                "events": trace.events,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        + b"\n"
    )
    return boot, trace, calls, raw


def functions(trace, calls, describe):
    text = trace.text
    reachable = reachability(text, calls)
    rows = []
    for fn, addr in sorted(text.start.items()):
        stage = fn.split(":")[0]
        if stage != getattr(text, "stage", "spl"):
            status, trigger = "boundary", "outside trace"
        elif trace.called[fn]:
            status, trigger = "ran", getattr(text, "scenario", "modeled boot")
        elif fn in reachable:
            status, trigger = "can run", reachable[fn]
        else:
            status, trigger = "not reachable", "no linked path found"
        purpose, verdict, reason = describe(fn, text, status)
        rows.append(
            [
                fn,
                stage,
                text.loc[fn],
                status,
                trace.called[fn],
                trace.own[fn],
                trace.inclusive[fn],
                trace.wait[fn],
                purpose,
                verdict,
                reason,
                hex(addr) if addr else UNKNOWN,
                trigger,
                ",".join(sorted(text.aliases.get(addr, []))) or "none",
                *trace.traffic.columns(fn),
            ]
        )
    return rows


def tables(trace, rows, calls, order, state, summary):
    result = {
        "functions.tsv": table(
            "id stage source state called own inclusive wait_us purpose verdict reason address trigger aliases "
            + " ".join(COLUMNS + ["inclusive_wait_us"]),
            rows,
        ),
        "calls.tsv": table(
            "caller site type callee target count first evidence condition inclusive wait_us own outcome "
            + " ".join(COLUMNS + ["own_wait_us", "inclusive_wait_us"]),
            (row + trace.traffic.columns(tuple(row[:5]), site=True) for row in calls),
        ),
        "order.tsv": table(
            "first depth caller site type callee target wait_us inclusive own outcome repeat span",
            order,
        ),
        "state.tsv": table(
            "type item writer reader site count wait_us evidence detail",
            sorted(state),
        ),
        "SUMMARY.md": summary.encode(),
    }
    assert result["SUMMARY.md"].count(b"\n") <= 200
    result["SHA256SUMS"] = "".join(
        f"{sha(data)}  {name}\n" for name, data in sorted(result.items())
    ).encode()
    return result


def render(folder, hashes):
    from notes import describe, state, summary

    boot, trace, calls, raw = collect(folder, hashes)
    text = trace.text
    rows = functions(trace, calls, describe)
    baseline, delta = compare_reference(folder, boot)
    from collections import Counter

    by_function = Counter()
    for pc, change in delta.items():
        by_function[text.owner[pc]] += change
    assert sum(by_function.values()) + baseline + boot.before == boot.split
    boot.reference = baseline, by_function
    result = tables(
        trace,
        rows,
        calls,
        trace.fold(),
        state(boot, trace),
        summary(boot, trace, hashes, sha(raw), rows, calls),
    )
    return result, raw, (boot.before, boot.split)


def main():
    if not __debug__:
        raise SystemExit("Run without -O to enable binary and trace checks")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--loader-sha256")
    p.add_argument("--elf-sha256")
    p.add_argument(
        "--stage", choices=("spl", "bl31", "proper", "bird-boot", "all"), default="all"
    )
    p.add_argument(
        "--bl31-debug",
        type=Path,
        help="additionally check the reference line table against a debug ELF",
    )
    p.add_argument(
        "--boot-folder",
        type=Path,
        help="read-only build 15 boot files for the EL2 comparison",
    )
    p.add_argument(
        "--uboot-archive",
        type=Path,
        help="build bird-boot from the pinned main revision before recording",
    )
    a = p.parse_args()
    if a.stage in ("proper", "bird-boot") and not a.boot_folder:
        p.error("the EL2 run requires --boot-folder")
    if a.uboot_archive and (not a.boot_folder or a.stage not in ("bird-boot", "all")):
        p.error("--uboot-archive needs --boot-folder and the bird-boot or all stage")
    hashes = {
        name: sha((a.folder / name).read_bytes()) for name in ("loader.bin", "spl.elf")
    }
    for name, expected in [("loader.bin", a.loader_sha256), ("spl.elf", a.elf_sha256)]:
        if expected and expected != hashes[name]:
            p.error(f"{name}: expected {expected}, got {hashes[name]}")
    print(hashes)
    secure_run = a.stage == "bl31" or (
        a.stage == "all" and (a.folder / "bl31-reference.elf").is_file()
    )
    if secure_run:
        import secure

        secure.inputs(a.folder, a.bl31_debug)
    compare = a.boot_folder and a.stage in ("proper", "bird-boot", "all")
    if compare:
        import bird
        import secure
        from volume import Volume

        if hashes["loader.bin"] != secure.DIGEST:
            p.error("this EL2 comparison is pinned to the final Loader 2")
        if not secure_run:
            secure.inputs(a.folder, a.bl31_debug)
        Volume(a.boot_folder)
        if a.stage != "proper":
            if a.uboot_archive:
                import subprocess

                subprocess.run(
                    [
                        "sh",
                        Path(__file__).with_name("bird-build.sh"),
                        a.folder,
                        a.uboot_archive,
                    ],
                    check=True,
                )
            bird.inputs(WORK / "bird")
    if a.stage in ("spl", "all"):
        first(a, hashes)
    if secure_run:
        secure.build(a.folder, a.bl31_debug)
    if compare:
        import proper

        proper.build(a.folder, a.boot_folder)
        if a.stage != "proper":
            import bird_notes
            from stage import verify_and_publish

            verify_and_publish(
                bird.BINARY[:8],
                lambda log: bird.execute(a.folder, WORK / "bird", a.boot_folder, log),
                bird_notes,
            )
    if secure_run or compare:
        from page import page

        page()


def first(a, hashes):
    files, raw, counts = render(a.folder, hashes)
    if render(a.folder, hashes) != (files, raw, counts):
        raise ValueError("nondeterministic trace or tables")
    independent = Replay(verified(a.folder, hashes), Recorder(False))
    if (independent.before, independent.split) != counts:
        raise ValueError("independent count differs")
    print(
        f"PASS byte-identical replays and independent count {counts[-1]}, log {sha(raw)}"
    )
    name = hashes["loader.bin"][:8]
    dest = MAPS / name
    WORK.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=WORK) as tmp:
        for leaf, data in files.items():
            (Path(tmp) / leaf).write_bytes(data)
        check(Map(tmp))
    if dest.exists() and hashes["loader.bin"] not in (dest / "SUMMARY.md").read_text():
        raise ValueError("digest prefix collision")
    dest.mkdir(parents=True, exist_ok=True)
    for leaf, data in files.items():
        (dest / leaf).write_bytes(data)
    (WORK / (name + ".json")).write_bytes(raw)
    from page import page

    page(Map(name), WORK / (name + ".html"))


if __name__ == "__main__":
    main()
