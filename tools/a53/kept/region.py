#!/usr/bin/env python3
"""Make kept code from the blocks a lab core recorded (BIRD_KEPT_RECORD).

    region.py RECORD LINES JUMPS OUT [--share 0.999] [--homes G,V] [--strong 0.25] [--dump]

RECORD is the core's record of one run, LINES the cycle model's .lines file of the same run
(how often every instruction ran) and JUMPS the file of plugin/jumps.c from that run (which
block followed which). OUT.kept is the file the core loads with BIRD_KEPT_USE, OUT.json says
what was done, for prove.py.

A piece of kept code replaces a group of hot blocks that jump to each other. Inside it the
console's registers that the blocks use most stay in ARM registers ("homes") from one block to
the next, instead of being read from memory at the start of every block and written back at
its end. Whenever control leaves the piece (a block outside it, the end of a time slice, a
block that is thrown away) the homes are written back first, so everything outside sees the
memory it would have seen. Nothing else changes: every access to the game's memory and every
floating point instruction stays, in its order.
"""
import argparse
import collections
import json
import struct
import sys

import a64

CTX_SIZE = 0x1c0
PC_SLOT = 0x108
# What may have a home: the console's registers. Not pc, not the status and control words
# that the emulator's own code reads and writes.
HOME_RANGES = ((0x00, 0x108), (0x10c, 0x110), (0x114, 0x118))
DISPATCH = 12       # in the main loop at the start of the cache: look the block for w9 up and go there
FIXED = (27, 28, 29)
GPR_POOL = [r for r in range(27) if r not in (16, 17, 18)]  # x0-x15, x19-x26; x16 and x17 are for the ways in and out
VEC_POOL = list(range(32))
WIDE_VEC = [r for r in range(32) if not 8 <= r <= 15]   # the main loop keeps only 32 bits of v8-v15
STATIC, COND, DYNAMIC = 'static', 'cond', 'dynamic'
END_KIND = {0: STATIC, 2: STATIC, 16: COND, 17: COND, 8: DYNAMIC, 10: DYNAMIC, 12: DYNAMIC}


def fnv(data, h=0xcbf29ce484222325):
    for b in data:
        h = ((h ^ b) * 0x100000001b3) & 0xffffffffffffffff
    return h


class Block:
    pass


def read_record(path, forget_faults=False):
    """The blocks alive at the end of the run, by host address. forget_faults: for a test, as if no
    access had faulted, so that kept code meets addresses that are no plain memory."""
    blocks = {}
    rewritten = set()      # blocks with an access that faulted, at any time of the session
    for line in open(path):
        f = line.split()
        if not f:
            continue
        if f[0] == 'X':
            blocks.clear()
        elif f[0] == 'B':
            b = Block()
            b.host = int(f[1], 16)
            b.vaddr, b.addr = int(f[2], 16), int(f[3], 16)
            b.glen, b.gcycles, b.btype = int(f[4]), int(f[5]), int(f[6])
            b.branch, b.next = int(f[7], 16), int(f[8], 16)
            b.relink, b.hsize, b.has_jcond, b.end_reg = int(f[9]), int(f[10]), int(f[11]), int(f[12])
            b.fpu_cfg, b.read_only, b.temp = int(f[13], 16), int(f[14]), int(f[15])
            b.sh4 = bytes.fromhex(f[16]) if f[16] != '-' else None
            b.code = bytes.fromhex(f[17])
            b.rewritten = False
            blocks[b.host] = b
        elif f[0] == 'D':
            blocks.pop(int(f[1], 16), None)
        elif f[0] == 'W':
            pc = int(f[1], 16)
            for b in blocks.values():
                if b.host <= pc < b.host + b.hsize:
                    rewritten.add((b.vaddr, b.sh4))
    for b in blocks.values():
        b.rewritten = (b.vaddr, b.sh4) in rewritten and not forget_faults
    return list(blocks.values())


def read_lines(path):
    runs = {}
    cycles = {}
    for line in open(path):
        a, r, c = line.split()[:3]
        runs[int(a, 16)] = int(r)
        cycles[int(a, 16)] = int(c)
    return runs, cycles


def body_hash(b):
    meta = struct.pack('<6I', b.btype, b.branch, b.next, b.gcycles, b.end_reg, b.has_jcond)
    return fnv(meta, fnv(b.code[:b.relink]))


# ---------------------------------------------------------------- reading a block

class Ineligible(Exception):
    pass


def lift(b):
    """The block's instructions between the time slice check and its end. Raises Ineligible with the reason."""
    if b.temp or not b.read_only or b.sh4 is None:
        raise Ineligible('not ordinary game code in memory')
    if b.rewritten:
        raise Ineligible('an access to the game\'s memory faulted')
    if b.btype not in END_KIND:
        raise Ineligible(f'end type {b.btype}')
    if b.relink % 4 or b.relink < 8:
        raise Ineligible('no body')
    words = struct.unpack(f'<{b.relink // 4}I', b.code[:b.relink])
    first = a64.decode(words[0])
    second = a64.decode(words[1])
    if not (first and first.name == 'subs_imm' and first.ops[0].n == 27 and first.ops[1].n == 27 and first.info['n'] == 32 and first.info['imm'] == b.gcycles):
        raise Ineligible('does not start with the time slice count')
    if not (second and second.ctl == 'bcond' and second.cond == 4 and 4 + second.target >= b.relink):
        raise Ineligible('no time slice branch')
    body = []
    for k, w in enumerate(words[2:], 2):
        i = a64.decode(w)
        if i is None:
            raise Ineligible(f'instruction {w:08x} is not known')
        if i.ctl:
            raise Ineligible(f'{i.name} inside the block')
        ctx = None
        for n, o in enumerate(i.ops):
            if o.cls == 'g' and o.n == 31 and o.sp:
                raise Ineligible('stack pointer')
            if o.cls == 'g' and o.n in (18, 30):
                raise Ineligible(f'x{o.n}')
            if o.cls == 'g' and o.n in FIXED:
                is_base = i.mem is not None and n == 1 and o.acc == 'r'
                if o.n == 28 and is_base and i.name == 'ldst_imm' and i.info['form'] in ('uimm', 'unscaled'):
                    off, size = i.info['offset'], i.mem[1]
                    if off < 0 or off + size > CTX_SIZE:
                        raise Ineligible('context offset')
                    ctx = (off, size)
                elif o.n == 29 and is_base and i.name == 'ldst_reg' and i.info['option'] == 3 and i.info['shift'] == 0:
                    pass
                else:
                    raise Ineligible(f'x{o.n} used in another way')
        if i.mem is not None and ctx is None and not (i.name == 'ldst_reg' and i.ops[1].n == 29):
            raise Ineligible('memory access that is neither the context nor the game')
        body.append((i, ctx))
    return first, body


# ---------------------------------------------------------------- virtual registers

class VI:
    """An instruction with virtual registers: regs[k] belongs to the template's operand k (None: not renamed)."""
    __slots__ = ('t', 'regs', 'note')

    def __init__(self, t, regs, note=None):
        self.t, self.regs, self.note = t, regs, note

    def reads(self):
        return [(k, v) for k, (o, v) in enumerate(zip(self.t.ops, self.regs)) if v is not None and o.acc in 'rm']

    def writes(self):
        return [(k, v) for k, (o, v) in enumerate(zip(self.t.ops, self.regs)) if v is not None and o.acc in 'wm']


def template(word):
    t = a64.decode(word)
    assert t is not None, hex(word)
    return t


def move(kind, dst, src):
    """dst <- src. kind: g4, g8 (general, bytes), v4, v8, v16."""
    if kind == 'g4':
        return VI(template(a64.e_mov_w(0, 1)), [dst, None, src])
    if kind == 'g8':
        return VI(template(a64.e_mov_x(0, 1)), [dst, None, src])
    if kind == 'v4':
        return VI(template(a64.e_fmov_s(0, 1)), [dst, src])
    if kind == 'v8':
        return VI(template(0x1e604000 | 1 << 5), [dst, src])
    return VI(template(a64.e_vmov(0, 1)), [dst, src, src])


def move_of(vi):
    """(dst virtual, src virtual, width) when the instruction only copies a register."""
    t = vi.t
    if t.name == 'orr_reg' and t.ops[1].n == 31 and t.ops[2].n != 31 and t.info['shift'][1] == 0 and not t.info['N']:
        return vi.regs[0], vi.regs[2], t.info['n']
    if t.name == 'fmov' and vi.regs[0] is not None:
        return vi.regs[0], vi.regs[1], t.ops[0].bits
    if t.name == 'vorr' and vi.regs[1] == vi.regs[2]:
        return vi.regs[0], vi.regs[1], 128
    return None


def is_home(v):
    return v is not None and v[0] == 'h'


def home_width(v):
    """How many low bits of a home can be other than zero."""
    return v[2] * 8


class Segment:
    """One block inside a piece."""

    def __init__(self, block, first, body, homes):
        self.block = block
        self.first = first
        self.code = []
        self.end = None
        cur = {}
        ntemp = [0]

        def temp(cls):
            ntemp[0] += 1
            return ('t', cls, ntemp[0])
        for insn, ctx in body:
            if ctx is not None:
                rt = insn.ops[0]
                key = (ctx[0], rt.cls, ctx[1])
                if key in homes and not insn.info.get('signed'):
                    h = ('h', rt.cls, ctx[1], ctx[0])
                    kind = f'{rt.cls}{ctx[1]}'
                    if insn.mem[0] == 'load':
                        v = cur[(rt.cls, rt.n)] = temp(rt.cls)
                        self.code.append(move(kind, v, h))
                    elif rt.cls == 'g' and rt.n == 31:
                        # a zero is stored
                        self.code.append(VI(template((0x2a1f03e0 if ctx[1] == 4 else 0xaa1f03e0)), [h, None, None]))
                    else:
                        if (rt.cls, rt.n) not in cur:
                            raise Ineligible('a register is read before the block sets it')
                        self.code.append(move(kind, h, cur[(rt.cls, rt.n)]))
                    continue
            regs = []
            for o in insn.ops:
                if o.cls == 'g' and o.n == 31:
                    regs.append(None)
                elif o.cls == 'g' and o.n in FIXED:
                    regs.append(('f', 'g', o.n))
                elif o.acc in 'rm':
                    if (o.cls, o.n) not in cur:
                        raise Ineligible('a register is read before the block sets it')
                    regs.append(cur[(o.cls, o.n)])
                else:
                    regs.append(None)   # set below, after all reads
            for k, o in enumerate(insn.ops):
                if o.acc == 'w' and not (o.cls == 'g' and (o.n == 31 or o.n in FIXED)):
                    regs[k] = cur[(o.cls, o.n)] = temp(o.cls)
                elif o.acc == 'w' and o.cls == 'g' and o.n in FIXED:
                    raise Ineligible(f'x{o.n} is written')
            self.code.append(VI(insn, regs))
        kind = END_KIND[block.btype]
        if kind != STATIC:
            if ('g', block.end_reg) not in cur:
                raise Ineligible('the register that decides the end is not set in the block')
            self.end = cur[('g', block.end_reg)]

    # -- passes

    def widths(self):
        """For every position, how wide each virtual's value can be before the instruction runs."""
        out = []
        w = {}
        for vi in self.code:
            out.append(dict(w))
            for k, v in vi.writes():
                o = vi.t.ops[k]
                if o.acc == 'm':
                    w[v] = max(w.get(v, 128 if o.cls == 'v' else 64), o.bits) if o.cls == 'v' else w.get(v, 64)
                    if o.cls == 'v':
                        w[v] = 128
                    elif o.bits == 32:
                        w[v] = 32
                else:
                    w[v] = o.bits
        return out

    @staticmethod
    def width_of(v, known):
        if v[0] == 'h':
            return home_width(v)
        if v[0] == 'f':
            return 64
        return known.get(v, 128 if v[1] == 'v' else 64)

    def propagate(self):
        """A register that only holds a copy is replaced by the one it was copied from."""
        widths = self.widths()
        copy = {}
        changed = False
        for pos, vi in enumerate(self.code):
            known = widths[pos]
            for k, v in vi.reads():
                o = vi.t.ops[k]
                if o.acc != 'r' or v not in copy:
                    continue
                src, bits_ = copy[v]
                if self.width_of(src, known) <= bits_ or o.bits <= bits_:
                    if src[0] == 'h' or src[0] == 't':
                        vi.regs[k] = src
                        changed = True
            mv = move_of(vi)
            for k, v in vi.writes():
                copy.pop(v, None)
                for d in [d for d, (s, _) in copy.items() if s == v]:
                    del copy[d]
            if mv is not None and mv[0] != mv[1] and mv[1] is not None and mv[1][0] != 'f':
                copy[mv[0]] = (mv[1], mv[2])
        if self.end in copy:
            src, bits_ = copy[self.end]
            if bits_ >= 32 and self.end != src:
                self.end = src
                changed = True
        return changed

    def coalesce(self):
        """`home <- temp` right after the temp was computed: compute into the home."""
        changed = False
        pos = 0
        while pos < len(self.code):
            vi = self.code[pos]
            mv = move_of(vi)
            pos += 1
            if mv is None or not is_home(mv[0]) or mv[1] is None or mv[1][0] != 't':
                continue
            home, x, bits_ = mv
            p = pos - 1
            defs = [(q, k) for q, c in enumerate(self.code) for k, v in c.writes() if v == x]
            if len(defs) != 1 or defs[0][0] >= p:
                continue
            d, dk = defs[0]
            dop = self.code[d].t.ops[dk]
            if dop.acc != 'w' or dop.bits != home_width(home) or bits_ != home_width(home):
                continue
            between = self.code[d + 1:p]
            if any(home in c.regs for c in between):
                continue
            # the instruction that computes x may read the home, but must not write it
            if any(v == home for _, v in self.code[d].writes()):
                continue
            # uses of x after the copy must come before the home changes again
            ok = True
            home_changed = False
            for c in self.code[p + 1:]:
                if any(v == x for _, v in c.reads()) and home_changed:
                    ok = False
                    break
                if any(v == home for _, v in c.writes()):
                    home_changed = True
            if self.end == x and home_changed:
                ok = False
            if not ok:
                continue
            for c in self.code[d:]:
                c.regs = [home if v == x else v for v in c.regs]
            if self.end == x:
                self.end = home
            del self.code[p]
            pos = p
            changed = True
        return changed

    def sweep(self, live_out):
        """Instructions whose results nobody reads go."""
        live = set(live_out)
        flags = False
        keep = []
        changed = False
        for vi in reversed(self.code):
            t = vi.t
            written = [v for _, v in vi.writes()]
            mv = move_of(vi)
            # a read of the context can't fault, so one that nobody uses may go; a read of the game's memory stays
            quiet = t.pure or (t.mem is not None and t.mem[0] == 'load' and ('f', 'g', 28) in vi.regs)
            dead = quiet and not any(v in live for v in written) and not (t.writes_flags and flags)
            if mv is not None and mv[0] == mv[1]:
                dead = True
            if dead and (written or t.writes_flags or t.name == 'nop'):
                changed = True
                continue
            for k, v in vi.writes():
                if vi.t.ops[k].acc == 'w':
                    live.discard(v)
            if t.writes_flags and not t.reads_flags:
                flags = False
            if t.reads_flags:
                flags = True
            for _, v in vi.reads():
                live.add(v)
            keep.append(vi)
        self.code = keep[::-1]
        return changed

    def optimise(self, live_out):
        for _ in range(6):
            a = self.propagate()
            b = self.coalesce()
            c = self.sweep(live_out | ({self.end} if self.end else set()))
            if not (a or b or c):
                break

    # -- registers

    def allocate(self, home_reg, gpr_free, vec_free):
        """Physical registers for the temporaries. Returns the words, or None when registers run out."""
        last = {}
        wide = set()
        for pos, vi in enumerate(self.code):
            for k, v in enumerate(vi.regs):
                if v is not None and v[0] == 't':
                    last[v] = pos
                    if v[1] == 'v' and vi.t.ops[k].bits > 32:
                        wide.add(v)
        if self.end is not None and self.end[0] == 't':
            last[self.end] = len(self.code)
        phys = {}
        free_g = list(gpr_free)
        free_v = list(vec_free)
        words = []
        for pos, vi in enumerate(self.code):
            ending = []
            mapped = [None] * len(vi.regs)
            for k, v in enumerate(vi.regs):
                if v is None:
                    continue
                o = vi.t.ops[k]
                if o.acc in 'rm':
                    mapped[k] = self.where(v, phys, home_reg)
                    if v[0] == 't' and last[v] == pos and v not in ending:
                        ending.append(v)
            for v in ending:
                (free_g if v[1] == 'g' else free_v).insert(0, phys[v])
            for k, v in enumerate(vi.regs):
                if v is None:
                    continue
                o = vi.t.ops[k]
                if o.acc == 'w':
                    if v[0] == 't' and v not in phys or (v[0] == 't' and v in ending):
                        pool = free_g if v[1] == 'g' else free_v
                        pick = None
                        for r in pool:
                            if v[1] == 'v' and v in wide and 8 <= r <= 15:
                                continue
                            pick = r
                            break
                        if pick is None:
                            return None
                        pool.remove(pick)
                        phys[v] = pick
                    mapped[k] = self.where(v, phys, home_reg)
            # a temporary that is written and never read again
            for k, v in enumerate(vi.regs):
                if v is not None and v[0] == 't' and last[v] == pos and vi.t.ops[k].acc == 'w':
                    (free_g if v[1] == 'g' else free_v).insert(0, phys[v])
            w = vi.t.word
            for k, r in enumerate(mapped):
                if r is not None:
                    o = vi.t.ops[k]
                    w = (w & ~(31 << o.pos)) | (r << o.pos)
            words.append(w)
        self.end_reg = self.where(self.end, phys, home_reg) if self.end is not None else None
        return words

    @staticmethod
    def where(v, phys, home_reg):
        if v[0] == 'f':
            return v[2]
        if v[0] == 'h':
            return home_reg[v]
        return phys[v]


# ---------------------------------------------------------------- a piece

class Asm:
    """Words and labels, resolved at the end."""

    def __init__(self):
        self.items = []
        self.labels = {}
        self.relocs = []

    def word(self, w):
        self.items.append(('w', w))

    def words(self, ws):
        for w in ws:
            self.word(w)

    def label(self, name):
        assert name not in self.labels, name
        self.labels[name] = len(self.items) * 4

    def here(self):
        return len(self.items) * 4

    def b(self, name):
        self.items.append(('b', name))

    def bcond(self, cond, name):
        self.items.append(('bcond', cond, name))

    def cbz(self, nz, reg, name):
        self.items.append(('cbz', nz, reg, name))

    def to_cache(self, link, arg):
        self.relocs.append((len(self.items) * 4, 0, arg))
        self.items.append(('w', 0x94000000 if link else 0x14000000))

    def finish(self):
        out = []
        for pos, it in enumerate(self.items):
            at = pos * 4
            if it[0] == 'w':
                out.append(it[1])
            elif it[0] == 'b':
                out.append(a64.e_b(self.labels[it[1]] - at))
            elif it[0] == 'bcond':
                out.append(a64.e_bcond(it[1], self.labels[it[2]] - at))
            else:
                out.append(a64.e_cbz(it[1], it[2], self.labels[it[3]] - at))
        return struct.pack(f'<{len(out)}I', *out)


def home_kind(h):
    return {('g', 4): 'w', ('g', 8): 'x', ('v', 4): 's', ('v', 8): 'd', ('v', 16): 'q'}[(h[1], h[2])]


# What the estimate counts, in cycles: a read or write of the context that goes, a home read on
# the way in or written on the way out, and the fixed part of a way in, a way out and a guess
# at a computed jump that was right.
W_ACCESS, W_LOAD, W_STORE, W_IN, W_OUT, W_GUESS = 1.0, 1.0, 1.0, 2.0, 7.0, 1.0
GUESSES = 3             # how many targets of a computed jump are tested for
GUESS_SHARE = 0.02      # a target counts when the jump goes there at least this often


class Plan:
    """A group of blocks, what is known about the jumps between them, and what kept code for it would be worth."""

    def __init__(self, members, edges, max_homes):
        self.members = members
        self.inside = {b.vaddr for b in members}
        self.lifted = {b.vaddr: lift(b) for b in members}
        byv = {b.vaddr: b for b in members}
        # jumps that stay inside: every fixed one, and the most used targets of computed ones
        self.guess = {}
        self.stay = collections.Counter()
        for b in members:
            kind = END_KIND[b.btype]
            if kind == DYNAMIC:
                targets = sorted(((n, d) for (s, d), n in edges.items() if s == b.vaddr and d in self.inside), reverse=True)
                targets = [(n, d) for n, d in targets if n >= GUESS_SHARE * max(b.runs, 1)][:GUESSES]
                self.guess[b.vaddr] = [d for n, d in targets]
                for n, d in targets:
                    self.stay[(b.vaddr, d)] = n
            else:
                for d in ([b.branch] if kind == STATIC else [b.branch, b.next]):
                    if d in self.inside:
                        self.stay[(b.vaddr, d)] = edges.get((b.vaddr, d), 0)
        self.entries = sum(max(b.runs - sum(n for (s, d), n in self.stay.items() if d == b.vaddr), 0) for b in members)
        self.exits = sum(max(b.runs - sum(n for (s, d), n in self.stay.items() if s == b.vaddr), 0) for b in members)
        self.guessed = sum(n for (s, d), n in self.stay.items() if END_KIND[byv[s].btype] == DYNAMIC)
        # how often each part of the context is read or written
        use = collections.Counter()
        written = set()
        shapes = collections.defaultdict(set)
        for b in members:
            for insn, ctx in self.lifted[b.vaddr][1]:
                if ctx is None:
                    continue
                rt = insn.ops[0]
                key = (ctx[0], rt.cls, ctx[1])
                shapes[key].add('signed' if insn.info.get('signed') else 'plain')
                use[key] += max(b.runs, 1)
                if insn.mem[0] == 'store':
                    written.add(key)
        self.written = written

        # a part of the context has a home only when every access to its bytes has the same shape
        def clash(key):
            lo_, hi_ = key[0], key[0] + key[2]
            if not any(a <= lo_ and hi_ <= b for a, b in HOME_RANGES):
                return True
            return any(o != key and o[0] < hi_ and lo_ < o[0] + o[2] for o in use) or 'signed' in shapes[key]
        worth = {}
        for key, n in use.items():
            if clash(key) or (key[1], key[2]) not in (('g', 4), ('g', 8), ('v', 4), ('v', 8), ('v', 16)):
                continue
            gain = n * W_ACCESS - self.entries * W_LOAD - (self.exits * W_STORE if key in written else 0)
            if gain > 0:
                worth[key] = gain
        self.candidates = sorted(worth, key=lambda k: -worth[k])
        self.worth = worth
        self.max_homes = max_homes

    def homes(self, budget_g, budget_v):
        out = []
        ng = nv = 0
        for k in self.candidates:
            if k[1] == 'g' and ng < budget_g:
                out.append(k)
                ng += 1
            elif k[1] == 'v' and nv < budget_v:
                out.append(k)
                nv += 1
        return out

    def profit(self, homes):
        return sum(self.worth[k] for k in homes) - self.entries * W_IN - self.exits * W_OUT + self.guessed * W_GUESS


def build(plan, edges):
    """Kept code for a plan. Returns a dict for the kept file, or None when registers run out."""
    members = plan.members
    lifted = plan.lifted
    budget_g, budget_v = plan.max_homes
    while True:
        homes = plan.homes(budget_g, budget_v)
        homeset = set(homes)
        # registers: homes from the top of each pool
        home_reg = {}
        gfree, vfree = list(GPR_POOL), list(VEC_POOL)
        for k in homes:
            h = ('h', k[1], k[2], k[0])
            if k[1] == 'g':
                home_reg[h] = gfree.pop()
            else:
                pick = next(r for r in reversed(vfree) if k[2] == 4 or not 8 <= r <= 15)
                vfree.remove(pick)
                home_reg[h] = pick
        segs = {}
        ok = True
        live_out = set(home_reg) | {('f', 'g', 27)}
        for b in members:
            first, body = lifted[b.vaddr]
            s = Segment(b, first, body, homeset)
            s.optimise(live_out)
            s.words = s.allocate(home_reg, gfree, vfree)
            if s.words is None:
                ok = False
                break
            segs[b.vaddr] = s
        if ok:
            break
        if budget_g + budget_v == 0:
            return None
        budget_g, budget_v = max(budget_g - 2, 0), max(budget_v - 2, 0)

    flush_list = sorted(h for h in home_reg if (h[3], h[1], h[2]) in plan.written)
    all_list = sorted(home_reg)

    def stores(asm):
        for h in flush_list:
            asm.word(a64.e_ldst(False, home_kind(h), home_reg[h], 28, h[3]))

    def loads(asm):
        for h in all_list:
            asm.word(a64.e_ldst(True, home_kind(h), home_reg[h], 28, h[3]))

    def leave(asm, vaddr=None, reg=None):
        """Write the homes back and go to the block at this address the way a block's own computed jump does."""
        stores(asm)
        if reg is None:
            asm.words(a64.e_mov_imm32(9, vaddr))
            asm.word(a64.e_ldst(False, 'w', 9, 28, PC_SLOT))
        elif reg != 9:
            asm.word(a64.e_mov_w(9, reg))
        asm.to_cache(False, DISPATCH)

    inside = plan.inside
    byv = {m.vaddr: m for m in members}
    # hot blocks first, each followed by the block it most often goes to when that is free
    order = []
    placed = set()
    for b in sorted(members, key=lambda b: -b.runs):
        while b is not None and b.vaddr not in placed:
            order.append(b)
            placed.add(b.vaddr)
            succ = [(n, d) for (s, d), n in plan.stay.items() if s == b.vaddr and d not in placed and END_KIND[b.btype] != DYNAMIC]
            b = byv[max(succ)[1]] if succ else None
    asm = Asm()
    cold = []
    for idx, b in enumerate(order):
        s = segs[b.vaddr]
        nxt = order[idx + 1].vaddr if idx + 1 < len(order) else None
        v = b.vaddr
        asm.label(f'seg{v:x}')
        asm.word(s.first.word)
        asm.bcond(4, f'slice{v:x}')
        asm.label(f'body{v:x}')
        asm.words(s.words)
        kind = END_KIND[b.btype]

        def go(target, asm=asm, nxt=nxt):
            """Unconditional way to the block at target."""
            if target in inside:
                if target != nxt:
                    asm.b(f'seg{target:x}')
                return
            leave(asm, vaddr=target)
        if kind == STATIC:
            go(b.branch)
        elif kind == COND:
            on_one = b.btype & 1
            taken, other = b.branch, b.next
            if taken in inside and taken != nxt:
                asm.cbz(bool(on_one), s.end_reg, f'seg{taken:x}')
                go(other)
            elif taken == nxt and taken in inside:
                # fall into the taken block, branch away for the other
                if other in inside:
                    asm.cbz(not on_one, s.end_reg, f'seg{other:x}')
                else:
                    name = f'out{v:x}_{other:x}'
                    asm.cbz(not on_one, s.end_reg, name)
                    cold.append((name, other))
            else:
                name = f'out{v:x}_{taken:x}'
                asm.cbz(bool(on_one), s.end_reg, name)
                cold.append((name, taken))
                go(other)
        else:
            # A computed jump. The targets it most often has are tested for, and those stay inside.
            guesses = plan.guess[v]
            if guesses:
                base = guesses[0]
                asm.words(a64.e_mov_imm32(16, base))
                asm.word(0x4b000000 | 16 << 16 | s.end_reg << 5 | 16)                   # sub w16, wEnd, w16
                asm.cbz(False, 16, f'seg{base:x}')
                for t in guesses[1:]:
                    d = t - base
                    if 0 < d < 4096:
                        asm.word(a64.e_addsub_imm_w(True, True, 31, 16, d))             # cmp w16, #d
                    elif -4096 < d < 0:
                        asm.word(a64.e_addsub_imm_w(False, True, 31, 16, -d))           # cmn w16, #-d
                    else:
                        asm.words(a64.e_mov_imm32(17, t))
                        asm.word(0x6b000000 | 17 << 16 | s.end_reg << 5 | 31)           # cmp wEnd, w17
                    asm.bcond(0, f'seg{t:x}')
            # the block itself stores the target as the new pc before it looks the block up
            asm.word(a64.e_ldst(False, 'w', s.end_reg, 28, PC_SLOT))
            leave(asm, reg=s.end_reg)
    for name, target in cold:
        asm.label(name)
        leave(asm, vaddr=target)
    for b in order:
        v = b.vaddr
        asm.label(f'slice{v:x}')
        stores(asm)
        asm.words(a64.e_mov_imm32(1, v))
        asm.to_cache(True, 0)
        loads(asm)
        asm.b(f'body{v:x}')
        asm.label(f'kill{v:x}')
        leave(asm, vaddr=v)
        asm.label(f'entry{v:x}')
        loads(asm)
        asm.b(f'seg{v:x}')
    code = asm.finish()
    return dict(
        members=[dict(vaddr=b.vaddr, guest_len=b.glen, guest_hash=fnv(b.sh4), body_len=b.relink, body_hash=body_hash(b),
                      entry=asm.labels[f'entry{b.vaddr:x}'], seg=asm.labels[f'seg{b.vaddr:x}'], kill=asm.labels[f'kill{b.vaddr:x}'],
                      slice=asm.labels[f'slice{b.vaddr:x}'], body=asm.labels[f'body{b.vaddr:x}'],
                      btype=b.btype, branch=b.branch, next=b.next, gcycles=b.gcycles, end_reg=b.end_reg, has_jcond=b.has_jcond,
                      guesses=plan.guess.get(b.vaddr, []), runs=b.runs, cycles=b.cycles, quick=b.code[:b.relink].hex()) for b in order],
        homes=[dict(offset=h[3], bytes=h[2], cls=h[1], reg=home_reg[h], written=h in flush_list) for h in all_list],
        code=code.hex(), relocs=asm.relocs,
        borders=[(asm.labels[f'seg{b.vaddr:x}'], asm.labels[f'kill{b.vaddr:x}']) for b in order],
        labels=asm.labels, entries=plan.entries, exits=plan.exits, estimate=plan.profit(set((h[3], h[1], h[2]) for h in home_reg)),
    )


def write_kept(path, pieces):
    """The file the core loads. Every piece ends with a sum over all of its bytes."""
    with open(path, 'wb') as f:
        f.write(b'BIRDKEPT' + struct.pack('<II', 2, len(pieces)))
        for p in pieces:
            r = struct.pack('<I', len(p['members']))
            for m in p['members']:
                r += struct.pack('<IIQIQI', m['vaddr'], m['guest_len'], m['guest_hash'], m['body_len'], m['body_hash'], m['entry'])
            code = bytes.fromhex(p['code'])
            r += struct.pack('<I', len(code)) + code
            r += struct.pack('<I', len(p['relocs']))
            for off, kind, arg in p['relocs']:
                r += struct.pack('<III', off, kind, arg)
            r += struct.pack('<I', len(p['borders']))
            for a, b in p['borders']:
                r += struct.pack('<II', a, b)
            f.write(r + struct.pack('<Q', fnv(r)))


def read_jumps(path, blocks):
    """How often control went from one block straight to the start of another: {(from, to): count}, by console
    address. Also how often each block was started at all, by its address in the cache."""
    import bisect
    starts = {b.host: b for b in blocks}
    spans = sorted((b.host, b.host + b.hsize, b.vaddr) for b in blocks)
    lows = [s[0] for s in spans]
    edges = collections.Counter()
    arrivals = collections.Counter()
    for line in open(path):
        f, t, n = line.split()
        dst = starts.get(int(t, 16))
        if dst is None:
            continue
        arrivals[dst.host] += int(n)
        f = int(f, 16)
        i = bisect.bisect_right(lows, f) - 1
        if i < 0 or f >= spans[i][1]:
            continue
        edges[(spans[i][2], dst.vaddr)] += int(n)
    return edges, arrivals


def groups(blocks, runs, cycles, edges, share, strong):
    """Hot blocks that can be read, grouped along the jumps that are taken often."""
    for b in blocks:
        b.cycles = sum(cycles.get(a, 0) for a in range(b.host, b.host + b.hsize, 4))
        b.runs = runs.get(b.host, 0)
    total = sum(b.cycles for b in blocks) or 1
    hot = {}
    acc = 0
    reasons = collections.Counter()
    for b in sorted(blocks, key=lambda b: -b.cycles):
        if acc >= share * total or b.cycles == 0:
            break
        acc += b.cycles
        if b.vaddr in hot:
            reasons['translated more than once'] += b.cycles
            continue
        try:
            lift(b)
            hot[b.vaddr] = b
        except Ineligible as e:
            reasons[str(e)] += b.cycles
    parent = {v: v for v in hot}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for (s, d), n in edges.items():
        if s in hot and d in hot and s != d and n >= strong * min(hot[s].runs, hot[d].runs):
            parent[find(s)] = find(d)
    out = collections.defaultdict(list)
    for b in hot.values():
        out[find(b.vaddr)].append(b)
    return list(out.values()), total, reasons


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('record')
    ap.add_argument('lines')
    ap.add_argument('jumps')
    ap.add_argument('out')
    ap.add_argument('--share', type=float, default=0.999)
    ap.add_argument('--homes', default='12,16')
    ap.add_argument('--strong', type=float, default=0.25)
    ap.add_argument('--all', action='store_true', help='also make pieces the estimate expects to lose')
    ap.add_argument('--dump', action='store_true')
    args = ap.parse_args()
    pieces, covered, total, reasons = make(args.record, args.lines, args.jumps, share=args.share, strong=args.strong,
                                           max_homes=tuple(int(x) for x in args.homes.split(',')), everything=args.all)
    write_kept(args.out + '.kept', pieces)
    json.dump(dict(pieces=pieces), open(args.out + '.json', 'w'))
    print(f'{len(pieces)} pieces from {sum(len(p["members"]) for p in pieces)} blocks, {100 * covered / total:.1f}% of the cycles in translated code')
    for r, c in reasons.most_common():
        print(f'  left alone, {100 * c / total:.1f}%: {r}')
    if args.dump:
        dump(pieces)


def make(record, lines, jumps, share=0.999, strong=0.25, max_homes=(12, 16), everything=False, forget_faults=False):
    """The pieces for one recorded run. lines may be '-': then a block's weight is how often it ran times its length."""
    blocks = read_record(record, forget_faults)
    edges, arrivals = read_jumps(jumps, blocks)
    if lines == '-':
        runs = dict(arrivals)
        cycles = {a: arrivals[b.host] for b in blocks for a in range(b.host, b.host + b.relink, 4)}
    else:
        runs, cycles = read_lines(lines)
    gs, total, reasons = groups(blocks, runs, cycles, edges, share, strong)
    pieces = []
    covered = 0
    for g in sorted(gs, key=lambda g: -sum(b.cycles for b in g)):
        weight = sum(b.cycles for b in g)
        try:
            plan = Plan(g, edges, max_homes)
            if not everything and plan.profit(plan.homes(*max_homes)) <= 0.02 * weight:
                reasons['nothing to win'] += weight
                continue
            p = build(plan, edges)
        except Ineligible as e:
            reasons[str(e)] += weight
            continue
        if p is None:
            reasons['registers ran out'] += weight
            continue
        covered += weight
        pieces.append(p)
    return pieces, covered, total, reasons


def dump(pieces):
    from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    for n, p in enumerate(pieces):
        names = collections.defaultdict(list)
        for k, v in p['labels'].items():
            names[v].append(k)
        print(f'piece {n}: {p["entries"]} times in, {p["exits"]} times out, estimate {p["estimate"]:.0f}; homes',
              ' '.join(f"{h['offset']:#x}/{h['bytes']}{'*' if h['written'] else ''}->{'xv'[h['cls'] == 'v']}{h['reg']}" for h in p['homes']))
        for i in md.disasm(bytes.fromhex(p['code']), 0):
            for nm in names.get(i.address, []):
                print(f'{nm}:')
            print(f'  {i.address:5x}  {i.mnemonic} {i.op_str}')


if __name__ == '__main__':
    main()
