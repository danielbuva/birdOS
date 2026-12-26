#!/usr/bin/env python3
"""bird/ as one file (provision/packed.py): the packer, what signing refuses,
and the update, repair and rescue tests again with a pack in every build that
follows the first one."""
import hashlib
import importlib
import os
from pathlib import Path
import shutil
import subprocess
from host_wait import process_communicate
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"provision"))
import offline as u
import packed

if not (shutil.which("mksquashfs") and shutil.which("unsquashfs")):
    print("SKIP: squashfs-tools missing")
    sys.exit(77)
base = importlib.import_module("test-offline")


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Packer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def card(self, name, times=0):
        """A folder with files of every size class, and its rows."""
        card, rows = self.root/name, [["file", "KERNEL", "644", "1", "0"*64]]
        for file, body in {"supervisor.sh": b"RELEASE_ID=v2\n"*300, "empty": b"", "sub/deep": b"\x01"*5,
                           "large": bytes(range(256))*1200, packed.PICTURE: b"picture"*50}.items():
            base.put(card, "bird/"+file, body)
            os.utime(card/"bird"/file, (times, times))
            (card/"bird"/file).chmod(0o600 + times % 2)
            rows.append(["file", "bird/"+file, "644", str(len(body)), sha(body)])
        return card, rows

    def test_same_files_same_bytes(self):
        packs = []
        for name, times in (("a", 0), ("b", 1700000001)):
            card, rows = self.card(name, times)
            packed.make(card, rows, u.record)
            packs.append((card/packed.PACK).read_bytes())
        self.assertEqual(*packs)
        self.assertEqual(sorted(p.name for p in card.iterdir()), ["bird.sqfs", "launcher-base.xrgb"])
        self.assertEqual({(r[0], r[1]) for r in rows},
                         {("file", "KERNEL"), ("file", "bird.sqfs"), ("file", "launcher-base.xrgb"), ("packed", "bird/empty"),
                          ("packed", "bird/large"), ("packed", "bird/sub/deep"), ("packed", "bird/supervisor.sh")})
        found = packed.check(card/packed.PACK, rows, sha)
        self.assertEqual(found["bird/supervisor.sh"], b"RELEASE_ID=v2\n"*300)

    def test_every_difference_is_refused(self):
        card, rows = self.card("a")
        rows.append(["file", "bird/ghost", "644", "0", sha(b"")])
        with self.assertRaisesRegex(ValueError, "differs from the manifest"):
            packed.make(card, rows, u.record)
        rows.pop()
        packed.make(card, rows, u.record)
        inside = [r for r in rows if r[0] == "packed"]
        for wrong in ([r for r in rows if r[1] != "bird/empty"], rows + [["packed", "bird/ghost", "644", "0", sha(b"")]],
                      [r if r is not inside[0] else [*r[:3], str(int(r[3])+1), r[4]] for r in rows],
                      [r if r is not inside[0] else [*r[:4], "0"*64] for r in rows]):
            with self.assertRaisesRegex(ValueError, "differs from its manifest"):
                packed.check(card/packed.PACK, wrong, sha)
        with self.assertRaisesRegex(ValueError, "unexpected files"):
            packed.make(card, rows, u.record)

    def test_only_plain_files(self):
        for name, spoil in (("link", lambda p: p.symlink_to("supervisor.sh")), ("pipe", os.mkfifo),
                            ("mode", lambda p: (p.touch(), p.chmod(0o4755)))):
            tree = self.root/name
            base.put(tree, packed.PICTURE, b"")
            tree.chmod(0o755)
            (tree/packed.PICTURE).chmod(0o755)
            spoil(tree/"x")
            subprocess.run(["mksquashfs", tree, self.root/(name+".sqfs"), "-quiet", "-no-progress", "-all-root"], check=True,
                           stdout=subprocess.DEVNULL)
            with self.assertRaisesRegex(ValueError, "unexpected file in the pack"):
                packed.contents(self.root/(name+".sqfs"))

    def test_missing_tools_are_named(self):
        path, os.environ["PATH"] = os.environ["PATH"], str(self.root)
        self.addCleanup(os.environ.__setitem__, "PATH", path)
        with self.assertRaisesRegex(ValueError, "install squashfs-tools"):
            packed.tool("mksquashfs", self.root)


class Signing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.boot, self.runtime = self.root/"boot", self.root/"runtime"
        base.fixture(self.boot, self.runtime, "v2", [], pack=True)

    def reseal(self, change):
        """Other bytes with a manifest that agrees, so only the pack's own check is left."""
        path = self.boot/"deploy-manifest.tsv"
        rows = [line.split("\t") for line in path.read_text().splitlines()]
        rows = change(rows) or rows
        for row in rows:
            if row[0] == "file":
                row[3:] = map(str, u.record(self.boot/row[1]))
        path.write_text("".join("\t".join(r)+"\n" for r in rows))
        (self.boot/".complete").write_text(u.record(path)[1])

    def validate(self, **more):
        return u.validate(self.boot, self.runtime, pinned=False, **more)

    def repack(self, change):
        tree = self.root/"tree"
        subprocess.run(["unsquashfs", "-d", tree, self.boot/packed.PACK], check=True, stdout=subprocess.DEVNULL)
        change(tree)
        (self.boot/packed.PACK).unlink()
        subprocess.run(["mksquashfs", tree, self.boot/packed.PACK, *packed.FLAGS], check=True, stdout=subprocess.DEVNULL)

    def test_accepted_and_never_opened_once_signed(self):
        target = self.validate()
        self.assertIn(packed.PACK, target["boot"])
        self.assertFalse(any(name.startswith("bird/") for name in target["boot"]))
        original, packed.contents = packed.contents, None
        self.addCleanup(setattr, packed, "contents", original)
        self.assertEqual(self.validate(expected=target), target)

    def test_a_pack_that_differs_from_its_rows(self):
        self.repack(lambda tree: (tree/"supervisor.sh").write_bytes(b"RELEASE_ID=v2\n#\n"))
        self.reseal(lambda rows: None)
        with self.assertRaisesRegex(ValueError, "differs from its manifest"):
            self.validate()

    def test_the_wrong_release_inside(self):
        body = b"RELEASE_ID=v3\n"
        self.repack(lambda tree: (tree/"supervisor.sh").write_bytes(body))
        self.reseal(lambda rows: [[*r[:3], str(len(body)), sha(body)] if r[1:2] == ["bird/supervisor.sh"] else r for r in rows])
        with self.assertRaisesRegex(ValueError, "supervisor release"):
            self.validate()

    def test_forms_are_not_mixed(self):
        base.put(self.boot, "bird/extra", b"x")
        self.reseal(lambda rows: rows + [["file", "bird/extra", "644", "", ""]])
        with self.assertRaisesRegex(ValueError, "mixed"):
            self.validate()
        shutil.rmtree(self.boot/"bird")
        self.reseal(lambda rows: [r for r in rows if r[0] != "packed" and r[1] != "bird/extra"])
        with self.assertRaisesRegex(ValueError, "mixed"):
            self.validate()


class Updates(unittest.TestCase):
    def test_the_update_tests_with_packs(self):
        env = dict(os.environ, BIRD_TEST_PACK="1", PYTHONDONTWRITEBYTECODE="1")
        names = "test-offline-build.py", "test-bird-rescue.py", "test-offline-transaction.py"
        running = [subprocess.Popen([sys.executable, HERE/name], env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True) for name in names]
        for name, process in zip(names, running):
            text = process_communicate(process, f"{name} packed update test output", 21600)[0]
            self.assertIn(process.returncode, (0, 77), f"{name}\n{text[-4000:]}")


if __name__ == "__main__":
    unittest.main()
