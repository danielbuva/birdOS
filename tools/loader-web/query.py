#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read a checked-in map. No emulator, build, network or Python packages needed."""

import argparse
import csv
import json
from collections import Counter, defaultdict, deque
from pathlib import Path

MAPS = Path(__file__).resolve().parents[2] / "docs/loader-web"
FORWARD = {
    "entry",
    "call",
    "indirect",
    "tail",
    "indirect-tail",
    "jump",
    "reset",
    "handoff",
}


def read(folder, name):
    with (folder / (name + ".tsv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def expand(rows):
    """Repeat contiguous event blocks without changing the original positions."""
    i = 0
    number = 1
    while i < len(rows):
        span = int(rows[i]["span"])
        repeat = int(rows[i]["repeat"])
        if span < 1 or repeat < 1 or i + span > len(rows):
            raise ValueError("invalid order block")
        for rep in range(repeat):
            for offset, event in enumerate(rows[i : i + span]):
                if int(event["first"]) + rep * span != number:
                    raise ValueError(f"gap at event {number}")
                if offset and (event["repeat"], event["span"]) != ("1", "1"):
                    raise ValueError("nested order block")
                yield dict(event, first=str(number))
                number += 1
        i += span


def path(edges, start, end=None, avoid=None):
    q = deque([start] if start != avoid else [])
    parent = {x: None for x in q}
    while q:
        x = q.popleft()
        if x == end:
            result = []
            while x is not None:
                result.append(x)
                x = parent[x]
            return result[::-1]
        for y in edges.get(x, ()):
            if y not in parent and y != avoid:
                q.append(y)
                parent[y] = x
    return set(parent) if end is None else []


class Map:
    def __init__(self, loader):
        self.folder = MAPS / loader
        if not (self.folder / "functions.tsv").is_file():
            raise ValueError(f"unknown map {loader!r}")
        self.rows = read(self.folder, "functions")
        self.nodes = {r["id"]: r for r in self.rows}
        self.aliases = {
            a: r["id"]
            for r in self.rows
            for a in r.get("aliases", "").split(",")
            if a and a != "none"
        }
        self.calls = read(self.folder, "calls")
        self.state = read(self.folder, "state")
        self.order = read(self.folder, "order")
        self.graph = defaultdict(list)
        for c in sorted(self.calls, key=lambda c: int(c["first"] or 10**15)):
            if c["type"] in FORWARD and c["callee"] in self.nodes:
                self.graph[c["caller"]].append(c["callee"])

        self.possible = {x: list(ys) for x, ys in self.graph.items()}
        for s in self.state:
            if s["type"] == "reference":
                self.possible.setdefault(s["writer"], []).append(s["reader"])

    def check(self, x):
        x = self.aliases.get(x, x)
        if x not in self.nodes:
            raise ValueError(f"unknown id {x!r} in {self.folder.name}")
        return x

    def route(self, a, b):
        # Prefer a witnessed chain. A shortest path through a union of call
        # sites can splice together two unrelated invocations of a helper.
        stack = ["rom:entry"]
        for e in expand(self.order):
            if e["type"] not in FORWARD:
                continue
            stack[int(e["depth"]) :] = [e["callee"]]
            if e["callee"] == b and a in stack:
                return [
                    {"id": x, "evidence": "recorded"} for x in stack[stack.index(a) :]
                ]
        chain = path(self.graph, a, b) or path(self.possible, a, b)
        return [
            {
                "id": x,
                "evidence": "possible"
                if i == 0 or x in self.graph.get(chain[i - 1], [])
                else "address reference only",
            }
            for i, x in enumerate(chain)
        ]

    def without(self, x):
        """Observed domination, plus direct and state dependencies outside the cut."""
        under, outside = set(), set()
        stack = ["rom:entry"]
        saved = int(self.nodes["spl:header"]["inclusive"]) if x == "rom:entry" else 0
        for e in expand(self.order):
            if e["type"] not in FORWARD:
                continue
            depth = int(e["depth"])
            stack[depth:] = [e["callee"]]
            if x in stack:
                under.add(stack[-1])
                if stack.index(x) == depth:
                    saved += int(e["inclusive"])
            else:
                outside.add(stack[-1])
        gone = under - outside
        possible = path(self.possible, "rom:entry", avoid=x)
        yield {
            "root": x,
            "observed_instructions": saved,
            "exclusive": len(gone),
            "shared": len(under & outside),
            "model": "recorded subtree, no replacement",
        }
        for c in self.calls:
            if (
                c["type"] in FORWARD
                and c["callee"] in (gone | {x})
                and c["caller"] not in (gone | {x})
            ):
                yield {
                    "required_by": c["caller"],
                    "target": c["callee"],
                    "site": c["site"],
                    "evidence": c["evidence"],
                    "condition": c["condition"],
                }
        for s in self.state:
            if (
                s["type"] == "reference"
                and s["reader"] in (gone | {x})
                and s["writer"] not in gone
            ):
                yield {
                    "reference_from": s["writer"],
                    "site": s["site"],
                    "target": s["reader"],
                    "evidence": "static",
                }
            if (
                s["writer"] in (gone | {x})
                and s["reader"] not in gone
                and s["type"] in ("data", "hardware", "register")
            ):
                yield {
                    "state": s["item"],
                    "detail": s["detail"],
                    "writer": s["writer"],
                    "reader": s["reader"],
                    "evidence": s["evidence"],
                }
        for key in sorted(gone, key=lambda n: (-int(self.nodes[n]["own"]), n)):
            yield {"disappears": key, "other_possible_path": key in possible}
        for key in sorted(under & outside):
            yield {"still_used": key}
        for key in sorted(path(self.possible, "rom:entry") - possible - under):
            yield {"possible_only": key}

    def tree(self, x, depth):
        q = deque([(x, 0, "")])
        seen = set()
        while q:
            node, level, parent = q.popleft()
            yield {
                "depth": level,
                "id": node,
                "via": parent,
                "state": self.nodes[node]["state"],
                "expanded_before": node in seen,
            }
            if node not in seen and level < depth:
                seen.add(node)
                q.extend((y, level + 1, node) for y in dict.fromkeys(self.graph[node]))

    def run(self, cmd, args, depth):
        if cmd == "diff":
            return diff(Map(args[0]), Map(args[1]))
        if cmd == "waits":
            return [s for s in self.state if s["type"] in ("delay", "poll", "policy")]
        if cmd in ("repeated", "unread-state"):
            return [
                s
                for s in self.state
                if s["type"] == ("repeat" if cmd == "repeated" else "unread")
            ]
        ids = [self.check(x) for x in args]
        x = ids[0]
        if cmd == "path":
            return self.route(*ids)
        if cmd == "without":
            return list(self.without(x))
        if cmd == "tree":
            return list(self.tree(x, depth))
        if cmd in ("callers", "callees"):
            side = "callee" if cmd == "callers" else "caller"
            return sorted(
                [c for c in self.calls if c[side] == x and c["type"] in FORWARD],
                key=lambda c: int(c["first"] or 10**15),
            )
        fields = (
            ("id", "source", "address", "purpose")
            if cmd == "source"
            else (
                "id",
                "state",
                "called",
                "own",
                "inclusive",
                "wait_us",
                "verdict",
                "reason",
            )
        )
        return [{k: self.nodes[x][k] for k in fields}]


def diff(a, b):
    """Pair by semantic keys and occurrence, so moved sites do not become new calls."""

    def index(rows, fields):
        ctr = Counter()
        out = {}
        for r in rows:
            key = tuple(r[k] for k in fields)
            ctr[key] += 1
            out[key + (ctr[key],)] = r
        return out

    changes = []
    for table, fields in [
        ("rows", ("id",)),
        ("calls", ("caller", "callee", "type")),
        ("state", ("writer", "reader", "type", "item")),
        ("order", ("first",)),
    ]:
        left, right = [index(getattr(m, table), fields) for m in (a, b)]
        for k in sorted(left.keys() | right.keys()):
            old, new = left.get(k, {}), right.get(k, {})
            if old != new:
                changes.append(
                    {
                        "table": "functions" if table == "rows" else table,
                        "key": list(k),
                        "changes": {
                            f: [old.get(f), new.get(f)]
                            for f in sorted(old.keys() | new.keys())
                            if old.get(f) != new.get(f)
                        },
                    }
                )
    return changes


def main():
    sizes = {
        "callers": 1,
        "callees": 1,
        "path": 2,
        "tree": 1,
        "cost": 1,
        "without": 1,
        "waits": 0,
        "repeated": 0,
        "diff": 2,
        "source": 1,
    }
    sizes["unread-state"] = 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=sizes)
    p.add_argument("ids", nargs="*")
    p.add_argument("--loader", default="0a16e23f")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--depth", type=int, default=2)
    p.add_argument("--json", action="store_true")
    a = p.parse_intermixed_args()
    if len(a.ids) != sizes[a.command] or min(a.depth, a.limit) < 0:
        p.error(
            f"{a.command} expects {sizes[a.command]} arguments and nonnegative limits"
        )
    try:
        m = Map(a.ids[0] if a.command == "diff" else a.loader)
        rows = m.run(a.command, a.ids, a.depth)
    except (OSError, KeyError, ValueError) as e:
        p.error(str(e))
    shown = rows[: a.limit]
    omitted = len(rows) - len(shown)
    if a.json:
        print(json.dumps({"rows": shown, "omitted": omitted}, ensure_ascii=False))
    else:
        if not rows:
            print("No matches.")
        for row in shown:
            print("  ".join(f"{k}={v}" for k, v in row.items() if v != ""))
        if omitted:
            print(f"... {omitted} rows omitted")


if __name__ == "__main__":
    main()
