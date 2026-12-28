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


def routes(log, vertices, whole=False):
    """Match producer writes to the GL chunks independently of their payload check."""
    counts, sizes = [0, 0], [0, 0]
    matched, clears = [], []
    for line in log.splitlines():
        if line.startswith("BIRD_DECODE "):
            _, length, scratch = line.split()
            n, kind = int(length), int(scratch)
            require(n > 0 and kind in (0, 1), "invalid decoder range")
            counts[kind] += 1
            sizes[kind] += n
        if line.startswith("BIRD_CLEAR "):
            _, length = line.split()
            require(int(length) > 0, "invalid clear length")
            clears.append(int(length))
        if line.startswith("BIRD_VERTEX "):
            _, length, mapped, direct = line.split()
            i = len(matched)
            require(i < len(vertices), "extra vertex range")
            packet = vertices[i]
            require((int(length), int(mapped)) == (packet["bytes"], packet["mapped"]),
                    f"wrong vertex range at {i+1}")
            require(0 <= int(direct) <= packet["bytes"], f"overrun at {i+1}")
            matched.append(int(direct))
    require(sum(counts) and len(matched) == len(vertices), "missing decoder or vertex ranges")
    require(sum(matched) == sizes[0], "unmatched direct writes")
    require(sum(clears) <= sizes[1], "clear exceeds scratch writes")
    if whole:
        require(sum(sizes) == sum(v["bytes"] for v in vertices) + sum(clears), "incomplete vertex coverage")
    through_gl = sum(n for n, v in zip(matched, vertices) if v["mapped"])
    return dict(push_calls=counts[0], scratch_calls=counts[1], scratch_bytes=sizes[1],
                clear_calls=len(clears), clear_bytes=sum(clears), push_bytes=sizes[0],
                mapped_bytes=through_gl, push_per_chunk=matched)


def check_routes(log, vertices, whole):
    result = routes(log, vertices, whole)
    # Flip one bit in the first buffer's direct count. Keep it in bounds
    # so only reconciliation with the producer can detect this fault.
    record = next(line for line in log.splitlines() if line.startswith("BIRD_VERTEX "))
    n = result["push_per_chunk"][0]
    changed = n & (n - 1) if n else 1
    bad = log.replace(record, record.rsplit(" ", 1)[0] + f" {changed}", 1)
    try:
        routes(bad, vertices, whole)
    except ValueError as error:
        require(str(error) == "unmatched direct writes", str(error))
    else:
        raise ValueError("missed decoder length fault")
    return result


def check_decode(routes, label, normal, mapped):
    """For the weighted strips and SDK sample the control always decodes to scratch."""
    on = label != "off"
    require(bool(routes["push_bytes"]) == on, "unexpected decoder destination")
    require(bool(routes["mapped_bytes"]) == (on and mapped and label != "failed"),
            "unexpected decoder writes into mappings")
    if label in ("failed", "alternate"):
        for key in ("push_calls", "push_bytes", "scratch_calls", "scratch_bytes", "push_per_chunk"):
            require(routes[key] == normal[key], f"map failure changed {key}")


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--binaries", nargs=2, required=True, type=lambda s: Path(s).resolve())
    for key in ("loads", "control", "out"):
        p.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    p.add_argument("--only", choices=CHOICES, nargs="+", required=True)
    p.add_argument("--mapped", action="store_true", help="require vertex maps and test failed maps too")
    p.add_argument("--routes", action="store_true", help="check decoder write ranges with --streams --routes")
    p.add_argument("--decode", action="store_true", help="require direct decoding on upload or skin")
    args = p.parse_args()
    if args.decode and (not args.routes or set(args.only) - {"upload", "skin"}):
        p.error("--decode needs --routes with the weighted upload or skin tests")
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
                log = invoke(trial, name, label, [elf], BIRD_MEASURE="1", BIRD_STREAMS=str(path), **env)
                read_times(log)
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
                if args.routes:
                    r = check_routes(log, vertices, name == "upload")
                    if args.decode:
                        check_decode(r, label, output.get("on", {}).get("routes"), args.mapped)
                    stats["routes"] = r
                    print(name, label, "scratch / of which cleared / push / of which mapped",
                          r["scratch_bytes"], r["clear_bytes"], r["push_bytes"], r["mapped_bytes"])
        record["loads"][name] = output
    (args.out / "streams.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
