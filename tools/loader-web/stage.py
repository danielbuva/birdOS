# SPDX-License-Identifier: GPL-2.0-or-later
"""Common evidence and publication checks for boot stages and runtime scenarios."""

import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from build import WORK, functions, tables
from check import check, edge
from graph import links
from linked import Calls
from order import compact, fold
from query import MAPS, Map, expand
from replay import sha
from traffic import us


def cache(name, value):
    return (
        ", ".join(
            word + (" on" if value & mask else " off")
            for word, mask in [
                ("MMU", 1),
                ("data cache", 4),
                ("instruction cache", 4096),
            ]
        )
        + f". {name} = {value:#x}."
    )


def evidence(board, trace, calls):
    t = trace.text
    entry = trace.events[0][0][3]
    for target, addresses in t.pointers.items():
        for addr in addresses:
            yield [
                "reference",
                "linked function pointer",
                entry,
                target,
                hex(addr),
                0,
                "",
                "static",
                "Stored in the linked image, dispatch unknown.",
            ]
    for pc, target in t.references.items():
        yield [
            "reference",
            "code address",
            t.owner[pc],
            target,
            hex(pc),
            0,
            "",
            "static",
            "Address formation alone does not establish a call.",
        ]
    for fn, why in getattr(t, "extra_roots", {}).items():
        yield [
            "reference",
            "alternate entry",
            entry,
            fn,
            hex(t.start[fn]),
            0,
            "",
            "static",
            why,
        ]
    for _, pc, name, value in board.control:
        if name == "sctlr_el" + str(board.level):
            yield [
                "cache",
                name,
                t.owner[pc],
                "hardware:processor",
                hex(pc),
                1,
                "",
                "recorded",
                cache(name, value),
            ]
    for (pc, target), n in sorted(trace.branches.items()):
        yield [
            "branch",
            "internal register branch",
            t.owner[pc],
            t.owner[target],
            hex(pc),
            n,
            "",
            "recorded",
            f"Observed target {target:#x} within the same function.",
        ]
    alts = Counter()
    for caller, site, kind, callee, target, count, *_ in calls:
        if (
            kind != "return"
            and target != "unknown"
            and int(target, 16) != t.start[callee]
        ):
            alts[callee, target] += count
    for (callee, target), n in alts.items():
        yield [
            "entry",
            "alternate entry address",
            callee,
            callee,
            target,
            n,
            "",
            "recorded" if n else "static",
            "Branch enters inside the symbol. Target preserved separately.",
        ]
    groups = defaultdict(Counter)
    for event in trace.events:
        k, _, delay = event[:3]
        if delay:
            groups[k] += Counter([delay])
    for (fn, site, _, to, _), values in groups.items():
        yield [
            "delay",
            board.wait_for(fn, site),
            fn,
            to,
            site,
            sum(values.values()),
            sum(v * n for v, n in values.items()),
            "recorded",
            ", ".join(f"{n} x {v} us" for v, n in sorted(values.items())),
        ]
    direct = defaultdict(Counter)
    for _, pc, ns in board.inline:
        direct[pc][ns] += 1
    for pc, delays in direct.items():
        fn = t.owner[pc]
        yield [
            "delay",
            board.wait_for(fn, hex(pc)),
            fn,
            "hardware:counter",
            hex(pc),
            sum(delays.values()),
            us(sum(v * n for v, n in delays.items())),
            "recorded",
            "Inline deadline. "
            + ", ".join(f"{n} x {v} ns" for v, n in sorted(delays.items())),
        ]
    io_groups = defaultdict(list)
    for _, pc, op, address, size, value in board.mmio:
        io_groups[pc, op, address, size].append(value)
    for (pc, op, address, size), values in io_groups.items():
        fn = t.owner[pc]
        how = "read" if op == "R" else "write"
        device = board.device(address)
        yield [
            "hardware",
            f"{device} {how}",
            fn,
            f"hardware:{address:#x}",
            hex(pc),
            len(values),
            "",
            "recorded",
            f"{size} bytes per access, first {values[0]:#x}, last {values[-1]:#x}.",
        ]
    assert len(board.mmio) == sum(trace.traffic.below[entry][4:6])


def raw_log(board, hashes):
    # Site, resolved PC, instruction ordinal and cumulative access counters.
    # These snapshots and the histogram replace hundreds of millions of PCs.
    obj = {
        "inputs": hashes,
        "first": board.first,
        "last": board.last,
        "hits": board.tape.histogram,
        "transfers": board.tape.records,
        "registers": board.control,
        "model": board.model,
        "ports": board.mmio,
        "requests": board.requests,
        "delays": board.delays,
        "inline_ns": board.inline,
        "pmic": board.chip,
        "handoff": board.handoff,
        "moves": board.moves,
    }
    return (
        json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str) + "\n"
    ).encode()


def check_order(data, trace):
    rows = list(csv.DictReader(io.StringIO(data.decode()), delimiter="\t"))
    for at, (r, event) in enumerate(zip(expand(rows), trace.events, strict=True), 1):
        k, d, wait, inclusive, outcome, own = event
        if (
            edge(r) != k
            or int(r["depth"]) != d
            or int(r["first"]) != at
            or r["wait_us"] != str(wait)
            or r["own"] != str(own)
            or r["inclusive"] != str(inclusive)
            or r["outcome"] != outcome
        ):
            raise ValueError(f"bad fold at {at}")


def generate(board, hashes, notes):
    trace = Calls(board, board.first, board.last)
    calls = list(links(trace))
    rows = functions(trace, calls, notes.describe)
    state = [*evidence(board, trace, calls), *notes.state(board, trace, calls)]
    raw = raw_log(board, hashes)
    folding = compact if board.text.stage == "bird-boot" else fold
    order = list(folding(trace.events))
    summary = notes.summary(board, trace, hashes, sha(raw), rows, calls, order)
    files = tables(trace, rows, calls, order, state, summary)
    check_order(files["order.tsv"], trace)
    return files, raw, board.tape.count


def publish(name, files, raw):
    out = MAPS / name
    WORK.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=WORK) as tmp:
        for leaf, data in files.items():
            (Path(tmp) / leaf).write_bytes(data)
        check(Map(tmp))
    out.mkdir(parents=True, exist_ok=True)
    for leaf, data in files.items():
        (out / leaf).write_bytes(data)
    tag = name.replace("/", "-")
    (WORK / (tag + ".json.gz")).write_bytes(
        gzip.compress(raw, compresslevel=3, mtime=0)
    )
    from page import page

    page(Map(name), WORK / (tag + ".html"))


def totals(board, trace, rows, calls, order):
    """Shared first-page navigation. Costs on adjacent levels overlap."""
    entry = trace.events[0][0][3]
    counts = Counter(r[3] for r in rows if r[3] != "boundary")
    r = trace.traffic.below[entry]
    yield f"- {entry} · {board.tape.count:,} instruction visits, {len(trace.events):,} transfers including returns, {len(order):,} lossless order rows."
    yield f"- {entry} · loads / stores for SRAM {r[0]:,} / {r[1]:,}, DRAM {r[2]:,} / {r[3]:,}, registers {r[4]:,} / {r[5]:,}. Card {r[6]:,} bytes. Fixed requests {us(r[7]):,} us."
    yield f"- {entry} · {counts['ran']} ran, {counts['can run']} possible but absent, {counts['not reachable']} without a linked path. Boundaries excluded."
    unresolved = sum(c[3] == "unknown" for c in calls)
    yield f"- {entry} · {unresolved} register branch sites without a recorded target. Static pointers are possibilities only."
    seen = set()
    for k, d, delay, inc, reason, own in trace.events:
        if k[2] == "return" or d > 3 or k[3] in seen:
            continue
        seen.add(k[3])
        yield f"{'  ' * (d - 1)}- {k[0]} → {k[3]} at {k[1]} · first invocation {inc:,} instructions including children."
    yield ""
    yield f"## {entry} · largest observed branches by work"
    yield ""
    for c in sorted(
        (r for r in calls if r[2] != "return" and r[5] and r[0] != board.first[0]),
        key=lambda r: -r[9],
    )[:8]:
        counts = trace.traffic.tree_at_site[tuple(c[:5])]
        yield f"- {c[0]} → {c[3]} at {c[1]} · {c[5]:,} calls, {c[9]:,} instructions, {counts[2] + counts[3]:,} DRAM accesses, {us(counts[-1]):,} us requested. Inclusive."


def provenance(entry, hashes, raw, command):
    yield ""
    yield f"## {entry} · verification"
    yield ""
    yield f"- {entry} · Rebuild with `{command}`. See [the map guide](/docs/LOADER_WEB.md) for inputs, units and assumptions."
    yield f"- {entry} · Two identical replays. Count-only pass without call or memory recording. Every fold expanded against the trace. A removed link must fail validation."
    yield f"- {entry} · SHA-256 of uncompressed raw JSON outside Git · `{raw}`."
    for name, digest in sorted(hashes.items()):
        yield f"- {entry} · {name} SHA-256 · `{digest}`."


def verify_and_publish(name, execute, notes):
    def collect():
        board, hashes = execute(True)
        return generate(board, hashes, notes)

    print(f"{name} · recording and repeating", flush=True)
    files, raw, total = collect()
    if collect() != (files, raw, total):
        raise ValueError(f"{name} nondeterministic trace or tables")
    board, _ = execute(False)
    if board.tape.count != total:
        raise ValueError(f"{name} independent count differs")
    print(
        f"PASS identical traces and independent count {total}, log {sha(raw)}",
        flush=True,
    )
    publish(name, files, raw)
