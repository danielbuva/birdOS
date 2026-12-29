#!/usr/bin/env python3
"""bird-boot's file system reader and selector parser on real FAT32 cards, sound and damaged."""
import os
from pathlib import Path
import platform
import random
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[3]
BOOT = ROOT / 'kernel/bird-boot'
FIRST = 32768 * 512
MISSING = [tool for tool in ('mkfs.vfat', 'mcopy', 'mmd', 'mdel') if not shutil.which(tool)]
WITHOUT_BROTLI = {name: value for name, value in os.environ.items() if name != 'BROTLI_TGZ'}


def run(*command, **more):
    return subprocess.run([str(part) for part in command], check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, **more).stdout.decode()


# What U-Boot's bird-safe.c needs on a PC. check/chain.c has the rest.
SAFE_HOST = '''
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#undef __section
#define __section(x)
#define readl		chain_readl
#define writel		chain_writel
#define mdelay(ms)	((void)0)
#define cpu_to_fdt32(v)	(v)
#define fdt_setprop(...) 0
#define min(a, b)	((a) < (b) ? (a) : (b))
typedef uint32_t u32, fdt32_t;
u32 chain_readl(unsigned long a);
void chain_writel(u32 v, unsigned long a);
char *env_get(const char *name);
'''


class BirdBoot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.work = Path(cls.directory.name)
        cls.program = cls.work / 'test-files'
        cc = os.environ.get('CC') or shutil.which('clang') or 'cc'
        run(cc, '-std=gnu11', '-g', '-O1', '-Wall', '-Wextra', '-Werror', '-Wno-sign-compare',
            '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
            '-I', BOOT, BOOT / 'check/test-files.c', BOOT / 'check/first-files.c',
            BOOT / 'files.c', BOOT / 'choice.c', BOOT / 'step.c', '-o', cls.program)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def say(self, *arguments):
        return subprocess.run([str(self.program), *map(str, arguments)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, timeout=120,
                              env={**os.environ, 'ASAN_OPTIONS': 'detect_leaks=0'})

    def selector(self, text):
        path = self.work / 'selector'
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
        result, first = self.say('selector', path), self.say('kernel', path)
        self.assertEqual((result.returncode, first.returncode), (0, 0), result.stdout + first.stdout)
        lines = result.stdout.splitlines()
        # The first part of two knows less, but never another kernel.
        if lines != ['odd']:
            self.assertEqual(first.stdout.splitlines(), lines[:1])
        return lines

    def test_first_part_reads_one_line(self):
        """What a later build may add to its selector must not stop the part that nobody can change any more."""
        for text, want in ((b'# new\nLABEL x\n  FUTURE a b c\n  LINUX /a/b/KERNEL\n  LINUX /c\n', '/a/b/KERNEL'), (b'LINUX /K', '/K'),
                           (b'LINUXX /K\n', 'edited'), (b'LINUX K\n', 'edited'), (b'LINUX \n', 'edited'), (b'LINUX', 'edited'), (b'', 'odd'),
                           (b'LINUX /' + b'k' * 300 + b'\n', 'edited'), (b'LINUX /a b\n', 'edited'),
                           # A person's is U-Boot's. One without the word is damaged, and the other selector's turn.
                           (b'LABEL x\n  kernel /a\n', 'edited'), (b'LABEL x\r\nLINUX /a\r\n', 'edited'), (b'LABEL x\nLINU', 'odd'),
                           (bytes(300), 'odd'), (b'\xff' * 4096, 'odd')):
            path = self.work / 'selector'
            path.write_bytes(text)
            self.assertEqual(self.say('kernel', path).stdout, want + '\n', text)

    def test_word_for_start(self):
        """Only the word on its own says that a build has a START."""
        for text, want in ((b'APPEND a bird.start=1 b\n', 'due'), (b'APPEND bird.start=1\n', 'due'), (b'APPEND bird.start=1', 'due'),
                           (b'APPEND bird.start=1\r\n', 'due'), (b'APPEND xbird.start=1\n', 'none'), (b'APPEND bird.start=10\n', 'none'),
                           (b'APPEND bird.start=0\n', 'none'), (b'APPEND bird.start=', 'none'), (b'', 'none')):
            path = self.work / 'selector'
            path.write_bytes(text)
            self.assertEqual(self.say('due', path).stdout, want + '\n', text)

    def test_steps(self):
        """step.c against the rules in words (docs/LOADER_LOCK.md), for every count, result and kind of build."""
        start, uboot, restart, stop, look, spare = range(6)
        ok, odd, broken = 0, -1, -2
        lines = self.say('steps').stdout.splitlines()
        self.assertEqual(len(lines), 256 * 3 * 2 * 7)
        for line in lines:
            asked, answer = line.split(': ')
            what, count, said, alone = asked.split()
            count, said, alone = int(count), int(said), alone == '1'
            got = tuple(map(int, answer.split()))        # what next, and the count to write or -1
            if what == 'spare' and said == odd:
                want = (start, 4)       # the spare build. From a count of 3 on lock.c doesn't ask any more
            elif what == 'back-spare':
                want = (uboot, -1) if said == odd else (restart, -1)
            elif what == 'begin':
                want = {0: (start, 1), 1: (look, -1), 2: (look, -1), 3: (spare, -1), 4: (uboot, -1)}.get(count, (stop, 0))
            elif what in ('read', 'spare') and not count:
                want = {ok: (start, -1), odd: (uboot, 0), broken: (restart, -1)}[said]
            elif what in ('read', 'spare'):
                want = (uboot, -1) if said or not alone else (start, count + 1)
            elif what == 'uncounted':
                want = (start if said == ok and alone else uboot, -1)
            elif what == 'back':
                want = (uboot, 0) if said == odd and not alone else (restart, -1)
            else:
                want = (restart, count + 1) if 0 < count < 3 else (stop, 0)
            self.assertEqual(got, want, line)
            self.assertFalse(alone and got[0] == uboot and what in ('back',), line)

    def test_selector(self):
        shipped = (ROOT / 'kernel/rocknix/stock-root/extlinux.conf').read_text()
        want = [line.split(' ', 1)[1] for word in ('LINUX', 'INITRD', 'FDT', 'APPEND')
                for line in map(str.strip, shipped.splitlines()) if line.startswith(word + ' ')]
        self.assertEqual(self.selector(shipped), want)
        self.assertEqual(self.selector(shipped.rstrip('\n')), want)
        self.assertEqual(self.selector('DEFAULT BIRD\nPROMPT 0\nTIMEOUT 0\n' + shipped), want)
        odd = [
            '', '\n', 'LABEL BIRD\n', shipped + shipped, shipped + 'LABEL TWO\n',
            shipped + '  LINUX /other\n', shipped + '# note\n', shipped + '\t\n',
            shipped.replace('\n', '\r\n'), shipped.replace('quiet', '${x}'), shipped.replace('quiet', 'a\\ b'),
            shipped.replace('LINUX /', 'LINUX '), shipped.replace('KERNEL', 'KER NEL'),
            shipped.replace('FDT', 'FDTDIR'), shipped.replace('INITRD', 'initrd'),
            'DEFAULT OTHER\n' + shipped, 'TIMEOUT 50\n' + shipped, 'MENU TITLE birdOS\n' + shipped,
            shipped.replace('quiet', 'q' * 1100), shipped.replace('KERNEL', 'K' * 300),
            shipped.replace('LABEL BIRD\n', ''), shipped.encode() + b'\0', shipped.replace('quiet', 'sch\u00f6n'),
        ]
        for text in odd:
            self.assertEqual(self.selector(text), ['odd'], text)
        source = random.Random(1)
        for _ in range(300):
            data = bytearray(shipped.encode())
            for _ in range(source.randrange(1, 6)):
                data[source.randrange(len(data))] = source.randrange(256)
            self.selector(bytes(data[:source.randrange(len(data) + 1)]))

    def test_trial(self):
        """One try for a new build, and no second one whatever ends it."""
        armed, tried, failed = 0x42545231, 0x42545232, 0x42545230
        none, new, after = range(3)

        def step(word):
            then, which = self.say('trial', f'{word:x}').stdout.split()
            return int(then, 16), int(which)
        self.assertEqual(step(armed), (tried, new))
        self.assertEqual(step(tried), (failed, after))
        # A failed try stays on record and changes no start. Every other word is no trial.
        for word in (failed, 0, 1, 0xffffffff, armed + 2, failed - 1, 0x42545531, 0x42545530):
            self.assertEqual(step(word), (word, none))

    def test_late_archive(self):
        """Linux has to be able to wait, and to say that it runs, before a selector may let the loader leave early."""
        words = (ROOT / 'kernel/rocknix/stock-root/extlinux.conf').read_text().split()
        if 'bird.archive=late' in words:
            self.assertIn('bird.unfinished=1', words)
            self.assertIn('\nlate_archive=1\n', (ROOT / 'tools/system/kernel.sh').read_text())

    def card(self, cluster, files, prepare=None):
        fat, image, one = self.work / 'fat', self.work / 'card', self.work / 'one'
        fat.unlink(missing_ok=True)
        with open(fat, 'wb') as file:
            file.truncate(max(40, 34 * cluster) << 20)
        run('mkfs.vfat', '-F32', f'-s{cluster}', '-n', 'BIRD', fat)
        if prepare:
            prepare(fat)
        for path, data in files.items():
            one.write_bytes(data)
            for depth in range(2, path.count('/') + 1):
                subprocess.run(['mmd', '-D', 's', '-i', str(fat), '::' + '/'.join(path.split('/')[:depth])],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            run('mcopy', '-i', fat, one, '::' + path)
        with open(image, 'wb') as file:
            file.seek(FIRST)
            file.write(fat.read_bytes())
        return image

    def same(self, image, path, data):
        copy = self.work / 'copy'
        copy.write_bytes(data)
        result = self.say(image, path, copy)
        self.assertEqual(result.returncode, 0, f'{path}: {result.stdout}')
        return int(result.stdout.split()[0])

    def refused(self, image, path):
        self.assertEqual(self.say(image, path, '-').returncode, 0, path)

    def test_files(self):
        if MISSING:
            self.skipTest('needs ' + ', '.join(MISSING))
        source = random.Random(2)
        release = '/bird-releases/v6.23-full'
        files = {
            '/extlinux/extlinux.conf': source.randbytes(331),
            f'{release}/KERNEL': source.randbytes(3_000_001),
            f'{release}/bird-initramfs.cpio.gz': source.randbytes(512 * 700),
            f'{release}/dtb.img': source.randbytes(49_444),
            f'{release}/a name that needs more than two long entries.txt': source.randbytes(1),
        }
        for cluster in (1, 2, 8):
            image = self.card(cluster, files)
            for path, data in files.items():
                self.assertEqual(self.same(image, path, data), 1)
                self.same(image, path.upper(), data)
            for path in ('/none', '/extlinux', '/extlinux/', '/extlinux/extlinux.con', '/extlinux/extlinux.confx',
                         f'{release}/KERNEL/x', '', 'extlinux/extlinux.conf', '//extlinux', '/BIRD',
                         '/extlinux/extlin~1.con/'):
                self.refused(image, path)

    def test_pieces_and_a_full_directory(self):
        if MISSING:
            self.skipTest('needs ' + ', '.join(MISSING))
        source = random.Random(3)
        kernel = source.randbytes(2_000_000)

        def holes(fat):
            small, names = self.work / 'small', self.work / 'names'
            small.write_bytes(bytes(100 << 10))
            names.mkdir(exist_ok=True)
            run('mmd', '-i', fat, '::hole', '::deep')
            for i in range(60):
                run('mcopy', '-i', fat, small, f'::hole/{i}')
            # The directory itself needs many clusters, with deleted entries between.
            for i in range(200):
                (names / f'a rather long file name number {i}').write_bytes(b'x')
            run('mcopy', '-i', fat, *sorted(names.iterdir()), '::deep/')
            run('mdel', '-i', fat, *(f'::deep/a rather long file name number {i}' for i in range(0, 200, 3)))
            free = int(''.join(run('mdir', '-i', fat, '::').split('bytes free')[0].splitlines()[-1].split()))
            with open(small, 'wb') as file:
                file.truncate(free - 8192)
            run('mcopy', '-i', fat, small, '::hole/rest')
            run('mdel', '-i', fat, *(f'::hole/{i}' for i in range(0, 60, 2)))

        image = self.card(1, {'/deep/KERNEL': kernel}, holes)
        self.assertGreater(self.same(image, '/deep/KERNEL', kernel), 10)
        self.same(image, '/deep/a rather long file name number 199', b'x')
        self.refused(image, '/deep/a rather long file name number 198')

    def test_one_read_for_two_chains(self):
        """Each command costs START about 2 ms on a handheld, whatever it brings."""
        if MISSING:
            self.skipTest('needs ' + ', '.join(MISSING))
        source, folder = random.Random(5), '/bird-releases/v1/'
        for sizes, want in (((460_000, 4_300_000), (1, 0)), ((4_300_000, 460_000), (1, 0)), ((460_000, 0, 4_300_000), (1, 0)), ((3_000, 5_000), (0, 1)),
                            # Too far from each other, and one that is longer than all that is kept
                            ((460_000, 20_000_000, 4_300_000), (1, 1)), ((460_000, 9_000_000), (1, 8))):
            names = ('KERNEL', 'other', 'archive') if len(sizes) == 3 else ('KERNEL', 'archive')
            image = self.card(2, {folder + name: source.randbytes(size or 1) for name, size in zip(names, sizes)})
            result = self.say('both', image, folder + 'KERNEL', folder + 'archive', folder + 'none')
            self.assertEqual((result.returncode, result.stdout.split()[:2]), (0, [str(n) for n in want]), sizes)

    def test_damage(self):
        if MISSING:
            self.skipTest('needs ' + ', '.join(MISSING))
        image = self.card(1, {f'/bird-releases/v1/{name}': random.Random(4).randbytes(300_000) for name in ('KERNEL', 'archive')})
        result = self.say('damage', image, '/bird-releases/v1/KERNEL', 4000, '/bird-releases/v1/archive')
        self.assertEqual(result.returncode, 0, result.stdout[-3000:])
        # Every damage to the boot sector that matters is refused, not guessed at.
        data = image.read_bytes()
        for offset, value in ((11, b'\0\x04'), (13, b'\0'), (13, b'\x03'), (14, b'\0\0'), (16, b'\0'), (16, b'\x07'),
                              (22, b'\x01\0'), (32, b'\0\0\0\0'), (36, b'\0\0\0\0'), (36, b'\x01\0\0\0'),
                              (44, b'\0\0\0\0'), (44, struct.pack('<I', 0x0ffffff0)), (82, b'FAT16   '), (510, b'\0\0')):
            damaged = bytearray(data)
            damaged[FIRST + offset:FIRST + offset + len(value)] = value
            broken = self.work / 'broken'
            broken.write_bytes(damaged)
            self.refused(broken, '/bird-releases/v1/KERNEL')

    def test_image(self):
        """The size and the two words BL31 looks for, when a cross compiler and the archive are here."""
        archive = Path(os.environ.get('UBOOT_TGZ', ROOT / 'kernel/work/loader/u-boot-2026.01.tar.gz'))
        if not shutil.which('aarch64-linux-gnu-gcc') or not archive.is_file():
            print('skip - bird-boot image: no aarch64-linux-gnu-gcc or pinned U-Boot archive')
            return
        uboot = self.work / 'uboot'
        uboot.write_bytes(bytes(1000) + b'bird.unfinished=1')
        out = self.work / 'build'
        run(BOOT / 'build.sh', archive, uboot, 640, out, env=WITHOUT_BROTLI)
        image = (out / 'bird-boot.bin').read_bytes()
        self.assertLess(len(image), 100_000)
        self.assertEqual(struct.unpack_from('<QQ', image, 8), (0x4a000000, len(image)))
        self.assertEqual(len(image) % 64, 8)    # the tree is read next to its place, see link.ld
        self.assertEqual((out / 'uboot.bin').read_bytes(), uboot.read_bytes())

    def test_two_parts(self):
        """The first part alone, and START with the head that agreement.h describes."""
        archive = Path(os.environ.get('UBOOT_TGZ', ROOT / 'kernel/work/loader/u-boot-2026.01.tar.gz'))
        if not shutil.which('aarch64-linux-gnu-gcc') or not archive.is_file():
            print('skip - bird-boot in two parts: no aarch64-linux-gnu-gcc or pinned U-Boot archive')
            return
        uboot = self.work / 'uboot'
        uboot.write_bytes(bytes(1000) + b'bird.unfinished=1')
        brotli = Path(os.environ.get('BROTLI_TGZ', ROOT / 'kernel/work/composition/boot/brotli.tgz'))
        kinds = [(0, 1, {}), (1, 1, {})]
        if brotli.is_file():
            kinds.append((0, 2, {'HALVES_ONLY': '1', 'BROTLI_TGZ': str(brotli)}))    # as a build has it
        else:
            print('skip - START for a kernel in two halves: no pinned Brotli archive')
        for alone, needs, more in kinds:
            out = self.work / f'two-{alone}-{needs}'
            run(BOOT / 'build.sh', archive, uboot, 640, out, env={**WITHOUT_BROTLI, 'TWO_PARTS': '1', 'START_ALONE': str(alone), **more})
            image, start = (out / 'bird-boot.bin').read_bytes(), (out / 'START').read_bytes()
            self.assertLess(len(image), 24 << 10)
            self.assertEqual((struct.unpack_from('<QQ', image, 8), len(image) % 64), ((0x4a000000, len(image)), 8))
            magic, total, version, size, entry, flags = struct.unpack_from('<4IQI', start)
            self.assertEqual((magic, total, version, size, flags), (0x54525453, zlib.crc32(start[8:]), needs, len(start), alone))
            self.assertTrue(0x4a100040 <= entry < 0x4a100000 + size)
            # The first part must not know how a kernel is packed or what a tree is.
            self.assertNotIn(b'pmic', image)
            # Only a START with the second core knows two halves, and that one reads no zstd.
            names = run('aarch64-linux-gnu-nm', out / 'START.elf')
            self.assertEqual(('BrotliDecoder' in names, 'ZSTD_' in names), (needs == 2, needs == 1))

    def test_chains(self):
        """Start after start, with U-Boot's own count: every chain ends in a system that runs or at the light."""
        if platform.machine() != 'x86_64':
            print('skip - chains of starts: lock-host.c makes x86-64 code')
            return
        lock = (BOOT / 'lock.c').read_text()
        lock, sums = re.subn(r'static u32 crc32\(.*?\n}\n', '', lock, flags=re.S)
        lock, flushes = re.subn(r'\tasm volatile\(.*?\);\n', '', lock)
        self.assertEqual((sums, flushes), (1, 1))
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            (work / 'lock.c').write_text('#define writel(v, a) (moment(), (writel)(v, a))\n#define watchdog(m) (arm(), (watchdog)(m))\n' + lock)
            (work / 'uboot.h').write_text('#define UBOOT_SECTOR 1024\n#define UBOOT_BYTES 4\n#define UBOOT_CRC 0x2144df1cu\n')
            # The one file that the two patches make in U-Boot.
            place = 'board/sunxi/bird-safe.c'
            (work / place).parent.mkdir(parents=True)
            for name in ('safe', 'count'):
                text = (ROOT / f'kernel/uboot-fast/jump/patches/{name}.patch').read_text()
                part, = re.findall(rf'^--- [^\n]*\n\+\+\+ b/{place}\n.*?(?=^diff --git|\Z)', text, flags=re.S | re.M)
                subprocess.run(['patch', '-p1', '--fuzz=0', '-s', '-d', work], input=part, text=True, check=True)
            (work / 'safe.c').write_text(SAFE_HOST + re.sub('#include <.*>\n', '', (work / place).read_text()) + '''
                void uboot_reset(void) { bird_safe = says_it_runs = false; memset(state, 0, sizeof(state)); }
                ''')
            run(os.environ.get('CC', 'cc'), '-std=gnu11', '-w', '-O1', '-I', work, '-I', BOOT, '-I', ROOT / 'tools/loader-model',
                f'-DLOCK_C="{work}/lock.c"', BOOT / 'check/chain.c', work / 'safe.c', BOOT / 'step.c', BOOT / 'choice.c', '-o', work / 'chain')
            for times in '1234':
                done = subprocess.run([work / 'chain', times], stdout=subprocess.PIPE, text=True)
                self.assertEqual(done.returncode, 0, done.stdout)

    def test_branch(self):
        """What branch.py packs, branch.h undoes: every kind of word, at the ends of each range."""
        branch = runpy.run_path(str(BOOT / 'branch.py'))
        words = [random.getrandbits(32) for _ in range(300_000)]
        words += [0x94000000 | random.getrandbits(26) for _ in range(300_000)]
        words += [0x90000000 | random.getrandbits(31) & 0x60ffffff for _ in range(300_000)]
        for page in (0, 1, 0x1ffff, 0x20000, 0x1dffff, 0x1e0000, 0x1fffff):
            words += [0x90000000 | (page & 3) << 29 | (page >> 2) << 5 | r for r in range(32)]
        random.shuffle(words)
        data = struct.pack(f'<{len(words)}I', *words) + b'end'
        packed = branch['change'](data, 1)
        self.assertNotEqual(packed, data)
        self.assertEqual(branch['change'](packed, -1), data)
        (self.work / 'branch.c').write_text('''#include <stdint.h>
            #include <stdio.h>
            typedef uint32_t u32;
            #include "branch.h"
            int main(void) { u32 w, at = 0; for (; fread(&w, 4, 1, stdin) == 1; at += 4) {
                w = branch_undo(w, at); fwrite(&w, 4, 1, stdout); } return 0; }''')
        cc = os.environ.get('CC') or shutil.which('clang') or 'cc'
        run(cc, '-O1', '-Wall', '-Wextra', '-Werror', '-I', BOOT, self.work / 'branch.c', '-o', self.work / 'branch')
        undone = subprocess.run([self.work / 'branch'], input=packed[:-3], stdout=subprocess.PIPE, check=True).stdout
        self.assertEqual(undone, data[:-3])

    def test_package(self):
        package = runpy.run_path(str(BOOT / 'package.py'))
        tree = runpy.run_path(str(BOOT / 'tree.py'))['tree']()
        self.assertLess(len(tree), 512)
        found, _ = package['nodes'](tree)
        chip, = (props for name, props in found.items() if name.endswith('/pmic@34'))
        self.assertIn(b'x-powers,axp717', chip['compatible'])

        parts = {'uboot': os.urandom(4096), 'atf': os.urandom(41065), 'fdt-1': os.urandom(35000)}
        loader = os.urandom(40960) + fit(parts)
        proper = package['uboot'](loader)
        self.assertEqual(proper, parts['uboot'] + parts['fdt-1'])
        program = os.urandom(120328)      # as large as with the two cores' decoder
        out = package['join'](loader, program, tree, proper)
        self.assertEqual(out[:40960], loader[:40960])
        self.assertEqual(package['images'](out)[0], {'uboot': program, 'atf': parts['atf'], 'fdt-1': tree})
        self.assertTrue(out[(package['UBOOT_SECTOR'] - 16) * 512:].startswith(proper))
        for bad in ((program, proper + b'x'), (program + b'x', proper), (os.urandom(600008), proper)):
            with self.assertRaises(AssertionError):
                package['join'](loader, bad[0], tree, bad[1])

        # The name that Linux reads is in the loader file, or in START beside it. Never in both, never in none.
        name = b'bird-boot 1\0'
        named = program[:-len(name)] + name
        for inside, start, fine in ((named, None, True), (program, name, True), (named, name, False),
                                    (program, None, False), (program, b'another', False)):
            with self.subTest(start=start, fine=fine), tempfile.TemporaryDirectory() as folder:
                folder = Path(folder)
                for file, data in (('loader.bin', loader), ('bird-boot.bin', inside), ('bird-boot.dtb', tree), ('uboot.bin', proper)):
                    (folder / file).write_bytes(data)
                if start:
                    (folder / 'START').write_bytes(start)
                done = subprocess.run([sys.executable, '-B', BOOT / 'package.py', 'join', folder / 'loader.bin', folder, folder / 'new.bin'],
                                      capture_output=True)
                self.assertEqual((done.returncode == 0, (folder / 'new.bin').exists()), (fine, fine), done.stderr)

    def test_second_copy(self):
        package = runpy.run_path(str(BOOT / 'package.py'))
        first = bytearray(b'\x16\0\0\xeaeGON.BT0' + os.urandom(28672 - 12))
        first[16:20], first[2000:2004] = struct.pack('<I', len(first)), b'BPLC'
        front = bytes(first).ljust(32768, b'\0') + fit({'uboot': os.urandom(20808), 'atf': os.urandom(41065), 'fdt-1': os.urandom(336)})
        front = front.ljust(-(-len(front) // 512) * 512, b'\0')
        proper = os.urandom(5120)
        loader = front.ljust((1024 - 16) * 512, b'\0') + proper
        out, at = package['copy'](loader), (512 - 16) * 512
        self.assertEqual(out[at:at + len(front)], front)
        self.assertEqual(out[:at] + bytes(len(front)) + out[at + len(front):], loader)
        with self.assertRaises(AssertionError):
            package['copy'](out)                                    # it has one
        with self.assertRaises(AssertionError):
            package['copy'](loader.replace(b'BPLC', b'none'))       # its images' places are not relative to it


def fit(parts):
    """A minimal FIT with its data behind it, as build.sh packs a loader."""
    strings = b'data-offset\0data-size\0'
    node = lambda name, inside: struct.pack('>I', 1) + (name + b'\0').ljust(len(name) // 4 * 4 + 4, b'\0') + inside + struct.pack('>I', 2)
    inside, data = b'', b''
    for name, part in parts.items():
        numbers = struct.pack('>8I', 3, 4, 0, len(data), 3, 4, 12, len(part))
        inside += node(name.encode(), numbers)
        data += part.ljust(-(-len(part) // 512) * 512, b'\0')
    body = node(b'', node(b'images', inside)) + struct.pack('>I', 9)
    size = 56 + len(body) + len(strings)
    head = struct.pack('>10I', 0xd00dfeed, size, 56, 56 + len(body), 40, 17, 16, 0, len(strings), len(body)) + bytes(16)
    return (head + body + strings).ljust(-(-size // 4) * 4, b'\0') + data


if __name__ == '__main__':
    if sys.platform == 'darwin' and MISSING:
        print('skip - cards need', ', '.join(MISSING))
    unittest.main()
