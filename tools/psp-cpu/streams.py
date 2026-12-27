#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare exact driver buffer contents after GL uploads, before drawing."""
from argparse import ArgumentParser
from copy import copy
from hashlib import sha256
import json
from pathlib import Path
from struct import Struct
from tempfile import TemporaryDirectory

from report import collect
from run import CHOICES, CONFIG, differences, invoke, read_checks, read_times, require, sha


TARGETS = {0x8892: "vertex", 0x8893: "index"}
HEADER = Struct("<IIIII")


def read(path):
    result = {k: [] for k in TARGETS.values()}
    with path.open("rb") as stream:
        while header := stream.read(HEADER.size):
            require(len(header) == HEADER.size, "short stream header")
            target, slot, sync, mapped, n = HEADER.unpack(header)
            require(target in TARGETS and slot < 16 and sync <= 1 and mapped <= 1 and 0 < n <= 64 << 20,
                    "invalid stream header")
            packet = stream.read(n)
            require(len(packet) == n, "truncated GL data")
            result[TARGETS[target]].append((slot, sync, mapped, packet))
    require(result["vertex"], "no vertex data")
    return result


def check(reference, trial):
    # Independent push buffers can flush in either order. Keep the call
    # order, slot reuse, sync boundaries and exact bytes within each stream.
    for key in TARGETS.values():
        require(len(reference[key]) == len(trial[key]), f"different number of {key} buffers")
        for i, (a, b) in enumerate(zip(reference[key], trial[key]), 1):
            require(a[:2] == b[:2], f"different {key} slot or sync at {i}")
            require(a[3] == b[3], f"different {key} payload at {i}")


def compare(reference, trial):
    check(reference, trial)
    stats = {}
    for key, packets in trial.items():
        if not packets:
            continue
        i = next((i for i, p in enumerate(packets) if p[2]), 0)
        slot, sync, mapped, data = packets[i]
        bad = bytearray(data)
        bad[len(bad) // 2] ^= 1
        faulty = {**trial, key: packets.copy()}
        faulty[key][i] = slot, sync, mapped, bad
        try:
            check(reference, faulty)
        except ValueError as e:
            require(str(e) == f"different {key} payload at {i+1}", str(e))
        else:
            raise ValueError(f"missed one-bit {key} fault")
        stats[key] = [dict(slot=s, sync=y, mapped=m, bytes=len(p), sha256=sha256(p).hexdigest())
                      for s, y, m, p in packets]
    return stats


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--binaries", nargs=2, required=True, type=lambda s: Path(s).resolve())
    for key in ("loads", "control", "out"):
        p.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    p.add_argument("--only", choices=CHOICES, nargs="+", required=True)
    p.add_argument("--mapped", action="store_true", help="require vertex maps and test failed maps too")
    args = p.parse_args()
    require(len(set(args.only)) == len(args.only), "duplicate load")
    checks = collect([args.control], args.only)
    record = dict(binaries=[sha(b) for b in args.binaries], loads={})
    args.out.mkdir(parents=True)
    args.graphics = "gles"
    for name, builds in checks.items():
        elf = args.loads / (name + ".elf")
        data = builds[args.control.name][0]
        require(dict(elf=sha(elf), graphics="gles", config=sha(CONFIG)) == data["inputs"], "different inputs")
        output = {"inputs": data["inputs"]}
        trials = [("off", {}), ("on", {})]
        if args.mapped:
            trials += [("failed", dict(BIRD_FAIL_MAP="1")), ("alternate", dict(BIRD_FAIL_MAP="2"))]
        with TemporaryDirectory(dir=args.out) as tmp:
            for label, env in trials:
                trial = copy(args)
                trial.binary = args.binaries[int(label != "off")]
                captured = read_checks(invoke(trial, name, label + "-check", [elf], BIRD_CHECK="1", **env))
                require(not differences(data["check"], captured), f"changed captures in {name} {label}")
                path = Path(tmp) / label
                read_times(invoke(trial, name, label, [elf], BIRD_MEASURE="1", BIRD_STREAMS=str(path), **env))
                packets = read(path)
                if label == "off":
                    reference = packets
                stats = compare(reference, packets)
                require(not any(r["mapped"] for r in stats.get("index", [])), "index buffer mapped")
                vertices = stats["vertex"]
                mapped = [r for r in vertices if r["mapped"]]
                if args.mapped:
                    if label in ("off", "failed"):
                        require(not mapped, "unexpected mapped buffer")
                    else:
                        require(mapped, "no mapped vertex writes")
                        if label == "alternate":
                            require(len(mapped) < len(vertices) and
                                    len(mapped) < sum(r["mapped"] for r in output["on"]["vertex"]),
                                    "map failures did not reduce coverage")
                if name == "upload":
                    require(all(len(stats.get(k, [])) >= 16 for k in TARGETS.values()), "missing uploads")
                output[label] = stats
                for key, entries in stats.items():
                    used = sum(r["bytes"] for r in entries)
                    direct = sum(r["bytes"] for r in entries if r["mapped"])
                    print(name, label, key, len(entries), "buffers,", used, "bytes,", direct,
                          "mapped, caught one-bit fault")
        record["loads"][name] = output
    (args.out / "streams.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
