#!/usr/bin/env python3
"""Short instruction sequences that ask the A53 one question each. Offline lab only.

    core_model.py emit FILE.S       write the sequences core-model.c runs
    core_model.py read ROWS.jsonl   answer the questions from a unit's rows

Every question comes from a choice a compiler or our scheduler makes: which two
instructions start together, how long a result takes to reach each kind of reader,
what a loop's address costs, and what a copy costs at each alignment.
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

# {d} is written, x1 is the data pointer, x2..x5 and v0..v3 never change.
PAIR = {
    'alu': 'add {d}, x2, x3', 'alui': 'add {d}, x2, #1', 'mov': 'mov {d}, x2', 'movz': 'movz {d}, #7',
    'shifted': 'add {d}, x2, x3, lsl #3', 'extended': 'add {d}, x2, w3, uxtw', 'logic_shifted': 'and {d}, x2, x3, lsr #5',
    'variable_shift': 'lsr {d}, x2, x3', 'bitfield': 'ubfx {d}, x2, #3, #9', 'insert': 'bfi {d}, x2, #3, #9',
    'extr': 'extr {d}, x2, x3, #9', 'csel': 'csel {d}, x2, x3, ne', 'cmp': 'cmp x2, x3', 'ccmp': 'ccmp x2, x3, #0, ne',
    'clz': 'clz {d}, x2', 'rev': 'rev {d}, x2', 'adr': 'adr {d}, .', 'mul32': 'mul {w}, w2, w3', 'mul64': 'mul {d}, x2, x3',
    'umull': 'umull {d}, w2, w3', 'madd64': 'madd {d}, x2, x3, x4',
    'ldr': 'ldr {d}, [x1, #16]', 'ldr32': 'ldr {w}, [x1, #16]', 'ldrb': 'ldrb {w}, [x1, #16]', 'ldrsb': 'ldrsb {d}, [x1, #16]',
    'ldr_index': 'ldr {d}, [x1, x4]', 'ldr_scaled': 'ldr {d}, [x1, x4, lsl #3]', 'ldp': 'ldp {d}, x{e}, [x1, #16]',
    'ldp32': 'ldp {w}, w{e}, [x1, #16]', 'str': 'str x2, [x1, #64]', 'strb': 'strb w2, [x1, #64]',
    'stp': 'stp x2, x3, [x1, #64]', 'str_index': 'str x2, [x1, x4]', 'prfm': 'prfm pldl1keep, [x1, #128]',
    'branch_not_taken': 'b.vs .+8', 'cbz_not_taken': 'cbz x2, .+8', 'tbz_not_taken': 'tbnz x2, #63, .+8', 'nop': 'nop',
    'vadd': 'add {v}.4s, v0.4s, v1.4s', 'vadd64': 'add {v}.2s, v0.2s, v1.2s', 'vmul': 'mul {v}.4s, v0.4s, v1.4s',
    'vmul64': 'mul {v}.2s, v0.2s, v1.2s', 'vshift': 'shl {v}.4s, v0.4s, #3', 'vlogic': 'and {v}.16b, v0.16b, v1.16b',
    'zip': 'zip1 {v}.4s, v0.4s, v1.4s', 'tbl': 'tbl {v}.16b, {{v0.16b}}, v1.16b', 'movi': 'movi {v}.4s, #1',
    'dup': 'dup {v}.4s, w2', 'umov': 'umov {w}, v0.s[1]', 'fmov_to_x': 'fmov {d}, d0', 'fmov_from_x': 'fmov {dd}, x2',
    'ins': 'ins {v}.d[1], x2', 'fadd': 'fadd {s}, s0, s1', 'fmul': 'fmul {s}, s0, s1', 'fmadd': 'fmadd {s}, s0, s1, s2',
    'vfadd': 'fadd {v}.4s, v0.4s, v1.4s', 'vfmla': 'fmla {v}.4s, v0.4s, v1.4s', 'scvtf': 'scvtf {s}, w2', 'fcvtzs': 'fcvtzs {w}, s0',
    'ldr_q': 'ldr {q}, [x1, #16]', 'ldr_d': 'ldr {dd}, [x1, #16]', 'ldr_s': 'ldr {s}, [x1, #16]', 'ldp_q': 'ldp {q}, q{f}, [x1, #32]',
    'str_q': 'str q0, [x1, #64]', 'str_d': 'str d0, [x1, #64]', 'stp_q': 'stp q0, q1, [x1, #64]',
}
# The classes that fill hot integer code: every ordered pair of them. The rest only against six neighbors.
CORE = ('alu shifted extended logic_shifted variable_shift bitfield insert csel cmp ccmp movz mul32 mul64 madd64 '
        'ldr ldr32 ldrb ldr_index ldr_scaled ldp str strb stp str_index branch_not_taken cbz_not_taken prfm').split()
NEIGHBOR = 'alu ldr str vadd vfadd branch_not_taken'.split()

# Producers write x6 (or flags, or v16). Readers take it in one particular place.
MAKE = {
    'alu': 'add x6, x2, x3', 'shifted': 'add x6, x2, x3, lsl #3', 'variable_shift': 'lsr x6, x2, x3',
    'bitfield': 'ubfx x6, x2, #3, #9', 'insert': 'bfi x6, x2, #3, #9', 'csel': 'csel x6, x2, x3, ne', 'movz': 'movz x6, #0',
    'mul32': 'mul w6, w2, w3', 'mul64': 'mul x6, x2, x3', 'madd64': 'madd x6, x2, x3, x4', 'ldr': 'ldr x6, [x1, #16]',
    'ldr32': 'ldr w6, [x1, #16]', 'ldrb': 'ldrb w6, [x1, #16]', 'ldrsb': 'ldrsb x6, [x1, #16]',
    'ldr_scaled': 'ldr x6, [x1, x4, lsl #3]', 'ldp_first': 'ldp x6, x24, [x1, #16]', 'ldp_second': 'ldp x24, x6, [x1, #16]',
    'umov': 'umov w6, v0.s[1]', 'fmov_to_x': 'fmov x6, d3',
}
READ = {
    'alu': 'add x7, x6, x3', 'alu_second': 'add x7, x3, x6', 'shifted_second': 'add x7, x3, x6, lsl #3',
    'extended_second': 'add x7, x3, w6, uxtw', 'logic': 'and x7, x6, #0xff', 'logic_shifted': 'and x7, x3, x6, lsr #5',
    'variable_shift': 'lsr x7, x6, x3', 'shift_amount': 'lsr x7, x3, x6', 'bitfield': 'ubfx x7, x6, #3, #9',
    'insert': 'bfi x7, x6, #3, #9', 'csel': 'csel x7, x6, x3, ne', 'cmp': 'cmp x6, x3', 'mul': 'mul x7, x6, x3',
    'madd_add': 'madd x7, x2, x3, x6', 'address': 'ldr x7, [x5, x6]',
    'store_data': 'str x6, [x1, #64]', 'store_pair': 'stp x6, x3, [x1, #64]', 'store_address': 'str x3, [x5, x6]',
    'tbz': 'tbnz x6, #63, .+8', 'fmov_from_x': 'fmov d20, x6',
}
FLAGS = {'cmp': 'cmp x2, x3', 'cmp_shifted': 'cmp x2, x3, lsl #3', 'tst': 'tst x2, #255', 'fcmp': 'fcmp s0, s1', 'ccmp': 'ccmp x2, x3, #0, vs'}
FLAG_READ = {'branch': 'b.vs .+8', 'csel': 'csel x7, x2, x3, ne', 'cset': 'cset w7, ne', 'adc': 'adc x7, x2, x3', 'ccmp': 'ccmp x2, x3, #0, vs'}
VMAKE = {
    'vadd': 'add v16.4s, v0.4s, v1.4s', 'vmul': 'mul v16.4s, v0.4s, v1.4s', 'vshift': 'shl v16.4s, v0.4s, #3',
    'zip': 'zip1 v16.4s, v0.4s, v1.4s', 'fadd': 'fadd s16, s0, s1', 'fmul': 'fmul s16, s0, s1', 'fmadd': 'fmadd s16, s0, s1, s2',
    'vfadd': 'fadd v16.4s, v0.4s, v1.4s', 'vfmla': 'fmla v16.4s, v0.4s, v1.4s', 'ldr_q': 'ldr q16, [x1, #16]',
    'ldr_d': 'ldr d16, [x1, #16]', 'ldr_s': 'ldr s16, [x1, #16]', 'dup': 'dup v16.4s, w2', 'fmov_from_x': 'fmov d16, x2', 'scvtf': 'scvtf s16, w2',
}
VREAD = {
    'vadd': 'add v20.4s, v16.4s, v1.4s', 'vmul': 'mul v20.4s, v16.4s, v1.4s', 'zip': 'zip1 v20.4s, v16.4s, v1.4s',
    'fadd': 'fadd s20, s16, s1', 'fmul': 'fmul s20, s16, s1', 'vfadd': 'fadd v20.4s, v16.4s, v1.4s',
    'vfmla': 'fmla v20.4s, v16.4s, v1.4s', 'vfmla_sum': 'fmla v16.4s, v0.4s, v1.4s',
    'umov': 'umov w7, v16.s[1]', 'fmov_to_x': 'fmov x7, d16', 'store_data': 'str q16, [x1, #64]',
}
SAFE = str.maketrans({'/': '_', '-': '_', '+': '_', '.': '_'})


class Emit:
    def __init__(self):
        self.text, self.table = [], []

    def test(self, name, body, copies=1, loops=2000, why=0, pad=0, align=64, shift=0, other=0, tail=None, setup=()):
        """body: the lines of one loop. pad: bytes in front of the loop inside its aligned block."""
        label = 't%d' % len(self.table)
        out = [f'.balign {align}', f'{label}:  // {name}',
               'stp x29, x30, [sp, #-112]!', 'stp x19, x20, [sp, #16]', 'stp x21, x22, [sp, #32]', 'stp x23, x24, [sp, #48]',
               'stp x25, x26, [sp, #64]', 'stp x27, x28, [sp, #80]', 'mov x28, x0', 'mov x9, x2',
               'mov x2, #5', 'mov x3, #3', 'mov x4, #8', 'add x5, x1, #256', 'mov x6, #0', 'mov x25, x1', 'mov x26, x9',
               'movi v0.4s, #1', 'movi v1.4s, #1', 'movi v2.4s, #1', 'movi v3.4s, #0', *setup, 'cmp x2, x3',
               f'b {label}l', f'.balign {align}', *['nop'] * (pad // 4), f'{label}l:', *body,
               *(tail or ['sub x28, x28, #1', f'cbnz x28, {label}l'])]
        out = [line.replace('@L', label) for line in out]
        out += ['ldp x19, x20, [sp, #16]', 'ldp x21, x22, [sp, #32]', 'ldp x23, x24, [sp, #48]', 'ldp x25, x26, [sp, #64]',
                'ldp x27, x28, [sp, #80]', 'ldp x29, x30, [sp], #112', 'ret']
        self.text += out
        self.table.append((name, label, loops, copies, why, shift, other))

    def write(self, path):
        lines = ['// Written by core_model.py', '.arch armv8-a+crc', '.text', *self.text,
                 '.section .rodata', '.balign 8', '.globl bird_test_count', 'bird_test_count: .word %d' % len(self.table)]
        lines += [f'n{i}: .asciz "{row[0]}"' for i, row in enumerate(self.table)]
        lines += ['.section .data.rel.ro, "aw"', '.balign 8', '.globl bird_tests', 'bird_tests:']
        for i, (_, label, loops, copies, why, shift, other) in enumerate(self.table):
            lines += [f'.quad n{i}, {label}', f'.word {loops}, {copies}, {why}, {shift}, {other}, 0']
        lines += ['.section .note.GNU-stack, "", %progbits']
        Path(path).write_text('\n'.join(lines) + '\n')


def fill(template, slot, turn):
    n = (6 if slot == 0 else 10) + turn % 4
    v = (16 if slot == 0 else 20) + turn % 4
    return template.format(d=f'x{n}', w=f'w{n}', v=f'v{v}', q=f'q{v}', dd=f'd{v}', s=f's{v}', e=24 - slot, f=28 + slot)


def pairs():
    for a in PAIR:
        for b in PAIR:
            if (a in CORE and b in CORE) or a == b or a in NEIGHBOR or b in NEIGHBOR:
                yield a, b


def emit(path):
    out = Emit()
    for a, b in pairs():
        for copies in (8, 24):
            out.test(f'pair/{a}/{b}/{copies}', [fill(PAIR[s], i, c) for c in range(copies) for i, s in enumerate((a, b))],
                     copies, 500)
    # A result and its reader, with 0 to 5 full cycles of other work between them. The same
    # sequence with the reader looking elsewhere is the control, so the difference is waiting.
    for kind, makers, readers, used, free in (
            ('int', MAKE, READ, ('x6', 'w6'), ('x8', 'w8')), ('flags', FLAGS, FLAG_READ, None, None),
            ('vector', VMAKE, VREAD, ('v16', 's16', 'd16', 'q16'), ('v3', 's3', 'd3', 'q3'))):
        for m, make in makers.items():
            for r, read in readers.items():
                for gap in (0, 1, 2, 3, 4, 6) if kind == 'vector' else (0, 1, 2, 3):
                    for wait in (1, 0):
                        first = make
                        if not wait and kind == 'flags':
                            first = {'fcmp': 'fadd s20, s0, s1'}.get(m, make.replace('cmp ', 'sub x11, ').replace('tst ', 'and x11, '))
                            if m == 'ccmp':
                                continue
                        last = read
                        if not wait and used:
                            for u, f in zip(used, free):
                                last = last.replace(u, f)
                        body = []
                        for _ in range(8):
                            body += [first, *[f'add x{12 + i % 8}, x2, x3' for i in range(2 * gap)], last, 'add x20, x2, x3', 'add x21, x2, x3']
                        out.test(f'wait/{kind}/{m}/{r}/{gap}/{wait}', body, 8, 300, setup=['mov x8, #0'])
    # The place of a small loop: its length and its first address.
    for n in range(1, 17):
        for pad in range(0, 64, 4) if n < 9 else range(0, 32, 4):
            body = [f'add x{6 + i % 8}, x2, x3' for i in range(n - 1)]
            out.test(f'loop/{n + 1}/{pad}', body, 1, 4000, why=1, pad=pad)
    # Taken branches: how far apart, and where the target lies in its 8 and 16 bytes.
    for gap in range(1, 9):
        for pad in range(0, 16, 4):
            body = []
            for i in range(16):
                body += [f'b @Lj{i}', *['nop'] * (gap - 1), f'@Lj{i}:', *[f'add x{6 + k}, x2, x3' for k in range(3)]]
            out.test(f'jump/{gap}/{pad}', body, 16, 1000, why=1, pad=pad)
    # Copy loops, the shapes compilers write, at each place and each data alignment.
    shapes = {
        'eight': ['ldr x6, [x25], #8', 'str x6, [x26], #8', 'cmp x25, x27'],
        'eight_apart': ['ldr x6, [x25], #8', 'cmp x25, x27', 'str x6, [x26], #8'],
        'sixteen': ['ldp x6, x7, [x25], #16', 'stp x6, x7, [x26], #16', 'cmp x25, x27'],
        'sixteen_q': ['ldr q16, [x25], #16', 'str q16, [x26], #16', 'cmp x25, x27'],
        'sixteen_two': ['ldr x6, [x25], #16', 'ldur x7, [x25, #-8]', 'cmp x25, x27', 'str x6, [x26], #16', 'stur x7, [x26, #-8]'],
        'byte': ['ldrb w6, [x25], #1', 'strb w6, [x26], #1', 'cmp x25, x27'],
    }
    for name, body in shapes.items():
        for pad in range(0, 32, 4):
            for shift, other in ((0, 0), (1, 0), (0, 3), (1, 3)):
                out.test(f'copy/{name}/{pad}/{shift}/{other}',
                         ['mov x25, x1', 'mov x26, x9', '@Lm:', *body, 'b.ne @Lm'], 1, 200, why=1, pad=pad,
                         shift=shift, other=other, setup=['mov x9, x26', 'add x27, x1, #1024'])
    # Loads and stores that touch the same bytes, and pieces that cross a boundary.
    for name, body in {
        'reload_same': ['str x2, [x1]', 'ldr x6, [x1]'], 'reload_part': ['str x2, [x1]', 'ldr w6, [x1, #4]'],
        'reload_wider': ['str w2, [x1]', 'str w3, [x1, #4]', 'ldr x6, [x1]'], 'reload_other': ['str x2, [x1]', 'ldr x6, [x1, #256]'],
        'two_loads': ['ldr x6, [x1]', 'ldr x7, [x1, #8]'], 'one_pair': ['ldp x6, x7, [x1]', 'nop'],
        'two_stores': ['str x2, [x1]', 'str x3, [x1, #8]'], 'one_store_pair': ['stp x2, x3, [x1]', 'nop'],
        'fetch_line': ['ldr x6, [x1, #60]'], 'load_cross8': ['ldur x6, [x1, #1]'], 'load_cross16': ['ldur x6, [x1, #13]'],
        'load_cross64': ['ldur x6, [x1, #61]'], 'store_cross8': ['stur x2, [x1, #1]'], 'store_cross16': ['stur x2, [x1, #13]'],
        'store_cross64': ['stur x2, [x1, #61]'],
    }.items():
        body = [line.replace('ldr x6, [x1, #60]', 'ldur x6, [x1, #60]') for line in body]
        out.test(f'memory/{name}', body * 16, 16, 1000, why=1)
    # A base register that a load or store moves on: when can the next access use it?
    for name, body in {
        'load': ['ldr x7, [x25], #8'], 'store': ['str x2, [x25], #8'], 'add_load': ['add x25, x25, #8', 'ldr x7, [x25]'],
        'load_add': ['ldr x7, [x25]', 'add x25, x25, #8'], 'offset': ['ldr x7, [x25, #8]'],
    }.items():
        out.test(f'walk/{name}', ['mov x25, x1', *body * 16], 16, 1000, why=1)
    # Interpreters: one indirect branch for every handler, or a copy in each.
    for ways in (1, 2, 4, 8):
        turn = ['sub x28, x28, #1', 'cbz x28, @Lend', 'add x10, x10, #1', f'and x10, x10, #{ways - 1}' if ways > 1 else 'mov x10, #0',
                'add x11, x12, x10, lsl #5', 'br x11']
        at = ['adr x12, @Lh', 'mov x10, #0']
        one, own = [*turn, '.balign 32', '@Lh:'], [*turn, '.balign 32', '@Lh:']
        for _ in range(ways):
            one += ['add x6, x2, x3', '@LB', *['nop'] * 6]
            own += [*turn, 'nop', 'nop']
        out.test(f'dispatch/one/{ways}', [line.replace('@LB', 'b @Ll') for line in one], 1, 20000, why=1, setup=at, tail=['@Lend:'])
        out.test(f'dispatch/own/{ways}', own, 1, 20000, why=1, setup=at, tail=['@Lend:'])
    # Code larger than the 32 KB instruction cache, and a branch nobody can guess.
    for size in (8, 16, 24, 32, 40, 48, 64):
        out.test(f'code/{size}K', ['add x6, x2, x3'] * (size * 256), size * 256, 60, why=1)
    out.test('guess/random', ['mul x10, x10, x11', 'add x10, x10, #1', 'tbz x10, #40, @Ls', 'nop', '@Ls:'], 1, 20000, why=1,
             setup=['movz x11, #0x4c95', 'movk x11, #0x7f2d, lsl #16', 'movk x11, #0x51f4, lsl #32', 'movk x11, #0x5851, lsl #48', 'mov x10, #1'])
    out.test('guess/always', ['mul x10, x10, x11', 'add x10, x10, #1', 'tbz xzr, #40, @Ls', 'nop', '@Ls:'], 1, 20000, why=1)
    # Can a reader start in the same cycle as its maker? With one free instruction beside
    # them the pair needs 1.5 cycles if it can and 2 if it can't.
    for kind, makers, readers in (('int', MAKE, READ), ('flags', FLAGS, FLAG_READ), ('vector', VMAKE, VREAD)):
        for m, make in makers.items():
            for r, read in readers.items():
                out.test(f'same/{kind}/{m}/{r}', [line for i in range(8) for line in (make, read, f'add x{12 + i}, x2, x3')], 8, 300,
                         setup=['mov x8, #0'])
    # What still fits beside an access or a multiply that takes the core two cycles.
    for name, line in {'ldp': PAIR['ldp'], 'ldp32': PAIR['ldp32'], 'mul64': PAIR['mul64'], 'ldr_q': PAIR['ldr_q'], 'ldp_q': PAIR['ldp_q'],
                       'stp': PAIR['stp'], 'stp_q': PAIR['stp_q'], 'two_ldr': 'ldr x6, [x1, #16]@ldr x7, [x1, #24]'}.items():
        for free in range(6):
            body = []
            for c in range(8):
                body += [*fill(line, 0, c).split('@'), *[f'add x{12 + i}, x2, x3' for i in range(free)]]
            out.test(f'beside/{name}/{free}', body, 8, 300)
    # Vector instructions that hot loops use and PAIR has only a cousin of: their results' delays.
    more = {
        'and': 'and v16.16b, v0.16b, v1.16b', 'ext': 'ext v16.16b, v0.16b, v1.16b, #4', 'uzp': 'uzp1 v16.8h, v0.8h, v1.8h',
        'rev': 'rev64 v16.4s, v0.4s', 'movi': 'movi v16.4s, #1', 'mov': 'mov v16.16b, v0.16b', 'sxtl': 'sxtl v16.4s, v0.4h',
        'ushr': 'ushr v16.4s, v0.4s, #3', 'sshl': 'sshl v16.4s, v0.4s, v1.4s', 'ssra': 'ssra v16.4s, v0.4s, #3',
        'xtn': 'xtn v16.4h, v0.4s', 'shrn': 'shrn v16.4h, v0.4s, #3', 'sqxtn': 'sqxtn v16.4h, v0.4s', 'sqrshrn': 'sqrshrn v16.4h, v0.4s, #3',
        'cmgt': 'cmgt v16.4s, v0.4s, v1.4s', 'bsl': 'bsl v16.16b, v0.16b, v1.16b', 'smin': 'smin v16.4s, v0.4s, v1.4s',
        'saddl': 'saddl v16.4s, v0.4h, v1.4h', 'addv': 'addv s16, v0.4s', 'addp': 'addp v16.4s, v0.4s, v1.4s', 'sqadd': 'sqadd v16.8h, v0.8h, v1.8h',
        'smull': 'smull v16.4s, v0.4h, v1.4h', 'smlal': 'smlal v16.4s, v0.4h, v1.4h', 'mla': 'mla v16.4s, v0.4s, v1.4s', 'mul16': 'mul v16.8h, v0.8h, v1.8h',
        'sqdmulh': 'sqdmulh v16.8h, v0.8h, v1.8h', 'tbl': 'tbl v16.16b, {v0.16b}, v1.16b', 'vscvtf': 'scvtf v16.4s, v0.4s', 'vfcvtzs': 'fcvtzs v16.4s, v0.4s',
        'half_add': 'add v16.2s, v0.2s, v1.2s', 'half_mul': 'mul v16.2s, v0.2s, v1.2s', 'fcvt': 'fcvt d16, s0', 'fcsel': 'fcsel s16, s0, s1, ne',
    }
    ends = {'add': 'add v20.4s, v16.4s, v1.4s', 'and': 'and v20.16b, v16.16b, v1.16b', 'zip': 'zip1 v20.4s, v16.4s, v1.4s', 'shl': 'shl v20.4s, v16.4s, #3',
            'mul': 'mul v20.4s, v16.4s, v1.4s', 'fadd': 'fadd v20.4s, v16.4s, v1.4s', 'store_data': 'str q16, [x1, #64]', 'umov': 'umov w7, v16.s[1]'}
    for m, make in more.items():
        for r, read in ends.items():
            for gap in (0, 1, 2, 3, 4):
                for wait in (1, 0):
                    last = read if wait else read.replace('v16', 'v3').replace('q16', 'q3')
                    body = [line for _ in range(8) for line in (make, *[f'add x{12 + i % 8}, x2, x3' for i in range(2 * gap)], last, 'add x20, x2, x3', 'add x21, x2, x3')]
                    out.test(f'wait/vector/{m}/{r}/{gap}/{wait}', body, 8, 300)
    # Taken branches inside a loop: how many, how far apart, what kind, and where source and target lie.
    for count in (1, 2, 3, 4, 8):
        for near in (1, 2, 3, 4, 6, 8, 12):
            for pad in (0, 4):
                for target in (0, 4):
                    body = []
                    for i in range(count):
                        body += [*[f'add x{6 + k % 8}, x2, x3' for k in range(near)], f'b @Lt{i}', '.balign 16', *['nop'] * (target // 4), f'@Lt{i}:']
                    out.test(f'taken/{count}/{near}/{pad}/{target}', body + ['add x14, x2, x3'] * near, 1, 4000, why=1, pad=pad)
    for name, line in {'b.cond': 'b.ne @T', 'cbz': 'cbnz x2, @T', 'tbz': 'tbnz x2, #0, @T', 'bl': 'bl @T', 'br': 'br x11'}.items():
        for target in (0, 4):
            body = [*[f'add x{6 + k}, x2, x3' for k in range(4)], line.replace('@T', '@Lt'), '.balign 16', *['nop'] * (target // 4), '@Lt:',
                    *[f'add x{13 + k}, x2, x3' for k in range(4)]]
            out.test(f'taken_kind/{name}/{target}', body, 1, 4000, why=1, setup=['adr x11, @Lt'])
    for work in (1, 2, 4, 8):
        body = ['bl @Lf', *['add x6, x2, x3'] * work, 'sub x28, x28, #1', 'cbnz x28, @Ll', 'b @Lend', '.balign 16', '@Lf:', *['add x7, x2, x3'] * work, 'ret', '@Lend:']
        out.test(f'call/{work}', [line.replace('@Ll', '@Ll') for line in body], 1, 4000, why=1, tail=['nop'])
    # The same instructions with the usual path falling through or taken around a rare block.
    for name, body in {
        'falls': ['add x6, x2, x3', 'cmp x2, x3', 'b.eq @Lr', 'add x7, x2, x3', '@Lb:', 'add x8, x2, x3', 'add x10, x2, x3'],
        'taken': ['add x6, x2, x3', 'cmp x2, x3', 'b.ne @Lb', 'add x7, x2, x3', 'add x11, x2, x3', '@Lb:', 'add x8, x2, x3', 'add x10, x2, x3'],
        'csel': ['add x6, x2, x3', 'cmp x2, x3', 'add x7, x2, x3', 'csel x7, x7, x4, eq', 'add x8, x2, x3', 'add x10, x2, x3'],
    }.items():
        out.test(f'path/{name}', body, 1, 4000, why=1, tail=['sub x28, x28, #1', 'cbnz x28, @Ll', 'b @Lend', '@Lr:', 'b @Lb' if name == 'falls' else 'nop', '@Lend:'])
    # Memory in order: a line at a time through the caches, with and without asking ahead.
    for kb in (16, 128, 768, 8192):
        loops = max(1, 16384 // kb)
        for name, line in {
            'read_ldp': ['ldp x6, x7, [x25]', 'ldp x10, x11, [x25, #16]', 'ldp x12, x13, [x25, #32]', 'ldp x14, x15, [x25, #48]'],
            'read_ldr_q': ['ldr q16, [x25]', 'ldr q17, [x25, #16]', 'ldr q18, [x25, #32]', 'ldr q19, [x25, #48]'],
            'touch': ['ldr x6, [x25]'], 'write_stp': ['stp x2, x3, [x25]', 'stp x2, x3, [x25, #16]', 'stp x2, x3, [x25, #32]', 'stp x2, x3, [x25, #48]'],
            'write_stnp': ['stnp q0, q1, [x25]', 'stnp q0, q1, [x25, #32]'], 'zero': ['dc zva, x25'],
        }.items():
            for ahead in ((0, 128, 256, 512) if name in ('read_ldp', 'touch') else (0,)):
                body = ['mov x25, x1', f'mov x26, #{kb * 16}', '@Lm:', *([f'prfm pldl1keep, [x25, #{ahead}]'] if ahead else []), *line,
                        'add x25, x25, #64', 'sub x26, x26, #1', 'cbnz x26, @Lm']
                out.test(f'stream/{name}/{kb}K/{ahead}', body, 1, loops, why=1, other=64)
        for ahead in (0, 128, 256, 512):
            body = ['mov x25, x1', 'mov x27, x9', f'mov x26, #{kb * 16}', '@Lm:', *([f'prfm pldl1keep, [x25, #{ahead}]'] if ahead else []),
                    *[line for o in (0, 16, 32, 48) for line in (f'ldp x6, x7, [x25, #{o}]', f'stp x6, x7, [x27, #{o}]')],
                    'add x25, x25, #64', 'add x27, x27, #64', 'sub x26, x26, #1', 'cbnz x26, @Lm']
            out.test(f'stream/copy/{kb}K/{ahead}', body, 1, loops, why=1, other=64)
    out.write(path)
    return len(out.table)


def read(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.startswith('{')]
    if not rows or rows[0].get('core_model') != 1:
        raise ValueError('need the output of core-model')
    return rows[0], {r['test']: r for r in rows[1:]}


def slopes(tests):
    """Cycles for one more copy of each pair. The loop's own cost cancels."""
    found = {}
    for name, r in tests.items():
        if name.startswith('pair/') and name.endswith('/24'):
            small = tests[name[:-2] + '8']
            found[tuple(name.split('/')[1:3])] = (r['cycles'] / r['loops'] - small['cycles'] / small['loops']) / 16
    return found


def waits(tests):
    """Cycles a reader waits for its result, by how many cycles of work stand between."""
    found = defaultdict(dict)
    for name, r in tests.items():
        if name.startswith('wait/') and name.endswith('/1'):
            _, kind, maker, reader, gap, _ = name.split('/')
            control = tests.get(name[:-1] + '0') or tests.get(f'wait/{kind}/cmp/{reader}/{gap}/0')
            found[kind, maker, reader][int(gap)] = (r['cycles'] - control['cycles']) / r['loops'] / r['copies']
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('emit', 'read'))
    parser.add_argument('file')
    args = parser.parse_args()
    if args.command == 'emit':
        print(emit(args.file), 'sequences')
        return
    head, tests = read(args.file)
    print('A53', head['midr'], 'core', head['core'])
    print('\nCycles for two instructions that need nothing from each other')
    for (a, b), cycles in sorted(slopes(tests).items(), key=lambda row: (round(row[1], 1), row[0])):
        print(f'{cycles:6.2f}  {a}, {b}')
    print('\nCycles a reader waits, with 0, 1, 2 ... cycles of other work before it')
    for key, gaps in sorted(waits(tests).items()):
        if max(gaps.values()) > 0.2:
            print(f"{'/'.join(key):40}", ' '.join(f'{gaps[g]:5.2f}' for g in sorted(gaps)))
    for name, r in tests.items():
        if name.split('/')[0] in ('loop', 'jump', 'copy', 'memory', 'walk', 'dispatch', 'code', 'guess', 'chase', 'beside', 'taken', 'taken_kind', 'call', 'path', 'stream', 'same'):
            extra = {k: round(v / r['loops'], 2) for k, v in r.items()
                     if k not in ('test', 'loops', 'copies', 'cycles') and v / r['loops'] >= 0.05} if 'loops' in r else ''
            print(f"{name:28} {r['cycles'] / r.get('loops', 1):9.2f}", extra)


if __name__ == '__main__':
    main()
