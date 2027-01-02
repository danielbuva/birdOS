#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""later-libs.py LIB=SYMBOL,SYMBOL... >OUT.S

Write stand-ins for functions of shared libraries that a program needs only now and then. The program links the
stand-ins in place of the library. The first call of any of them loads the library and looks that function up, later
calls are one load and one jump more. Functions only: a stand-in can't take the place of data.

Linking the libraries themselves makes the loader open, map and relocate each one at every start, used or not.
A program that can't find such a library ends at the first call, and says which.
"""
import re
import sys


def write(libs):
    seen, out = set(), ["""/* Written by later-libs.py. */
\t.arch armv8-a
\t.section .note.GNU-stack,"",%progbits
\t.text
/* x16: number of the function. Everything that can hold an argument survives: x0 to x8 and q0 to q7. */
\t.type later, %function
later:
\t.cfi_startproc
\tstp x29, x30, [sp, #-224]!
\t.cfi_def_cfa_offset 224
\t.cfi_offset 29, -224
\t.cfi_offset 30, -216
\tmov x29, sp
\tstp x0, x1, [sp, #16]
\tstp x2, x3, [sp, #32]
\tstp x4, x5, [sp, #48]
\tstp x6, x7, [sp, #64]
\tstr x8, [sp, #80]
\tstp q0, q1, [sp, #96]
\tstp q2, q3, [sp, #128]
\tstp q4, q5, [sp, #160]
\tstp q6, q7, [sp, #192]
\tmov x0, x16
\tbl bird_later
\tmov x16, x0
\tldp x0, x1, [sp, #16]
\tldp x2, x3, [sp, #32]
\tldp x4, x5, [sp, #48]
\tldp x6, x7, [sp, #64]
\tldr x8, [sp, #80]
\tldp q0, q1, [sp, #96]
\tldp q2, q3, [sp, #128]
\tldp q4, q5, [sp, #160]
\tldp q6, q7, [sp, #192]
\tldp x29, x30, [sp], #224
\t.cfi_restore 30
\t.cfi_restore 29
\t.cfi_def_cfa_offset 0
\tbr x16
\t.cfi_endproc
\t.size later, .-later
"""]
    names, files = [], []
    for lib, symbols in libs:
        if not re.fullmatch(r"[\w.+-]+\.so[\w.]*", lib) or not symbols:
            raise SystemExit(f"not a library with functions: {lib}")
        files.append(lib)
        for s in symbols:
            if not re.fullmatch(r"[A-Za-z_]\w*", s) or s in seen:
                raise SystemExit(f"bad or repeated name: {s}")
            seen.add(s)
            n = len(names)
            names.append((s, len(files) - 1))
            out.append(f"""\t.globl {s}
\t.hidden {s}
\t.type {s}, %function
{s}:
\tadrp x17, bird_later_at+{8 * n}
\tldr x17, [x17, #:lo12:bird_later_at+{8 * n}]
\tmov x16, #{n}
\tcbz x17, later
\tbr x17
\t.size {s}, .-{s}
""")
    # Offsets, not addresses: nothing here needs the loader's help at a start.
    out.append("\t.section .rodata\n\t.balign 4\n\t.globl bird_later_name, bird_later_lib\n\t.hidden bird_later_name, bird_later_lib\nbird_later_name:\n")
    out += [f"\t.word .Ln{n} - bird_later_name, .Ll{l} - bird_later_name\n" for n, (_, l) in enumerate(names)]
    out += [f'.Ln{n}:\t.asciz "{s}"\n' for n, (s, _) in enumerate(names)]
    out += [f'.Ll{l}:\t.asciz "{f}"\n' for l, f in enumerate(files)]
    out.append(f"\t.bss\n\t.balign 8\n\t.globl bird_later_at\n\t.hidden bird_later_at\nbird_later_at:\n\t.zero {8 * len(names)}\n\t.size bird_later_at, {8 * len(names)}\n")
    return "".join(out).replace("bird_later_name, bird_later_lib", "bird_later_name")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    print(write([(a.partition("=")[0], [s for s in a.partition("=")[2].split(",") if s]) for a in sys.argv[1:]]), end="")
