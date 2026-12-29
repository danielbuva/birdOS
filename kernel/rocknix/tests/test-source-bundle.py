#!/usr/bin/env python3
"""The source offered beside a download (tools/system/source-bundle.py) and the
license texts an image carries (tools/system/licenses.py), on small stand-ins."""
import gzip
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"
sys.path.insert(0, str(SYSTEM))
import licenses
import locked


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SYSTEM/(name+".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bundle = load("source-bundle")


def tgz(path, files):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as archive:
        for name, data in files.items():
            member = tarfile.TarInfo("top-1/"+name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Repo(unittest.TestCase):
    """A repository with one lock of each kind that needs different handling."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.repo, self.inputs = self.temp/"repo", self.temp/"inputs"
        recipe = self.repo/"tools/system"
        recipe.mkdir(parents=True)
        gpl = b"GPL stand-in\n"*300
        shas = {
            "engine.tgz": tgz(self.inputs/"engine.tgz", {"COPYING": gpl, "src/a.c": b"int a;\n",
                                                       "src/license.c": b"not a notice\n"}),
            "other.tgz": tgz(self.inputs/"other.tgz", {"LICENSE": gpl}),
            "patches.tgz": tgz(self.inputs/"patches.tgz", {
                "LICENSE.md": b"mixed\n", "licenses/GPL-2.0-only.txt": gpl,
                "projects/ROCKNIX/packages/emulators/libretro/retroarch/sounds/ring.ogg": b"not ours",
                "projects/ROCKNIX/packages/emulators/libretro/retroarch/package.mk": b"recipe\n"}),
            "providers/PortMaster.zip": tgz(self.inputs/"providers/PortMaster.zip", {"a": b"binary"}),
        }
        (recipe/"sources").write_text("".join(
            f"{shas[name]} {name} https://example.org/{name}\n" for name in shas if "/" not in name))
        (recipe/"providers.sources").write_text(
            f"{shas['providers/PortMaster.zip']} PortMaster.zip https://example.org/PortMaster.zip\n")
        for name in ("boot.sources", "reader.sources", "dsperate.sources", "armhf.sources", "cores.lock", "ports.sha256"):
            (recipe/name).write_text("")
        (recipe/"VERSION").write_text("0.1.0\n")
        (recipe/"x-source-review.json").write_text("{" + ",".join(
            f'"{name}": {{"sha256": "{sha}", "license": "GPL-2.0", "restriction": "none-recorded",'
            f' "patches": [], "evidence": ["x"]}}' for name, sha in shas.items()) + "}")
        run = lambda *a: subprocess.run(["git", "-C", str(self.repo), *a], check=True, stdout=subprocess.DEVNULL)
        run("init", "-q")
        run("add", "-A")
        run("-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false",
            "commit", "-qm", "x")
        self.recipe = recipe
        self.legal = self.temp/"legal"
        for path, data in {"manifest.csv": "PACKAGE,VERSION,SOURCE ARCHIVE\nzlib,1,zlib.tar\n",
                           "sources/zlib-1/zlib.tar": "z", "sources/zlib-1/0001.patch": "p",
                           "licenses/zlib-1/LICENSE": "zlib", "host-sources/gcc-final-14/gcc.tar": "g",
                           "host-sources/cmake-3/cmake.tar": "c"}.items():
            (self.legal/path).parent.mkdir(parents=True, exist_ok=True)
            (self.legal/path).write_text(data)
        self.config = self.temp/"linux.config"
        self.config.write_text("CONFIG_X=y\n")

    def make(self, name="out", **more):
        args = dict(repo=self.repo, inputs=self.inputs, configs=[self.config],
                    legal=[(n, self.legal) for n in bundle.LEGAL])
        args.update(more)
        return bundle.make(self.temp/name, **args)


class SourceBundle(Repo):
    def test_complete(self):
        made = self.make()
        out = self.temp/"out"
        self.assertEqual(made.missing, [])
        self.assertIn("Holds the locked inputs", (out/"README.md").read_text())
        self.assertFalse((out/"MISSING.txt").exists())
        self.assertEqual(len(list((out/"birdos").glob("*.tar.gz"))), 1)
        self.assertEqual((out/"locked/engine.tgz").read_bytes(), (self.inputs/"engine.tgz").read_bytes())
        # The closed program stays out, and the manifest says so.
        self.assertFalse((out/"locked/providers/PortMaster.zip").exists())
        self.assertIn("locked/providers/PortMaster.zip\t-", (out/"MANIFEST.tsv").read_text())
        with tarfile.open(out/"locked/patches.tgz") as archive:
            names = archive.getnames()
        self.assertFalse([n for n in names if n.endswith(".ogg")])
        self.assertTrue([n for n in names if n.endswith("package.mk")])
        self.assertTrue((out/"buildroot/base/sources/zlib-1/0001.patch").is_file())
        self.assertTrue((out/"buildroot/base/host-sources/gcc-final-14/gcc.tar").is_file())
        self.assertFalse((out/"buildroot/base/host-sources/cmake-3").exists())
        again = self.make("again")
        self.assertEqual(sorted(made.rows), sorted(again.rows))

    def test_an_app_made_from_ubuntu_libraries_needs_their_list(self):
        app = self.repo/"apps/web"
        app.mkdir(parents=True)
        (app/"sysroot.sh").write_text("DAY=20260101T000000Z\n")
        (app/"app.tsv").write_text("birdapp\t1\n")
        for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.org",
                                     "-c", "commit.gpgsign=false", "commit", "-qm", "app"]):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, stdout=subprocess.DEVNULL)
        self.assertIn("web/Ubuntu sources", "\n".join(self.make(apps=["web"]).missing))

    def test_what_is_absent_is_named(self):
        (self.inputs/"engine.tgz").write_bytes(b"changed")
        (self.legal/"sources/zlib-1/zlib.tar").unlink()
        made = self.make(configs=[])
        text = (self.temp/"out/MISSING.txt").read_text()
        for what in ("engine.tgz", "base/zlib", "linux.config"):
            self.assertIn(what, text)
        self.assertIn("INCOMPLETE", (self.temp/"out/README.md").read_text())
        self.assertTrue(made.missing)

    def compat(self, listed, source=b"source"):
        """A prebuilt library archive beside the source compat.tsv names for it."""
        sha = tgz(self.inputs/bundle.COMPAT, {"libx.so.1": b"binary", "libSDL2-2.0.so.0": b"left out"})
        (self.recipe/"providers.sources").write_text(
            f"{sha} compat.tar.gz https://example.org/compat.tar.gz\n")
        (self.recipe/"compat.tsv").write_text(
            f"libx.so.1\t{hashlib.sha256(listed).hexdigest()}\tlibx1\t1.0-1\tx\t1.0-1\n")
        (self.inputs/"providers/compat").mkdir(exist_ok=True)
        (self.inputs/"providers/compat/x_1.0.orig.tar.gz").write_bytes(source)
        (self.recipe/"compat.lock").write_text(
            f"{hashlib.sha256(b'source').hexdigest()} x_1.0.orig.tar.gz https://example.org/x_1.0.orig.tar.gz\n")
        # The bundle reads the recipe of a commit, not the working tree.
        for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.org",
                                     "-c", "commit.gpgsign=false", "commit", "-qm", "compat"]):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, stdout=subprocess.DEVNULL)
        return self.make()

    def test_prebuilt_libraries_travel_with_their_source(self):
        made = self.compat(b"binary")
        self.assertFalse([m for m in made.missing if "compat" in m])
        self.assertTrue((self.temp/"out/locked/providers/compat/x_1.0.orig.tar.gz").is_file())
        self.assertFalse((self.temp/"out/locked/providers/compat.tar.gz").exists())

    def test_a_library_nobody_traced_is_missing(self):
        made = self.compat(b"another binary", b"changed")
        text = "\n".join(made.missing)
        self.assertIn("compat/libx.so.1", text)
        self.assertIn("compat/x_1.0.orig.tar.gz", text)

    def test_every_traced_library_has_locked_source_and_a_notice(self):
        libraries, sources = locked.compat(SYSTEM)
        self.assertGreater(len(libraries), 40)
        for row in libraries:
            files = locked.compat_files(sources, row["source"], row["version"])
            self.assertTrue([n for n in files if ".orig." not in n and not n.endswith(".dsc")], row)


class SourceDifference(Repo):
    """Only generated stand-ins: no build volume or upstream download."""

    @staticmethod
    def files(directory):
        return {p.relative_to(directory).as_posix(): p.read_bytes()
                for p in directory.rglob("*") if p.is_file()}

    def pair(self):
        self.earlier = self.temp/"earlier"
        self.current = self.temp/"current"
        self.delta = self.temp/"delta"
        # A larger unchanged original file, copied into each of the three
        # legal-info folders. Counts below are uncompressed file bytes.
        (self.legal/"sources/zlib-1/unchanged.dat").write_bytes(bytes(range(256)) * 256)
        self.make("earlier")
        self.config.write_text("CONFIG_X=n\n")
        (self.legal/"sources/zlib-1/0001.patch").unlink()
        (self.legal/"sources/zlib-1/0002.patch").write_text("new patch\n")
        self.make("current")
        bundle.difference(self.delta, self.earlier, self.current)

    def test_full_difference_round_trip(self):
        self.pair()
        before, target = self.files(self.earlier), self.files(self.current)
        delta = self.files(self.delta)
        self.assertEqual(delta["MANIFEST.tsv"], target["MANIFEST.tsv"])
        self.assertEqual(delta["README.md"], target["README.md"])
        self.assertNotIn("locked/engine.tgz", delta)
        self.assertIn(b"locked/engine.tgz", delta["REUSED.tsv"])
        self.assertIn("config/linux.config", delta)
        self.assertIn("buildroot/base/sources/zlib-1/0002.patch", delta)
        restored = self.temp/"restored"
        subprocess.run([sys.executable, "-B", SYSTEM/"source-bundle.py", restored,
                        "--reconstruct", self.earlier, self.delta], check=True)
        self.assertEqual(self.files(restored), target)
        self.assertNotIn("buildroot/base/sources/zlib-1/0001.patch", self.files(restored))
        self.assertEqual(self.files(self.earlier), before)
        again = self.temp/"delta-again"
        subprocess.run([sys.executable, "-B", SYSTEM/"source-bundle.py", again,
                        "--difference", self.earlier, self.current], check=True)
        self.assertEqual(self.files(again), delta)
        payload = set(target) - bundle.BUNDLE_METADATA
        saved = sum(len(target[name]) for name in payload - set(delta))
        overhead = sum(len(delta[name]) for name in bundle.DIFFERENCE_METADATA)
        self.assertGreater(saved, overhead)
        self.assertEqual(sum(map(len, target.values())) - sum(map(len, delta.values())),
                         saved - overhead)
        print(f"Source difference: {saved} payload bytes reused, {overhead} metadata bytes")

    def test_metadata_only_difference(self):
        earlier, current = self.temp/"earlier", self.temp/"current"
        delta, restored = self.temp/"delta", self.temp/"restored"
        self.make("earlier")
        self.make("current")
        manifest = current/"MANIFEST.tsv"
        lines = manifest.read_text().splitlines()
        engine = next(i for i, line in enumerate(lines) if line.startswith("locked/engine.tgz\t"))
        row = lines[engine].split("\t")
        row[3:] = ["fixture license label", "fixture origin"]
        lines[engine] = "\t".join(row)
        manifest.write_text("\n".join(lines)+"\n")
        (current/"README.md").write_text((current/"README.md").read_text()+"\nFixture note.\n")
        before, target = self.files(earlier), self.files(current)
        payload = set(target) - bundle.BUNDLE_METADATA
        self.assertEqual({name: before[name] for name in payload},
                         {name: target[name] for name in payload})
        self.assertNotEqual(before["MANIFEST.tsv"], target["MANIFEST.tsv"])
        self.assertNotEqual(before["README.md"], target["README.md"])
        omitted = b"locked/providers/PortMaster.zip\t-\t-\tnot included"
        self.assertIn(omitted, target["MANIFEST.tsv"])
        bundle.difference(delta, earlier, current)
        offered = self.files(delta)
        self.assertEqual(set(offered), bundle.BUNDLE_METADATA | bundle.DIFFERENCE_METADATA)
        self.assertEqual(offered["MANIFEST.tsv"], target["MANIFEST.tsv"])
        self.assertEqual(offered["README.md"], target["README.md"])
        self.assertNotIn("locked/engine.tgz", offered)
        self.assertIn(b"locked/engine.tgz", offered["REUSED.tsv"])
        self.assertNotIn(b"locked/providers/PortMaster.zip", offered["REUSED.tsv"])
        bundle.reconstruct(restored, earlier, delta)
        self.assertEqual(self.files(restored), target)
        self.assertEqual(self.files(earlier), before)

    def test_missing_earlier_file(self):
        self.pair()
        (self.earlier/"locked/engine.tgz").unlink()
        out = self.temp/"restored"
        with self.assertRaises(ValueError):
            bundle.reconstruct(out, self.earlier, self.delta)
        self.assertFalse(out.exists())
        with self.assertRaises(ValueError):
            bundle.difference(out, self.earlier, self.current)
        self.assertFalse(out.exists())

    def test_changed_earlier_file(self):
        self.pair()
        path = self.earlier/"locked/engine.tgz"
        path.write_bytes(b"a" * path.stat().st_size)
        out = self.temp/"restored"
        with self.assertRaises(ValueError):
            bundle.reconstruct(out, self.earlier, self.delta)
        self.assertFalse(out.exists())
        with self.assertRaises(ValueError):
            bundle.difference(out, self.earlier, self.current)
        self.assertFalse(out.exists())


class Apps(unittest.TestCase):
    def test_every_replaced_x86_file_has_its_package(self):
        debs = {name for _, name, _ in locked.rows((SYSTEM/"x86.lock").read_text())}
        rows = [line.split("\t") for line in (SYSTEM/"x86.tsv").read_text().splitlines()
                if line and not line.startswith("#")]
        replaced = [row for row in rows if row[2] != "-"]
        self.assertEqual({row[2] for row in replaced}, debs)
        names = {row[0] for row in replaced}
        for folder, program in (("x86-64", "bash-x64"), ("i386", "bash-x86")):
            self.assertIn(f"{folder}/{program}", names)
            for library in ("libstdc++.so.6", "libstdc++.so.5", "libgcc_s.so.1"):
                self.assertIn(f"{folder}/{library}", names)

    def test_box_programs_without_source_are_not_passed_on(self):
        pattern = bundle.STRIP["box86.tgz"]
        for name in ("box86-1/tests/bash", "box86-1/x86lib/libstdc++.so.5", "box86-1/x86lib/libgcc_s.so.1",
                     "box64-1/tests/box64-bash", "box64-1/x64lib/libstdc++.so.6"):
            self.assertTrue(re.search(pattern, "/"+name), name)
        for name in ("box86-1/tests/test01", "box86-1/x86lib/libpng12.so.0", "box86-1/src/libstdc.c"):
            self.assertFalse(re.search(pattern, "/"+name), name)


    def test_angrylion_is_not_passed_on(self):
        pattern = bundle.STRIP["core/mupen64plus_next.tgz"]
        self.assertTrue(re.search(pattern, "/n64-1/mupen64plus-video-angrylion/n64video.c"))
        self.assertFalse(re.search(pattern, "/n64-1/gles2n64/src/RDP.c"))
        self.assertTrue(set(bundle.STRIP) - {"box86.tgz"} <= set(locked.entries(SYSTEM)))

    def test_firmware_recordings_and_built_programs_are_not_passed_on(self):
        for key, gone, kept in (
                ("core/applewin.tgz", ("resource/Apple2e.rom", "bin/BLANK.DSK", "ddraw_lib/x86/ddraw.lib"),
                 ("resource/Hddrvr.bin", "source/CPU.cpp")),
                ("core/hypseushw.tgz", ("core/sound/saveme.wav",), ("core/fonts/daphne.ttf",)),
                ("core/np2kai.tgz", ("np2tool/npmouse/npmouse.hdm",), ("bios/itfrom.res",)),
                ("core/x1.tgz", ("adv/agb/advlibc/lib/makegba.exe",), ("font/fontdata.c",)),
                ("core/hypseushw-SDL3_image.tgz", ("VisualC/external/optional/x64/libwebp-7.dll",), ("src/IMG.c",)),
                ("onscripter-deps.tar.xz", ("sdl/Borland.zip", "sdl-mixer/Xcode/Frameworks/Ogg.framework/Ogg"),
                 ("sdl/src/hermes/COPYING.LIB", "sdl/src/SDL.c"))):
            for name in gone:
                self.assertTrue(re.search(bundle.STRIP[key], "/top-1/"+name), name)
            for name in kept:
                self.assertFalse(re.search(bundle.STRIP[key], "/top-1/"+name), name)

    def test_an_xz_archive_stays_xz_without_its_members(self):
        with tempfile.TemporaryDirectory() as scratch:
            source, dest = Path(scratch)/"a.tar.xz", Path(scratch)/"b.tar.xz"
            with tarfile.open(source, "w:xz") as archive:
                for name in ("sdl/SDL.c", "sdl/x.dll"):
                    member = tarfile.TarInfo(name)
                    member.size = 1
                    archive.addfile(member, io.BytesIO(b"x"))
            self.assertEqual(bundle.strip_members(source, dest, r"\.dll$"), 1)
            with tarfile.open(dest, "r:xz") as archive:
                self.assertEqual(archive.getnames(), ["sdl/SDL.c"])

    def test_go_modules_follow_go_mod(self):
        mod = ("module x\nrequire a.org/b v1.2.0\nrequire (\n\tc.org/d v1.0.0 // indirect\n)\n"
               "replace a.org/b v1.1.0 => e.org/f v1.1.1\nreplace c.org/d => ./local\n")
        sums = "a.org/b v1.2.0 h1:aaa=\na.org/b v1.2.0/go.mod h1:bbb=\n"
        # A replacement of another version does not apply, and a local folder
        # is already part of the program's own source.
        self.assertEqual(list(bundle.go_modules(mod, sums)), [("a.org/b", "v1.2.0", "h1:aaa=")])


class Notices(Repo):
    def test_an_apps_submodules_come_along(self):
        """GitHub's archive of a commit leaves them out."""
        config = {"GIT_CONFIG_COUNT": "3", "GIT_CONFIG_KEY_0": "protocol.file.allow", "GIT_CONFIG_VALUE_0": "always",
                  "GIT_CONFIG_KEY_1": "user.name", "GIT_CONFIG_VALUE_1": "t",
                  "GIT_CONFIG_KEY_2": "user.email", "GIT_CONFIG_VALUE_2": "t@example.org"}
        for word, value in config.items():
            old = os.environ.get(word)
            self.addCleanup(os.environ.__setitem__ if old is not None else os.environ.pop, word, old)
            os.environ[word] = value

        def git(folder, *words):
            return subprocess.run(["git", "-C", str(folder), *words], check=True, stdout=subprocess.PIPE).stdout.decode().strip()

        for name in ("inner", "program"):
            (self.temp/name).mkdir()
            git(self.temp/name, "init", "-q")
            (self.temp/name/f"{name}.c").write_text("int a;\n")
        git(self.temp/"inner", "add", ".")
        git(self.temp/"inner", "commit", "-qm", "inner")
        git(self.temp/"program", "submodule", "add", "-q", str(self.temp/"inner"), "third")
        git(self.temp/"program", "add", ".")
        git(self.temp/"program", "commit", "-qm", "program")
        commit = git(self.temp/"program", "rev-parse", "HEAD")
        archive = self.temp/"program-archive"
        tgz(archive, {".gitmodules": b"x", "program.c": b"int a;\n"})
        out = bundle.Bundle(self.temp/"offer")
        bundle.add_submodules(out, "play", "program", str(self.temp/"program"), commit, archive)
        self.assertEqual(out.missing, [])
        (name, *_), = out.rows
        with tarfile.open(self.temp/"offer"/name) as whole:
            files = {member.name for member in whole if member.isreg()}
        self.assertEqual(files, {"program/.gitmodules", "program/program.c", "program/third/inner.c"})
        # Without submodules nothing is added, and a commit that can't be had is missing.
        plain = self.temp/"plain-archive"
        tgz(plain, {"program.c": b"int a;\n"})
        bundle.add_submodules(out, "play", "plain", "nowhere", commit, plain)
        self.assertEqual((len(out.rows), out.missing), (1, []))
        bundle.add_submodules(out, "play", "gone", str(self.temp/"nowhere"), commit, archive)
        self.assertEqual((len(out.rows), len(out.missing)), (1, 1))

    def test_one_file_a_part(self):
        folder, missing = licenses.collect(self.recipe, self.inputs, True)
        self.assertEqual(missing, [])
        licenses.add_tree(folder, "Buildroot", self.legal/"licenses")
        out = self.temp/"notices"
        folder.write(out, "credits\n")
        self.assertEqual((out/"00 birdOS.txt").read_text(), "credits\n")
        engine = (out/"engine.txt").read_text()
        self.assertIn("GPL stand-in", engine)
        self.assertNotIn("not a notice", engine)
        # The same long text is written once and named after that.
        self.assertIn('The same text as COPYING in "engine"', (out/"other.txt").read_text())
        self.assertIn("own release", (out/"PortMaster.txt").read_text())
        self.assertIn("zlib", (out/"zlib-1.txt").read_text())

    def test_missing_notice(self):
        tgz(self.inputs/"engine.tgz", {"src/a.c": b"int a;\n"})
        _, missing = licenses.collect(self.recipe, self.inputs, True)
        self.assertEqual(missing, ["engine.tgz: no license file found"])


class RealLocks(unittest.TestCase):
    def test_every_also_pattern_names_a_locked_input(self):
        # A lock that is renamed or replaced must take its notice pattern along.
        self.assertEqual(set(licenses.ALSO) - set(locked.entries(SYSTEM)), set())

    def test_every_lock_is_reviewed(self):
        reviews = locked.reviews(SYSTEM)
        for key, item in locked.entries(SYSTEM).items():
            self.assertEqual(reviews.get(key, {}).get("sha256"), item["sha256"], key)


class Viewer(unittest.TestCase):
    def test_list_and_read(self):
        if sys.platform != "linux" or not shutil.which("cc"):
            self.skipTest("needs Linux and a C compiler")
        spec = importlib.util.spec_from_file_location("try_app", ROOT/"apps/kit/try_app.py")
        app = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(app)
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            (temp/"text").mkdir()
            (temp/"text/00 birdOS.txt").write_text("hello\n")
            (temp/"text/long.txt").write_text("a line of words\n"*200 + "x"*400)
            (temp/"text/empty.txt").write_text("")
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", ROOT/"apps/kit",
                            "-I", ROOT/"launcher", "-o", temp/"viewer", SYSTEM/"bird-licenses.c",
                            ROOT/"apps/kit/bird-kit.c", ROOT/"apps/kit/qrcodegen.c"], check=True)
            running = app.App([temp/"viewer", temp/"text"])
            app.time.sleep(.3)
            listed = running.pixels()
            running.press("down", settle=.2)
            running.press("down", settle=.2)
            running.press("a", settle=.3)
            first = running.pixels()
            self.assertNotEqual(first, listed)
            running.press("r1", settle=.2)
            self.assertNotEqual(running.pixels(), first)
            running.press("l1", settle=.2)
            self.assertEqual(running.pixels(), first)
            running.press("b", settle=.2)
            running.press("b", settle=.2)
            self.assertEqual(running.end(), 0)


if __name__ == "__main__":
    unittest.main()
