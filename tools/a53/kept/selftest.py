#!/usr/bin/env python3
"""Does an instruction do on a processor what a64.py says it does?

    selftest.py FILE... [--cases 4] [--cc aarch64-linux-gnu-gcc]
                [--runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"] [--seed 1]

FILE is a core's record (BIRD_KEPT_RECORD) or a kept file. Every different instruction in them
that a64.py knows runs alone in selftest.c, on --cases sets of random registers, flags and memory,
and every register, the flags and both memory areas afterwards are compared with what a64.py's
meaning of the instruction gives for the same start. Without a runner the program runs directly,
on an AArch64 computer or the handheld.

The prover rests on these meanings: a wrong one could make wrong kept code look right. Floating
point results are not computed by a64.py (the same instruction on the same inputs is the same
unknown), so for those only the rest is compared: which register is written, how wide, and that
nothing else changes.
"""
import argparse
import collections
from pathlib import Path
import random
import shlex
import struct
import subprocess
import sys
import tempfile

import z3

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import a64            # noqa: E402
from a64 import BV    # noqa: E402
from sym import Env, State, Unsupported   # noqa: E402

CONTEXT, GAME = 0x10000000, 0x20000000
CONTEXT_SIZE, GAME_SIZE = 0x1c0, 256
SPECIAL = (0, 1, 2, 0x7f, 0x80, 0xff, 0x7fff, 0x8000, 0xffff, 0x7fffffff, 0x80000000, 0xffffffff,
           0x100000000, 0x7fffffffffffffff, 0x8000000000000000, 0xffffffffffffffff)


class Concrete(State):
    """A state with numbers in it. The game's memory is a real array here."""

    def load(self, addr, nbytes):
        kind, off = self.where(addr)
        if kind == 'ctx':
            return super().load(addr, nbytes)
        o = self.place(off, nbytes)
        return BV(int.from_bytes(self.game[o:o + nbytes], 'little'), nbytes * 8)

    def store(self, addr, nbytes, val):
        kind, off = self.where(addr)
        if kind == 'ctx':
            return super().store(addr, nbytes, val)
        o = self.place(off, nbytes)
        n = self.number(val)
        if n is None:
            raise Unsupported('a result that is not computed goes to memory')
        self.game[o:o + nbytes] = n.to_bytes(nbytes, 'little')

    @staticmethod
    def place(off, nbytes):
        if not z3.is_bv_value(off) or off.as_long() + nbytes > GAME_SIZE:
            raise Unsupported('outside the test\'s memory')
        return off.as_long()

    def number(self, term):
        """The term as a number, or None when it holds a result that a64.py does not compute."""
        t = z3.simplify(z3.substitute(term, *self.subs))
        return t.as_long() if z3.is_bv_value(t) else None


def words_of(path):
    data = open(path, 'rb').read()
    if data[:8] == b'BIRDKEPT':
        sys.path.insert(0, str(HERE))
        import prove
        for piece in prove.read_kept(path):
            yield from struct.unpack(f'<{len(piece["code"]) // 4}I', piece['code'])
        return
    for line in data.decode('ascii', 'replace').splitlines():
        f = line.split()
        if f and f[0] == 'B' and len(f) >= 18:
            code = bytes.fromhex(f[17])
            yield from struct.unpack(f'<{len(code) // 4}I', code[:len(code) // 4 * 4])


def value(rng):
    r = rng.random()
    if r < 0.3:
        return rng.choice(SPECIAL)
    if r < 0.5:
        return rng.getrandbits(32)
    return rng.getrandbits(64)


def make_case(word, insn, rng):
    """One start for the instruction: (bytes for selftest.c, the state for a64.py), or None."""
    env = Env()
    st = Concrete(env, 't')
    x = [value(rng) for _ in range(31)]
    based = [0] * 31
    x[28], x[29] = 0, 0
    based[28], based[29] = 1, 2
    if insn.mem is not None:
        regs = [o for o in insn.ops if o.cls == 'g' and o.pos in (5, 16)]
        base = next(o for o in regs if o.pos == 5)
        index = next((o for o in regs if o.pos == 16), None)
        if base.n == 31:
            return None
        if base.n == 29:
            if index is None or index.n in (28, 29, 31):
                return None
            x[index.n] = rng.randrange(0, GAME_SIZE - 16)
        elif base.n != 28:
            # a register that holds an address inside the context, as after "add x1, x28, #..."
            x[base.n] = rng.randrange(0, 0x100, 8)
            based[base.n] = 1
            if index is not None:
                if index.n in (28, 29, 31, base.n):
                    return None
                x[index.n] = rng.randrange(0, 0x40)
    v = [rng.getrandbits(128) if rng.random() < 0.7 else rng.choice(SPECIAL) for _ in range(32)]
    flags = rng.getrandbits(4)
    context = bytes(rng.getrandbits(8) for _ in range(CONTEXT_SIZE))
    game = bytes(rng.getrandbits(8) for _ in range(GAME_SIZE))
    x27 = x[27]
    for n in range(31):
        if n == 27:
            continue            # the state keeps the cycle counter as an unknown of its own
        if based[n] == 1:
            st.x[n] = env.X28 + BV(x[n], 64) if n != 28 else env.X28
        elif based[n] == 2:
            st.x[n] = env.X29
        else:
            st.x[n] = BV(x[n], 64)
    st.v = [BV(q, 128) for q in v]
    st.flags = tuple(BV(flags >> k & 1, 1) for k in (3, 2, 1, 0))
    for off in range(CONTEXT_SIZE):
        st.ctx_init[off] = BV(context[off], 8)
    st.game = bytearray(game)
    st.subs = [(env.X27, BV(x27, 64)), (env.X28, BV(CONTEXT, 64)), (env.X29, BV(GAME, 64))]
    raw = struct.pack('<I31s5x', word, bytes(based)) + struct.pack('<31QQ', *x, flags << 28)
    raw += b''.join(q.to_bytes(16, 'little') for q in v) + context + game
    return raw, st


def compare(word, st, out):
    """What differs between the processor's state and a64.py's, as a list of words."""
    x = struct.unpack_from('<31Q', out, 0)
    nzcv, = struct.unpack_from('<Q', out, 248)
    v = [int.from_bytes(out[256 + 16 * n:272 + 16 * n], 'little') for n in range(32)]
    context = out[768:768 + CONTEXT_SIZE]
    game = out[768 + CONTEXT_SIZE:768 + CONTEXT_SIZE + GAME_SIZE]
    bad = []
    unknown = []

    def same(name, term, real):
        n = st.number(term)
        if n is None:
            unknown.append((term, real))
        elif n != real:
            bad.append(f'{name}: the processor {real:#x}, a64.py {n:#x}')
    for n in range(31):
        same(f'x{n}', st.x[n], x[n])
    for n in range(32):
        same(f'v{n}', st.v[n], v[n])
    for k, name in enumerate('nzcv'):
        same(name, st.flags[k], nzcv >> (31 - k) & 1)
    for off in range(CONTEXT_SIZE):
        b = st.ctx.get(off)
        if b is None:
            b = st.ctx_init[off]
        same(f'context byte {off:#x}', b, context[off])
    if bytes(st.game) != game:
        bad.append('the game\'s memory')
    if unknown and not bad:
        # results a64.py does not compute: is there any value for them that fits what the processor did?
        s = z3.Solver()
        for term, real in unknown:
            s.add(z3.substitute(term, *st.subs) == BV(real, term.size()))
        if s.check() != z3.sat:
            bad.append('a result that is not computed sits in other bits or another register than a64.py says')
    return bad, bool(unknown)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('files', nargs='+')
    ap.add_argument('--cases', type=int, default=4)
    ap.add_argument('--cc', default='aarch64-linux-gnu-gcc')
    ap.add_argument('--runner', default='qemu-aarch64 -L /usr/aarch64-linux-gnu')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--show', type=int, default=12, help='how many differences to print')
    args = ap.parse_args()

    words = set()
    for f in args.files:
        words.update(words_of(f))
    stats = collections.Counter()
    tests = []
    for word in sorted(words):
        insn = a64.decode(word)
        if insn is None:
            stats['instructions a64.py does not know (blocks with them are left alone)'] += 1
            continue
        if insn.ctl is not None:
            stats['jumps (followed by the prover, not run here)'] += 1
            continue
        rng = random.Random(args.seed * 0x100000000 + word)
        made = 0
        for _ in range(args.cases * 4):
            try:
                case = make_case(word, insn, rng)
                if case is None:
                    break
                raw, st = case
                insn.sem(st)
            except Unsupported:
                continue        # this start leads outside the test's memory: another one
            tests.append((word, insn, raw, st))
            made += 1
            if made == args.cases:
                break
        stats['instructions tried' if made else 'instructions that the prover refuses in any block (a form of memory access)'] += 1
    with tempfile.TemporaryDirectory(prefix='bird-kept-selftest-') as name:
        d = Path(name)
        subprocess.run([args.cc, '-O1', '-static', str(HERE / 'selftest.c'), '-o', str(d / 'selftest')], check=True)
        (d / 'in').write_bytes(b''.join(t[2] for t in tests))
        subprocess.run([*shlex.split(args.runner), str(d / 'selftest'), str(d / 'in'), str(d / 'out')], check=True)
        out = (d / 'out').read_bytes()
    size = 768 + CONTEXT_SIZE + GAME_SIZE
    if len(out) != size * len(tests):
        sys.exit('selftest.c did not answer every case')
    wrong = collections.OrderedDict()
    for k, (word, insn, raw, st) in enumerate(tests):
        bad, unknown = compare(word, st, out[k * size:(k + 1) * size])
        stats['cases'] += 1
        stats['cases with a result that is not computed'] += unknown
        if bad:
            wrong.setdefault(word, (insn.name, bad))
    for word, (name, bad) in list(wrong.items())[:args.show]:
        print(f'{word:08x} {name}: {"; ".join(bad[:3])}')
    for k, n in sorted(stats.items()):
        print(f'  {n:8} {k}')
    print(f'{stats["instructions tried"] - len(wrong)} of {stats["instructions tried"]} instructions do what a64.py says')
    raise SystemExit(bool(wrong))


if __name__ == '__main__':
    main()
