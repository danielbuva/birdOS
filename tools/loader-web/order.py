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


def compact(events, window=864):
    """Match a run of the same transfers and specify only changed costs.

    Only instruction counts can vary. Never substitute a different return
    outcome, depth, delay, site, caller, resolved target or operation.
    """
    palette = {}
    codes = [
        palette.setdefault((k, d, wait, o), len(palette))
        for k, d, wait, _, o, _ in events
    ]
    recent = defaultdict(lambda: deque(maxlen=256))
    i = 0
    while i < len(codes):
        edge, depth, delay, tree, outcome, own = events[i]
        best = 1
        previous = None
        for j in reversed(recent[codes[i]]):
            # Use a completed earlier phrase. At most window events per
            # override row, so plain text fields stay individually legible.
            stop = min(i - j, len(codes) - i, window)
            if stop <= best or codes[i + best] != codes[j + best]:
                continue
            n = 1
            while n < stop and codes[i + n] == codes[j + n]:
                n += 1
            if n > best:
                previous, best = j, n
        if previous is None:
            yield [i + 1, depth, *edge, delay, tree, own, outcome, 1, 1]
            used = 1
        else:

            def adjustments(column, previous=previous, i=i, best=best):
                return " ".join(
                    f"{n}={events[i + n][column]}"
                    for n in range(best)
                    if events[i + n][column] != events[previous + n][column]
                )

            trees, local = adjustments(3), adjustments(5)
            repeat = 1
            while (
                i + (repeat + 1) * best <= len(codes)
                and events[i : i + best]
                == events[i + repeat * best : i + (repeat + 1) * best]
            ):
                repeat += 1
            kind = "vary" if trees or local else "replay"
            yield [
                i + 1,
                depth,
                edge[0],
                edge[1],
                kind,
                edge[3],
                previous + 1,
                "",
                trees,
                local,
                "",
                repeat,
                best,
            ]
            used = repeat * best
        for at in range(i, i + used):
            recent[codes[at]].append(at)
        i += used
