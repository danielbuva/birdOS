#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read a checked-in map. No emulator, build, network or Python packages needed."""

import argparse
import csv
import json
from collections import Counter, defaultdict, deque
from decimal import Decimal
from pathlib import Path

# Fixed order in both the native recorder and the tables.
METRICS = (
    "sram_loads",
    "sram_stores",
    "dram_loads",
    "dram_stores",
    "reg_loads",
    "reg_stores",
    "card_bytes",
    "wait_us",
)
COLUMNS = [scope + "_" + k for scope in ("own", "inclusive") for k in METRICS[:-1]]
MAPS = Path(__file__).resolve().parents[2] / "docs/loader-web"
DEFAULT = "3b970cbb"
NAMES = {
    "spl": DEFAULT,
    **{k: DEFAULT + "/" + k for k in ("bl31", "restart", "power-off")},
}
BOOT = ("spl", "bl31")
SCENARIOS = (*BOOT, "restart", "power-off")


def published(names):
    return [
        Map(name) for name in names if (MAPS / NAMES[name] / "functions.tsv").is_file()
    ]


FORWARD = {
    "entry",
    "call",
    "indirect",
    "tail",
    "indirect-tail",
    "jump",
    "reset",
    "handoff",
    "smc",
    "eret",
    "watchdog",
    "wfi",
}


def read(folder, name):
    with (folder / (name + ".tsv")).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def expand(rows):
    """Repeat contiguous event blocks without changing the original positions."""
    i = 0
    history = []
    while i < len(rows):
        first = rows[i]
        span, repeat = int(first["span"]), int(first["repeat"])
        if span < 1 or repeat < 1 or int(first["first"]) != len(history) + 1:
            raise ValueError("invalid order block or gap")
        if first["type"] == "replay":
            start = int(first["target"]) - 1
            if start < 0 or start + span > len(history):
                raise ValueError("invalid replay source")
            block = history[start : start + span]
            if any(
                first[k] != block[0][k] for k in ("caller", "site", "depth", "callee")
            ):
                raise ValueError("replay does not match named start")
            i += 1
        else:
            block = rows[i : i + span]
            if len(block) != span:
                raise ValueError("truncated order block")
            for offset, event in enumerate(block):
                if int(event["first"]) != len(history) + offset + 1:
                    raise ValueError("gap inside order block")
                if offset and (event["repeat"], event["span"]) != ("1", "1"):
                    raise ValueError("nested order block")
            i += span
        for _ in range(repeat):
            for event in block:
                history.append(event)
                yield dict(event, first=str(len(history)))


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
        self.folder = MAPS / NAMES.get(loader, loader)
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
        self.root = self.order[0]["caller"]
        self.entry = self.order[0]["callee"]
        self.graph = defaultdict(list)
        for c in sorted(self.calls, key=lambda c: int(c["first"] or 10**15)):
            if c["type"] in FORWARD and c["callee"] in self.nodes:
                self.graph[c["caller"]].append(c["callee"])

        self.possible = {x: list(ys) for x, ys in self.graph.items()}
        for s in self.state:
            if s["type"] == "reference":
                self.possible.setdefault(s["writer"], []).append(s["reader"])

    def check(self, x):
        matches = self.matches(x)
        if len(matches) > 1:
            raise ValueError(f"ambiguous id {x!r}: " + ", ".join(matches))
        if not matches:
            raise ValueError(f"unknown id {x!r} in {self.folder.name}")
        return matches[0]

    def matches(self, x):
        if x in self.nodes or x in self.aliases:
            return [self.aliases.get(x, x)]
        # Include aliases and file-qualified duplicates, never substring matches.
        return sorted(
            {
                self.aliases.get(k, k)
                for k in (*self.nodes, *self.aliases)
                if x in (k.split("@", 1)[0], k.split(":", 1)[-1].split("@", 1)[0])
            }
        )

    def route(self, a, b):
        # Prefer a witnessed chain. A shortest path through a union of call
        # sites can splice together two unrelated invocations of a helper.
        if a == b:
            return [
                {
                    "id": a,
                    "evidence": "recorded"
                    if a == self.root or self.nodes[a]["state"] == "ran"
                    else "possible",
                }
            ]
        if a == self.root and self.nodes[b]["state"] == "ran":
            if not hasattr(self, "paths"):
                self.paths = {}
                stack = [self.root]
                todo = {name for name, r in self.nodes.items() if r["state"] == "ran"}
                for e in expand(self.order):
                    if e["type"] not in FORWARD:
                        continue
                    stack[int(e["depth"]) :] = [e["callee"]]
                    if e["callee"] in todo:
                        self.paths[e["callee"]] = stack[:]
                        todo.remove(e["callee"])
                        if not todo:
                            break
            if b in self.paths:
                return [{"id": x, "evidence": "recorded"} for x in self.paths[b]]
        stack = [self.root]
        events = (
            ()
            if self.nodes[b]["state"] in ("can run", "not reachable")
            else expand(self.order)
        )
        for e in events:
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
        stack = [self.root]
        saved = int(self.nodes[self.entry]["inclusive"]) if x == self.root else 0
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
        possible = path(self.possible, self.root, avoid=x)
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
        for key in sorted(path(self.possible, self.root) - possible - under):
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
        if cmd == "slow":
            return slow(self.rows)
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
                "inclusive_wait_us",
                *COLUMNS,
                "verdict",
                "reason",
            )
        )
        return [{k: self.nodes[x][k] for k in fields}]


def resolve(maps, x):
    matches = sorted({key for m in maps for key in m.matches(x)})
    if not matches:
        raise ValueError(f"unknown id {x!r} in boot maps")
    if len(matches) > 1:
        raise ValueError(f"ambiguous id {x!r}: " + ", ".join(matches))
    key = matches[0]
    owner = next(
        (m for m in maps if key in m.nodes and m.nodes[key]["state"] != "boundary"),
        next(m for m in maps if key in m.nodes),
    )
    return key, owner


def query(maps, cmd, args, depth):
    """Resolve across cold stages. Runtime requests are distinct executions."""
    if cmd == "slow":
        return slow([r for m in maps for r in m.rows])
    if not args:
        return [r for m in maps for r in m.run(cmd, [], depth)]
    pairs = [resolve(maps, x) for x in args]
    x, m = pairs[0]
    if cmd == "path":
        y, dest = pairs[1]
        if dest is m or y in m.nodes:
            return m.route(x, y)
        if maps.index(m) > maps.index(dest):
            return []
        result = []
        for i in range(maps.index(m), maps.index(dest) + 1):
            current = maps[i]
            target = y if current is dest else maps[i + 1].root
            part = current.route(x, target)
            if not part:
                return []
            if result and part[0]["id"] == result[-1]["id"]:
                part = part[1:]
            result.extend(part)
            x = target
        return result
    return m.run(cmd, [x], depth)


def review(r):
    """Editorial ordering of likely bottlenecks. No conversion between units."""
    x = r["id"]
    wait = Decimal(r["wait_us"])
    dram = int(r["own_dram_loads"]) + int(r["own_dram_stores"])
    regs = int(r["own_reg_loads"]) + int(r["own_reg_stores"])
    card = int(r["own_card_bytes"])
    # The first rows name particular work visible in these linked builds.
    # Use relative order inside each class only. Unknown costs are kept.
    if card:
        return 0, -card, "card transfer"
    if x == "spl:mctl_core_init":
        return 1, -wait, "live training (dani decides)"
    if x == "spl:sunxi_mmc_send_cmd_legacy":
        return 2, -regs, "card commands and polls"
    if x == "spl:ns16550_putc":
        return 3, -regs, "serial transmit"
    if wait >= 1000:
        return 4, -wait, "fixed wait"
    if x in (
        "bl31:fdt32_ld@fdt.c",
        "bl31:fdt_offset_ptr",
        "bl31:memmove",
        "bl31:fdt_next_tag",
    ):
        return 5, -dram, "cached control tree work"
    if x == "spl:memcpy":
        return 4.5, -dram, "uncached copy"
    if wait:
        return 6, -wait, "fixed wait"
    if regs:
        return 7, -regs, "register traffic"
    if dram:
        return 8, -dram, "DRAM traffic"
    return 9, -int(r["own"]), "other work"


def slow(rows):
    ran = (r for r in rows if r["state"] == "ran")
    ordered = sorted(ran, key=lambda r: (*review(r)[:2], r["id"]))
    return [
        {
            "rank": i,
            "id": r["id"],
            "wait_us": r["wait_us"],
            "dram": int(r["own_dram_loads"]) + int(r["own_dram_stores"]),
            "registers": int(r["own_reg_loads"]) + int(r["own_reg_stores"]),
            "card_bytes": int(r["own_card_bytes"]),
            "instructions": int(r["own"]),
            "reason": review(r)[2],
        }
        for i, r in enumerate(ordered, 1)
    ]


def changes(a, b):
    """Show the useful totals before shifted addresses and event ordinals."""
    if a.entry == b.entry and a.rows != b.rows:
        for name, field in (
            ("instructions", "inclusive"),
            ("events", None),
            *((k, "inclusive_" + k) for k in METRICS),
        ):

            def value(m, field=field):
                return (
                    Decimal(m.nodes[m.entry][field])
                    if field
                    else sum(int(r["count"]) for r in m.calls)
                )

            x, y = value(a), value(b)
            yield {
                "metric": name,
                "before": str(x),
                "after": str(y),
                "delta": str(y - x),
            }
        for key in ("ran", "can run", "not reachable"):
            old, new = [{r["id"] for r in m.rows if r["state"] == key} for m in (a, b)]
            if old != new:
                yield {
                    "state": key,
                    "added": sorted(new - old),
                    "removed": sorted(old - new),
                }
    yield from diff(a, b)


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
        "slow": 0,
        "repeated": 0,
        "diff": 2,
        "source": 1,
    }
    sizes["unread-state"] = 0
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=sizes)
    p.add_argument("ids", nargs="*")
    p.add_argument(
        "--loader", help="digest, digest/scenario, or " + ", ".join(SCENARIOS)
    )
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--depth", type=int, default=2)
    p.add_argument("--json", action="store_true")
    a = p.parse_intermixed_args()
    if len(a.ids) != sizes[a.command] or min(a.depth, a.limit) < 0:
        p.error(
            f"{a.command} expects {sizes[a.command]} arguments and nonnegative limits"
        )
    try:
        if a.command == "diff":
            rows = list(changes(Map(a.ids[0]), Map(a.ids[1])))
        elif a.loader:
            rows = Map(a.loader).run(a.command, a.ids, a.depth)
        else:
            rows = query(published(BOOT), a.command, a.ids, a.depth)
    except (OSError, KeyError, ValueError) as e:
        p.error(str(e))
    shown = rows[: a.limit]
    omitted = len(rows) - len(shown)
    if a.json:
        print(json.dumps({"rows": shown, "omitted": omitted}, ensure_ascii=False))
    else:
        if not rows:
            print("No matches.")
        if a.command == "slow" and shown:
            print("Likely time drivers · review order · own counts · no elapsed time")
            fields = list(shown[0])
            widths = [max(len(k), *(len(str(r[k])) for r in shown)) for k in fields]
            for r in [dict(zip(fields, fields)), *shown]:
                print(
                    "  ".join(
                        str(r[k]).ljust(w)
                        if k in ("id", "reason")
                        else str(r[k]).rjust(w)
                        for k, w in zip(fields, widths)
                    ).rstrip()
                )
        else:
            for row in shown:
                hide = COLUMNS if a.command in ("callers", "callees") else ()
                print(
                    "  ".join(
                        f"{k}={v}" for k, v in row.items() if v != "" and k not in hide
                    )
                )
        if omitted:
            print(f"... {omitted} rows omitted")


if __name__ == "__main__":
    main()
