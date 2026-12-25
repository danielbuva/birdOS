"""The A64 instructions that Flycast's translator emits: their fields, the registers they
read and write, and their meaning as solver terms.

One decoder serves the tool that makes kept code and the one that proves it, so that both
see an instruction the same way. It is checked against Capstone (which registers) and
against instructions really run (what they compute): see selftest.py. An instruction that
is not listed here is not decoded, and a block with such an instruction is left alone.
"""
import z3

MASK64 = (1 << 64) - 1


class Reg:
    """A register an instruction names. cls: 'g' general, 'v' vector. acc: 'r' read, 'w' written whole,
    'm' read and written. pos: where its five bits are. bits: the width used. sp: 31 means the stack pointer."""
    __slots__ = ('cls', 'n', 'acc', 'pos', 'bits', 'sp')

    def __init__(self, cls, n, acc, pos, bits, sp=False):
        self.cls, self.n, self.acc, self.pos, self.bits, self.sp = cls, n, acc, pos, bits, sp

    def __repr__(self):
        return f'{self.cls}{self.n}:{self.acc}{self.bits}'


class Insn:
    __slots__ = ('word', 'name', 'ops', 'sem', 'mem', 'reads_flags', 'writes_flags', 'ctl', 'target', 'cond', 'pure', 'info')

    def __init__(self, word, name):
        self.word, self.name = word, name
        self.ops = []
        self.sem = None
        self.mem = None            # ('load'|'store', size in bytes, base Reg, None | offset int | index Reg, ...)
        self.reads_flags = self.writes_flags = False
        self.ctl = None            # 'b', 'bl', 'bcond', 'cbz', 'cbnz', 'tbz', 'tbnz', 'br', 'blr', 'ret'
        self.target = None         # branch offset in bytes
        self.cond = None
        self.pure = True           # no effect besides the registers and flags it writes
        self.info = {}

    def reads(self, cls):
        return [o.n for o in self.ops if o.cls == cls and o.acc in 'rm' and not (cls == 'g' and o.n == 31)]

    def writes(self, cls):
        return [o.n for o in self.ops if o.cls == cls and o.acc in 'wm' and not (cls == 'g' and o.n == 31)]

    def renamed(self, mapping):
        """The same instruction with other registers. mapping: (cls, old) -> new, by position of the operand."""
        w = self.word
        for i, o in enumerate(self.ops):
            new = mapping.get((i, o.cls, o.n))
            if new is None or (o.cls == 'g' and o.n == 31):
                continue
            w = (w & ~(31 << o.pos)) | (new << o.pos)
        return w


def bits(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


def sext(v, n):
    return v - (1 << n) if v >> (n - 1) & 1 else v


def BV(v, n):
    return z3.BitVecVal(v, n)


def zx(x, n):
    return x if x.size() == n else z3.ZeroExt(n - x.size(), x)


def sx(x, n):
    return x if x.size() == n else z3.SignExt(n - x.size(), x)


def lo(x, n):
    return x if x.size() == n else z3.Extract(n - 1, 0, x)


def b1(cond):
    return z3.If(cond, BV(1, 1), BV(0, 1))


def add_with_carry(x, y, cin):
    """x, y of the same width, cin one bit. Result and the four flags as one-bit vectors."""
    n = x.size()
    wide = zx(x, n + 1) + zx(y, n + 1) + zx(cin, n + 1)
    r = z3.Extract(n - 1, 0, wide)
    c = z3.Extract(n, n, wide)
    sxb, syb, srb = z3.Extract(n - 1, n - 1, x), z3.Extract(n - 1, n - 1, y), z3.Extract(n - 1, n - 1, r)
    v = (~(sxb ^ syb)) & (sxb ^ srb)
    return r, (srb, b1(r == 0), c, v)


def logic_flags(r):
    n = r.size()
    return (z3.Extract(n - 1, n - 1, r), b1(r == 0), BV(0, 1), BV(0, 1))


def cond_holds(cond, f):
    n, z, c, v = f
    base = cond >> 1
    one = BV(1, 1)
    if base == 0: r = z == one
    elif base == 1: r = c == one
    elif base == 2: r = n == one
    elif base == 3: r = v == one
    elif base == 4: r = z3.And(c == one, z == BV(0, 1))
    elif base == 5: r = n == v
    elif base == 6: r = z3.And(n == v, z == BV(0, 1))
    else: r = z3.BoolVal(True)
    if cond & 1 and cond != 15:
        r = z3.Not(r)
    return r


def ror(x, s):
    return z3.RotateRight(x, s) if s else x


def shifted(x, kind, amount):
    if amount == 0:
        return x
    n = x.size()
    a = BV(amount, n)
    if kind == 0: return x << a
    if kind == 1: return z3.LShR(x, a)
    if kind == 2: return x >> a
    return z3.RotateRight(x, amount)


def decode_bit_masks(N, imms, immr, datasize):
    combined = (N << 6) | (~imms & 0x3f)
    length = combined.bit_length() - 1
    if length < 1:
        return None
    levels = (1 << length) - 1
    s, r = imms & levels, immr & levels
    esize = 1 << length
    d = (s - r) & levels
    welem = (1 << (s + 1)) - 1
    telem = (1 << (d + 1)) - 1
    if s == levels:
        return None

    def rep(e):
        e = ((e >> r) | (e << (esize - r))) & ((1 << esize) - 1) if r else e
        out = 0
        for i in range(datasize // esize):
            out |= e << (i * esize)
        return out

    def rep_plain(e):
        out = 0
        for i in range(datasize // esize):
            out |= e << (i * esize)
        return out
    return rep(welem), rep_plain(telem)


COND_NAMES = ['eq', 'ne', 'hs', 'lo', 'mi', 'pl', 'vs', 'vc', 'hi', 'ls', 'ge', 'lt', 'gt', 'le', 'al', 'nv']


def G(n, acc, pos, width, sp=False):
    return Reg('g', n, acc, pos, width, sp)


def V(n, acc, pos, width):
    return Reg('v', n, acc, pos, width)


# ---------------------------------------------------------------- integer

def d_addsub_imm(w):
    sf, op, S, sh, imm12, rn, rd = bits(w, 31, 31), bits(w, 30, 30), bits(w, 29, 29), bits(w, 22, 22), bits(w, 21, 10), bits(w, 9, 5), bits(w, 4, 0)
    if bits(w, 23, 23):
        return None
    n = 64 if sf else 32
    imm = imm12 << (12 if sh else 0)
    i = Insn(w, ('sub' if op else 'add') + ('s' if S else '') + '_imm')
    i.ops = [G(rd, 'w', 0, n, sp=not S), G(rn, 'r', 5, n, sp=True)]
    i.writes_flags = bool(S)
    i.info = dict(imm=imm, sub=op, S=S, n=n)

    def sem(st):
        a = st.rg(rn, n, sp=True)
        if op:
            r, f = add_with_carry(a, BV(~imm & ((1 << n) - 1), n), BV(1, 1))
        else:
            r, f = add_with_carry(a, BV(imm, n), BV(0, 1))
        if S:
            st.flags = f
        st.wg(rd, n, r, sp=not S)
    i.sem = sem
    return i


def d_logical_imm(w):
    sf, opc, N, immr, imms, rn, rd = bits(w, 31, 31), bits(w, 30, 29), bits(w, 22, 22), bits(w, 21, 16), bits(w, 15, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    if not sf and N:
        return None
    masks = decode_bit_masks(N, imms, immr, n)
    if masks is None:
        return None
    imm = masks[0]
    i = Insn(w, ['and', 'orr', 'eor', 'ands'][opc] + '_imm')
    i.ops = [G(rd, 'w', 0, n, sp=opc != 3), G(rn, 'r', 5, n)]
    i.writes_flags = opc == 3
    i.info = dict(imm=imm, n=n)

    def sem(st):
        a = st.rg(rn, n)
        m = BV(imm, n)
        r = [a & m, a | m, a ^ m, a & m][opc]
        if opc == 3:
            st.flags = logic_flags(r)
        st.wg(rd, n, r, sp=opc != 3)
    i.sem = sem
    return i


def d_movewide(w):
    sf, opc, hw, imm16, rd = bits(w, 31, 31), bits(w, 30, 29), bits(w, 22, 21), bits(w, 20, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    if opc == 1 or (not sf and hw > 1):
        return None
    pos = hw * 16
    i = Insn(w, ['movn', None, 'movz', 'movk'][opc])
    i.ops = [G(rd, 'm' if opc == 3 else 'w', 0, n)]
    i.info = dict(imm=imm16, shift=pos, n=n)

    def sem(st):
        if opc == 3:
            old = st.rg(rd, n)
            r = (old & BV(~(0xffff << pos) & ((1 << n) - 1), n)) | BV(imm16 << pos, n)
        elif opc == 2:
            r = BV(imm16 << pos, n)
        else:
            r = BV(~(imm16 << pos) & ((1 << n) - 1), n)
        st.wg(rd, n, r)
    i.sem = sem
    return i


def d_bitfield(w):
    sf, opc, N, immr, imms, rn, rd = bits(w, 31, 31), bits(w, 30, 29), bits(w, 22, 22), bits(w, 21, 16), bits(w, 15, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    if opc == 3 or N != sf or (not sf and (immr > 31 or imms > 31)):
        return None
    masks = decode_bit_masks(N, imms, immr, n)
    if masks is None:
        # imms == all ones is legal for bitfields: compute directly
        levels = n - 1
        s, r = imms & levels, immr & levels
        welem = (1 << (s + 1)) - 1
        wmask = ((welem >> r) | (welem << (n - r))) & ((1 << n) - 1) if r else welem
        tmask = (1 << (((s - r) & levels) + 1)) - 1
    else:
        wmask, tmask = masks
    i = Insn(w, ['sbfm', 'bfm', 'ubfm'][opc])
    i.ops = [G(rd, 'm' if opc == 1 else 'w', 0, n), G(rn, 'r', 5, n)]
    i.info = dict(immr=immr, imms=imms, n=n)

    def sem(st):
        src = st.rg(rn, n)
        rot = ror(src, immr)
        full = (1 << n) - 1
        if opc == 1:
            dst = st.rg(rd, n)
            bot = (dst & BV(~wmask & full, n)) | (rot & BV(wmask, n))
            r = (dst & BV(~tmask & full, n)) | (bot & BV(tmask, n))
        else:
            bot = rot & BV(wmask, n)
            if opc == 0:
                sign = z3.Extract(imms, imms, src)
                top = z3.If(sign == BV(1, 1), BV(full, n), BV(0, n))
                r = (top & BV(~tmask & full, n)) | (bot & BV(tmask, n))
            else:
                r = bot & BV(tmask, n)
        st.wg(rd, n, r)
    i.sem = sem
    return i


def d_extr(w):
    sf, N, rm, imms, rn, rd = bits(w, 31, 31), bits(w, 22, 22), bits(w, 20, 16), bits(w, 15, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    if N != sf or bits(w, 30, 29) or bits(w, 21, 21) or (not sf and imms > 31):
        return None
    i = Insn(w, 'extr')
    i.ops = [G(rd, 'w', 0, n), G(rn, 'r', 5, n), G(rm, 'r', 16, n)]

    def sem(st):
        hi_, lo_ = st.rg(rn, n), st.rg(rm, n)
        cat = z3.Concat(hi_, lo_)
        st.wg(rd, n, z3.Extract(imms + n - 1, imms, cat))
    i.sem = sem
    return i


def d_logical_reg(w):
    sf, opc, sh, N, rm, imm6, rn, rd = bits(w, 31, 31), bits(w, 30, 29), bits(w, 23, 22), bits(w, 21, 21), bits(w, 20, 16), bits(w, 15, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    if not sf and imm6 > 31:
        return None
    i = Insn(w, ['and', 'orr', 'eor', 'ands'][opc] + ('n' if N else '') + '_reg')
    i.ops = [G(rd, 'w', 0, n), G(rn, 'r', 5, n), G(rm, 'r', 16, n)]
    i.writes_flags = opc == 3
    i.info = dict(shift=(sh, imm6), n=n, N=N, opc=opc)

    def sem(st):
        a = st.rg(rn, n)
        b = shifted(st.rg(rm, n), sh, imm6)
        if N:
            b = ~b
        r = [a & b, a | b, a ^ b, a & b][opc]
        if opc == 3:
            st.flags = logic_flags(r)
        st.wg(rd, n, r)
    i.sem = sem
    return i


def d_addsub_reg(w):
    sf, op, S, sh, rm, imm6, rn, rd = bits(w, 31, 31), bits(w, 30, 30), bits(w, 29, 29), bits(w, 23, 22), bits(w, 20, 16), bits(w, 15, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    if sh == 3 or (not sf and imm6 > 31):
        return None
    i = Insn(w, ('sub' if op else 'add') + ('s' if S else '') + '_reg')
    i.ops = [G(rd, 'w', 0, n), G(rn, 'r', 5, n), G(rm, 'r', 16, n)]
    i.writes_flags = bool(S)
    i.info = dict(shift=(sh, imm6), n=n)

    def sem(st):
        a = st.rg(rn, n)
        b = shifted(st.rg(rm, n), sh, imm6)
        r, f = add_with_carry(a, ~b, BV(1, 1)) if op else add_with_carry(a, b, BV(0, 1))
        if S:
            st.flags = f
        st.wg(rd, n, r)
    i.sem = sem
    return i


def d_addsub_ext(w):
    sf, op, S, rm, option, imm3, rn, rd = bits(w, 31, 31), bits(w, 30, 30), bits(w, 29, 29), bits(w, 20, 16), bits(w, 15, 13), bits(w, 12, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    if imm3 > 4 or bits(w, 23, 22):
        return None
    src_bits = [8, 16, 32, 64][option & 3]
    i = Insn(w, ('sub' if op else 'add') + ('s' if S else '') + '_ext')
    i.ops = [G(rd, 'w', 0, n, sp=not S), G(rn, 'r', 5, n, sp=True), G(rm, 'r', 16, 64 if (option & 3) == 3 else 32)]
    i.writes_flags = bool(S)

    def sem(st):
        a = st.rg(rn, n, sp=True)
        m = st.rg(rm, 64)
        part = lo(m, min(src_bits, n))
        b = (sx if option & 4 else zx)(part, n)
        if imm3:
            b = b << BV(imm3, n)
        r, f = add_with_carry(a, ~b, BV(1, 1)) if op else add_with_carry(a, b, BV(0, 1))
        if S:
            st.flags = f
        st.wg(rd, n, r, sp=not S)
    i.sem = sem
    return i


def d_adc(w):
    sf, op, S, rm, rn, rd = bits(w, 31, 31), bits(w, 30, 30), bits(w, 29, 29), bits(w, 20, 16), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    i = Insn(w, ('sbc' if op else 'adc') + ('s' if S else ''))
    i.ops = [G(rd, 'w', 0, n), G(rn, 'r', 5, n), G(rm, 'r', 16, n)]
    i.reads_flags = True
    i.writes_flags = bool(S)

    def sem(st):
        a, b = st.rg(rn, n), st.rg(rm, n)
        r, f = add_with_carry(a, ~b if op else b, st.flags[2])
        if S:
            st.flags = f
        st.wg(rd, n, r)
    i.sem = sem
    return i


def d_csel(w):
    sf, op, S, rm, cond, op2, rn, rd = bits(w, 31, 31), bits(w, 30, 30), bits(w, 29, 29), bits(w, 20, 16), bits(w, 15, 12), bits(w, 11, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    if S or op2 > 1:
        return None
    i = Insn(w, ['csel', 'csinc', 'csinv', 'csneg'][op * 2 + op2])
    i.ops = [G(rd, 'w', 0, n), G(rn, 'r', 5, n), G(rm, 'r', 16, n)]
    i.reads_flags = True
    i.cond = cond

    def sem(st):
        a, b = st.rg(rn, n), st.rg(rm, n)
        if op == 0 and op2 == 1: b = b + BV(1, n)
        elif op == 1 and op2 == 0: b = ~b
        elif op == 1 and op2 == 1: b = -b
        st.wg(rd, n, z3.If(cond_holds(cond, st.flags), a, b))
    i.sem = sem
    return i


def d_dp2(w):
    sf, rm, opcode, rn, rd = bits(w, 31, 31), bits(w, 20, 16), bits(w, 15, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    names = {2: 'udiv', 3: 'sdiv', 8: 'lslv', 9: 'lsrv', 10: 'asrv', 11: 'rorv'}
    if opcode not in names or bits(w, 29, 29):
        return None
    i = Insn(w, names[opcode])
    i.ops = [G(rd, 'w', 0, n), G(rn, 'r', 5, n), G(rm, 'r', 16, n)]

    def sem(st):
        a, b = st.rg(rn, n), st.rg(rm, n)
        if opcode == 2:
            r = z3.If(b == 0, BV(0, n), z3.UDiv(a, b))
        elif opcode == 3:
            r = z3.If(b == 0, BV(0, n), a / b)
        else:
            amount = b & BV(n - 1, n)
            r = [a << amount, z3.LShR(a, amount), a >> amount, z3.RotateRight(a, amount)][opcode - 8]
        st.wg(rd, n, r)
    i.sem = sem
    return i


def d_dp1(w):
    sf, opcode, rn, rd = bits(w, 31, 31), bits(w, 15, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    if bits(w, 20, 16) or bits(w, 29, 29):
        return None
    names = {0: 'rbit', 1: 'rev16', 2: 'rev32' if sf else 'rev', 3: 'rev' if sf else None, 4: 'clz'}
    if names.get(opcode) is None:
        return None
    i = Insn(w, names[opcode])
    i.ops = [G(rd, 'w', 0, n), G(rn, 'r', 5, n)]

    def sem(st):
        a = st.rg(rn, n)
        by = [z3.Extract(8 * k + 7, 8 * k, a) for k in range(n // 8)]
        if opcode == 0:
            r = z3.Concat(*[z3.Extract(k, k, a) for k in range(n)])
        elif opcode == 1:
            r = z3.Concat(*[by[k ^ 1] for k in reversed(range(n // 8))])
        elif names[opcode] == 'rev32':
            r = z3.Concat(*[by[k ^ 3] for k in reversed(range(n // 8))])
        elif names[opcode] == 'rev':
            r = z3.Concat(*by)
        else:
            r = BV(n, n)
            for k in range(n):
                r = z3.If(z3.Extract(k, k, a) == BV(1, 1), BV(n - 1 - k, n), r)
        st.wg(rd, n, r)
    i.sem = sem
    return i


def d_dp3(w):
    sf, op31, rm, o0, ra, rn, rd = bits(w, 31, 31), bits(w, 23, 21), bits(w, 20, 16), bits(w, 15, 15), bits(w, 14, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    if bits(w, 30, 29):
        return None
    if op31 == 0:
        i = Insn(w, 'msub' if o0 else 'madd')
        i.ops = [G(rd, 'w', 0, n), G(rn, 'r', 5, n), G(rm, 'r', 16, n), G(ra, 'r', 10, n)]

        def sem(st):
            p = st.rg(rn, n) * st.rg(rm, n)
            acc = st.rg(ra, n)
            st.wg(rd, n, acc - p if o0 else acc + p)
    elif op31 in (1, 5) and sf:
        i = Insn(w, ('u' if op31 == 5 else 's') + ('msubl' if o0 else 'maddl'))
        i.ops = [G(rd, 'w', 0, 64), G(rn, 'r', 5, 32), G(rm, 'r', 16, 32), G(ra, 'r', 10, 64)]
        ext = zx if op31 == 5 else sx

        def sem(st):
            p = ext(st.rg(rn, 32), 64) * ext(st.rg(rm, 32), 64)
            acc = st.rg(ra, 64)
            st.wg(rd, 64, acc - p if o0 else acc + p)
    elif op31 in (2, 6) and sf and not o0 and ra == 31:
        i = Insn(w, 'umulh' if op31 == 6 else 'smulh')
        i.ops = [G(rd, 'w', 0, 64), G(rn, 'r', 5, 64), G(rm, 'r', 16, 64)]
        ext = zx if op31 == 6 else sx

        def sem(st):
            p = ext(st.rg(rn, 64), 128) * ext(st.rg(rm, 64), 128)
            st.wg(rd, 64, z3.Extract(127, 64, p))
    else:
        return None
    i.sem = sem
    return i


# ---------------------------------------------------------------- branches

def d_b(w):
    i = Insn(w, 'bl' if w >> 31 else 'b')
    i.ctl = i.name
    i.target = sext(bits(w, 25, 0), 26) * 4
    i.pure = False
    return i


def d_bcond(w):
    if bits(w, 4, 4):
        return None
    i = Insn(w, 'bcond')
    i.ctl = 'bcond'
    i.cond = bits(w, 3, 0)
    i.target = sext(bits(w, 23, 5), 19) * 4
    i.reads_flags = True
    i.pure = False
    return i


def d_cbz(w):
    sf, op, rt = bits(w, 31, 31), bits(w, 24, 24), bits(w, 4, 0)
    i = Insn(w, 'cbnz' if op else 'cbz')
    i.ctl = i.name
    i.ops = [G(rt, 'r', 0, 64 if sf else 32)]
    i.target = sext(bits(w, 23, 5), 19) * 4
    i.pure = False
    return i


def d_tbz(w):
    b5, op, b40, rt = bits(w, 31, 31), bits(w, 24, 24), bits(w, 23, 19), bits(w, 4, 0)
    i = Insn(w, 'tbnz' if op else 'tbz')
    i.ctl = i.name
    i.ops = [G(rt, 'r', 0, 64 if b5 else 32)]
    i.info = dict(bit=b5 << 5 | b40)
    i.target = sext(bits(w, 18, 5), 14) * 4
    i.pure = False
    return i


def d_br(w):
    opc, rn = bits(w, 22, 21), bits(w, 9, 5)
    if opc > 2:
        return None
    i = Insn(w, ['br', 'blr', 'ret'][opc])
    i.ctl = i.name
    i.ops = [G(rn, 'r', 5, 64)]
    i.pure = False
    return i


# ---------------------------------------------------------------- memory

def _mem_sem(i, size, V_, opc, rt, addr_of, post=None):
    """size: log2 bytes for general registers; for vector registers the size is given by size and opc."""
    if V_:
        nbytes = {(0, 1): 1, (1, 1): 2, (2, 1): 4, (3, 1): 8, (0, 3): 16, (0, 0): 1, (1, 0): 2, (2, 0): 4, (3, 0): 8, (0, 2): 16}.get((size, opc))
        if nbytes is None:
            return False
        load = bool(opc & 1)
        i.ops.insert(0, V(rt, 'w' if load else 'r', 0, nbytes * 8))
        i.mem = ('load' if load else 'store', nbytes)

        def sem(st):
            a = addr_of(st)
            if load:
                st.wv(rt, nbytes * 8, st.load(a, nbytes))
            else:
                st.store(a, nbytes, st.rv(rt, nbytes * 8))
            if post:
                post(st)
    else:
        nbytes = 1 << size
        if opc == 0:
            i.ops.insert(0, G(rt, 'r', 0, 64 if size == 3 else 32))
            i.mem = ('store', nbytes)

            def sem(st):
                st.store(addr_of(st), nbytes, lo(st.rg(rt, 64), nbytes * 8))
                if post:
                    post(st)
        elif opc == 1:
            i.ops.insert(0, G(rt, 'w', 0, 64 if size == 3 else 32))
            i.mem = ('load', nbytes)

            def sem(st):
                a = addr_of(st)
                v = st.load(a, nbytes)
                if post:
                    post(st)
                st.wg(rt, 64 if size == 3 else 32, zx(v, 64 if size == 3 else 32))
        else:
            # sign-extending loads: opc 2 to 64 bits, opc 3 to 32 bits
            if size == 3 or (size == 2 and opc == 3):
                return False
            to = 64 if opc == 2 else 32
            i.ops.insert(0, G(rt, 'w', 0, to))
            i.mem = ('load', nbytes)
            i.info['signed'] = True

            def sem(st):
                a = addr_of(st)
                v = st.load(a, nbytes)
                if post:
                    post(st)
                st.wg(rt, to, sx(v, to))
    i.sem = sem
    i.pure = False
    return True


def d_ldst_uimm(w):
    size, V_, opc, imm12, rn, rt = bits(w, 31, 30), bits(w, 26, 26), bits(w, 23, 22), bits(w, 21, 10), bits(w, 9, 5), bits(w, 4, 0)
    scale = size if not V_ else {(0, 3): 4, (0, 2): 4}.get((size, opc), size)
    off = imm12 << scale
    i = Insn(w, 'ldst_imm')
    i.ops = [G(rn, 'r', 5, 64, sp=True)]
    i.info = dict(offset=off, form='uimm')
    if not _mem_sem(i, size, V_, opc, rt, lambda st: st.rg(rn, 64, sp=True) + BV(off, 64)):
        return None
    return i


def d_ldst_unscaled(w):
    size, V_, opc, imm9, kind, rn, rt = bits(w, 31, 30), bits(w, 26, 26), bits(w, 23, 22), bits(w, 20, 12), bits(w, 11, 10), bits(w, 9, 5), bits(w, 4, 0)
    off = sext(imm9, 9)
    if kind == 2:
        return None
    i = Insn(w, 'ldst_imm')
    wb = kind in (1, 3)
    i.ops = [G(rn, 'm' if wb else 'r', 5, 64, sp=True)]
    i.info = dict(offset=off, form=['unscaled', 'post', None, 'pre'][kind])
    if wb and rn == rt and not V_:
        return None
    if kind == 1:
        addr = lambda st: st.rg(rn, 64, sp=True)
        post = lambda st: st.wg(rn, 64, st.rg(rn, 64, sp=True) + BV(off & MASK64, 64), sp=True)
    elif kind == 3:
        addr = lambda st: st.rg(rn, 64, sp=True) + BV(off & MASK64, 64)
        post = lambda st: st.wg(rn, 64, st.rg(rn, 64, sp=True) + BV(off & MASK64, 64), sp=True)
    else:
        addr = lambda st: st.rg(rn, 64, sp=True) + BV(off & MASK64, 64)
        post = None
    if not _mem_sem(i, size, V_, opc, rt, addr, post):
        return None
    return i


def d_ldst_reg(w):
    size, V_, opc, rm, option, S, rn, rt = bits(w, 31, 30), bits(w, 26, 26), bits(w, 23, 22), bits(w, 20, 16), bits(w, 15, 13), bits(w, 12, 12), bits(w, 9, 5), bits(w, 4, 0)
    if option not in (2, 3, 6, 7):
        return None
    scale = size if not V_ else {(0, 3): 4, (0, 2): 4}.get((size, opc), size)
    shift = scale if S else 0
    i = Insn(w, 'ldst_reg')
    i.ops = [G(rn, 'r', 5, 64, sp=True), G(rm, 'r', 16, 64 if option & 1 else 32)]
    i.info = dict(option=option, shift=shift, form='reg')

    def addr(st):
        m = st.rg(rm, 64)
        if option == 2: m = zx(lo(m, 32), 64)
        elif option == 6: m = sx(lo(m, 32), 64)
        if shift:
            m = m << BV(shift, 64)
        return st.rg(rn, 64, sp=True) + m
    if not _mem_sem(i, size, V_, opc, rt, addr):
        return None
    return i


# ---------------------------------------------------------------- floating point

def _fp_bits(ftype):
    return {0: 32, 1: 64}.get(ftype)


def d_fp2(w):
    ftype, rm, opcode, rn, rd = bits(w, 23, 22), bits(w, 20, 16), bits(w, 15, 12), bits(w, 9, 5), bits(w, 4, 0)
    n = _fp_bits(ftype)
    names = {0: 'fmul', 1: 'fdiv', 2: 'fadd', 3: 'fsub', 4: 'fmax', 5: 'fmin', 6: 'fmaxnm', 7: 'fminnm', 8: 'fnmul'}
    if n is None or opcode not in names:
        return None
    i = Insn(w, names[opcode])
    i.ops = [V(rd, 'w', 0, n), V(rn, 'r', 5, n), V(rm, 'r', 16, n)]

    def sem(st):
        st.wv(rd, n, st.uf(f'{names[opcode]}{n}', [st.rv(rn, n), st.rv(rm, n)], n))
    i.sem = sem
    return i


def d_fp1(w):
    ftype, opcode, rn, rd = bits(w, 23, 22), bits(w, 20, 15), bits(w, 9, 5), bits(w, 4, 0)
    n = _fp_bits(ftype)
    if n is None:
        return None
    names = {0: 'fmov', 1: 'fabs', 2: 'fneg', 3: 'fsqrt', 4: 'fcvt_s', 5: 'fcvt_d', 8: 'frintn', 9: 'frintp', 10: 'frintm', 11: 'frintz', 12: 'frinta', 14: 'frintx', 15: 'frinti'}
    if opcode not in names or (opcode == 4 and n == 32) or (opcode == 5 and n == 64):
        return None
    out = {4: 32, 5: 64}.get(opcode, n)
    i = Insn(w, names[opcode])
    i.ops = [V(rd, 'w', 0, out), V(rn, 'r', 5, n)]

    def sem(st):
        a = st.rv(rn, n)
        if opcode == 0: r = a
        elif opcode == 1: r = a & BV((1 << (n - 1)) - 1, n)
        elif opcode == 2: r = a ^ BV(1 << (n - 1), n)
        else: r = st.uf(f'{names[opcode]}{n}', [a], out)
        st.wv(rd, out, r)
    i.sem = sem
    return i


def d_fcmp(w):
    ftype, rm, rn, opc2 = bits(w, 23, 22), bits(w, 20, 16), bits(w, 9, 5), bits(w, 4, 0)
    n = _fp_bits(ftype)
    if n is None or opc2 not in (0, 8, 16, 24):
        return None
    zero = bool(opc2 & 8)
    if zero and rm:
        return None
    i = Insn(w, 'fcmpe' if opc2 & 16 else 'fcmp')
    i.ops = [V(rn, 'r', 5, n)] + ([] if zero else [V(rm, 'r', 16, n)])
    i.writes_flags = True

    def sem(st):
        b = BV(0, n) if zero else st.rv(rm, n)
        f = st.uf(f'{i.name}{n}', [st.rv(rn, n), b], 4)
        st.flags = tuple(z3.Extract(k, k, f) for k in (3, 2, 1, 0))
    i.sem = sem
    return i


def d_fmov_imm(w):
    ftype, imm8, rd = bits(w, 23, 22), bits(w, 20, 13), bits(w, 4, 0)
    n = _fp_bits(ftype)
    if n is None or bits(w, 9, 5):
        return None
    sign, b6, rest = imm8 >> 7, imm8 >> 6 & 1, imm8 & 0x3f
    if n == 32:
        value = sign << 31 | (b6 ^ 1) << 30 | (0x1f if b6 else 0) << 25 | rest << 19
    else:
        value = sign << 63 | (b6 ^ 1) << 62 | (0xff if b6 else 0) << 54 | rest << 48
    i = Insn(w, 'fmov_imm')
    i.ops = [V(rd, 'w', 0, n)]
    i.info = dict(value=value)

    def sem(st):
        st.wv(rd, n, BV(value, n))
    i.sem = sem
    return i


def d_fcsel(w):
    ftype, rm, cond, rn, rd = bits(w, 23, 22), bits(w, 20, 16), bits(w, 15, 12), bits(w, 9, 5), bits(w, 4, 0)
    n = _fp_bits(ftype)
    if n is None:
        return None
    i = Insn(w, 'fcsel')
    i.ops = [V(rd, 'w', 0, n), V(rn, 'r', 5, n), V(rm, 'r', 16, n)]
    i.reads_flags = True
    i.cond = cond

    def sem(st):
        st.wv(rd, n, z3.If(cond_holds(cond, st.flags), st.rv(rn, n), st.rv(rm, n)))
    i.sem = sem
    return i


def d_fp3(w):
    ftype, o1, rm, o0, ra, rn, rd = bits(w, 23, 22), bits(w, 21, 21), bits(w, 20, 16), bits(w, 15, 15), bits(w, 14, 10), bits(w, 9, 5), bits(w, 4, 0)
    n = _fp_bits(ftype)
    if n is None:
        return None
    name = ['fmadd', 'fmsub', 'fnmadd', 'fnmsub'][o1 * 2 + o0]
    i = Insn(w, name)
    i.ops = [V(rd, 'w', 0, n), V(rn, 'r', 5, n), V(rm, 'r', 16, n), V(ra, 'r', 10, n)]

    def sem(st):
        st.wv(rd, n, st.uf(f'{name}{n}', [st.rv(ra, n), st.rv(rn, n), st.rv(rm, n)], n))
    i.sem = sem
    return i


def d_fp_int(w):
    sf, ftype, rmode, opcode, rn, rd = bits(w, 31, 31), bits(w, 23, 22), bits(w, 20, 19), bits(w, 18, 16), bits(w, 9, 5), bits(w, 4, 0)
    n = 64 if sf else 32
    f = _fp_bits(ftype)
    if f is None:
        return None
    if rmode == 0 and opcode in (2, 3):
        name = 'ucvtf' if opcode == 3 else 'scvtf'
        i = Insn(w, name)
        i.ops = [V(rd, 'w', 0, f), G(rn, 'r', 5, n)]

        def sem(st):
            st.wv(rd, f, st.uf(f'{name}{n}to{f}', [st.rg(rn, n)], f))
    elif rmode == 3 and opcode in (0, 1):
        name = 'fcvtzu' if opcode == 1 else 'fcvtzs'
        i = Insn(w, name)
        i.ops = [G(rd, 'w', 0, n), V(rn, 'r', 5, f)]

        def sem(st):
            st.wg(rd, n, st.uf(f'{name}{f}to{n}', [st.rv(rn, f)], n))
    elif rmode == 0 and opcode in (6, 7) and n == f:
        to_fp = opcode == 7
        i = Insn(w, 'fmov_gv' if to_fp else 'fmov_vg')
        i.ops = [V(rd, 'w', 0, f), G(rn, 'r', 5, n)] if to_fp else [G(rd, 'w', 0, n), V(rn, 'r', 5, f)]

        def sem(st):
            if to_fp:
                st.wv(rd, f, st.rg(rn, n))
            else:
                st.wg(rd, n, st.rv(rn, f))
    else:
        return None
    i.sem = sem
    return i


# ---------------------------------------------------------------- vectors (only what the translator uses)

def d_vec_elem(w):
    """fmul and fmla of four singles by one lane."""
    Q, U, sz, L, M, rm, opcode, H, rn, rd = bits(w, 30, 30), bits(w, 29, 29), bits(w, 22, 22), bits(w, 21, 21), bits(w, 20, 20), bits(w, 19, 16), bits(w, 15, 12), bits(w, 11, 11), bits(w, 9, 5), bits(w, 4, 0)
    if sz or U or opcode not in (1, 9) or not Q or bits(w, 23, 23) != 1:
        return None
    index = H << 1 | L
    rm |= M << 4
    name = 'fmla_e' if opcode == 1 else 'fmul_e'
    i = Insn(w, name)
    i.ops = [V(rd, 'm' if opcode == 1 else 'w', 0, 128), V(rn, 'r', 5, 128), V(rm, 'r', 16, 128)]
    i.info = dict(index=index)

    def sem(st):
        a = st.rv(rn, 128)
        e = z3.Extract(index * 32 + 31, index * 32, st.rv(rm, 128))
        acc = st.rv(rd, 128) if opcode == 1 else None
        lanes = []
        for k in range(4):
            x = z3.Extract(k * 32 + 31, k * 32, a)
            if opcode == 1:
                lanes.append(st.uf('vfmla32', [z3.Extract(k * 32 + 31, k * 32, acc), x, e], 32))
            else:
                lanes.append(st.uf('vfmul32', [x, e], 32))
        st.wv(rd, 128, z3.Concat(*reversed(lanes)))
    i.sem = sem
    return i


def d_vec_same(w):
    """orr (a whole register moved), fmul, fadd and faddp of four singles."""
    Q, U, size, rm, opcode, rn, rd = bits(w, 30, 30), bits(w, 29, 29), bits(w, 23, 22), bits(w, 20, 16), bits(w, 15, 11), bits(w, 9, 5), bits(w, 4, 0)
    if not Q:
        return None
    if U == 0 and size == 2 and opcode == 3:
        i = Insn(w, 'vorr')
        i.ops = [V(rd, 'w', 0, 128), V(rn, 'r', 5, 128), V(rm, 'r', 16, 128)]

        def sem(st):
            st.wv(rd, 128, st.rv(rn, 128) | st.rv(rm, 128))
        i.sem = sem
        return i
    if size == 0 and (U, opcode) in ((1, 27), (0, 26), (1, 26)):
        name = {(1, 27): 'vfmul', (0, 26): 'vfadd', (1, 26): 'vfaddp'}[(U, opcode)]
        i = Insn(w, name)
        i.ops = [V(rd, 'w', 0, 128), V(rn, 'r', 5, 128), V(rm, 'r', 16, 128)]

        def sem(st):
            a, b = st.rv(rn, 128), st.rv(rm, 128)
            la = [z3.Extract(k * 32 + 31, k * 32, a) for k in range(4)]
            lb = [z3.Extract(k * 32 + 31, k * 32, b) for k in range(4)]
            if name == 'vfaddp':
                both = la + lb
                lanes = [st.uf('vfadd32', [both[2 * k], both[2 * k + 1]], 32) for k in range(4)]
            else:
                lanes = [st.uf(name + '32', [la[k], lb[k]], 32) for k in range(4)]
            st.wv(rd, 128, z3.Concat(*reversed(lanes)))
        i.sem = sem
        return i
    return None


def d_faddp_scalar(w):
    rn, rd = bits(w, 9, 5), bits(w, 4, 0)
    i = Insn(w, 'faddp_s')
    i.ops = [V(rd, 'w', 0, 32), V(rn, 'r', 5, 64)]

    def sem(st):
        a = st.rv(rn, 64)
        st.wv(rd, 32, st.uf('vfadd32', [z3.Extract(31, 0, a), z3.Extract(63, 32, a)], 32))
    i.sem = sem
    return i


def d_ins_elem(w):
    """mov vD.s[i], vN.s[j] and mov sD, vN.s[j] for single lanes."""
    scalar = bits(w, 31, 21) == 0x2f0
    imm5, imm4, rn, rd = bits(w, 20, 16), bits(w, 14, 11), bits(w, 9, 5), bits(w, 4, 0)
    if imm5 & 7 != 4:
        return None
    to = imm5 >> 3
    if scalar:
        if imm4:
            return None
        i = Insn(w, 'dup_s')
        i.ops = [V(rd, 'w', 0, 32), V(rn, 'r', 5, 128)]
        i.info = dict(index=to)

        def sem(st):
            st.wv(rd, 32, z3.Extract(to * 32 + 31, to * 32, st.rv(rn, 128)))
    else:
        frm = imm4 >> 2
        if imm4 & 3:
            return None
        i = Insn(w, 'ins_e')
        i.ops = [V(rd, 'm', 0, 128), V(rn, 'r', 5, 128)]
        i.info = dict(to=to, frm=frm)

        def sem(st):
            old = st.rv(rd, 128)
            e = z3.Extract(frm * 32 + 31, frm * 32, st.rv(rn, 128))
            parts = [z3.Extract(k * 32 + 31, k * 32, old) if k != to else e for k in range(4)]
            st.wv(rd, 128, z3.Concat(*reversed(parts)))
    i.sem = sem
    return i


def d_nop(w):
    i = Insn(w, 'nop')
    i.sem = lambda st: None
    return i


TABLE = [
    (0xffffffff, 0xd503201f, d_nop),
    (0x1f800000, 0x11000000, d_addsub_imm),
    (0x1f800000, 0x12000000, d_logical_imm),
    (0x1f800000, 0x12800000, d_movewide),
    (0x1f800000, 0x13000000, d_bitfield),
    (0x1f800000, 0x13800000, d_extr),
    (0x7c000000, 0x14000000, d_b),
    (0xff000000, 0x54000000, d_bcond),
    (0x7e000000, 0x34000000, d_cbz),
    (0x7e000000, 0x36000000, d_tbz),
    (0xff9ffc1f, 0xd61f0000, d_br),
    (0x3b000000, 0x39000000, d_ldst_uimm),
    (0x3b200000, 0x38000000, d_ldst_unscaled),
    (0x3b200c00, 0x38200800, d_ldst_reg),
    (0x1f000000, 0x0a000000, d_logical_reg),
    (0x1f200000, 0x0b000000, d_addsub_reg),
    (0x1f200000, 0x0b200000, d_addsub_ext),
    (0x1fe0fc00, 0x1a000000, d_adc),
    (0x1fe00800, 0x1a800000, d_csel),
    (0x5fe00000, 0x1ac00000, d_dp2),
    (0x5fe00000, 0x5ac00000, d_dp1),
    (0x1f000000, 0x1b000000, d_dp3),
    (0xff200c00, 0x1e200800, d_fp2),
    (0xff207c00, 0x1e204000, d_fp1),
    (0xff20fc00, 0x1e202000, d_fcmp),
    (0xff201fe0, 0x1e201000, d_fmov_imm),
    (0xff200c00, 0x1e200c00, d_fcsel),
    (0xff000000, 0x1f000000, d_fp3),
    (0x7f20fc00, 0x1e200000, d_fp_int),
    (0xbf000400, 0x0f000000, d_vec_elem),
    (0x9f200400, 0x0e200400, d_vec_same),
    (0xfffffc00, 0x7e30d800, d_faddp_scalar),
    (0xffe08400, 0x6e000400, d_ins_elem),
    (0xffe0fc00, 0x5e000400, d_ins_elem),
]


def decode(word):
    for mask, value, fn in TABLE:
        if word & mask == value:
            i = fn(word)
            if i is not None:
                return i
    return None


# ---------------------------------------------------------------- encoders for the few instructions the tool adds

def e_mov_w(rd, rm):
    return 0x2a0003e0 | rm << 16 | rd


def e_mov_x(rd, rm):
    return 0xaa0003e0 | rm << 16 | rd


def e_fmov_s(rd, rn):
    return 0x1e204000 | rn << 5 | rd


def e_vmov(rd, rn):
    return 0x4ea01c00 | rn << 16 | rn << 5 | rd


def e_ldst(load, kind, rt, rn, offset):
    """kind 'w', 'x', 's', 'd', 'q'. Unsigned scaled offset."""
    size, v, opc, scale = {'w': (2, 0, 0, 2), 'x': (3, 0, 0, 3), 's': (2, 1, 0, 2), 'd': (3, 1, 0, 3), 'q': (0, 1, 2, 4)}[kind]
    assert offset >= 0 and offset % (1 << scale) == 0 and offset >> scale < 4096
    return size << 30 | 0x39000000 | v << 26 | (opc | (1 if load else 0)) << 22 | (offset >> scale) << 10 | rn << 5 | rt


def e_movz_w(rd, imm16, hw=0):
    return 0x52800000 | hw << 21 | imm16 << 5 | rd


def e_movk_w(rd, imm16, hw=0):
    return 0x72800000 | hw << 21 | imm16 << 5 | rd


def e_mov_imm32(rd, value):
    """One or two instructions that put a 32-bit number into wD."""
    lo16, hi16 = value & 0xffff, value >> 16 & 0xffff
    if hi16 == 0:
        return [e_movz_w(rd, lo16)]
    if lo16 == 0:
        return [e_movz_w(rd, hi16, 1)]
    return [e_movz_w(rd, lo16), e_movk_w(rd, hi16, 1)]


def e_b(offset):
    return 0x14000000 | (offset >> 2 & 0x03ffffff)


def e_bl(offset):
    return 0x94000000 | (offset >> 2 & 0x03ffffff)


def e_bcond(cond, offset):
    assert -(1 << 20) <= offset < (1 << 20)
    return 0x54000000 | (offset >> 2 & 0x7ffff) << 5 | cond


def e_cbz(nz, rt, offset, sf=0):
    assert -(1 << 20) <= offset < (1 << 20)
    return sf << 31 | 0x34000000 | (1 if nz else 0) << 24 | (offset >> 2 & 0x7ffff) << 5 | rt


def e_addsub_imm_w(sub, S, rd, rn, imm):
    assert 0 <= imm < 4096
    return (0x11000000 | (1 if sub else 0) << 30 | (1 if S else 0) << 29) | imm << 10 | rn << 5 | rd


def e_dup_s(rd, rn, index):
    return 0x5e000400 | (index << 3 | 4) << 16 | rn << 5 | rd


def e_ins_e(rd, to, rn, frm):
    return 0x6e000400 | (to << 3 | 4) << 16 | (frm << 2) << 11 | rn << 5 | rd
