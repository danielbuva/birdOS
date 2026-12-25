#!/usr/bin/env python3
"""Prove kept code equal to the quick translations it stands in for.

    prove.py OUT.kept OUT.json [--piece N] [--quiet]

The quick translation of a block is the specification. For every block of a piece, the kept
code that replaces it is run next to the block's own code on a machine state made of unknowns,
and a solver has to show that both do the same:

  the same reads and writes of the game's memory, in the same order, with the same values,
  the same context (the console's registers in memory) wherever control can leave the piece,
  the same decision where to go next, and the same count of cycles.

Between two blocks of a piece the console's registers may live in ARM registers ("homes").
There the claim is: every home holds what the quick code would have in memory, and the rest
of the context is equal. Floating point instructions are not computed at all: the same
instruction on the same inputs is the same unknown value, so a proof never rests on what an
FPU result is.

What is trusted: this file, a64.py (what each instruction does, checked by selftest.py against
instructions really run), the solver, and the core's installer (kept.h). The tool that made the
piece (region.py) is not trusted: OUT.json only says where the parts are, and every such hint
is either checked against the kept file or has to survive the proof itself.
"""
import argparse
import collections
import json
import struct
import sys
import time

import z3

import a64
from a64 import BV, zx, lo
from sym import Env, State, Unsupported

CTX_SIZE = 0x1c0
PC = 0x108
DISPATCH = 12
STATIC, COND, DYNAMIC = 'static', 'cond', 'dynamic'
END_KIND = {0: STATIC, 2: STATIC, 16: COND, 17: COND, 8: DYNAMIC, 10: DYNAMIC, 12: DYNAMIC}
HOME_RANGES = ((0x00, 0x108), (0x10c, 0x110), (0x114, 0x118))


class Refused(Exception):
    pass


def fnv(data, h=0xcbf29ce484222325):
    for b in data:
        h = ((h ^ b) * 0x100000001b3) & 0xffffffffffffffff
    return h


def read_kept(path):
    d = open(path, 'rb').read()
    if d[:8] != b'BIRDKEPT':
        raise Refused('not a kept file')
    version, count = struct.unpack_from('<II', d, 8)
    if version != 2:
        raise Refused('version')
    o = 16
    pieces = []
    for _ in range(count):
        start = o
        n, = struct.unpack_from('<I', d, o)
        o += 4
        members = []
        for _ in range(n):
            vaddr, glen, ghash, blen, bhash, entry = struct.unpack_from('<IIQIQI', d, o)
            o += 32
            members.append(dict(vaddr=vaddr, guest_len=glen, guest_hash=ghash, body_len=blen, body_hash=bhash, entry=entry))
        size, = struct.unpack_from('<I', d, o)
        o += 4
        code = d[o:o + size]
        o += size
        n, = struct.unpack_from('<I', d, o)
        o += 4
        relocs = [struct.unpack_from('<III', d, o + 12 * k) for k in range(n)]
        o += 12 * n
        n, = struct.unpack_from('<I', d, o)
        o += 4
        borders = [struct.unpack_from('<II', d, o + 8 * k) for k in range(n)]
        o += 8 * n
        total, = struct.unpack_from('<Q', d, o)
        if total != fnv(d[start:o]):
            raise Refused('sum of a piece')
        o += 8
        pieces.append(dict(members=members, code=code, relocs=relocs, borders=borders))
    return pieces


def mem(st, off):
    b = st.ctx.get(off)
    if b is None:
        b = st.ctx_init.get(off)
    if b is None:
        b = st.env.base(off)
    return b


class Piece:
    def __init__(self, kept, hint, stats, timeout=20000):
        self.stats = stats
        self.timeout = timeout
        self.code = kept['code']
        if len(self.code) % 4:
            raise Refused('length of the code')
        self.words = struct.unpack(f'<{len(self.code) // 4}I', self.code)
        self.relocs = {}
        for off, kind, arg in kept['relocs']:
            if kind != 0 or off % 4 or off >= len(self.code) or off in self.relocs:
                raise Refused('a place to fill in')
            w = self.words[off // 4]
            if (w & 0x7c000000) != 0x14000000:
                raise Refused('a place to fill in is not a branch')
            self.relocs[off] = (arg, bool(w >> 31))
        # the hints, checked against the kept file wherever it says the same thing
        if hint['code'] != self.code.hex():
            raise Refused('the description is of other code')
        self.members = {}
        if len(hint['members']) != len(kept['members']):
            raise Refused('number of blocks')
        for m, k in zip(hint['members'], kept['members']):
            quick = bytes.fromhex(m['quick'])
            meta = struct.pack('<6I', m['btype'], m['branch'], m['next'], m['gcycles'], m['end_reg'], m['has_jcond'])
            if (m['vaddr'], len(quick), fnv(meta, fnv(quick)), m['entry']) != (k['vaddr'], k['body_len'], k['body_hash'], k['entry']):
                raise Refused(f'block {m["vaddr"]:x}: the description is of another block')
            if m['vaddr'] in self.members:
                raise Refused('a block twice')
            if m['btype'] not in END_KIND:
                raise Refused('kind of end')
            m = dict(m)
            m['words'] = struct.unpack(f'<{len(quick) // 4}I', quick)
            self.members[m['vaddr']] = m
        self.seg_at = {m['seg']: v for v, m in self.members.items()}
        if len(self.seg_at) != len(self.members):
            raise Refused('two blocks at one place')
        if sorted(kept['borders']) != sorted((m['seg'], m['kill']) for m in self.members.values()):
            raise Refused('the ways out for taking the piece out are not one per block')
        self.homes = hint['homes']
        seen = []
        regs = set()
        for h in self.homes:
            lo_, hi_ = h['offset'], h['offset'] + h['bytes']
            if (h['cls'], h['bytes']) not in (('g', 4), ('g', 8), ('v', 4), ('v', 8), ('v', 16)):
                raise Refused('shape of a home')
            if not any(a <= lo_ and hi_ <= b for a, b in HOME_RANGES):
                raise Refused('a home for something that is not a register of the console')
            if any(lo_ < b and a < hi_ for a, b in seen) or (h['cls'], h['reg']) in regs:
                raise Refused('homes overlap')
            if h['cls'] == 'g' and h['reg'] in (16, 17, 18, 27, 28, 29, 30, 31):
                raise Refused('a home in a register with another job')
            if h['cls'] == 'v' and h['bytes'] > 4 and 8 <= h['reg'] <= 15:
                raise Refused('a wide home in a register the main loop keeps only half of')
            seen.append((lo_, hi_))
            regs.add((h['cls'], h['reg']))
        self.home_bytes = {h['offset'] + k for h in self.homes for k in range(h['bytes'])}

    # ---- claims

    def hold(self, assumptions, claims, where):
        """Every claim follows from the assumptions, or Refused."""
        open_ = []
        for what, c in claims:
            s = z3.simplify(c)
            if z3.is_true(s):
                self.stats['claims settled by rewriting'] += 1
            else:
                open_.append((what, s))
        if not open_:
            return
        solver = z3.Solver()
        solver.set('timeout', self.timeout)
        for a in assumptions:
            solver.add(a)
        for what, c in open_:
            solver.push()
            solver.add(z3.Not(c))
            r = solver.check()
            solver.pop()
            if r == z3.unsat:
                self.stats['claims settled by the solver'] += 1
            elif r == z3.sat:
                raise Refused(f'{where}: {what} can differ')
            else:
                raise Refused(f'{where}: {what} was not decided in time')

    # ---- states

    def pair(self):
        """Two states at the start of a block inside the piece: quick code's and kept code's."""
        env = Env()
        q, r = State(env, 'q'), State(env, 'r')
        for h in self.homes:
            slot = [env.base(h['offset'] + k) for k in range(h['bytes'])]
            value = z3.Concat(*reversed(slot)) if len(slot) > 1 else slot[0]
            if h['cls'] == 'g':
                r.x[h['reg']] = zx(value, 64)
            else:
                r.v[h['reg']] = zx(value, 128)
            if h['written']:
                # what kept code has in memory there is old
                for k in range(h['bytes']):
                    r.ctx_init[h['offset'] + k] = env.fresh('old', 8)
        for k in range(4):
            q.ctx_init[PC + k] = env.fresh('q.pc', 8)
            r.ctx_init[PC + k] = env.fresh('r.pc', 8)
        return env, q, r

    def related(self, q, r, full):
        """The claims that two states belong together. full: also the homes are in memory, as outside the piece."""
        claims = [('the order of accesses to the game\'s memory', r.g == q.g),
                  ('the cycle counter', lo(r.x[27], 32) == lo(q.x[27], 32))]
        offsets = set(q.ctx) | set(r.ctx) | set(r.ctx_init) | set(q.ctx_init) | self.home_bytes
        home_of = {}
        for h in self.homes:
            for k in range(h['bytes']):
                home_of[h['offset'] + k] = h
        for off in sorted(offsets):
            if PC <= off < PC + 4:
                continue
            h = home_of.get(off)
            if h is None or full or not h['written']:
                claims.append((f'context byte {off:#x}', mem(r, off) == mem(q, off)))
        if not full:
            for h in self.homes:
                want = q.slot(h['offset'], h['bytes'])
                have = r.x[h['reg']] if h['cls'] == 'g' else r.v[h['reg']]
                claims.append((f'the home of {h["offset"]:#x}', have == zx(want, have.size())))
        return claims

    # ---- running kept code

    def step(self, i, w, st, where):
        """One instruction without a choice. An access to the game's memory may fault on an address
        that is no plain memory; the core then does it the slow way, and knows one form only:
        [x29, x register], 1 to 8 bytes."""
        before = st.events
        try:
            i.sem(st)
        except Unsupported as e:
            raise Refused(f'{where}{w:08x}: {e}')
        if st.events != before:
            size, vector, opc = w >> 30, (w >> 26) & 1, (w >> 22) & 3
            plain = (w & 0x3b200c00) == 0x38200800 and (w >> 5) & 31 == 29 and (w >> 12) & 15 == 6
            if vector:
                plain = plain and size >= 2 and opc <= 1
            else:
                plain = plain and not (size == 3 and opc > 1) and not (size == 2 and opc == 3)
            if not plain or st.events != before + 1:
                raise Refused(f'{where}{w:08x}: an access to the game\'s memory in a form the slow way does not know')
            self.stats['accesses to the game\'s memory'] += 1

    def explore(self, st, off, start_is_border=False):
        """Run kept code from off along every path. Yields (kind, value, state, conditions):
        ('block', vaddr) at the start of another block's part, ('leave', None) at the jump to the
        main loop's search, ('slice', next offset) at the call that ends a time slice."""
        todo = [(st, off, [], 0, start_is_border)]
        paths = 0
        while todo:
            st, off, conds, steps, skip = todo.pop()
            while True:
                if off < 0 or off + 4 > len(self.code) or off % 4:
                    raise Refused('runs out of the piece')
                if off in self.seg_at and not skip:
                    yield 'block', self.seg_at[off], st, conds
                    break
                skip = False
                steps += 1
                if steps > 4096:
                    raise Refused('does not come to an end')
                w = self.words[off // 4]
                if off in self.relocs:
                    arg, link = self.relocs[off]
                    if arg == DISPATCH and not link:
                        yield 'leave', None, st, conds
                    elif arg == 0 and link:
                        yield 'slice', off + 4, st, conds
                    else:
                        raise Refused('a jump out to an unknown place')
                    break
                i = a64.decode(w)
                if i is None:
                    raise Refused(f'instruction {w:08x} is not known')
                if i.ctl is None:
                    self.step(i, w, st, '')
                    off += 4
                elif i.ctl == 'b':
                    off += i.target
                elif i.ctl in ('bcond', 'cbz', 'cbnz'):
                    if i.ctl == 'bcond':
                        c = a64.cond_holds(i.cond, st.flags)
                    else:
                        zero = st.rg(i.ops[0].n, i.ops[0].bits) == 0
                        c = zero if i.ctl == 'cbz' else z3.Not(zero)
                    paths += 1
                    if paths > 64:
                        raise Refused('too many paths')
                    todo.append((st.copy(), off + i.target, conds + [c], steps, False))
                    conds = conds + [z3.Not(c)]
                    off += 4
                else:
                    raise Refused(f'{i.ctl} in kept code')
        return

    # ---- the proofs

    def run_quick(self, m, q):
        """The block's own code between its time slice test and its end. Returns where it goes: a 32-bit value."""
        words = m['words']
        first = a64.decode(words[0])
        second = a64.decode(words[1])
        if not (first and first.name == 'subs_imm' and first.ops[0].n == 27 and first.ops[1].n == 27 and first.info['n'] == 32 and first.info['imm'] == m['gcycles']):
            raise Refused('the block does not start with its count of cycles')
        if not (second and second.ctl == 'bcond' and second.cond == 4 and 4 + second.target >= len(words) * 4):
            raise Refused('the block has no time slice test')
        for w in words[2:]:
            i = a64.decode(w)
            if i is None or i.ctl is not None:
                raise Refused(f'block instruction {w:08x}')
            try:
                i.sem(q)
            except Unsupported as e:
                raise Refused(f'block instruction {w:08x}: {e}')
        if any(PC <= off < PC + 4 for off in q.read_first):
            raise Refused('the block reads pc')
        kind = END_KIND[m['btype']]
        if kind == STATIC:
            return BV(m['branch'], 32)
        c = lo(q.x[m['end_reg']], 32)
        if kind == COND:
            taken = c != 0 if m['btype'] & 1 else c == 0
            return z3.If(taken, BV(m['branch'], 32), BV(m['next'], 32))
        return c

    def straight(self, st, off, goal, where):
        """Run kept code that must go to goal without a choice."""
        steps = 0
        while off != goal:
            steps += 1
            if steps > 256 or off < 0 or off + 4 > len(self.code) or off in self.relocs:
                raise Refused(f'{where}: does not arrive')
            i = a64.decode(self.words[off // 4])
            if i is None:
                raise Refused(f'{where}: instruction not known')
            if i.ctl is None:
                self.step(i, self.words[off // 4], st, f'{where}: ')
                off += 4
            elif i.ctl == 'b':
                off += i.target
            else:
                raise Refused(f'{where}: a choice')
        if any(PC <= o < PC + 4 for o in st.read_first):
            raise Refused(f'{where}: reads pc')

    def prove_entry(self, v):
        """From the block's first instruction into the piece: the homes are read, nothing else changes."""
        m = self.members[v]
        env = Env()
        q, r = State(env, 'q'), State(env, 'r')
        for k in range(4):
            r.ctx_init[PC + k] = env.fresh('r.pc', 8)
        self.straight(r, m['entry'], m['seg'], f'block {v:x}, way in')
        self.hold([], self.related(q, r, False), f'block {v:x}, way in')

    def prove_kill(self, v):
        """The way out when the piece is taken out: memory as the block expects it, then the block itself."""
        m = self.members[v]
        env, q, r = self.pair()
        ends = 0
        for kind, value, st, conds in self.explore(r, m['kill'], start_is_border=m['kill'] in self.seg_at):
            ends += 1
            if kind != 'leave' or conds:
                raise Refused(f'block {v:x}: the way out for taking the piece out')
            self.hold([], [('where to go', lo(st.x[9], 32) == BV(v, 32)), ('pc', st.slot(PC, 4) == BV(v, 32))] + self.related(q, st, True),
                      f'block {v:x}, way out for taking the piece out')
        if ends != 1:
            raise Refused(f'block {v:x}: the way out for taking the piece out')

    def prove(self):
        for v in self.members:
            self.prove_block(v)

    def prove_block(self, v):
        m = self.members[v]
        seg = m['seg']
        where = f'block {v:x}'
        if seg + 8 > len(self.code) or self.words[seg // 4] != m['words'][0]:
            raise Refused(f'{where}: the count of cycles')
        test = a64.decode(self.words[seg // 4 + 1])
        if not (test and test.ctl == 'bcond' and test.cond == 4) or seg + 4 in self.relocs or seg in self.relocs:
            raise Refused(f'{where}: the time slice test')
        slice_at = seg + 4 + test.target
        body_at = seg + 8

        # the body, against the block's own code
        env, q, r = self.pair()
        target = self.run_quick(m, q)
        ends = 0
        for kind, value, st, conds in self.explore(r, body_at):
            ends += 1
            if any(PC <= off < PC + 4 for off in st.read_first):
                raise Refused(f'{where}: kept code reads pc')
            if kind == 'block':
                claims = [('where to go', target == BV(value, 32))] + self.related(q, st, False)
            elif kind == 'leave':
                claims = [('where to go', lo(st.x[9], 32) == target),
                          ('pc for a block that is not translated yet', st.slot(PC, 4) == lo(st.x[9], 32))] + self.related(q, st, True)
            else:
                raise Refused(f'{where}: a time slice ends in the middle')
            self.hold(conds, claims, f'{where}, way {ends}')
            self.stats['ways through a block'] += 1
        if not ends:
            raise Refused(f'{where}: no end')

        # when the time slice is over: everything in memory as the block would have it, and the same call
        env, q, r = self.pair()
        calls = 0
        after = None
        for kind, value, st, conds in self.explore(r, slice_at, start_is_border=slice_at in self.seg_at):
            if kind != 'slice' or conds:
                raise Refused(f'{where}: the end of a time slice does not come to its call')
            calls += 1
            after = value
            if any(PC <= off < PC + 4 for off in st.read_first):
                raise Refused(f'{where}: kept code reads pc')
            self.hold([], [('the block\'s address for the call', lo(st.x[1], 32) == BV(v, 32))] + self.related(q, st, True), f'{where}, end of a time slice')
        if calls != 1:
            raise Refused(f'{where}: the end of a time slice')
        # after the call: the context can be anything, the same on both sides. The homes are read again.
        env = Env()
        q, r = State(env, 'q'), State(env, 'r')
        for k in range(4):
            r.ctx_init[PC + k] = env.fresh('r.pc', 8)
        self.straight(r, after, body_at, f'{where}, after a time slice')
        self.hold([], self.related(q, r, False), f'{where}, after a time slice')

        self.prove_entry(v)
        self.prove_kill(v)
        self.stats['blocks'] += 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kept')
    ap.add_argument('hints')
    ap.add_argument('--piece', type=int)
    ap.add_argument('--quiet', action='store_true')
    args = ap.parse_args()
    kept = read_kept(args.kept)
    hints = json.load(open(args.hints))['pieces']
    if len(kept) != len(hints):
        sys.exit('the description is of another file')
    stats = collections.Counter()
    bad = 0
    t0 = time.time()
    for n, (k, h) in enumerate(zip(kept, hints)):
        if args.piece is not None and n != args.piece:
            continue
        try:
            Piece(k, h, stats).prove()
            stats['pieces proven'] += 1
            if not args.quiet:
                print(f'piece {n}: proven ({len(k["members"])} blocks, {len(k["code"]) // 4} instructions)')
        except Refused as e:
            bad += 1
            print(f'piece {n}: REFUSED, {e}')
    if not args.quiet:
        print(', '.join(f'{v} {k}' for k, v in sorted(stats.items())), f'in {time.time() - t0:.1f} s')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
