# SPDX-License-Identifier: GPL-2.0-or-later
"""Lossless text folding for long traces with recurring nonadjacent subtrees."""

from collections import defaultdict, deque


def fold(events):
    # Dictionary of identical rows. Costs and stack depth are part of equality.
    palette = {}
    codes = [palette.setdefault(tuple(row), len(palette)) for row in events]
    recent = defaultdict(lambda: deque(maxlen=12))
    i = 0
    while i < len(codes):
        best = 1
        start = None
        edge, depth, delay, tree, outcome, own = events[i]
        for j in reversed(recent[codes[i]]):
            if i + best >= len(codes) or codes[j + best] != codes[i + best]:
                continue
            n = 1
            while i + n < len(codes) and codes[i + n] == codes[j + n]:
                n += 1
            if n > best:
                best = n
                start = j
        if start is not None:
            # A copy may run into itself. Split full repetitions and a
            # partial final repetition to give every block an explicit count.
            span = min(best, i - start)
            repeat = best // span
            best = span * repeat
            yield [
                i + 1,
                depth,
                edge[0],
                edge[1],
                "replay",
                edge[3],
                start + 1,
                "",
                "",
                "",
                "",
                repeat,
                span,
            ]
        else:
            yield [i + 1, depth, *edge, delay, tree, own, outcome, 1, 1]
        for at in range(i, i + best):
            recent[codes[at]].append(at)
        i += best
