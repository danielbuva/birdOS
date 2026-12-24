#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline checks. The synthetic ELF is only a table-reader fixture."""
import contextlib
import io
import struct
import tempfile
import unittest
from pathlib import Path

from front import HERE, base, exact, indirect, ran


def fixture():
    # Synthetic ET_REL. Section numbers 1..4 are code. 1 calls 2, data
    # names 3, and 4 is unreferenced. 1 also refers to an undefined name.
    strings = bytearray(b'\0')

    def name(s):
        offset = len(strings)
        strings.extend(s.encode()+b'\0')
        return offset

    def sym(n, i):
        return struct.pack('<IBBHQQ', name(n), 18, 0, i, 0, 4)

    def reloc(i, k):
        return struct.pack('<QQq', 0, i << 32 | k, 0)

    funcs = ['root', 'callee.isra.0', 'callback', 'idle']
    syms = bytes(24) + b''.join(sym(n,i+1) for i,n in enumerate(funcs)) + sym('missing',0)
    image = bytearray(64)
    headers = bytearray(64)

    def section(s, kind, flags, data, link=0, info=0, stride=0):
        offset = len(image)
        label = name(s)
        image.extend(data)
        headers.extend(struct.pack('<IIQQQQIIQQ', label, kind, flags, 0,
                                   offset, len(data), link, info, 1, stride))

    for n in funcs:
        section('.text.'+n, 1, 6, struct.pack('<I', 0xd63f0020 if n == 'callback' else 0))
    section('.data', 1, 3, bytes(8))
    section('.rela.text.root', 4, 0, reloc(2,283)+reloc(5,282), 8, 1, 24)
    section('.rela.data', 4, 0, reloc(3,257), 8, 5, 24)
    section('.symtab', 2, 0, syms, 9, 1, 24)
    section('.strtab', 3, 0, strings)
    image[:64] = struct.pack('<16sHHIQQQIHHHHHH', b'\x7fELF\2\1\1', 1,183,1,0,0,
                             len(image),0,64,0,0,64,10,9)
    return image+headers


class TestFront(unittest.TestCase):
    def test_lists(self):
        front = (HERE/'front.txt').read_text().splitlines()
        self.assertEqual(front, sorted(set(front)))
        self.assertFalse(ran().intersection(front))
        self.assertIn('dismiss_delayed_filename', front)
        self.assertEqual(base('f.isra.0.cold'), 'f')
        self.assertEqual(indirect(0xd61f0020), 'BR')
        self.assertIsNone(indirect(0xd65f03c0))
        sites = (HERE/'front-indirect.tsv').read_text().splitlines()
        self.assertEqual(len({int(s.split()[0],16) for s in sites}), 8710)
        self.assertTrue(all(len(s.split('\t')) == 5 for s in sites))

    def test_elf(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            t = Path(tmp)
            (t/'arch').mkdir()
            (t/'vmlinux.o').write_bytes(fixture())
            (t/'arch/root.o').write_bytes(fixture().replace(b'.text.c', b'.skip.c')
                                         .replace(b'.text.idle', b'.skip.idle'))
            late = t/'late.txt'
            late.write_text('.text.callee.isra.0\n.text.callback\n.text.idle\n')
            exact(t, late, t)
            self.assertEqual((t/'front.txt').read_text(), 'callback\ncallee\n')
            self.assertIn('missing', (t/'unresolved.tsv').read_text())
            self.assertIn('callback\tBLR\tfront', (t/'indirect.tsv').read_text())
            late.write_text('.text.stale\n')
            with self.assertRaises(ValueError):
                exact(t, late, t)


if __name__ == '__main__':
    unittest.main()
