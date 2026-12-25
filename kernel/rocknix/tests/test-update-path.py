#!/usr/bin/env python3
"""The updater of today's build against builds that do not exist yet
(docs/ONE_BUILD_UPDATE.md, "What a later build may change")."""
import importlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import handheld as h
import offline as u

built = importlib.import_module("test-offline-build")
on_card = importlib.import_module("test-handheld")
put = built.put
TOOL = Path(__file__).resolve().parents[3]/"tools/system/check-update-path.py"
PARTS = {"arcade": [], "psp": []}


def changed(text, *pairs):
    for old, new in pairs:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def reseal(boot):
    """The manifest again, for the files as they are now."""
    rows = boot/"deploy-manifest.tsv"
    kept = [line for line in rows.read_text().splitlines() if not line.startswith("file\t")]
    kept += [f"file\t{name}\t644\t{size}\t{sha}" for name, (size, sha) in sorted(u.inventory(boot).items())
             if name not in (rows.name, ".complete")]
    rows.write_text("\n".join(kept)+"\n")
    (boot/".complete").write_text(u.record(rows)[1]+"\n")


# Everything we could think of that a later build may want to be, all at once.
LATER_OFFLINE = (
    ('kernel="7.0.11"', 'kernel="7.2.1"'), ('modules="7.0.11"', 'modules="7.2.1"'), ("state=1, packs=1", "state=2, packs=2"),
    # Beside the loader's file others at the top of BIRD's folder, and a second SYSTEM.
    ('"START"}', '"START", "START2.BIN", "later/x"}'),
    ("managed.keys() <= optional | {SYSTEM}", 'managed.keys() <= optional | {SYSTEM, "SYSTEM-2"}'),
    # Made from other sources than today's.
    ("initramfs/init initramfs/busybox linux/config", "initramfs/init initramfs/other linux/config"),
    # More words in the signed description.
    ("follows=follows, loaders=sorted(LOADERS))", "follows=follows, loaders=sorted(LOADERS), later=dict(start=2), words=[])"),
)


def make_later(path, tools):
    """Turn a build that isn't signed yet into one of that time, its tools too."""
    for where in (tools, path/"boot/update"):
        (where/"offline.py").write_text(changed((where/"offline.py").read_text(), *LATER_OFFLINE))
    contract = path/"boot/bird/bird-device-contract.tsv"
    contract.write_text(contract.read_text().replace("7.0.11", "7.2.1"))
    for name, body in (("START2.BIN", b"y"), ("later/x", b"x"), ("update/another-tool.py", b"pass\n")):
        put(path/"boot", name, body)
    put(path/"runtime", "SYSTEM-2", b"more of the system")


# A later build has a START as well (built.start_file), which its own tools check.
def later_inputs():
    return u.SOURCE_INPUTS - {"initramfs/busybox"} | {"initramfs/other"}


def seal(path, tools, key, number, follows):
    """Sign it with the tools of its own time."""
    reseal(path/"boot")
    layout = path.with_name(path.name+"-layout.json")
    layout.write_text(json.dumps(dict(parts={n: dict(packed=True, requires=w) for n, w in PARTS.items()})))
    done = subprocess.run([sys.executable, "-B", tools/"offline.py", "build-sign", "--build", str(number), "--follows",
                           str(follows), "--packs", layout, path, key], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout+done.stderr


class UpdatePath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built.BuildFixture.setUpClass.__func__(cls)

    keys = built.BuildFixture.__dict__["keys"]

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def release(self, name, number, follows, later=False, key=None, trust=None, along=None):
        """The update file of a build, made with the tools of its own time."""
        path = self.root/name
        built.fixture(path/"boot", path/"runtime", name, [], inputs=later_inputs() if later else u.SOURCE_INPUTS,
                      start=built.start_file() if later else None)
        (path/"runtime/components.json").unlink()
        for part in PARTS:
            put(path/"runtime", u.pack_file(part), (part+name).encode())
        on_card.add_update(path/"boot", trust or self.trusted)
        tools = self.root/f"tools-{name}"
        shutil.copytree(path/"boot/update", tools)
        if later:
            make_later(path, tools)
        seal(path, tools, key or self.key, number, follows)
        file = self.root/(name+h.SUFFIX)
        subprocess.run([sys.executable, "-B", tools/"handheld.py", "pack", path, file], check=True)
        return file

    def path(self, *files):
        done = subprocess.run([sys.executable, "-B", TOOL, *files], capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    def test_a_build_like_none_before(self):
        old, new = self.release("v1", 1, 0), self.release("v5", 5, 1, later=True)
        code, said = self.path(new, old)
        self.assertEqual(code, 0, said)
        self.assertIn("v1 (build 1): installs v5", said)
        # And that one takes the build after it, which is like today's again.
        code, said = self.path(self.release("v6", 6, 1), new, old)
        self.assertEqual(code, 0, said)
        self.assertEqual(said.count("installs v6"), 2)

    def test_new_keys_all_at_once(self):
        """The old spare signs. It stays as the third key until the build after."""
        fresh = []
        for n in range(2):
            fresh.append(self.root/f"key{n}")
            subprocess.run(["openssl", "genrsa", "-out", fresh[n], "3072"], check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", fresh[n], "-pubout", "-out", f"{fresh[n]}.pub"], check=True)
        for key in fresh:
            key.with_suffix(".pub").write_bytes(Path(f"{key}.pub").read_bytes())
        trust = self.root/"trust"
        trust.write_bytes(b"".join(key.with_suffix(".pub").read_bytes() for key in fresh))
        # It would install and stay, and no later update could check it.
        with self.assertRaisesRegex(AssertionError, "doesn't trust the key that signs it"):
            self.release("v4", 4, 1, key=self.spare, trust=trust)
        three = self.root/"three"
        three.write_bytes(trust.read_bytes() + self.spare.with_suffix(".pub").read_bytes())
        old, turn = self.release("v1", 1, 0), self.release("v5", 5, 1, later=True, key=self.spare, trust=three)
        code, said = self.path(turn, old)
        self.assertEqual(code, 0, said)
        # Then the new key signs, and the old spare is gone.
        code, said = self.path(self.release("v6", 6, 5, key=fresh[0], trust=trust), turn, old)
        self.assertEqual(code, 0, said)
        self.assertIn("v5 (build 5): installs v6", said)
        self.assertIn("needs build 5 or later first", said)

    def test_what_a_release_may_not_do(self):
        old = self.release("v1", 1, 0)
        self.assertIn("needs build 2 or later first", self.path(self.release("v5", 5, 2), old)[1])
        # Signed by nobody the old build knows.
        code, said = self.path(self.release("v6", 6, 1, key=self.other, trust=self.other.with_suffix(".pub")), old)
        self.assertNotEqual(code, 0)
        self.assertIn("not an official update", said)
        # Its tools know fewer loaders than cards have.
        real = changed
        with patch.object(sys.modules[__name__], "changed", lambda text, *pairs: real(text, *pairs).replace(
                "           " + '"3b970cbb', '           # "3b970cbb')):
            code, said = self.path(self.release("v7", 7, 1, later=True), old)
        self.assertNotEqual(code, 0)
        self.assertIn("not signed for this card's loader", said)

    def test_a_list_of_things_to_come_along_that_it_does_not_know(self):
        folder = self.root/"data/Bird"
        put(folder, "apps/linnet-1.birdapp", b"old")
        text = ("apps/linnet-2.birdapp\t5\t"+"a"*64+"\tmore\nsounds/x.wav\t5\t"+"b"*64+"\nlanguages/a/b\t1\tc\tnew\n").encode()
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as out:
            out.writestr("boot/"+h.ALONG_LIST, text)
        import hashlib
        import types
        desc = dict(boot={h.ALONG_LIST: [len(text), hashlib.sha256(text).hexdigest()]})
        self.assertEqual(h.to_bring(types.SimpleNamespace(data=self.root/"data"), desc, zipfile.ZipFile(archive)),
                         {"apps/linnet-2.birdapp": [5, "a"*64]})


if __name__ == "__main__":
    unittest.main()
