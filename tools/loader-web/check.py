#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate a published map from text alone, then prove link loss is detected."""

import sys
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256

from query import FORWARD, METRICS, SCENARIOS, Map, expand, published


def require(test, why):
    if not test:
        raise ValueError(why)


def edge(row):
    return tuple(row[k] for k in ("caller", "site", "type", "callee", "target"))


def check_traffic(m):
    """Verify both directions for each component, including shared callees."""
    for k in METRICS:
        local, incoming, children = Counter(), Counter(), Counter()
        parse = Decimal if k == "wait_us" else int
        for c in m.calls:
            own, tree = (parse(c[p + k]) for p in ("own_", "inclusive_"))
            require(0 <= own <= tree, f"{k} edge {edge(c)}")
            if c["type"] == "return" or not int(c["count"]):
                require(tree == 0, f"spurious {k} at {edge(c)}")
            local[c["callee"]] += own
            incoming[c["callee"]] += tree
            children[c["caller"]] += tree
        for x, r in m.nodes.items():
            own = parse(r[k if k == "wait_us" else "own_" + k])
            tree = parse(r["inclusive_" + k])
            require(own == local[x] and tree == incoming[x], f"{k} input {x}")
            if x != m.root:
                require(tree == own + children[x], f"{k} subtree {x}")
        require(children[m.root] == sum(local.values()), f"{k} stage sum")


def validate(m):
    require(len(m.rows) == len(m.nodes), "duplicate function id")
    links = {edge(r): r for r in m.calls}
    require(len(links) == len(m.calls), "duplicate call site and target")
    first, counts, called, inclusive, children, waits = (
        {},
        Counter(),
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    edge_cost, edge_wait = Counter(), Counter()
    outcomes = defaultdict(set)
    own, by_edge = Counter(), Counter()
    stack = []
    entries = {(s["writer"], s["site"]) for s in m.state if s["type"] == "entry"}

    def close():
        frame = stack.pop()
        require(
            int(frame["inclusive"]) == frame["subtree"],
            f"unbalanced subtree at {frame['first']}",
        )
        return frame

    for event in expand(m.order):
        k = edge(event)
        require(k in links, f"missing link {k}")
        first.setdefault(k, event["first"])
        counts[k] += 1
        edge_cost[k] += int(event["inclusive"])
        edge_wait[k] += Decimal(event["wait_us"])
        by_edge[k] += int(event["own"])
        if event["outcome"]:
            outcomes[k].add(event["outcome"])
        caller, _site, typ, callee, target = k
        require(caller in m.nodes and callee in m.nodes, f"unmapped {k}")
        require(
            caller == (stack[-1]["callee"] if stack else m.root),
            f"wrong caller {k}",
        )
        depth = int(event["depth"])
        if typ == "return":
            require(len(stack) == depth, f"return depth at {k}")
            while stack and stack[-1]["type"] in ("tail", "indirect-tail"):
                require(
                    close()["outcome"] == "returns via inherited link",
                    f"tail outcome {k}",
                )
            require(bool(stack), f"unmatched return {k}")
            call = close()
            require(
                call["type"] in ("call", "indirect")
                and call["outcome"] == "returns"
                and call["caller"] == callee
                and int(call["site"], 16) + 4 == int(target, 16),
                f"bad return {k}",
            )
        else:
            require(typ in FORWARD and depth == len(stack) + 1, f"call depth at {k}")
            require(
                target == m.nodes[callee]["address"] or (callee, target) in entries,
                f"wrong entry {k}",
            )
            if stack:
                stack[-1]["subtree"] += int(event["inclusive"])
            event["subtree"] = int(event["own"])
            stack.append(event)
            own[callee] += int(event["own"])
            called[callee] += 1
            inclusive[callee] += int(event["inclusive"])
            children[caller] += int(event["inclusive"])
            waits[caller] += Decimal(event["wait_us"])
    require(
        stack and stack[-1]["type"] in ("handoff", "eret", "watchdog", "wfi"),
        "missing handoff",
    )
    require(
        all(e["outcome"] == "handoff to " + stack[-1]["callee"] for e in stack),
        "unnamed non-return",
    )
    while stack:
        close()
    for k, link in links.items():
        require(int(link["own"]) == by_edge[k], f"own cost {k}")
        require(
            link["caller"] in m.nodes
            and (link["callee"] in m.nodes or link["callee"] == "unknown"),
            f"unknown node {k}",
        )
        require(
            int(link["count"]) == counts[k] and link["first"] == first.get(k, ""),
            f"count/position {k}",
        )
        require(
            int(link["inclusive"]) == edge_cost[k]
            and Decimal(link["wait_us"]) == edge_wait[k],
            f"edge cost {k}",
        )
        require(
            link["outcome"] == (", ".join(sorted(outcomes[k])) or "none"),
            f"edge outcome {k}",
        )
        require((link["evidence"] == "recorded") == bool(counts[k]), f"evidence {k}")
    # Inline waits have no callee. An explicit request and its inline
    # implementation must never be charged twice.
    for row in m.state:
        if (
            row["type"] == "delay"
            and row["evidence"] == "recorded"
            and row["reader"] == "hardware:counter"
        ):
            waits[row["writer"]] += Decimal(row["wait_us"])
    check_traffic(m)
    total = 0
    for x, r in m.nodes.items():
        if r["state"] == "boundary":
            continue
        require((r["state"] == "ran") == bool(called[x]), f"coverage {x}")
        require(
            int(r["called"]) == called[x] and int(r["inclusive"]) == inclusive[x],
            f"cost {x}",
        )
        require(
            int(r["own"]) == own[x] == inclusive[x] - children[x]
            and int(r["own"]) >= 0,
            f"own {x}",
        )
        require(Decimal(r["wait_us"]) == waits[x], f"delay {x}")
        total += int(r["own"])
    require(total == children[m.root], "stage sum")
    for row in m.state:
        require(row["writer"] in m.nodes, f"unknown writer {row['writer']}")
    require(
        sum(
            Decimal(r["wait_us"])
            for r in m.state
            if r["type"] == "delay" and r["evidence"] == "recorded"
        )
        == sum(waits.values()),
        "wait sum",
    )
    return total, sum(counts.values())


def check(m):
    total, events = validate(m)
    lost = next(
        (c for c in m.calls if c["type"] == "indirect" and int(c["count"])),
        next(c for c in m.calls if c["type"] == "call" and int(c["count"])),
    )
    m.calls.remove(lost)
    try:
        validate(m)
    except ValueError as e:
        require("missing link" in str(e), str(e))
        print(f"PASS deletion caught: {e}")
    else:
        raise ValueError("missing link went undetected")
    finally:
        m.calls.append(lost)
    for line in (m.folder / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        require(
            sha256((m.folder / name).read_bytes()).hexdigest() == digest,
            f"digest mismatch {name}",
        )
    print(f"PASS {total} instructions, {events} events, {len(m.calls)} links")


if __name__ == "__main__":
    for m in map(Map, sys.argv[1:]) if sys.argv[1:] else published(SCENARIOS):
        print(m.folder)
        check(m)
