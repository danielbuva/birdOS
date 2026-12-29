#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Playtime's in-memory accounting against a separate one-second calendar count."""
from collections import defaultdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[3]
CC = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang")
if not sys.platform.startswith("linux") or not CC or not shutil.which(CC):
    print("SKIP: Playtime accounting needs Linux and a C compiler")
    sys.exit(77)

A = "/storage/roms/GBA/Synthetic A.gba"
B = "/storage/roms/SNES/Synthetic B.sfc"


def epoch(y, m, d, h=0, minute=0):
    return int(datetime(y, m, d, h, minute, tzinfo=timezone.utc).timestamp())


def marks(anchor, *items):
    return [(kind, up, anchor + up, rest[0] if rest else "") for kind, up, *rest in items]


# Each case independently specifies awake screen intervals, game start times
# and awake intervals; all intervals are half-open, and all marks are complete.
midnight = epoch(2026, 12, 22, 23, 58)
spring = epoch(2026, 3, 28, 23)
autumn = epoch(2026, 10, 24, 22)
corrected = epoch(2026, 12, 22, 23, 57)
same = epoch(2026, 12, 22, 23, 30)
CASES = [
    ("UTC midnight and sleep", "UTC", midnight,
     marks(midnight, ("g", 60, A), ("s", 120), ("w", 180), ("e", 300, "0"), ("q", 360)),
     [(0, 120), (180, 360)], [(A, 60, [(60, 120), (180, 300)])]),
    ("Berlin 23-hour spring day", "Europe/Berlin", spring,
     marks(spring, ("g", 0, A), ("e", 86400, "0")), [(0, 86400)], [(A, 0, [(0, 86400)])]),
    ("Berlin 25-hour autumn day", "Europe/Berlin", autumn,
     marks(autumn, ("g", 0, A), ("e", 93600, "0")), [(0, 93600)], [(A, 0, [(0, 93600)])]),
    ("Berlin autumn with sleep across repeated hour", "Europe/Berlin", autumn,
     marks(autumn, ("g", 0, A), ("s", 9000), ("w", 12600), ("e", 93600, "0")),
     [(0, 9000), (12600, 93600)], [(A, 0, [(0, 9000), (12600, 93600)])]),
    ("wall set forward", "UTC", corrected,
     [("g", 60, corrected - 3600 + 60, A), ("e", 360, corrected + 360, "0"), ("q", 420, corrected + 420, "")],
     [(0, 420)], [(A, 60, [(60, 360)])]),
    ("wall set backward", "UTC", corrected,
     [("g", 60, corrected + 3600 + 60, A), ("e", 360, corrected + 360, "0"), ("q", 420, corrected + 420, "")],
     [(0, 420)], [(A, 60, [(60, 360)])]),
    ("next start closes the prior game", "UTC", same,
     marks(same, ("g", 0, A), ("g", 120, B), ("e", 300, "0")),
     [(0, 300)], [(A, 0, [(0, 120)]), (B, 120, [(120, 300)])]),
]
for zone in ("UTC", "Europe/Berlin", "America/Los_Angeles"):
    CASES.append((f"same two sessions in {zone}", zone, same,
                  marks(same, ("g", 0, A), ("e", 3600, "0"), ("g", 3600, A), ("e", 7200, "0")),
                  [(0, 7200)], [(A, 0, [(0, 3600)]), (A, 3600, [(3600, 7200)])]))

try:
    zones = {case[1]: ZoneInfo(case[1]) for case in CASES}
except ZoneInfoNotFoundError:
    print("SKIP: the local time zone database is missing")
    sys.exit(77)


def reference(zone, anchor, screen, games):
    # Independent per-second enumeration, not production's next-midnight
    # calculation. The corrected offset is explicitly specified by the case.
    dates = {}
    days = defaultdict(lambda: [0, 0])
    titles = {}
    title_days = defaultdict(int)

    def date(second):
        if second not in dates:
            t = datetime.fromtimestamp(anchor + second, timezone.utc).astimezone(zones[zone])
            dates[second] = t.year * 10000 + t.month * 100 + t.day
        return dates[second]

    for start, end in screen:
        for second in range(start, end):
            days[date(second)][0] += 1
    for title, start, intervals in games:
        item = titles.setdefault(title, [0, 0, anchor + start, anchor + start])
        item[1] += 1
        item[2] = min(item[2], anchor + start)
        item[3] = max(item[3], anchor + start)
        for begin, end in intervals:
            for second in range(begin, end):
                item[0] += 1
                day = date(second)
                days[day][1] += 1
                title_days[day, title] += 1
    return dict(days), titles, dict(title_days)


SOURCE = r'''
#define main playtime_cli
#include "playtime.c"
#undef main
#include <assert.h>
/* Nothing calls the CLI, journal reader, collection or writer. These are
 * complete event arrays for the actual in-memory accounting functions. */
'''
for n, (_, _, _, events, _, _) in enumerate(CASES):
    SOURCE += f"static struct event case_{n}[] = {{\n"
    for kind, up, when, rest in events:
        SOURCE += f"    {{ '{kind}', \"12345678\", {up}, {when}LL, {json.dumps(rest)} }},\n"
    SOURCE += "};\n"
SOURCE += r'''
int main(int argc, char **argv)
{
    assert(argc == 2);
    switch (atoi(argv[1])) {
'''
for n in range(len(CASES)):
    SOURCE += f"    case {n}: events.at = case_{n}; events.n = sizeof(case_{n}) / sizeof(case_{n}[0]); break;\n"
SOURCE += r'''
    default: return 1;
    }
    add_boot("12345678", false);
    for (size_t i = 0; i < totals.days.n; i++) {
        const struct day *d = &totals.days.at[i];
        printf("D\t%d\t%ld\t%ld\n", d->date, d->screen, d->play);
    }
    for (size_t i = 0; i < totals.titles.n; i++) {
        const struct title *t = &totals.titles.at[i];
        printf("G\t%s\t%ld\t%ld\t%lld\t%lld\n", t->path, t->total, t->sessions, t->first, t->last);
    }
    for (size_t i = 0; i < totals.title_days.n; i++) {
        const struct title_day *d = &totals.title_days.at[i];
        printf("P\t%d\t%s\t%ld\n", d->date, d->path, d->seconds);
    }
    forget_all();
    free(totals.days.at); free(totals.titles.at); free(totals.title_days.at); free(totals.folded.at);
    return 0;
}
'''


def actual(program, n, zone):
    output = subprocess.run([program, str(n)], env={**os.environ, "TZ": zone}, check=True,
                            capture_output=True, text=True, timeout=15).stdout
    days, games, title_days = {}, {}, {}
    for row in output.splitlines():
        kind, *cells = row.split("\t")
        if kind == "D":
            key = int(cells[0])
            assert key not in days
            days[key] = list(map(int, cells[1:]))
        elif kind == "G":
            assert cells[0] not in games
            games[cells[0]] = list(map(int, cells[1:]))
        elif kind == "P":
            key = int(cells[0]), cells[1]
            assert key not in title_days
            title_days[key] = int(cells[2])
        else:
            raise AssertionError(row)
    return days, games, title_days


with tempfile.TemporaryDirectory(prefix="bird-playtime-memory-") as name:
    folder = Path(name)
    source = folder / "count.c"
    source.write_text(SOURCE)
    program = folder / "count"
    san = ["-fsanitize=undefined", "-fno-sanitize-recover=undefined"]
    probe = folder / "probe"
    built = subprocess.run([CC, *san, "-x", "c", "-", "-o", probe],
                           input=b"int main(void) { return 0; }\n",
                           capture_output=True, timeout=60)
    if built.returncode or subprocess.run([probe], capture_output=True, timeout=30).returncode:
        print("NOTE: UBSan unavailable; running the ordinary accounting checks")
        san = []
    subprocess.run([CC, "-std=c11", "-O1", "-Wall", "-Wextra", "-Werror", *san, f"-I{ROOT / 'apps/playtime'}",
                    source, "-o", program], check=True, timeout=60)
    for n, (label, zone, anchor, _, screen, games) in enumerate(CASES):
        expected = reference(zone, anchor, screen, games)
        got = actual(program, n, zone)
        assert got == expected, (label, got, expected)
        titles = {Path(title).stem: fields[:2] for title, fields in got[1].items()}
        print(f"ok - {label}: {sorted(got[0].items())}, games {titles}")
    print(f"{len(CASES)} in-memory accounting cases matched an independent reference")
