# SPDX-License-Identifier: GPL-2.0-or-later
"""Charge data accesses, card requests and fixed waits to dynamic stack frames."""

from collections import defaultdict
from decimal import Decimal

from query import METRICS


def zero():
    return [0] * len(METRICS)


def us(ns):
    """Integer nanoseconds internally. Retain fractional microseconds in the TSV."""
    return Decimal(ns) / 1000


def add(dest, values):
    for i, value in enumerate(values):
        dest[i] += value


class Traffic:
    """A memory operation belongs to exactly one live frame.

    Each snapshot is cumulative through the transferring instruction. Include
    inline delays there. Charge out-of-line requests to the calling frame at
    the transfer itself. Pop inherited links as for the instruction trace.
    """

    def __init__(self, trace, snapshots):
        self.local = defaultdict(zero)
        self.below = defaultdict(zero)
        self.by_site = defaultdict(zero)
        self.tree_at_site = defaultdict(zero)
        stack = []
        last = zero()

        def close():
            link, own, tree = stack.pop()
            add(tree, own)
            add(self.local[link[3]], own)
            add(self.below[link[3]], tree)
            add(self.by_site[link], own)
            add(self.tree_at_site[link], tree)
            if stack:
                add(stack[-1][2], tree)

        for event, totals in zip(trace.events, snapshots, strict=True):
            link, depth, delay = event[:3]
            assert len(totals) == len(last)
            delta = [v - prev for v, prev in zip(totals, last)]
            assert min(delta) >= 0
            delta[-1] += int(delay * 1000)
            if stack:
                assert stack[-1][0][3] == link[0]
                add(stack[-1][1], delta)
            else:
                assert not any(delta)
            if link[2] == "return":
                while stack[-1][0][2] in ("tail", "indirect-tail"):
                    close()
                close()
            else:
                assert len(stack) + 1 == depth
                stack.append((link, zero(), zero()))
            last = totals
        while stack:
            close()
        root = trace.events[0][0][3]
        assert self.below[root][:-1] == list(last[:-1])
        assert sum(v[-1] for v in self.local.values()) == self.below[root][-1]
        for fn, values in self.local.items():
            trace.wait[fn] = us(values[-1])

    def columns(self, key, site=False):
        own, inclusive = (
            (self.by_site, self.tree_at_site) if site else (self.local, self.below)
        )
        a, b = own[key], inclusive[key]
        return [*a[:-1], *b[:-1], *([us(a[-1])] if site else []), us(b[-1])]


def spl_snapshots(boot, trace):
    """Count all guest data operations, including both elements of LDP/STP."""
    ops = iter(boot.rec.memory)
    requests = iter(boot.requests)
    op = next(ops, None)
    card = next(requests, None)
    total = zero()
    for position in trace.positions:
        while op and op[0] <= position:
            _, kind, addr, size, _ = op
            if 0x20000 <= addr and addr + size <= 0x60000:
                region = 0
            elif 0x40000000 <= addr and addr + size <= 0x140000000:
                region = 2
            elif 0x01000000 <= addr and addr + size <= 0x0A000000:
                region = 4
            else:
                raise ValueError(f"unclassified data access {addr:#x}")
            total[region + (kind == "W")] += 1
            op = next(ops, None)
        while card and card[0] <= position:
            total[6] += card[3] * 512
            card = next(requests, None)
        yield tuple(total)
    assert op is card is None
    assert sum(total[:6]) == len(boot.rec.memory)
    assert total[6] == boot.words * 4 + (boot.dma.bytes if boot.dma else 0)
