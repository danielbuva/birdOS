#!/usr/bin/env python3
"""A patch beside a game becomes a game of its own (bird-patch.py, docs/PATCHES.md).

The patches are written here by small encoders that use every record kind. The
xdelta ones come from the real xdelta3, and are skipped where it is missing."""
import contextlib
import hashlib
import importlib.util
import io
import mmap
import pathlib
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import tracemalloc
import types
import unittest
import zipfile
import zlib
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
XDELTA = shutil.which("xdelta3")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


PATCH = load("bird_patch", ROOT / "bird-patch.py")
INDEX = load("bird_library_index", ROOT / "bird-library-index.py")

random.seed(7)
ORIGINAL = random.randbytes(200_000)
CHANGED = bytearray(ORIGINAL)
CHANGED[10:20] = b"TRANSLATED"
CHANGED[5000:5600] = b"\x55" * 600
CHANGED[9000:9100] = ORIGINAL[100:200]
CHANGED += b"more text at the end" * 50
CHANGED = bytes(CHANGED)


def beat(value):
    out = bytearray()
    while True:
        byte, value = value & 0x7F, value >> 7
        if not value:
            return bytes(out + bytes([byte | 0x80]))
        out.append(byte)
        value -= 1


def sealed(body, before, after):
    body += struct.pack("<II", zlib.crc32(before), zlib.crc32(after))
    return body + struct.pack("<I", zlib.crc32(body))


def ips(before=ORIGINAL, after=CHANGED):
    """Data records, one run, and growth."""
    out = bytearray(b"PATCH")

    def record(offset, data):
        out.extend(offset.to_bytes(3, "big") + len(data).to_bytes(2, "big") + data)

    record(10, after[10:20])
    out.extend((5000).to_bytes(3, "big") + b"\0\0" + (600).to_bytes(2, "big") + b"\x55")
    record(9000, after[9000:9100])
    record(len(before), after[len(before):])
    return bytes(out + b"EOF")


def bps(before=ORIGINAL, after=CHANGED):
    """SourceRead, TargetRead, SourceCopy and a TargetCopy that overlaps itself."""
    out = bytearray(b"BPS1" + beat(len(before)) + beat(len(after)) + beat(0))

    def action(kind, length):
        out.extend(beat((length - 1) << 2 | kind))

    def signed(value):
        out.extend(beat(abs(value) << 1 | (value < 0)))

    action(0, 10)
    action(1, 10)
    out.extend(after[10:20])
    action(0, 4980)
    action(1, 1)
    out.extend(b"\x55")
    action(3, 599)
    signed(5000)
    action(0, 3400)
    action(2, 100)
    signed(100)
    action(0, len(before) - 9100)
    action(1, len(after) - len(before))
    out.extend(after[len(before):])
    return sealed(bytes(out), before, after)


def ups(before=ORIGINAL, after=CHANGED):
    out = bytearray(b"UPS1" + beat(len(before)) + beat(len(after)))
    padded = before.ljust(len(after), b"\0")
    at = last = 0
    while at < len(after):
        if padded[at] == after[at]:
            at += 1
            continue
        start = at
        while at < len(after) and padded[at] != after[at]:
            at += 1
        out.extend(beat(start - last) + bytes(a ^ b for a, b in zip(padded[start:at], after[start:at])) + b"\0")
        last = at = at + 1
    return sealed(bytes(out), before, after)


def ppf3(before, changes, checked=True):
    out = bytearray(b"PPF30\x02" + b"d".ljust(50) + bytes([0, checked, 0, 0]))
    if checked:
        out.extend(before[0x9320:0x9720])
    for offset, data in changes:
        out.extend(struct.pack("<QB", offset, len(data)) + data)
    return bytes(out)


class BpsMemory(unittest.TestCase):
    def assert_bounded_apply(self, patch, original, expected):
        # Real BPS decoder and mmap writes, with an anonymous output mapping:
        # no filesystem timing/RSS claim, only Python allocation and byte parity.
        size = len(expected)
        expected_hash = hashlib.sha256(expected).digest()

        class Destination:
            def truncate(self, length):
                if length != size:
                    raise AssertionError(length)

            def fileno(self):
                return -1

        @contextlib.contextmanager
        def observe(fd, length):
            self.assertEqual((fd, length), (-1, size))
            with mmap.mmap(fd, length) as output:
                yield output
                self.assertEqual(hashlib.sha256(output).digest(), expected_hash)

        with mmap.mmap(-1, len(original)) as source:
            source[:] = original
            with mock.patch.object(PATCH, "mmap", types.SimpleNamespace(mmap=observe)):
                tracemalloc.start()
                try:
                    self.assertTrue(PATCH.bps(patch, source, Destination(), PATCH.nothing))
                    peak = tracemalloc.get_traced_memory()[1]
                finally:
                    tracemalloc.stop()
            self.assertEqual(hashlib.sha256(source).digest(), hashlib.sha256(original).digest())
        self.assertLess(peak, 2 << 20, f"BPS record heap peak: {peak} bytes")

    def test_large_source_records_have_bounded_heap(self):
        size = 16 << 20
        half = size // 2
        original = (bytes(range(251)) * (size // 251 + 1))[:size]
        expected = original[:half] + original[32:32 + half]
        body = b"BPS1" + beat(size) + beat(size) + beat(0)
        body += beat((half - 1) << 2)                # SourceRead
        body += beat((half - 1) << 2 | 2) + beat(64)  # SourceCopy from 32
        self.assert_bounded_apply(sealed(body, original, expected), original, expected)

    def test_large_target_records_have_bounded_heap(self):
        size = 16 << 20
        seed = bytes(range(251))
        repeated = (seed * (size // len(seed) + 1))[:size]
        large = repeated[:size // 2]
        for name, original, expected in (("repeat", seed, repeated),
                                         ("nonoverlap", large, large + large)):
            with self.subTest(name=name):
                body = b"BPS1" + beat(len(original)) + beat(len(expected)) + beat(0)
                body += beat((len(original) - 1) << 2)
                body += beat((len(expected) - len(original) - 1) << 2 | 3) + beat(0)
                self.assert_bounded_apply(sealed(body, original, expected), original, expected)


class UpsMemory(unittest.TestCase):
    def test_large_xor_record_has_bounded_heap(self):
        # A real in-memory stream; the peak includes the entire output.
        size = 16 << 20
        original = (bytes(range(251)) * (size // 251 + 1))[:size]
        original_hash = hashlib.sha256(original).digest()
        expected = original.translate(bytes(value ^ 0x55 for value in range(256)))
        body = b"UPS1" + beat(size) + beat(size) + beat(0) + b"\x55" * size + b"\0"
        patch = sealed(body, original, expected)
        with io.BytesIO() as out:
            tracemalloc.start()
            try:
                self.assertTrue(PATCH.ups(patch, original, out, PATCH.nothing))
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
            self.assertEqual(hashlib.sha256(out.getvalue()).digest(), hashlib.sha256(expected).digest())
        self.assertEqual(hashlib.sha256(original).digest(), original_hash)
        self.assertLess(peak, 3 * size, f"UPS XOR record heap peak: {peak} bytes")


class VcdiffMemory(unittest.TestCase):
    def test_large_target_copy_has_bounded_heap(self):
        # Original, uncompressed VCDIFF windows; not an xdelta3 oracle.
        def number(value):
            parts = [value & 127]
            value >>= 7
            while value:
                parts.append((value & 127) | 128)
                value >>= 7
            return bytes(reversed(parts))

        def delta(expected, data, instructions, addresses, source_length=0):
            kind = 5 if source_length else 4       # source window and Adler32
            segment = number(source_length) + number(0) if source_length else b""
            body = (number(len(expected)) + b"\0" + number(len(data))
                    + number(len(instructions)) + number(len(addresses))
                    + struct.pack(">I", zlib.adler32(expected)) + data + instructions + addresses)
            return b"\xd6\xc3\xc4\0\0" + bytes([kind]) + segment + number(len(body)) + body

        size = 16 << 20
        seed = bytes(range(251))
        original_hash = hashlib.sha256(seed).digest()
        repeated = (seed * (size // len(seed) + 1))[:size]
        half = repeated[:size // 2]
        for name, expected, data, instructions, source_length, limit in (
                ("run", b"a" * size, b"a", b"\0" + number(size), 0, 3 * size // 2),
                ("repeat", repeated, seed,
                 b"\x01" + number(len(seed)) + b"\x13" + number(size - len(seed)),
                 0, 3 * size // 2),
                ("source-crossing", repeated, b"", b"\x13" + number(size),
                 len(seed), 3 * size // 2),
                ("nonoverlap", half + half, half,
                 b"\x01" + number(len(half)) + b"\x13" + number(len(half)),
                 0, 5 * size // 2)):
            with self.subTest(name=name):
                patch = delta(expected, data, instructions, b"" if name == "run" else number(0), source_length)
                with tempfile.NamedTemporaryFile() as out:
                    tracemalloc.start()
                    try:
                        self.assertTrue(PATCH.vcdiff(patch, seed, out, PATCH.nothing))
                        peak = tracemalloc.get_traced_memory()[1]
                    finally:
                        tracemalloc.stop()
                    out.seek(0)
                    self.assertEqual(hashlib.sha256(out.read()).digest(), hashlib.sha256(expected).digest())
                self.assertEqual(hashlib.sha256(seed).digest(), original_hash)
                self.assertLess(peak, limit, f"VCDIFF target-copy heap peak: {peak} bytes")


class Formats(unittest.TestCase):
    def setUp(self):
        self.work = pathlib.Path(tempfile.mkdtemp(prefix="bird-patch-"))
        self.addCleanup(shutil.rmtree, self.work)
        self.game = self.work / "Quest.sfc"
        self.game.write_bytes(ORIGINAL)

    def apply(self, name, data, game=None):
        patch = self.work / name
        patch.write_bytes(data)
        game = game or self.game
        chosen, skip = PATCH.pick(patch, PATCH.mapped(patch), [game], (".sfc", ".zip", ".cue"), False, PATCH.nothing)
        out = self.work / "made"
        proved = PATCH.make(patch, chosen, skip, out)
        return proved, out.read_bytes()

    def test_three_cartridge_formats(self):
        for name, data, proved in (("Quest.ips", ips(), False), ("Quest.bps", bps(), True),
                                   ("Quest.ups", ups(), True)):
            with self.subTest(name):
                self.assertEqual(self.apply(name, data), (proved, CHANGED))
        self.assertEqual(self.game.read_bytes(), ORIGINAL)

    def test_ips_can_shorten(self):
        data = b"PATCH" + b"\0\0\0\0\x02hi" + b"EOF" + (1000).to_bytes(3, "big")
        self.assertEqual(self.apply("Quest.ips", data)[1], b"hi" + ORIGINAL[2:1000])

    def test_another_version_is_refused(self):
        self.game.write_bytes(ORIGINAL[:-1] + b"!")
        for name, data in (("Quest.bps", bps()), ("Quest.ups", ups())):
            with self.subTest(name), self.assertRaisesRegex(PATCH.Refused, "another version"):
                self.apply(name, data)
        self.assertFalse((self.work / "made").exists())

    def test_damaged_files_leave_nothing(self):
        for name, data in (("Quest.ips", b"PATCH\0\0"), ("Quest.ips", b"nonsense"), ("Quest.bps", bps()[:-3]),
                           ("Quest.ups", b"UPS1"), ("Quest.ppf", b"PPF30"), ("Quest.xdelta", b"\xd6\xc3\xc4\0\x01\x05"),
                           ("Quest.ips", b"PATCH" + b"\xff\xff\xff\xff\xff")):
            with self.subTest(name=name, data=data[:12]), self.assertRaises(PATCH.Refused):
                self.apply(name, data)
            self.assertEqual(sorted(p.name for p in self.work.iterdir() if p.suffix != pathlib.Path(name).suffix),
                             ["Quest.sfc"])
            (self.work / name).unlink()

    def test_random_damage_never_crashes(self):
        for name, data in (("Quest.ips", ips()), ("Quest.bps", bps()), ("Quest.ups", ups())):
            for _ in range(60):
                broken = bytearray(data)
                for _ in range(3):
                    broken[random.randrange(4, len(broken))] = random.randrange(256)
                if name != "Quest.ips":     # past the file's own checksum, into the parser
                    broken[-4:] = struct.pack("<I", zlib.crc32(broken[:-4]))
                try:
                    self.apply(name, bytes(broken))
                except PATCH.Refused:
                    pass

    def test_header_of_a_copier(self):
        self.game.write_bytes(bytes(512) + ORIGINAL)
        self.assertEqual(self.apply("Quest.bps", bps()), (True, CHANGED))

    def test_game_in_a_zip(self):
        packed = self.work / "Quest.zip"
        with zipfile.ZipFile(packed, "w") as archive:
            archive.writestr("Quest.sfc", ORIGINAL)
        self.assertEqual(self.apply("Quest.bps", bps(), packed), (True, CHANGED))

    @unittest.skipUnless(XDELTA, "xdelta3 is not installed")
    def test_large_reference_target_copy(self):
        # Original, highly repetitive input; no commercial ROM or disc data.
        seed = bytes(range(251))
        original = (seed * 100) + b"original source"
        expected = (seed * ((16 << 20) // len(seed) + 1))[:16 << 20]
        self.game.write_bytes(original)
        target = self.work / "target"
        target.write_bytes(expected)
        made = self.work / "reference"
        subprocess.run([XDELTA, "-e", "-f", "-S", "none", "-s", self.game, target, made], check=True)
        self.assertEqual(self.apply("Quest.xdelta", made.read_bytes()), (True, expected))
        self.assertEqual(self.game.read_bytes(), original)

    def test_disc_patch_checks_the_disc(self):
        disc = self.work / "Disc.bin"
        disc.write_bytes(ORIGINAL)
        cue = self.work / "Disc.cue"
        cue.write_text('FILE "Disc.bin" BINARY\n  TRACK 01 MODE2/2352\n')
        data = ppf3(ORIGINAL, [(100, b"hello"), (150_000, b"world")])
        proved, made = self.apply("Disc.ppf", data, cue)
        self.assertTrue(proved)
        self.assertEqual((made[100:105], made[150_000:150_005], len(made)), (b"hello", b"world", len(ORIGINAL)))
        disc.write_bytes(bytes(200_000))
        with self.assertRaisesRegex(PATCH.Refused, "another version"):
            self.apply("Disc.ppf", data, cue)

    @unittest.skipUnless(XDELTA, "xdelta3 is not installed")
    def test_xdelta_from_xdelta3(self):
        big = random.randbytes(3_000_000) + b"a line of dialogue. " * 20000
        after = bytearray(big)
        for at in range(0, len(after), 50_000):
            after[at:at + 7] = b"ENGLISH"
        after = bytes(after[:1000] + b"new words " * 3000 + after[1000:])
        (self.work / "old").write_bytes(big)
        (self.work / "new").write_bytes(after)
        self.game.write_bytes(big)
        for options in ([], ["-S", "lzma"], ["-S", "none"], ["-n"], ["-W", "131072"], ["-9", "-S", "lzma"]):
            with self.subTest(options=options):
                made = self.work / "Quest.xdelta"
                subprocess.run([XDELTA, "-e", "-f", *options, "-s", self.work / "old", self.work / "new", made],
                               check=True)
                proved, out = self.apply("Quest.xdelta", made.read_bytes())
                self.assertEqual((proved, out == after), ("-n" not in options, True))
        self.game.write_bytes(big[::-1])
        with self.assertRaisesRegex(PATCH.Refused, "another version"):
            self.apply("Quest.xdelta", made.read_bytes())


class OnACard(unittest.TestCase):
    def setUp(self):
        self.card = pathlib.Path(tempfile.mkdtemp(prefix="bird-patch-card-"))
        self.addCleanup(shutil.rmtree, self.card)
        self.snes = self.card / "ROMS/SNES"
        self.snes.mkdir(parents=True)
        (self.snes / "Quest.sfc").write_bytes(ORIGINAL)

    def index(self, *options):
        subprocess.run([sys.executable, "-B", ROOT / "bird-library-index.py", self.card, *options],
                       check=True, capture_output=True)

    def table(self):
        return [line.split("\t") for line in (self.card / "Bird/library/patches.tsv").read_text().splitlines()]

    def names(self):
        text = (self.card / "Bird/library/inventory.tsv").read_text()
        return [name for name in ("Quest.sfc", "Quest (Patched).sfc", "Quest (English).sfc") if name in text]

    def test_drop_a_patch_and_it_is_a_game(self):
        self.index()
        (self.snes / "Quest.ips").write_bytes(ips())
        self.index()
        self.assertEqual((self.snes / "Quest (Patched).sfc").read_bytes(), CHANGED)
        self.assertEqual((self.snes / "Quest.sfc").read_bytes(), ORIGINAL)
        self.assertFalse((self.snes / "Quest.ips").exists())    # RetroArch would patch the original with it
        self.assertTrue((self.snes / "patches/Quest.ips").exists())
        self.assertEqual(self.names(), ["Quest.sfc", "Quest (Patched).sfc"])
        self.assertEqual(self.table()[0][:4], ["ROMS/SNES", "Quest.ips", "unproven", "Quest (Patched).sfc"])
        self.index()
        self.index("--force")
        self.assertEqual(len(list(self.snes.glob("*.sfc"))), 2)
        self.assertEqual(len(self.table()), 1)

    def test_any_name_when_the_patch_knows_its_game(self):
        (self.snes / "Quest (English).bps").write_bytes(bps())
        self.index()
        self.assertEqual((self.snes / "Quest (English).sfc").read_bytes(), CHANGED)
        self.assertEqual(self.table()[0][2], "made")

    def test_wrong_version_stays_and_says_so_until_the_game_comes(self):
        (self.snes / "Quest.sfc").write_bytes(b"other" * 100)
        (self.snes / "Quest.bps").write_bytes(bps())
        self.index()
        self.assertTrue((self.snes / "Quest.bps").exists())
        self.assertEqual(self.table()[0][2:], ["refused", "",
                                               "This patch is for another version of the game."])
        (self.snes / "Quest (Rev 1).sfc").write_bytes(ORIGINAL)
        self.index()
        self.assertEqual((self.snes / "Quest (Patched).sfc").read_bytes(), CHANGED)
        self.assertEqual(self.table()[0][2], "made")

    def test_nothing_is_written_over(self):
        (self.snes / "Quest (Patched).sfc").write_bytes(b"mine")
        (self.snes / "Quest.ips").write_bytes(ips())
        self.index()
        self.assertEqual((self.snes / "Quest (Patched).sfc").read_bytes(), b"mine")
        self.assertEqual((self.snes / "Quest (Patched) 2.sfc").read_bytes(), CHANGED)

    def test_disc_in_its_own_folder(self):
        disc = self.card / "ROMS/PS/Disc"
        disc.mkdir(parents=True)
        (disc / "Disc (Track 1).bin").write_bytes(ORIGINAL)
        (disc / "Disc (Track 2).bin").write_bytes(b"music" * 1000)
        (disc / "Disc.cue").write_text('FILE "Disc (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n'
                                       'FILE "Disc (Track 2).bin" BINARY\n  TRACK 02 AUDIO\n')
        (disc / "English.bps").write_bytes(bps())
        self.index()
        self.assertEqual((disc / "English.bin").read_bytes(), CHANGED)
        cue = (disc / "English.cue").read_text()
        self.assertIn('FILE "English.bin"', cue)
        self.assertIn('FILE "English (Track 2).bin"', cue)
        self.assertEqual((disc / "English (Track 2).bin").read_bytes(), b"music" * 1000)

    def two_track_disc(self):
        disc = self.card / "ROMS/PS/Disc"
        disc.mkdir(parents=True)
        (disc / "Disc.bin").write_bytes(ORIGINAL)
        (disc / "Audio.bin").write_bytes(b"music" * 1000)
        (disc / "Disc.cue").write_text('FILE "Disc.bin" BINARY\nFILE "Audio.bin" BINARY\n')
        (disc / "English.bps").write_bytes(bps())
        return disc

    def test_power_cut_at_each_step_of_a_disc(self):
        """A run that dies leaves what the next one clears; one good copy results."""
        for step in ("make", "copy_track", "rename"):
            with self.subTest(step):
                shutil.rmtree(self.card / "ROMS/PS", ignore_errors=True)
                disc = self.two_track_disc()
                run = ("import importlib.util,os,pathlib,sys\n"
                       "spec=importlib.util.spec_from_file_location('p',sys.argv[1]);p=importlib.util.module_from_spec(spec)\n"
                       "spec.loader.exec_module(p)\n"
                       "cut=lambda *a,**k: os._exit(9)\n"
                       "step=sys.argv[3]\n"
                       "real=p.make\n"
                       "if step=='make': p.make=lambda *a: (real(*a), os._exit(9))\n"
                       "elif step=='copy_track': p.copy_track=cut\n"
                       "else: os.rename=cut\n"
                       "p.folder(pathlib.Path(sys.argv[2]),['Disc.cue'],['English.bps'],('.cue',),True)\n")
                done = subprocess.run([sys.executable, "-B", "-c", run, ROOT / "bird-patch.py", disc, step])
                self.assertEqual(done.returncode, 9)
                self.index()
                self.assertEqual(sorted(p.name for p in disc.iterdir()),
                                 ["Audio.bin", "Disc.bin", "Disc.cue", "English (Track 2).bin", "English.bin",
                                  "English.cue", "patches"])
                self.assertEqual((disc / "English.bin").read_bytes(), CHANGED)

    def test_power_cut_before_a_cartridge_patch_moved(self):
        (self.snes / "Quest.ips").write_bytes(ips())
        (self.snes / "Quest (Patched).sfc").write_bytes(CHANGED)
        (self.snes / ".Quest (Patched) 2.sfc.making").write_bytes(b"half")
        self.index()
        self.assertEqual(sorted(p.name for p in self.snes.iterdir()),
                         ["Quest (Patched).sfc", "Quest.sfc", "patches"])

    def test_card_fills_while_writing(self):
        disc = self.two_track_disc()
        module = load("bird_patch_full", ROOT / "bird-patch.py")

        def full(*args):
            raise OSError(28, "No space left on device")

        module.copy_track = full
        made, rows, again = module.folder(disc, ["Disc.cue"], ["English.bps"], (".cue",), True)
        self.assertEqual((made, again), ([], True))
        self.assertIn("No space left", rows[0][3])
        self.assertEqual(sorted(p.name for p in disc.iterdir()),
                         ["Audio.bin", "Disc.bin", "Disc.cue", "English.bps"])

    def test_switched_off_and_other_folders(self):
        (self.snes / "Quest.ips").write_bytes(ips())
        (self.card / "Bird/library").mkdir(parents=True)
        (self.card / "Bird/library/keep-patches").touch()
        ports = self.card / "ROMS/Ports"
        ports.mkdir(parents=True)
        (ports / "x.ips").write_bytes(ips())
        self.index()
        self.index("--dry-run")
        self.assertTrue((self.snes / "Quest.ips").exists())
        self.assertFalse((self.snes / "Quest (Patched).sfc").exists())

    def test_no_room(self):
        indexer_paths = INDEX.Paths(self.card, None)
        (self.snes / "Quest.ips").write_bytes(ips())
        real = shutil.disk_usage
        self.addCleanup(setattr, shutil, "disk_usage", real)
        shutil.disk_usage = lambda path: type("u", (), {"free": 1000})()
        patcher = INDEX.Patcher(indexer_paths, INDEX.ContentGate(None))
        files, again = patcher(self.snes, "ROMS/SNES", ["Quest.sfc"], ["Quest.ips"], (".sfc",))
        self.assertEqual((files, again), (["Quest.sfc"], True))
        self.assertIn("Not enough room", patcher.said["ROMS/SNES"][0][3])
        self.assertTrue((self.snes / "Quest.ips").exists())


if __name__ == "__main__":
    unittest.main()
