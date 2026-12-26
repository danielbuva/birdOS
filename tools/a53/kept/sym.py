"""A machine state made of solver terms, for running translated code without numbers.

Two runs share one Env: the same unknowns for the console's registers in memory, the game's
memory, the cycle counter and the results of floating point work. Floating point instructions
are not computed: the same instruction on the same inputs gives the same term, and nothing else
is taken as equal. That keeps every bit of a result as the quick code has it.
"""
import z3
from a64 import BV, zx, lo


class Unsupported(Exception):
    pass


class Env:
    def __init__(self):
        self.X27 = z3.BitVec('x27', 64)
        self.X28 = z3.BitVec('x28', 64)
        self.X29 = z3.BitVec('x29', 64)
        self.G = z3.DeclareSort('G')
        self.G0 = z3.Const('g0', self.G)
        self.ctx0 = {}
        self.ufs = {}
        self.fresh_count = 0
        self._special = {self.X28.get_id(), self.X29.get_id()}
        self._mentions = {}

    def base(self, off):
        b = self.ctx0.get(off)
        if b is None:
            b = self.ctx0[off] = z3.BitVec(f'c{off:+x}', 8)
        return b

    def fresh(self, name, n):
        self.fresh_count += 1
        return z3.BitVec(f'{name}!{self.fresh_count}', n)

    def uf(self, name, args, out):
        f = self.ufs.get(name)
        if f is None:
            sorts = [a.sort() for a in args] + [out if not isinstance(out, int) else z3.BitVecSort(out)]
            f = self.ufs[name] = z3.Function(name, *sorts)
        return f(*args)

    def mentions_base(self, t):
        """Does the term contain x28 or x29?"""
        key = t.get_id()
        r = self._mentions.get(key)
        if r is None:
            if key in self._special:
                r = True
            else:
                r = any(self.mentions_base(c) for c in t.children())
            self._mentions[key] = r
        return r


class State:
    def __init__(self, env, name):
        self.env = env
        self.name = name
        self.x = [env.fresh(f'{name}.x{i}', 64) for i in range(31)]
        self.x[27], self.x[28], self.x[29] = env.X27, env.X28, env.X29
        self.sp = z3.BitVec('sp', 64)
        self.v = [env.fresh(f'{name}.v{i}', 128) for i in range(32)]
        self.flags = tuple(env.fresh(f'{name}.{f}', 1) for f in 'nzcv')
        self.ctx = {}
        self.ctx_init = {}         # bytes that start as something else than the shared unknowns
        self.g = env.G0
        self.read_first = set()    # context bytes read before this run wrote them
        self.events = 0

    def copy(self, name=None):
        s = State.__new__(State)
        s.env, s.name = self.env, name or self.name
        s.x, s.v, s.sp, s.flags = list(self.x), list(self.v), self.sp, self.flags
        s.ctx, s.ctx_init, s.g = dict(self.ctx), dict(self.ctx_init), self.g
        s.read_first, s.events = set(self.read_first), self.events
        return s

    # registers
    def rg(self, n, bits_, sp=False):
        if n == 31:
            return lo(self.sp, bits_) if sp else BV(0, bits_)
        return lo(self.x[n], bits_)

    def wg(self, n, bits_, val, sp=False):
        if n == 31:
            if sp:
                raise Unsupported('write to sp')
            return
        if n in (28, 29):
            raise Unsupported(f'write to x{n}')
        self.x[n] = zx(val, 64)

    def rv(self, n, bits_):
        return lo(self.v[n], bits_)

    def wv(self, n, bits_, val):
        self.v[n] = zx(val, 128)

    def uf(self, name, args, out):
        return self.env.uf(name, args, out)

    # memory
    def ctx_byte(self, off):
        b = self.ctx.get(off)
        if b is None:
            self.read_first.add(off)
            b = self.ctx_init.get(off)
            if b is None:
                b = self.env.base(off)
        return b

    def where(self, addr):
        d = z3.simplify(addr - self.env.X28)
        if z3.is_bv_value(d):
            v = d.as_signed_long()
            return 'ctx', v
        d = z3.simplify(addr - self.env.X29)
        if not self.env.mentions_base(d):
            return 'guest', d
        raise Unsupported('memory access that is neither the context nor the game')

    def load(self, addr, nbytes):
        kind, off = self.where(addr)
        if kind == 'ctx':
            if not -0x1000 < off < 0x1c0 - nbytes + 1 or off < 0:
                raise Unsupported(f'context offset {off}')
            parts = [self.ctx_byte(off + k) for k in range(nbytes)]
            return z3.Concat(*reversed(parts)) if nbytes > 1 else parts[0]
        self.events += 1
        value = self.env.uf(f'gload{nbytes}', [self.g, off], nbytes * 8)
        self.g = self.env.uf(f'gtouch{nbytes}', [self.g, off], self.env.G)
        return value

    def store(self, addr, nbytes, val):
        kind, off = self.where(addr)
        if kind == 'ctx':
            if off < 0 or off + nbytes > 0x1c0:
                raise Unsupported(f'context offset {off}')
            for k in range(nbytes):
                self.ctx[off + k] = z3.Extract(8 * k + 7, 8 * k, val)
            return
        self.events += 1
        self.g = self.env.uf(f'gstore{nbytes}', [self.g, off, val], self.env.G)

    def slot(self, off, nbytes):
        """The context's bytes as one value, without counting as a read."""
        parts = []
        for k in range(nbytes):
            b = self.ctx.get(off + k)
            if b is None:
                b = self.ctx_init.get(off + k)
            if b is None:
                b = self.env.base(off + k)
            parts.append(b)
        return z3.Concat(*reversed(parts)) if nbytes > 1 else parts[0]
