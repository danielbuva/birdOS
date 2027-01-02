#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Do two builds of Flycast translate SH4 programs to the same results?

    check-flycast-translator.py OLD.so NEW.so FLYCAST_SOURCE [--programs N] [--first SEED]
        [--cc aarch64-linux-gnu-gcc] [--runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"]

Each program is random: 40 blocks of loops, branches with work in the delay slot,
calls, integer and float work, and reads and writes of every size to work memory,
video memory, sound memory and the store queues, under a timer's interrupts. A few
rarer pieces are mixed in: double numbers, register banks, traps, cache instructions
and code that is written over while the program runs (slow: the core then starts over).
After the first round there is more than 256 KB of translated code, so links are long.
Every block folds all registers into a hash. Both cores must end with the same hash, sound and saved state. Works
on any build for ARM64; OpenGL is answered with zeros. Needs SH4 binutils. The
programs are our own and temporary. By default test the SH4 XTRCT instruction
against known answers as well. With --exchange, also make each core load the
other's unmodified save file and play it on. Use --no-xtrct for comparison to
a core that did not handle a constant source or shared register correctly.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import os
from pathlib import Path
import random
import re
import shlex
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
# Flycast saves addresses of its own process in these parts of a state.
OWN_ADDRESSES = ((0x211e80, 0x214880), (0x22e8e0, 0x22e990), (0x2308c0, 0x230920), (0xad0800, 0xad0b50), (0xad83c0, 0xad83e0))


def program(seed, rare_ones=.08, kinds=range(13)):
    R = random.Random(seed)
    G = [1, 2, 3, 4, 5, 6, 7]; P = [8, 9, 10]
    out = []; words = []
    def e(x):
        for l in x.split('\n'):
            if '=' in l:
                head, rest = l.split('='); value, reg = rest.split(',')
                words.append(value); l = f'{head}K{len(words)},{reg}'
            out.append(l)
    done = 0
    lab = [0]
    def L():
        lab[0] += 1; return f'L{lab[0]}'
    def g(): return f'r{R.choice(G)}'
    def a(): return f'r{R.choice(G + P + [0])}'
    def p(): return f'r{R.choice(P)}'
    def f(): return f'fr{R.randrange(12)}'
    def alu(slot=False):
        k = R.randrange(38 if not slot else 30)
        d, s = g(), a()
        two = ['mov', 'add', 'sub', 'and', 'or', 'xor', 'not', 'neg', 'negc', 'addc', 'subc', 'addv', 'subv', 'exts.b', 'exts.w', 'extu.b', 'extu.w', 'swap.b', 'swap.w', 'xtrct', 'mul.l', 'muls.w', 'mulu.w', 'dmuls.l', 'dmulu.l', 'shad', 'shld', 'cmp/eq', 'cmp/hs', 'cmp/ge', 'cmp/hi', 'cmp/gt', 'cmp/str', 'tst', 'div0s']
        one = ['shll', 'shlr', 'shal', 'shar', 'rotl', 'rotr', 'rotcl', 'rotcr', 'shll2', 'shlr2', 'shll8', 'shlr8', 'shll16', 'shlr16', 'cmp/pz', 'cmp/pl', 'dt', 'movt']
        if k < 20: e(f' {R.choice(two)} {s},{d}')
        elif k < 26: e(f' {R.choice(one)} {d}')
        elif k < 28: e(f' {R.choice(["mov", "add"])} #{R.randrange(-128, 128)},{d}')
        elif k < 30: e(f' {R.choice(["sts mach", "sts macl"])},{d}')
        elif k < 32: e(f' {R.choice(["and", "or", "xor", "tst", "cmp/eq"])} #{R.randrange(0, 120)},r0')
        elif k < 34: e(f' {R.choice(["clrt", "sett", "div0u"])}')
        elif k < 36:
            x, y = R.sample(G, 2)
            for _ in range(R.randrange(1, 5)): e(f' rotcl r{x}'); e(f' div1 r{y},r{x}')
        else: e(f' mov {s},r0')
    def fp():
        k = R.randrange(14)
        if k < 6: e(f' {R.choice(["fadd", "fsub", "fmul", "fdiv", "fmov"])} {f()},{f()}')
        elif k == 6: e(f' fmac fr0,{f()},{f()}')
        elif k == 7: e(f' {R.choice(["fabs", "fneg", "fldi0", "fldi1", "fsqrt"])} {f()}')
        elif k == 8: e(f' lds {g()},fpul'); e(f' float fpul,{f()}')
        elif k == 9: e(f' ftrc {f()},fpul'); e(f' sts fpul,{g()}')
        elif k == 10: e(f' {R.choice(["fcmp/gt", "fcmp/eq"])} {f()},{f()}')
        elif k == 11: e(f' flds {f()},fpul'); e(f' sts fpul,{g()}'); e(f' lds {g()},fpul'); e(f' fsts fpul,{f()}')
        elif k == 12: e(' ftrv xmtrx,fv4' if R.random() < .5 else ' fipr fv0,fv8')
        else: e(f' lds {g()},fpul'); e(f' fsca fpul,dr{R.choice([0, 2, 4, 6, 8])}') if R.random() < .6 else e(f' fsrra {f()}')
    def mem(slot=False):
        k = R.randrange(16 if not slot else 12); q = p(); s = R.choice('bwl'); u = {'b': 1, 'w': 2, 'l': 4}[s]
        if k < 2: e(f' mov.{s} @{q},{g()}')
        elif k < 4: e(f' mov.{s} {a()},@{q}')
        elif k == 4: e(f' mov.{s} @{q}+,{g()}')
        elif k == 5: e(f' mov.{s} {g()},@-{q}')
        elif k == 6: e(f' mov.l @({4 * R.randrange(16)},{q}),{g()}')
        elif k == 7: e(f' mov.l {a()},@({4 * R.randrange(16)},{q})')
        elif k == 8: e(f' mov.{R.choice("bw")} @({2 * R.randrange(8)},{q}),r0')
        elif k == 9: e(f' mov.{R.choice("bw")} r0,@({2 * R.randrange(8)},{q})')
        elif k == 10: e(f' mov.{s} @({u * R.randrange(200 // u)},gbr),r0')
        elif k == 11: e(f' mov.{s} r0,@({u * R.randrange(200 // u)},gbr)')
        elif k == 12: e(' and #0x78,r0'); e(f' mov.{s} @(r0,{q}),{g()}')
        elif k == 13: e(' and #0x78,r0'); e(f' mov.{s} {g()},@(r0,{q})')
        elif k == 14: e(f' {R.choice(["tas.b @" + q, "mov.l @" + q + "+,r0", "cmp/eq #" + str(R.randrange(100)) + ",r0"])}')
        else: e(f' pref @{q}')
    def fmem():
        q = p(); k = R.randrange(7); x = f()
        if k < 2: e(f' fmov.s @{q},{x}')
        elif k < 4: e(f' fmov.s {x},@{q}')
        elif k == 4: e(f' fmov.s @{q}+,{x}')
        elif k == 5: e(f' fmov.s {x},@-{q}')
        else: e(' and #0x78,r0'); e(R.choice([f' fmov.s @(r0,{q}),{x}', f' fmov.s {x},@(r0,{q})']))
    def pairs():
        e(' fschg')
        for _ in range(R.randrange(1, 5)):
            q = R.choice(P); x = f'dr{2 * R.randrange(6)}'; e(' mov #-8,r0'); e(f' and r0,r{q}')
            e(R.choice([f' fmov @r{q},{x}', f' fmov {x},@r{q}', f' fmov @r{q}+,{x}', f' fmov {x},@-r{q}', f' fmov {x},dr{2 * R.randrange(6)}']))
        e(' fschg')
    def rare():
        k = R.choice(kinds); x, y = g(), f'r{R.choice(G[3:])}'
        if k == 0:
            # double precision
            e(' mov.l =0x000c0001,r0\n lds r0,fpscr')
            for _ in range(R.randrange(1, 5)):
                c, d = (f'dr{2 * R.randrange(6)}' for _ in 'cd')
                e(R.choice([f' {R.choice(["fadd", "fsub", "fmul", "fdiv", "fcmp/gt", "fcmp/eq"])} {c},{d}', f' {R.choice(["fabs", "fneg", "fsqrt"])} {c}', f' fcnvds {c},fpul\n sts fpul,{x}', f' lds {x},fpul\n fcnvsd fpul,{c}', f' lds {x},fpul\n float fpul,{c}', f' ftrc {c},fpul\n sts fpul,{x}']))
            e(' mov.l =0x00040001,r0\n lds r0,fpscr')
        elif k == 1: e(' frchg'); [fp() for _ in range(3)]; e(' frchg')
        elif k == 2: e(f' mac.{R.choice("wl")} @{p()}+,@{p()}+')
        elif k == 3: e(f' and #0x78,r0\n {R.choice(["and.b", "or.b", "xor.b", "tst.b"])} #{R.randrange(256)},@(r0,gbr)')
        elif k == 4: e(f' {R.choice(["ocbp", "ocbwb", "ocbi"])} @{p()}' if R.random() < .5 else f' movca.l r0,@{p()}')
        elif k == 5: e(R.choice([f' stc sr,{x}', f' ldc {x},r{R.randrange(4, 8)}_bank', f' stc r{R.randrange(4, 8)}_bank,{x}', ' stc sr,r0\n ldc r0,sr', f' stc gbr,{x}', f' sts fpscr,{x}']))
        elif k == 6: e(f' mov.l =0x70000000,r0\n ldc r0,sr\n mov.l =0x40000000,r0\n add r0,{y}\n xor {y},r5\n ldc r0,sr')
        elif k == 7: e(' sts.l macl,@-r15\n sts.l fpul,@-r15\n stc.l gbr,@-r15\n ldc.l @r15+,gbr\n lds.l @r15+,mach\n lds.l @r15+,fpul')
        elif k == 8: e(f' mova =0,r0\n mov.l @r0,{x}')
        elif k == 9: t, h = L(), L(); e(f' mov.l ={t}-{h}-4,r0\n{h}: braf r0'); slot(); e(' add #1,r1'); e(t + ':')
        elif k == 10: e(f' trapa #{R.randrange(256)}')
        else:
            # A routine that is written over: alone on its page, or beside data that changes.
            # Only in one round of 64, because the core then throws all its code away.
            q = L(); e(f' mov.l @r14,r0\n tst #63,r0\n bf {q}')
            at = R.choice([0x8c220000, 0x8c310800, 0x8c320c00]) + 64 * R.randrange(3)
            e(f' mov.l ={at:#x},r0')
            for i in range(R.randrange(1, 4)): e(f' mov.l ={(0x7000 | R.choice(G) << 8 | R.randrange(256)) << 16 | 0x7000 | R.choice(G) << 8 | R.randrange(256):#x},{y}\n mov.l {y},@({4 * i},r0)')
            e(f' mov.l =0x0009000b,{y}\n mov.l {y},@(12,r0)\n mov.l @(8,r0),{y}\n tst {y},{y}'); t = L()
            e(f' bf {t}\n mov.l =0x71017201,{y}\n mov.l {y},@(4,r0)\n mov.l {y},@(8,r0)\n{t}: jsr @r0'); slot(); e(q + ':')
    def ops(n):
        for _ in range(n):
            k = R.random()
            if R.random() < rare_ones: rare()
            elif k < .48: alu()
            elif k < .78: mem()
            elif k < .9: fp()
            elif k < .98: fmem()
            else: pairs()
    def slot():
        R.choice([lambda: alu(True), lambda: mem(True), lambda: e(' nop')])()
    def point(q):
        # one of the regions, eight entries in the table, plus an offset from a register
        e(f' mov r{R.choice(G)},r0'); e(' and #28,r0'); e(' mov.l @(r0,r12),r0')
        e(f' mov r0,r{q}'); e(f' mov r{R.choice(G)},r0'); e(' and #0xf8,r0'); e(f' add r0,r{q}')
    def pool():
        nonlocal done
        out.append(' .align 2')
        for i in range(done, len(words)): out.append(f'K{i + 1}: .long {words[i]}')
        done = len(words)
    BLOCKS = 40
    e(' .text\n .global _start\n_start:\n mov.l =0x8cff0000,r15\n mov.l =0x00040001,r0\n lds r0,fpscr\n mov.l =table,r12\n mov.l =0x8c300000,r0\n ldc r0,gbr\n mov.l =0x8c200000,r14')
    # A register holding a known immediate may have no backing host register.
    # Use one runtime memory operand, one constant, then exchange their roles.
    e(' mov.l =0x8c200100,r7\n mov.l =0xabcdef12,r6\n mov.l r6,@r7')
    e(' mov.l @r7,r1\n mov #0x23,r2\n xtrct r2,r1\n mov.l r1,@(4,r7)')
    e(' mov.l @r7,r2\n mov #-4,r1\n xtrct r2,r1\n mov.l r1,@(8,r7)')
    e(' mov.l @r7,r1\n xtrct r1,r1\n mov.l r1,@(12,r7)')

    # A timer interrupts about every 20,000 cycles. Its handler counts and keeps a hash of the places it interrupts.
    e(' mov.l =vectors,r0\n ldc r0,vbr\n mov.l =0x40000000,r0\n ldc r0,sr\n mov.l =0xffd00004,r1\n mov.l =0x8000,r0\n mov.w r0,@r1')
    e(' mov.l =0xffd80004,r1\n mov #0,r0\n mov.b r0,@r1\n mov.l =1250,r0\n mov.l r0,@(4,r1)\n mov.l r0,@(8,r1)\n mov #0x20,r0\n mov.w r0,@(12,r1)\n mov #1,r0\n mov.b r0,@r1')
    e(' mov.l =0x8c380000,r8\n mov r8,r9\n mov r8,r10\n mov.l =0xff000038,r1\n mov #12,r0\n mov.l r0,@r1\n mov.l r0,@(4,r1)')
    for i in G: e(f' mov.l ={R.getrandbits(32):#x},r{i}')
    for i in range(16): e(f' mov.l ={(R.getrandbits(23) | 0x3f000000):#x},r0\n lds r0,fpul\n fsts fpul,fr{i}')
    e(' frchg')
    for i in range(16): e(f' mov.l ={(R.getrandbits(23) | 0x3e800000):#x},r0\n lds r0,fpul\n fsts fpul,fr{i}')
    e(' frchg\n bra main\n nop'); pool(); e(' .align 5\nmain:')
    for b in range(BLOCKS):
        e(f'B{b}:')
        for q in R.sample(P, R.randrange(1, 4)): point(q)
        e(f' mov #{R.randrange(2, 6)},r13')
        top = L(); e(top + ':')
        ops(R.randrange(2, 14))
        if b % 3 == 0:
            # The first round goes round this piece. When it is translated, the places it goes to are far behind.
            x, y, z = L(), L(), g(); e(f' mov.l @r14,r0\n tst r0,r0\n bt {x}'); alu(True); e(f' mov {z},r0\n tst #1,r0\n {R.choice(["bt", "bf"])} {y}'); alu(True)
            e(x + ':'); alu(True); e(y + ':')
        for _ in range(R.randrange(1, 5)):
            k = R.randrange(7); t = L()
            if k < 2: e(f' {R.choice(["bt", "bf"])} {t}'); ops(R.randrange(1, 6)); e(t + ':')
            elif k < 5: e(f' {R.choice(["bt.s", "bf.s"])} {t}'); slot(); ops(R.randrange(1, 6)); e(t + ':')
            elif k == 5: e(f' bra {t}'); slot(); ops(2); e(t + ':')
            else:
                sub = L(); e(f' bsr {sub}'); slot(); e(f' bra {t}\n nop\n{sub}:\n sts.l pr,@-r15'); ops(R.randrange(1, 6)); e(' lds.l @r15+,pr\n rts'); slot(); e(t + ':')
            ops(R.randrange(0, 5))
        # keep the pointers in their regions, then once more round the loop
        for q in P: e(f' mov.l =0x8c380000,r0\n mov r0,r{q}') if R.random() < .5 else None
        out_ = L(); e(f' dt r13\n bt {out_}\n mov.l ={top},r0\n jmp @r0\n nop'); pool(); e(out_ + ':')
        e(' mov.l =fold,r0\n jsr @r0\n nop')
        if 1: t = L(); e(f' bra {t}\n nop'); pool(); e(t + ':')
    # After the first round 8,000 short pieces (bra, nop), so that translated code is far more than 256 KB
    e(' mov.l @r14,r0\n tst r0,r0\n bf again\n mov.l =0x8c240000,r0\n mov r0,r2\n mov.l =8000,r3\n mov.l =0x0009a000,r1\n1: mov.l r1,@r0\n add #4,r0\n dt r3\n bf 1b')
    e(' mov.l =0x0009000b,r1\n mov.l r1,@r0\n jsr @r2\n nop\nagain:\n mov.l @r14,r0\n add #1,r0\n mov.l r0,@r14\n mov.l =B0,r0\n jmp @r0\n nop'); pool()
    # r14: results. word 1 is a running hash over every register, then the registers themselves
    e(' .align 2\nfold:\n mov.l r1,@(8,r14)\n mov.l r2,@(12,r14)\n mov.l r3,@(16,r14)\n mov.l r4,@(20,r14)\n mov.l r5,@(24,r14)\n mov.l r6,@(28,r14)\n mov.l r7,@(32,r14)\n mov.l r8,@(36,r14)\n mov.l r9,@(40,r14)\n mov.l r10,@(44,r14)')
    e(' movt r0\n mov.l r0,@(48,r14)\n sts mach,r0\n mov.l r0,@(52,r14)\n sts macl,r0\n mov.l r0,@(56,r14)\n sts fpul,r0\n mov.l r0,@(60,r14)\n mov r14,r0\n add #112,r0\n add #16,r0')
    for i in range(15, -1, -1): e(f' fmov.s fr{i},@-r0')
    e(' mov.l r1,@-r15\n mov.l r2,@-r15\n mov.l r3,@-r15\n mov.l @(4,r14),r1\n mov r14,r2\n add #8,r2\n mov #30,r3\n1: mov.l @r2+,r0\n xor r0,r1\n mov r1,r0\n shll2 r0\n shll r0\n add r0,r1\n mov r1,r0\n shlr8 r0\n shlr2 r0\n shlr2 r0\n xor r0,r1\n dt r3\n bf 1b\n mov.l r1,@(4,r14)')
    # start the next block from ordinary floats, so that they do not all end as not-a-number
    for i in range(12): e(f' mov.l @r15,r0\n add #{i},r0\n lds r0,fpul\n float fpul,fr{i}') if R.random() < .7 else None
    e(' mov.l @r15+,r3\n mov.l @r15+,r2\n rts\n mov.l @r15+,r1'); pool()
    e(' .align 5\nvectors: .space 0x100\n mov.l =0x8c210008,r0\n mov.l @r0,r1\n add #1,r1\n mov.l r1,@r0\n rte\n nop'); pool()
    e(' .org vectors + 0x600\n mov.l =0x8c210000,r0\n mov.l @r0,r1\n add #1,r1\n mov.l r1,@r0\n stc spc,r2\n mov.l @(4,r0),r3\n rotl r3\n xor r2,r3\n mov.l r3,@(4,r0)')
    e(' mov.l =0xffd80010,r0\n mov.w @r0,r1\n mov #0x20,r1\n mov.w r1,@r0')
    if seed & 1:
        # As games do it: everything goes to the stack and comes back, the return address too
        floats = [f'fr{i}' for i in range(16)]
        e(' stc.l ssr,@-r15\n stc.l spc,@-r15\n sts.l pr,@-r15\n stc.l gbr,@-r15\n stc.l vbr,@-r15\n sts.l mach,@-r15\n sts.l macl,@-r15')
        e(' stc sr,r0\n mov.l =0xdfffffff,r1\n and r1,r0\n ldc r0,sr')
        for i in range(14, -1, -1): e(f' mov.l r{i},@-r15')
        e(' stc.l sr,@-r15\n sts.l fpul,@-r15\n sts.l fpscr,@-r15')
        for _ in 'ab': [e(f' fmov.s {x},@-r15') for x in reversed(floats)]; e(' frchg')
        e(' mov.l =serve,r0\n jsr @r0\n nop')
        for _ in 'ab': e(' frchg'); [e(f' fmov.s @r15+,{x}') for x in floats]
        e(' lds.l @r15+,fpscr\n lds.l @r15+,fpul\n ldc.l @r15+,sr')
        for i in range(15): e(f' mov.l @r15+,r{i}')
        e(' lds.l @r15+,macl\n lds.l @r15+,mach\n ldc.l @r15+,vbr\n ldc.l @r15+,gbr\n lds.l @r15+,pr\n ldc.l @r15+,spc\n ldc.l @r15+,ssr')
        e(' rte\n nop'); pool()
        e('serve:'); [e(f' mov.l =0x3f8{i}0000,r{i}\n lds r{i},fpul\n fsts fpul,fr{i}') for i in range(8)]
        e(' add #1,r8\n add #1,r9\n mov r8,r10\n rts\n nop'); pool()
    else: e(' rte\n nop'); pool()
    RAM = [0x8c310000, 0x8c320000, 0xac330000, 0x0c340000]
    ODD = [0xa5000000, 0xe0000000, 0xa4010000, 0xa0810000, 0xa5700000, 0x8d350000, 0xa0820000]
    t = RAM + [R.choice(ODD if R.random() < .7 else RAM) for _ in range(4)]
    e(' .align 2\ntable:'); [e(f' .long {x:#x}') for x in t]
    return '\n'.join(out) + '\n'


def disc(directory, seed, prefix, xtrct):
    """The state check's disc with our program as its file."""
    spec = importlib.util.spec_from_file_location('state_load', HERE / 'check-flycast-state-load.py')
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    base.PAYLOAD = program(seed)
    if not xtrct:
        base.PAYLOAD = re.sub(r'^ xtrct .*$', ' nop', base.PAYLOAD, flags=re.M)
    run = subprocess.run

    def build(command, **options):
        # Our program uses the whole instruction set and absolute addresses
        if command[-1] == 'payload.S':
            run([prefix + 'as', '--little', '--isa=any', '-o', 'relocatable.o', 'payload.S'], **options)
            command = [prefix + 'ld', '-EL', '-Ttext=0x8c010000', '-o', 'payload.o', 'relocatable.o']
        return run(command, **options)
    base.subprocess = type('Tools', (), {'run': staticmethod(build)})
    return base.generate(directory, prefix)


def play(core, gdi, where, args, host, restore=None):
    where.mkdir()
    state = where / 'state'
    result = subprocess.run([*shlex.split(args.runner), str(host), str(core.resolve()), str(gdi), str(args.frames),
                             str(state), "skip" if args.no_xtrct else "xtrct", *([str(restore)] if restore else [])],
                            cwd=where, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()
        return f"exit {result.returncode} " + (detail[-1][:140] if detail else ""), b""
    line = next((l for l in reversed(result.stdout.splitlines()) if l.startswith("rounds ")), "")
    return checked(line, state)


def checked(line, state):
    match = re.fullmatch(r"rounds ([1-9][0-9]*) hash [a-f0-9]{8} interrupts ([1-9][0-9]*) [a-f0-9]{8} "
                         r"audio ([1-9][0-9]*) [a-f0-9]{16} state ([1-9][0-9]*)", line)
    if not match or not state.is_file() or state.stat().st_size != int(match[4]):
        return "no complete run", b""
    if not max(end for _, end in OWN_ADDRESSES) < state.stat().st_size <= (64 << 20):
        return "unexpected state size", b""
    data = bytearray(state.read_bytes())
    for low, high in OWN_ADDRESSES:
        data[low:high] = bytes(high - low)
    return (line, bytes(data)) if any(data) else ("empty state", b"")


def compare(left, right):
    old, old_state = left
    new, new_state = right
    if not old_state or not new_state or old != new:
        return f'old: {old}, new: {new}'
    if len(old_state) != len(new_state):
        return 'state lengths differ'
    if old_state != new_state:
        return f'states differ at {next(i for i, (a, b) in enumerate(zip(old_state, new_state)) if a != b):#x}'
    return ''


def check(seed, args, host):
    with tempfile.TemporaryDirectory(prefix='bird-flycast-') as name:
        directory = Path(name)
        gdi = disc(directory, seed, args.sh4_prefix, not args.no_xtrct)
        why = compare(play(args.old, gdi, directory / 'old', args, host),
                      play(args.new, gdi, directory / 'new', args, host))
        if why or not args.exchange:
            return seed, why
        # Compare both receivers with each original writer. The five ranges
        # ignored during comparison still belong to the bytes the reader gets.
        for writer in ['old', 'new']:
            state = directory / writer / 'state'
            why = compare(play(args.old, gdi, directory / (writer + '-old'), args, host, state),
                          play(args.new, gdi, directory / (writer + '-new'), args, host, state))
            if why:
                return seed, f'restore from {writer}: {why}'
        return seed, ''


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('old', type=Path)
    p.add_argument('new', type=Path)
    p.add_argument('flycast_source', type=Path)
    p.add_argument('--programs', type=int, default=120)
    p.add_argument('--first', type=int, default=1)
    p.add_argument('--frames', type=int, default=4)
    p.add_argument('--no-xtrct', action='store_true', help='omit XTRCT when comparing to an older core')
    p.add_argument('--exchange', action='store_true', help='load both original states in both cores and play on')
    p.add_argument('--sh4-prefix', default='sh4-linux-gnu-')
    p.add_argument('--cc', default='aarch64-linux-gnu-gcc')
    p.add_argument('--runner', default='qemu-aarch64 -L /usr/aarch64-linux-gnu')
    p.add_argument('--jobs', type=int, default=min(2, max(1, (os.cpu_count() or 1) // 2)))
    args = p.parse_args()
    if min(args.jobs, args.programs, args.frames) < 1:
        p.error('jobs, programs and frames must be positive')
    with tempfile.TemporaryDirectory(prefix='bird-flycast-host-') as name:
        host = Path(name) / 'host'
        subprocess.run([args.cc, '-O2', '-I', str(args.flycast_source.resolve() / 'core/libretro-common/include'),
                        str(HERE / 'flycast-translator-host.c'), '-ldl', '-o', str(host)], check=True)
        with ThreadPoolExecutor(args.jobs) as pool:
            results = list(pool.map(lambda seed: check(seed, args, host), range(args.first, args.first + args.programs)))
    bad = [r for r in results if r[1]]
    for seed, why in bad:
        print(f'program {seed}: {why}')
    print(f'{len(results) - len(bad)} of {len(results)} programs the same')
    raise SystemExit(bool(bad))


if __name__ == '__main__':
    main()
