#!/usr/bin/env python3
"""What a start waited for, from the log of a kernel built with boot_waits=1.

    bird-waits.py LOG System.map [--all]

Adds up the waits by the code that asked for them: first the start's own thread
(S: it slept until another thread answered), then fixed pauses of any thread
(m msleep, r usleep_range, u udelay). The times are the machine's own, so a log
from the emulator is good for the number of waits only, never for their length.
"""
import argparse
import bisect
import re
from collections import defaultdict

LINE = re.compile(r"bird_wait (\d+) ([Smru]) (\d+) (\d+) (\d+) (.+?)((?: [0-9a-f]+){7})\s*$")
# Every wait goes through these. The first other name says who waited.
PLUMBING = {"schedule", "schedule_timeout", "schedule_timeout_uninterruptible", "schedule_preempt_disabled", "schedule_hrtimeout_range",
            "wait_for_completion", "wait_for_completion_killable", "wait_for_completion_timeout", "__flush_work", "msleep",
            "usleep_range_state", "__const_udelay", "__udelay", "__ndelay", "__mutex_lock.constprop.0", "__mutex_lock_slowpath"}


def symbols(text):
    rows = sorted((int(at, 16), name) for at, kind, name in (line.split() for line in text.splitlines()) if kind in "tTwW")
    first = next(at for at, name in rows if name == "_text")
    rows = [(at - first, name) for at, name in rows if at >= first]
    return [at for at, _ in rows], [name for _, name in rows]


def waits(log, table):
    at, names = table
    for line in log.splitlines():
        if not (found := LINE.search(line)):
            continue
        chain = []
        for value in found[7].split():
            value = int(value, 16)
            if value > at[-1] + 0x10000:
                break
            chain.append(names[bisect.bisect_right(at, value) - 1])
        yield {"at": int(found[1]), "kind": found[2], "us": int(found[3]), "cpu": int(found[4]), "pid": int(found[5]),
               "thread": found[6], "chain": chain}


def grouped(rows):
    sums = defaultdict(lambda: [0, 0, []])
    for row in rows:
        who = [name for name in row["chain"] if name.split(".")[0] not in PLUMBING and name not in PLUMBING]
        entry = sums[row["kind"], " < ".join(who[:4]) or "?"]
        entry[0] += row["us"]
        entry[1] += 1
        entry[2].append(row["at"])
    return sorted(((us, n, min(at), max(at), kind, who) for (kind, who), (us, n, at) in sums.items()), reverse=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log")
    parser.add_argument("map")
    parser.add_argument("--all", action="store_true", help="also those under 20 us in all")
    args = parser.parse_args()
    log = open(args.log, errors="replace").read()
    rows = list(waits(log, symbols(open(args.map).read())))
    said = re.search(r"bird_waits (\d+)", log)
    if not rows or not said or int(said[1]) != len(rows):
        raise SystemExit(f"{len(rows)} of {said[1] if said else 'no'} waits are in this log")
    start = [row for row in rows if row["pid"] == 1]
    for title, some in (("The start's own thread", start), ("Fixed pauses of other threads", [r for r in rows if r["pid"] != 1])):
        print(f"{title}: {len(some)} waits, {sum(r['us'] for r in some) / 1000:.1f} ms")
        for us, n, first, last, kind, who in grouped(some):
            if args.all or us >= 20:
                print(f"{us:9} us {n:4} x  {kind}  {first / 1000:7.1f} to {last / 1000:7.1f} ms  {who}")


if __name__ == "__main__":
    main()
