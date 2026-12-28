#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Who waited for whom in a start, from /proc/bird-look of a kernel with look.patch.

    waits.py SYMBOLS LOOK [--to=NAME | --to=NAME@MS]   the chain that ends when NAME first runs (the menu), or when it runs at MS
    waits.py SYMBOLS LOOK --ready=MS                   every task that could have run and had to wait for a core for longer than MS
    waits.py SYMBOLS LOOK --task=NAME                  what one task did
    waits.py SYMBOLS LOOK --disk[=FROM,TO]             each request that a card or a loop device got: when, how long, where, who asked

SYMBOLS is the kernel's vmlinux or System.map. Times are ms from the first event on. In a chain each line is one piece of the start:
run (that task worked), ready (it could have, but its core was busy, and with whom), and an interrupt that woke it.
"""
from bisect import bisect_right
import re
import struct
import subprocess
import sys

MHZ = 24000
AHEAD = 19                # REQ_RAHEAD, a read that nobody waits for yet (include/linux/blk_types.h)
NM = __import__('shutil').which('aarch64-birdos-linux-gnu-nm') or 'nm'


def symbols(path):
    if path.endswith('.map'):
        rows = [x.split() for x in open(path)]
    else:
        rows = [x.split() for x in subprocess.run([NM, path], capture_output=True, text=True, check=True).stdout.splitlines()]
    rows = sorted((int(r[0], 16), r[2]) for r in rows if len(r) == 3 and r[1] in 'tTwW' and not r[2].startswith('$'))
    text = next(a for a, n in rows if n == '_text')
    return [a - text for a, n in rows], [n for a, n in rows]


class Look:
    def __init__(self, names, data):
        self.names = names
        clock, counter, looks, tasks, *count = struct.unpack_from('<8Q', data)
        at = 64
        self.comm = {n: data[at + n * 16:at + n * 16 + 16].split(b'\0')[0].decode(errors='replace') for n in range(tasks)}
        self.comm[0] = 'nobody'
        at += tasks * 16
        self.events = []
        for core in range(4):
            for n in range(count[core]):
                when, what, state, one, two, more, *from_ = struct.unpack_from('<IBBHHH5I', data, at + (core * looks + n) * 32)
                self.events.append((when, core, chr(what), state, one, two, more, from_))
        self.events.sort(key=lambda e: e[0])
        self.zero = self.events[0][0]
        self.offset = (clock / 1e6 - ((counter & 0xffffffff) - self.zero) / MHZ) if counter else 0
        self.on = {core: [] for core in range(4)}       # (begin, pid, prio)
        self.runs, self.wakes, self.calls, self.disk = {}, {}, [], []
        now, asked = [None] * 4, {}
        for when, core, what, state, one, two, more, from_ in self.events:
            t = (when - self.zero) / MHZ + self.offset
            if what == 's':
                if now[core] is None or now[core][1] != one:
                    now[core] = (now[core][0] if now[core] else self.offset, one)
                self.runs.setdefault(one, []).append([now[core][0], t, core, state, from_])
                now[core] = (t, two)
                self.on[core].append((t, two))
            elif what == 'q':                           # an idle core will wake it. This is who asked for that
                asked[one] = (t, two, state, core)
            elif what == 'w':
                self.wakes.setdefault(one, []).append((*asked.pop(one, (t, two, state, core)), more))
            elif what in 'brd':
                self.disk.append((t, what, more, from_[0], from_[1], from_[2], one))
            elif what in 'ie':
                self.calls.append((t, what, self.name(from_[0]), core))
        self.end = t

    def name(self, address):
        n = bisect_right(self.names[0], address) - 1
        return self.names[1][n] if n >= 0 else '?'

    def who(self, pid):
        return f'{self.comm.get(pid, "?")}:{pid}'

    def where(self, from_):
        skip = 'schedule', 'schedule_timeout', '__wait_for_common', 'wait_for_completion', 'preempt_schedule_irq', '__schedule'
        return '<'.join(n for n in map(self.name, filter(None, from_)) if n not in skip) or '-'

    def requests(self):
        """(begin, end, disk, sector, bytes, flags, [(asked, who, sector, bytes)]) in the order of their begin"""
        asked, open_, found = [], {}, []
        for t, what, disk, sector, size, flags, one in self.disk:
            if what == 'b':
                asked.append((t, self.who(one), disk, sector, size))
            elif what == 'r':
                inside = [a for a in asked if a[2] == disk and sector <= a[3] < sector + max(size // 512, 1)]
                asked = [a for a in asked if a not in inside]
                open_[disk, one] = [t, None, disk, sector, size, flags, [(a[0], a[1], a[3], a[4]) for a in inside]]
                found.append(open_[disk, one])
            elif (disk, one) in open_:      # the last piece counts
                open_[disk, one][1] = t
        return found

    def busy(self, core, a, b):
        """who had that core between a and b"""
        had, on = {}, self.on[core]
        i = max(bisect_right(on, (a, 1 << 20)) - 1, 0)
        while i < len(on) and on[i][0] < b:
            t0, t1 = max(on[i][0], a), min(on[i + 1][0] if i + 1 < len(on) else b, b)
            had[on[i][1]] = had.get(on[i][1], 0) + t1 - t0
            i += 1
        return ', '.join(f'{self.who(p)} {ms:.2f}' for p, ms in sorted(had.items(), key=lambda x: -x[1])[:3])

    def during(self, a, b, core):
        """the initcalls that ran then, the longest first"""
        begun, all_ = {}, []
        for t, what, name, _ in self.calls:
            if t > b:
                break
            if what == 'i':
                begun[name] = t
            elif name in begun:
                all_.append((begun.pop(name), t, name))
        all_ += [(t, b, name) for name, t in begun.items()]
        some = sorted(((min(t1, b) - max(t0, a), n) for t0, t1, n in all_ if t1 > a and t0 < b), reverse=True)
        return ' '.join(f'{n} {ms:.2f}' for ms, n in some[:4] if ms > .05)


def chain(look, pid, t):
    out = []
    while t > look.offset + .01 and len(out) < 3000:
        runs = look.runs.get(pid, [])
        i = bisect_right([r[0] for r in runs], t) - 1
        if i < 0:
            break
        begin, end, core, state, from_ = runs[i]
        out.append((begin, min(t, end), 'run', pid, core, look.during(begin, min(t, end), core) if pid == 1 else ''))
        if not i:
            woke = [w for w in look.wakes.get(pid, []) if w[0] <= begin][:1]
            before, how = woke[0][0] if woke else begin, 5
        else:
            before, how = runs[i - 1][1], runs[i - 1][3]
            # The wake can come while it is still on its way to sleep. One that came sooner belongs to the turn before.
            woke = [w for w in look.wakes.get(pid, []) if before - .02 <= w[0] <= begin]
            woke = [w for w in woke if w[0] >= before] or woke[-1:]
        if how == 0:                                    # somebody took its core
            out.append((before, begin, 'ready', pid, core, 'behind ' + look.busy(core, before, begin)))
            t = before
            continue
        if not woke:
            break
        at, by, kind, waker, _ = woke[0]
        what = look.where(runs[i - 1][4]) if i else 'its first turn'
        if begin - at > .005:
            out.append((at, begin, 'ready', pid, core, f'behind {look.busy(core, at, begin)}, it had waited in {what}'))
        if kind or not by:                              # an interrupt: what it interrupted has nothing to do with it
            out.append((before, at, 'soft' if kind == 1 else 'interrupt', pid, waker, f'{look.who(pid)} waited in {what}'))
            t = before
            if t <= look.offset:
                break
            continue
        out.append((at, at, 'wakes', by, waker, f'{look.who(pid)}, which waited {at - before:.2f} in {what}'))
        pid, t = by, at
    return out[::-1]


def main():
    path, data, *words = sys.argv[1:]
    look = Look(symbols(path), open(data, 'rb').read())
    word = dict((w[2:] + '=').split('=')[:2] for w in words)
    if 'ready' in word:
        rows = []
        for pid, wakes in look.wakes.items():
            begins = [r[0] for r in look.runs.get(pid, [])]
            for at, by, kind, waker, target in wakes:
                i = bisect_right(begins, at)
                if i < len(begins) and begins[i] - at > float(word['ready']) and not (i and look.runs[pid][i - 1][1] > at):
                    core = look.runs[pid][i][2]
                    rows.append((at, begins[i] - at, look.who(pid), core, look.who(by), look.busy(core, at, begins[i])))
        for at, ms, who, core, by, busy in sorted(rows):
            print(f'{at:8.2f} {ms:6.2f} {who} core {core}, woken by {by}, behind {busy}')
        return
    if 'disk' in word:
        first, last = map(float, (word['disk'] or f'0,{look.end}').split(','))
        for a, b, disk, sector, size, flags, asked in look.requests():
            if first <= a <= last:
                name = f'loop{disk & 255}' if disk >> 8 == 7 else f'card{disk & 255 or ""}'
                by = ', '.join(f'{who} {(a - t):.2f} before' for t, who, *_ in asked[:3]) + (f' and {len(asked) - 3} more' if len(asked) > 3 else '')
                kind = 'read' if not flags & 255 else 'write' if flags & 255 == 1 else f'op {flags & 255}'
                print(f'{a:8.2f} {b - a if b else float("nan"):6.2f} {name} {kind}{" ahead" if flags & 1 << AHEAD else ""} {size // 1024:5} KB at {sector}  {by}')
        return
    if 'task' in word:
        for pid in look.runs:
            if look.comm.get(pid) == word['task'] or str(pid) == word['task']:
                for a, b, core, state, from_ in look.runs[pid]:
                    print(f'{a:8.2f} {b - a:6.2f} {look.who(pid)} core {core}, then {"waits in " + look.where(from_) if state else "gives way"}')
        return
    name, _, ms = word.get('to', 'bird-launcher').partition('@')
    pid = next(p for p in sorted(look.runs) if look.comm.get(p) == name or str(p) == name)
    for a, b, kind, who, core, what in chain(look, pid, float(ms) if ms else look.runs[pid][0][0] + .001):
        if b - a >= .02 or kind == 'wakes':
            print(f'{a:8.2f} {b - a:6.2f} {kind:9} {look.who(who)} core {core}  {what}')


if __name__ == '__main__':
    main()
