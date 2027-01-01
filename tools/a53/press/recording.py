# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the two logs written together by the RetroArch trial observer."""

COLUMNS = "planned wake handed gpu due flip delay sound"


def checked(condition, message):
    if not condition:
        raise ValueError(message)


def read_trace(path):
    lines = path.read_text().splitlines()
    checked(2 <= len(lines) <= 65537 and lines[-1] == f"end {len(lines)-1}", "incomplete trace")
    for line in lines[:-1]:
        k, t, a = line.split()
        checked(len(k) == 1 and k in "SQVDBIURCGZ" and int(t) > 0 and int(a) >= 0,
                f"invalid event or display error {k}")
        yield k, int(t), int(a)


def display(events):
    flips, pulls = [], []
    pending = None
    for k, t, a in events:
        if k == "Q":
            checked(pending is None, "two swaps pending")
            pending = t, a
        elif k == "V":
            checked(pending and pending[0] <= t and (not flips or (flips[-1][1] < t and flips[-1][2] < a)),
                    "missing or out of order flip")
            flips.append((pending[0], t, a, pending[1]))
            pending = None
        elif k == "B":
            pulls.append(a)
    checked(len(flips) >= 2 and pending is None and pulls, "missing flips or sound pulls")
    return flips, pulls


def costs(path):
    """One row per measured flip. A time before handoff can mean the GPU was already done."""
    rows = path.read_text().splitlines()
    if len(rows) < 3 or rows[0] != COLUMNS or rows[-1] != f"end {len(rows) - 2}" or len(rows) - 2 > 32768:
        raise ValueError("missing or incomplete costs")
    previous = 0
    for row in rows[1:-1]:
        planned, wake, handed, gpu, due, flip, delay, sound = map(int, row.split())
        if not (0 < planned <= wake <= handed <= flip and 0 < gpu <= flip + 500000 and
                0 < due and previous < flip and sound >= 0):
            raise ValueError("inconsistent clocks or unavailable GPU time")
        previous = flip
        yield planned, wake, handed, gpu, due, flip, delay, sound


def first_gap(flips, rows):
    """The first five flips can include setup before the frame clock starts."""
    timed = {row[5] for row in rows}
    checked(timed <= {v for _, v, _, _ in flips}, "unmatched cost")
    return next((i for i, (_, v, _, _) in enumerate(flips, 1) if i > 5 and v not in timed), None)


def covered_costs(path):
    """A valid end marker cannot show where the driver stopped measuring."""
    trace = path.with_name("trace")
    checked(trace.is_file(), f"{path}: screening needs the matching trace")
    flips, _ = display(read_trace(trace))
    rows = list(costs(path))
    missing = first_gap(flips, rows)
    checked(missing is None, f"{path}: missing timing at flip {missing}")
    return rows
