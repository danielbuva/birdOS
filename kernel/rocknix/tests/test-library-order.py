#!/usr/bin/env python3
"""library-order.py on small made-up programs: the busy library goes first, nothing else in the file
changes, and an order that would take a symbol from another library is refused."""
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('library_order', ROOT / 'tools/system/library-order.py')
order = importlib.util.module_from_spec(spec)
spec.loader.exec_module(order)
if not shutil.which('clang') or not shutil.which('ld.lld'):
    print('SKIP: needs clang and lld')
    sys.exit(77)


class Case(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for folder in ('usr/lib', 'usr/bin'):
            (self.root / folder).mkdir(parents=True)

    def build(self, name, text, *libraries, program=False):
        out = self.root / ('usr/bin' if program else 'usr/lib') / name
        source = self.root / 'source.c'
        source.write_text(text)
        kind = ['-pie', '-Wl,-e,main,--dynamic-linker=/lib/ld-linux-aarch64.so.1'] if program else ['-shared', f'-Wl,-soname,{name}']
        subprocess.run(['clang', '--target=aarch64-linux-gnu', '-fuse-ld=lld', '-nostdlib', '-fPIC', '-fno-builtin', '-O1', '-Wl,--hash-style=gnu,--no-as-needed,-z,now',
                        *kind, '-o', out, source, *(self.root / 'usr/lib' / n for n in libraries)], check=True)
        return out

    def program(self, conflict=''):
        calls = [f'c{n}' for n in range(40)]
        self.build('libc.so.6', '\n'.join(f'int {c}(void) {{ return 1; }}' for c in calls) + '\nint frexp(void) { return 1; }')
        self.build('libm.so.6', 'int frexp(void) { return 1; }\nint sine(void) { return 1; }')
        small = [f'lib{n}.so' for n in range(7)]
        for n, name in enumerate(small):
            self.build(name, f'int own{n}(void) {{ return 1; }}\n' + (conflict if n == 3 else ''))
        used = [*calls, 'frexp', 'sine', 'own1']
        text = '\n'.join(f'int {c}(void);' for c in used) + '\nint main(void) { return ' + ' + '.join(f'{c}()' for c in used) + '; }'
        return self.build('player', text, *small, 'libm.so.6', 'libc.so.6', program=True)

    def run_it(self, *extra):
        return subprocess.run([sys.executable, '-B', ROOT / 'tools/system/library-order.py', self.root, *extra], check=True, capture_output=True, text=True).stdout

    def test_the_busy_library_goes_first(self):
        path = self.program()
        before = path.read_bytes()
        self.assertIn('with libc.so.6, libm.so.6 first', self.run_it())
        self.assertEqual(path.read_bytes(), before)             # only said
        self.run_it('--write')
        after, old, new = path.read_bytes(), None, order.Elf(path)
        path.write_bytes(before)
        old = order.Elf(path)
        self.assertEqual(new.needed[:2], ['libc.so.6', 'libm.so.6'])
        self.assertEqual(sorted(new.needed), sorted(old.needed))
        self.assertEqual(new.needed[2:], [n for n in old.needed if n[3] in '0123456'])
        changed = {n // 16 * 16 for n, (a, b) in enumerate(zip(before, after)) if a != b}
        self.assertLessEqual(changed, set(old.needed_at))       # nothing but the list
        path.write_bytes(after)
        self.assertIn('0 programs', self.run_it('--write'))     # a second time finds nothing
        self.assertEqual(path.read_bytes(), after)

    def test_another_librarys_symbol_is_refused(self):
        self.program('int c7(void) { return 2; }')              # lib3 answers c7 today, the C library would tomorrow
        self.assertIn('0 programs', self.run_it('--write'))

    def test_a_missing_library_is_left_alone(self):
        path = self.program()
        before = path.read_bytes()
        (self.root / 'usr/lib/lib2.so').unlink()
        self.assertIn('left alone', self.run_it('--write'))
        self.assertEqual(path.read_bytes(), before)

    def test_the_switch_is_off(self):
        self.assertIn('\nlibrary_order=0\n', (ROOT / 'tools/system/console.sh').read_text())


unittest.main()
