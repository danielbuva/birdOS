#!/usr/bin/env python3
"""A game made only when its owner asks (apps/patches/patches-job): a packed disc
(CHD) or a PSP game. It waits while a game runs, stops when asked, and a kill in
the middle costs no more than the last pieces.

A stand-in unpacks the made-up discs. With LIBCHDR=<libchdr source> and chdman
installed, the real chd-unpack is built and compared with the files a disc was
packed from."""
import importlib.util
import json
import os
import pathlib
import random
import shutil
import signal
import struct
import subprocess
from host_wait import process_wait
import sys
import tempfile
import time
import unittest
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("bird_patch", ROOT / "bird-patch.py")
PATCH = importlib.util.module_from_spec(spec)
spec.loader.exec_module(PATCH)
JOB = ROOT / "apps/patches/patches-job"

# What chd-unpack says and gives, from a folder of plain files.
STAND_IN = '''#!/usr/bin/env python3
import json, os, sys, time
disc = json.load(open(sys.argv[2]))
if sys.argv[1] == "list":
    for line in disc["list"]: print(line)
else:
    track, first, count = map(int, sys.argv[3:6])
    time.sleep(float(os.environ.get("SLOW", "0")))
    with open(os.environ["CALLS"], "a") as calls: calls.write(f"{track} {first}\\n")
    path, size = disc["tracks"][str(track)]
    with open(path, "rb") as file:
        file.seek(first * size)
        sys.stdout.buffer.write(file.read(count * size))
'''

r = random.Random(3)
DATA = r.randbytes(2352 * 9000)         # three pieces
AUDIO = r.randbytes(2352 * 301)
CHANGES = [(1000, b"TRANSLATED"), (2352 * 5000, b"here too")]


def ppf(before):
    out = bytearray(b"PPF30" + b"\x02" + bytes(50) + bytes([0, 0, 0, 0]))
    for offset, data in CHANGES:
        out += struct.pack("<Q", offset) + bytes([len(data)]) + data
    return bytes(out)


def changed(data):
    out = bytearray(data)
    for offset, new in CHANGES:
        out[offset:offset + len(new)] = new
    return bytes(out)


class Card(unittest.TestCase):
    def setUp(self):
        self.work = pathlib.Path(tempfile.mkdtemp(prefix="bird-patches-job-"))
        self.addCleanup(shutil.rmtree, self.work)
        self.folder = self.work / "roms/PS"
        self.folder.mkdir(parents=True)
        self.app, self.groups = self.work / "home", self.work / "groups"
        self.app.mkdir()
        self.groups.mkdir()
        (self.work / "one.bin").write_bytes(DATA)
        (self.work / "two.bin").write_bytes(AUDIO)
        self.disc = self.folder / "Quest.chd"
        self.disc.write_text(json.dumps({
            "list": ["cd 1 MODE2_RAW 9000 0 MODE1 0", "cd 2 AUDIO 301 150 VAUDIO 0"],
            "tracks": {"1": [str(self.work / "one.bin"), 2352], "2": [str(self.work / "two.bin"), 2352]}}))
        self.patch = self.folder / "Quest.ppf"
        self.patch.write_bytes(ppf(DATA))
        unpack = self.work / "chd-unpack"
        unpack.write_text(STAND_IN)
        unpack.chmod(0o755)
        self.env = dict(os.environ, BIRD_HOME=str(self.app), BIRD_APP=str(self.app), BIRD_CHD_UNPACK=str(unpack),
                        BIRD_PATCHER=str(ROOT / "bird-patch.py"), BIRD_PATCH_RECORDS=str(self.work / "patches.tsv"),
                        BIRD_GAME_GROUPS=str(self.groups / "bird-content-*.scope"),
                        BIRD_PATCH_LOCK=str(self.work / "lock"), BIRD_STAY_ON=str(self.work / "stay"),
                        BIRD_CHANGED=str(self.work / "changed"), CALLS=str(self.work / "calls"))
        self.queue = self.app / "queue"
        self.ask(self.patch, self.disc)

    def ask(self, patch, game):
        self.queue.write_text(f"{patch}\t{game}\n")

    def job(self, **env):
        return subprocess.Popen([sys.executable, "-B", str(JOB)], env=self.env | env, start_new_session=True)

    def run_job(self):
        self.assertEqual(self.job().wait(30), 0)

    def indexer(self):
        spec = importlib.util.spec_from_file_location("bird_library_index", ROOT / "bird-library-index.py")
        module = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        paths = type("Paths", (), {"library": self.work, "data_root": self.work})
        made = module.Patcher(paths, None)
        made.module = PATCH
        (self.work / "roms").rename(self.work / "ROMS")
        return made

    def names(self):
        return sorted(p.name for p in self.folder.iterdir())

    def rows(self):
        return [n.split("\t") for n in (self.work / "patches.tsv").read_text().splitlines()]

    def made(self):
        self.assertEqual(self.names(), ["Quest (Patched) (Track 1).bin", "Quest (Patched) (Track 2).bin",
                                        "Quest (Patched).cue", "Quest.chd", "patches"])
        self.assertEqual((self.folder / "Quest (Patched) (Track 1).bin").read_bytes(), changed(DATA))
        self.assertEqual((self.folder / "Quest (Patched) (Track 2).bin").read_bytes(), AUDIO)
        self.assertEqual((self.folder / "Quest (Patched).cue").read_text(),
                         'FILE "Quest (Patched) (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'
                         'FILE "Quest (Patched) (Track 2).bin" BINARY\n  TRACK 02 AUDIO\n'
                         '    INDEX 00 00:00:00\n    INDEX 01 00:02:00\n')
        self.assertFalse(self.queue.exists())
        self.assertEqual(self.rows(), [["ROMS/PS", "Quest.ppf", "unproven", "Quest (Patched).cue",
                                        "Made. This patch can't say which version it is for, so try it."]])

    def pieces(self):
        try:
            return (self.work / "calls").read_text().splitlines()
        except OSError:
            return []

    def wait_for(self, what, seconds=20):
        until = time.monotonic() + seconds
        while not what():
            self.assertLess(time.monotonic(), until)
            time.sleep(0.05)

    def test_makes_the_game_and_leaves_the_disc(self):
        before = self.disc.read_bytes()
        self.run_job()
        self.made()
        self.assertEqual(self.disc.read_bytes(), before)
        self.assertTrue((self.work / "changed").exists())

    def test_waits_while_a_game_runs(self):
        group = self.groups / "bird-content-1.scope"
        group.mkdir()
        (group / "cgroup.events").write_text("populated 1\n")
        job = self.job()
        time.sleep(1.5)
        self.assertEqual(self.pieces(), [])
        (group / "cgroup.events").write_text("populated 0\n")
        self.assertEqual(job.wait(30), 0)
        self.made()

    def test_stop_leaves_nothing(self):
        job = self.job(SLOW="0.7")
        self.wait_for(self.pieces)
        self.queue.unlink()
        self.assertEqual(job.wait(30), 0)
        self.assertEqual(self.names(), ["Quest.chd", "Quest.ppf"])

    def test_a_kill_keeps_what_was_safely_unpacked(self):
        job = self.job(SLOW="0.4", BIRD_CHUNK="1000")
        self.wait_for(lambda: len(self.pieces()) >= 6)
        os.killpg(job.pid, signal.SIGKILL)
        process_wait(job, "killed patch job exit", group=True)
        self.assertNotIn("Quest (Patched).cue", self.names())
        (self.work / "calls").unlink()
        self.assertEqual(self.job(BIRD_CHUNK="1000").wait(30), 0)
        self.assertNotEqual(self.pieces()[0], "1 0")        # carried on
        self.made()

    def test_another_version_is_refused(self):
        self.patch.unlink()
        before, after = DATA[::-1], changed(DATA[::-1])
        self.patch = self.folder / "Quest.ups"

        def beat(v):
            out = bytearray()
            while True:
                byte, v = v & 0x7F, v >> 7
                if not v:
                    return bytes(out + bytes([byte | 0x80]))
                out.append(byte)
                v -= 1

        body = b"UPS1" + beat(len(before)) + beat(len(after))
        body += struct.pack("<II", zlib.crc32(before), zlib.crc32(after))
        self.patch.write_bytes(body + struct.pack("<I", zlib.crc32(body)))
        self.ask(self.patch, self.disc)
        self.run_job()
        self.assertEqual(self.names(), ["Quest.chd", "Quest.ups"])
        self.assertEqual(self.rows()[0][2:], [PATCH.stamp(self.patch), "Quest.chd", PATCH.OTHER_VERSION])
        self.assertFalse(self.queue.exists())
        # The indexer lists the folder again and does not offer it again.
        indexer = self.indexer()
        indexer.said = {"ROMS/PS": [("Quest.ups", "asks", "Quest.chd", "Open Translations to make it.")]}
        indexer.save()
        self.assertEqual(self.rows()[0][3:], ["Quest.chd", PATCH.OTHER_VERSION])

    def test_a_psp_game(self):
        folder = self.work / "roms/PSP"
        folder.mkdir()
        game, patch = folder / "Trip.iso", folder / "Trip.ppf"
        game.write_bytes(DATA)
        patch.write_bytes(ppf(DATA))
        made, rows, _ = PATCH.folder(folder, ["Trip.iso"], ["Trip.ppf"], (".iso", ".chd"), False, system="PSP")
        self.assertEqual((made, rows[0][1:3]), ([], ("asks", "Trip.iso")))
        self.ask(patch, game)
        self.run_job()
        self.assertEqual((folder / "Trip (Patched).iso").read_bytes(), changed(DATA))
        self.assertEqual(game.read_bytes(), DATA)

    def test_the_indexer_only_asks(self):
        for system, state in (("PS", "asks"), ("DREAMCAST", "refused")):
            made, rows, _ = PATCH.folder(self.folder, ["Quest.chd"], ["Quest.ppf"], (".chd", ".cue"), False,
                                         system=system)
            self.assertEqual((made, rows[0][1]), ([], state))
        self.assertEqual(self.names(), ["Quest.chd", "Quest.ppf"])


@unittest.skipUnless(os.environ.get("LIBCHDR") and shutil.which("chdman"), "needs LIBCHDR and chdman")
class Unpacker(unittest.TestCase):
    def test_tracks_come_out_as_they_went_in(self):
        source = pathlib.Path(os.environ["LIBCHDR"])
        with tempfile.TemporaryDirectory() as temporary:
            work = pathlib.Path(temporary)
            tool = work / "chd-unpack"
            subprocess.run(["gcc", "-O2", "-w", f"-I{source / 'include'}", f"-I{source}", "-o", tool,
                            ROOT / "apps/patches/chd-unpack.c", source / "unity.c"], check=True)
            for name, data in (("a.bin", DATA), ("b.bin", AUDIO), ("d.iso", DATA[:2048 * 999])):
                (work / name).write_bytes(data)
            (work / "a.cue").write_text(
                'FILE "a.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'
                'FILE "b.bin" BINARY\n  TRACK 02 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:02:00\n')
            for kind, name, out in (("createcd", "a.cue", "a.chd"), ("createdvd", "d.iso", "d.chd")):
                subprocess.run(["chdman", kind, "-i", work / name, "-o", work / out], check=True,
                               capture_output=True)

            def cat(disc, track, count):
                return subprocess.check_output([tool, "cat", work / disc, str(track), "0", str(count)])

            self.assertEqual(cat("a.chd", 1, 9000), DATA)
            self.assertEqual(cat("a.chd", 2, 301), AUDIO)
            self.assertEqual(cat("d.chd", 0, 999), DATA[:2048 * 999])
            listed = subprocess.check_output([tool, "list", work / "a.chd"], text=True).splitlines()
            self.assertEqual(listed, ["cd 1 MODE2_RAW 9000 0 MODE1 0", "cd 2 AUDIO 301 150 VAUDIO 0"])
            self.assertNotEqual(subprocess.run([tool, "cat", work / "a.chd", "1", "8999", "2"],
                                               capture_output=True).returncode, 0)


if __name__ == "__main__":
    if sys.platform != "linux":
        print("SKIP: the job reads Linux's cgroups")
        sys.exit(77)
    unittest.main()
