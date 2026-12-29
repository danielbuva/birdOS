#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare exact driver buffer contents after GL uploads, before drawing."""
from argparse import ArgumentParser
from copy import copy
import csv
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
from struct import Struct
from tempfile import TemporaryDirectory

from report import collect
from run import CHOICES, CONFIG, FRAMES, differences, invoke, read_checks, read_times, require, sha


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


def accesses(path, vertices):
    """Cross-check producer accesses against chunks observed on the GL thread."""
    keys = "chunk mapped capacity used reads stores store_bytes written tail".split()
    keys += "scratch_reads scratch_read_bytes scratch_stores scratch_store_bytes".split()
    with path.open() as f:
        trace = csv.DictReader(f)
        require(trace.fieldnames == keys, "wrong access columns")
        records = []
        for row in trace:
            require(None not in row and None not in row.values(), "wrong access column count")
            records.append({k: int(v) for k, v in row.items()})
    check_accesses(records, vertices)
    # Change the observation, never read a write-only buffer as a test.
    i = next((j for j, r in enumerate(records) if r["mapped"]), 0)
    r = records[i]
    faults = [("written", r["written"] - 1, "unwritten vertex bytes")]
    if r["mapped"]:
        faults.append(("reads", 1, "read from write-only mapping"))
    for field, value, error in faults:
        bad = records.copy()
        bad[i] = {**r, field: value}
        try:
            check_accesses(bad, vertices)
        except ValueError as e:
            require(str(e) == f"{error} at {i+1}", str(e))
        else:
            raise ValueError(f"missed {field} fault")
    return records


def check_accesses(records, vertices):
    require(records and len(records) == len(vertices), "missing vertex accesses")
    for i, (r, vertex) in enumerate(zip(records, vertices), 1):
        require(min(r.values()) >= 0 and r["chunk"] == i, "invalid vertex access counts")
        require(not vertex["sync"], "mid-picture GL sync is outside this measurement")
        require((r["mapped"], r["used"]) == (vertex["mapped"], vertex["bytes"]),
                f"wrong producer range at {i}")
        require(not r["mapped"] or not r["reads"], f"read from write-only mapping at {i}")
        require(r["written"] == r["used"], f"unwritten vertex bytes at {i}")
        require(r["tail"] <= 16 and r["used"] + r["tail"] <= r["capacity"], f"excess vertex write at {i}")
        # Stores may overlap, including a vector store into the next vertex.
        require(r["written"] <= r["store_bytes"] and
                0 < r["stores"] <= r["store_bytes"] <= 16 * r["stores"], "impossible vertex stores")
        for key in ("read", "store"):
            n, size = r[f"scratch_{key}s"], r[f"scratch_{key}_bytes"]
            require(n <= size <= 16 * n, "impossible scratch accesses")


def check_scratch(events, routes):
    """Weighted strips and SDK skin copy all scratch output except clears."""
    for key, minimum in (("store", routes["scratch_bytes"]),
                         ("read", routes["scratch_bytes"] - routes["clear_bytes"])):
        size = sum(a[f"scratch_{key}_bytes"] for a in events)
        require(size >= minimum, f"missing scratch {key}s")


def access_pictures(log, vertices, events, decoder, *, weighted=True):
    """Match slot changes to swaps, including the rollover inside a picture."""
    # A rollover can produce two chunks with the same slot on one picture.
    groups = [list(group) for _, group in groupby(range(len(vertices)), lambda i: vertices[i]["slot"])]
    require(len(groups) == len(FRAMES), "missing vertex slot changes")
    require(len(events) == len(vertices) == len(decoder["push_per_chunk"]), "missing decoder chunks")
    pictures = []
    sizes, clear = [0, 0], 0
    for line in log.splitlines():
        if line.startswith("BIRD_DECODE "):
            _, length, scratch = line.split()
            sizes[int(scratch)] += int(length)
        elif line.startswith("BIRD_CLEAR "):
            clear += int(line.split()[1])
        elif line.startswith("BIRD_TIME "):
            frame = int(line.split()[1])
            require(frame in FRAMES and frame == len(pictures) + 1, "unexpected swap")
            indices = groups[frame - 1]
            rows = [events[i] for i in indices]
            require(sum(decoder["push_per_chunk"][i] for i in indices) == sizes[0],
                    f"wrong direct writes on picture {frame}")
            require(clear <= sizes[1], f"excess clear on picture {frame}")
            if weighted:
                # Other loads can transform, clip or expand the decoded
                # vertices. Only these strips copy all non-clear scratch.
                require(sum(a["used"] for a in rows) == sum(sizes) - clear,
                        f"wrong vertex bytes on picture {frame}")
                check_scratch(rows, dict(scratch_bytes=sizes[1], clear_bytes=clear))
            pictures.append(rows)
            sizes, clear = [0, 0], 0
    require(len(pictures) == len(FRAMES) and not (sum(sizes) or clear), "incomplete vertex intervals")
    return pictures


def access_intervals(pictures, decoder):
    direct = decoder["push_per_chunk"]
    keys = ("used", "store_bytes", "scratch_store_bytes", "scratch_read_bytes")
    offset = 0
    for interval, frames in (("1", pictures[:1]), ("2-16", pictures[1:])):
        rows = [a for frame in frames for a in frame]
        amounts = {k: sum(a[k] for a in rows) for k in keys}
        amounts["mapped"] = sum(a["used"] for a in rows if a["mapped"])
        amounts["direct_mapped"] = sum(direct[offset + i] for i, a in enumerate(rows) if a["mapped"])
        yield interval, amounts
        offset += len(rows)
    require(offset == len(direct), "unmatched chunks")


def check_expansion(log, rows, direct):
    """The rectangle inputs have no lines or points using the expansion buffer."""
    require("BIRD_EXPANDED" in log.splitlines(), "missing expansion probe")
    require(rows, "missing expansion trace")

    def verify(row):
        if direct:
            require(not row["scratch_reads"] and not row["scratch_stores"], "still using expansion scratch")
            # check_accesses already requires complete coverage. Also
            # reject rewriting a corner, even if its final bytes match.
            require(not row["reads"], "reading expanded output")
            require(not row["tail"] and row["store_bytes"] == row["used"], "extra rectangle store")
        else:
            require(row["scratch_read_bytes"] >= row["used"] and row["scratch_store_bytes"] >= row["used"],
                    "incomplete expansion scratch control")

    for row in rows:
        verify(row)
    # Change one observation. Check the reason for each rejection.
    last = rows[-1]
    if direct:
        faults = [
            (dict(scratch_reads=1, scratch_read_bytes=4), "still using expansion scratch"),
            (dict(scratch_stores=1, scratch_store_bytes=4), "still using expansion scratch"),
            (dict(reads=1), "reading expanded output"),
            (dict(store_bytes=last["used"] + 4), "extra rectangle store"),
        ]
    else:
        faults = [({f"scratch_{kind}_bytes": last["used"] - 1}, "incomplete expansion scratch control")
                  for kind in ("read", "store")]
    for change, error in faults:
        try:
            verify({**last, **change})
        except ValueError as exc:
            require(str(exc) == error, str(exc))
        else:
            raise ValueError(f"missed expansion fault {change}")


def check_limits(log, pictures, indices, direct):
    """Match the full draw, the split and the retained projected rectangles at each swap."""
    require("BIRD_EXPANDED" in log.splitlines(), "missing expansion probe")
    # The copying path writes expansion scratch *before* push-buffer
    # allocation. A rollover can put its scratch writes in the previous
    # chunk. Reconcile the whole picture, including both sides of a split.
    groups = [list(g) for _, g in groupby(indices, key=lambda r: r["slot"])]
    require(len(pictures) == len(groups) == len(FRAMES), "missing rectangle picture")
    repeated = {}
    for i, rows, elements in zip(FRAMES, pictures, groups):
        # Two, three, two and one visible rectangles outside the variable
        # draw. One projected pair is out of range. Drop lone last corners.
        pairs = 8 + (16384 if i in (4, 8) else 16385 if i in (11, 12) else 8)
        size = pairs * 160
        require(sum(r["used"] for r in rows) == size, f"wrong rectangle output at {i}")
        require(sum(r["bytes"] for r in elements) == pairs * 12, f"wrong rectangle indices at {i}")
        stored = sum(r["scratch_store_bytes"] for r in rows)
        reads = sum(r["scratch_read_bytes"] for r in rows)
        # On the direct path only two projected rectangles need staging.
        require((stored == 320 and reads >= 320) if direct else min(stored, reads) >= size,
                f"wrong expansion scratch at {i}")
        # The same expansion repeats with and without a rollover. Compare
        # even overlapping accesses, which can exceed the minimum above.
        previous = repeated.setdefault(320 if direct else size, (stored, reads))
        require(previous == (stored, reads), f"different repeated expansion at {i}")


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--qemu", default="qemu-aarch64")
    p.add_argument("--binaries", nargs=2, required=True, type=lambda s: Path(s).resolve())
    for key in ("loads", "control", "out"):
        p.add_argument("--" + key, type=lambda s: Path(s).resolve(), required=True)
    p.add_argument("--only", choices=CHOICES, nargs="+", required=True)
    p.add_argument("--mapped", action="store_true", help="require vertex maps and test failed maps too")
    p.add_argument("--routes", action="store_true", help="check decoder write ranges with --streams --routes")
    p.add_argument("--access", type=lambda s: Path(s).resolve(), metavar="PLUGIN",
                   help="measure producer memory accesses with access.so and the --access probe")
    p.add_argument("--expanded", action="store_true",
                   help="compare expansion scratch off and on with the rectangle patch")
    p.add_argument("--decode", action="store_true", help="require direct decoding on upload or skin")
    args = p.parse_args()
    if args.decode and (not args.routes or set(args.only) - {"upload", "skin"}):
        p.error("--decode needs --routes with the weighted upload or skin tests")
    if args.expanded and (not args.access or set(args.only) - {"sprites", "draws", "textures", "limits"}):
        p.error("--expanded needs --access with sprites, draws, textures or limits")
    if args.expanded and "limits" in args.only and not args.routes:
        p.error("--expanded with limits needs --routes to group uploads by picture")
    require(len(set(args.only)) == len(args.only), "duplicate load")
    checks = collect([args.control], args.only)
    record = dict(binaries=[sha(b) for b in args.binaries], loads={})
    if args.access:
        record["access"] = sha(args.access)
        if args.expanded:
            record["scratch"] = "transformedExpanded"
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
                access_path = None
                if args.access:
                    trial.plugin = args.access
                    access_path = args.out / f"{name}-{label}-access.csv"
                    env["BIRD_ACCESS"] = "2" if args.expanded else "1"
                log = invoke(trial, name, label, [elf], plugin=access_path,
                             BIRD_MEASURE="1", BIRD_STREAMS=str(path), **env)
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
                if access_path:
                    events = accesses(access_path, vertices)
                    if args.expanded and name != "limits":
                        check_expansion(log, events, label != "off")
                    stats["access"] = events
                    print(name, label, "producer reads / bytes stored / unique used bytes / max overhang",
                          sum(a["reads"] for a in events), sum(a["store_bytes"] for a in events),
                          sum(a["written"] for a in events), max(a["tail"] for a in events))
                    print(name, label, "expansion scratch bytes read / stored" if args.expanded else
                          "scratch bytes read / stored",
                          sum(a["scratch_read_bytes"] for a in events), sum(a["scratch_store_bytes"] for a in events))
                if args.routes:
                    r = check_routes(log, vertices, name == "upload")
                    if access_path:
                        pictures = access_pictures(log, vertices, events, r, weighted=name in ("upload", "skin"))
                        if args.expanded and name == "limits":
                            check_limits(log, pictures, stats.get("index", []), label != "off")
                        for interval, amounts in access_intervals(pictures, r):
                            print(name, label, interval, *amounts, *amounts.values())
                    if args.decode:
                        check_decode(r, label, output.get("on", {}).get("routes"), args.mapped)
                    stats["routes"] = r
                    print(name, label, "decoder scratch / of which cleared / push / of which mapped",
                          r["scratch_bytes"], r["clear_bytes"], r["push_bytes"], r["mapped_bytes"])
        record["loads"][name] = output
    (args.out / "streams.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
