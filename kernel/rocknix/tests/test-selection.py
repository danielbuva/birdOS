#!/usr/bin/env python3
"""Host selection contract; optional offline replay of hash-verified language sources."""
import hashlib
import itertools
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from selection_fixture import fixture, native_image, native_stage, require_readback, shared_object, split_fixture
import components
import offline as update
import selection

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT/"tools/system"
sys.path.insert(0, str(SYSTEM))
import languages
import packs

CATALOG = json.loads(components.CATALOG.read_bytes())
VECTORS = json.loads((ROOT/"configurator/selection-vectors.json").read_bytes())


def choice(options=(), profile="packs", tags="all"):
    return dict(schema="bird-selection-v1", profile=profile, options=list(options), languages=tags)


class Contract(unittest.TestCase):
    def test_shared_vectors(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"bird-selection.json"
            for row in VECTORS:
                with self.subTest(name=row["name"]):
                    path.write_text(json.dumps(row["plan"]))
                    if not row["valid"]:
                        self.assertRaises(ValueError, selection.read, path)
                        continue
                    result = json.loads(subprocess.check_output([SYSTEM/"build.sh", "check-selection", path]))
                    self.assertEqual(result["plan"], row["plan"])
                    self.assertEqual(result["sha256"], selection.digest(row["plan"]))
                    self.assertEqual(result["packs"], components.resolve(row["plan"]["options"])[1])
            for raw in (b'{"schema":"other",' + update.encode(choice())[1:], b" " * 8192 + update.encode(choice()),
                        b"[" * 3000 + b"]" * 3000, b"\xff", b"null"):
                path.write_bytes(raw)
                self.assertRaises(ValueError, selection.read, path)
            path.write_bytes(update.encode(choice()))
            link = path.with_name("alias")
            link.symlink_to(path)
            self.assertRaises(ValueError, selection.read, link)

    def test_shared_and_excluded_providers(self):
        supported = CATALOG["source"]["options"]
        todos = {o["id"] for o in CATALOG["options"]} - set(supported)
        for name in todos:
            self.assertRaises(ValueError, selection.validate, choice([name]))
        for pair in itertools.chain(itertools.combinations(supported, 2), [supported, []]):
            plan = selection.validate(choice(pair))
            options, ids = components.resolve(plan["options"])
            self.assertEqual(options, list(pair))
            self.assertEqual(ids, sorted({p for o in CATALOG["options"] if o["id"] in pair for p in o["packs"]}))
            self.assertEqual(len(components.routes(options, {p: "a"*64 for p in ids}).splitlines()), len(pair))

    def test_exact_private_pack_inventories(self):
        import updates
        supported = CATALOG["source"]["options"]
        # The expected binary leaves come directly from the reviewed rows,
        # independently of resolve(). Sharing a file does not share a route.
        routes = {row["id"]: row["packs"] for row in CATALOG["options"]}
        plans = [choice([name]) for name in supported] + [
            choice(), choice(supported), choice(["movies", "music"]), choice(["sys-gb", "sys-gbc"])]
        with tempfile.TemporaryDirectory() as work:
            source = Path(work)
            fixture.put(source, "console-full/SYSTEM", b"synthetic baseline")
            fixture.put(source, "console-packs/SYSTEM", b"synthetic private split")
            lab = updates.laboratory(source, updates.SPLIT)
            system = update.record(source / "console-packs/SYSTEM")
        for plan in plans:
            options = plan["options"]
            names = {f"packs/{pack}.birdpack" for name in options for pack in routes[name]}
            runtime = {path: [1, "1" * 64] for path in names | {"components.json"}}
            runtime[lab.SYSTEM] = system
            target = dict(runtime=runtime, options=options)
            lab.match_selection(plan, target)
            self.assertRaises(ValueError, selection.match, plan, target)
            for missing in runtime:
                incomplete = runtime.copy()
                del incomplete[missing]
                self.assertRaises(ValueError, lab.match_selection, plan, dict(target, runtime=incomplete))
            extra = {**runtime, "packs/other.birdpack": [1, "2" * 64]}
            self.assertRaises(ValueError, lab.match_selection, plan, dict(target, runtime=extra))
            for other in plans:
                if other != plan:
                    self.assertRaises(ValueError, lab.match_selection, other, target)

    def test_language_replay_rejects_wrong_vm_before_build(self):
        from selection_fixture import check_pinned_languages
        with tempfile.TemporaryDirectory() as work, patch.object(subprocess, "run") as run:
            fixture.put(Path(work), "providers/reader-luajit.tar", b"not the pinned reader VM")
            self.assertRaisesRegex(ValueError, "incorrect pinned source", check_pinned_languages, Path(work))
            run.assert_not_called()

    def test_language_cross_product(self):
        for profile, tag in itertools.product(("native", "full", "multilib"), languages.CATALOGS):
            tags = ",".join(sorted({"en", tag}))
            plan = selection.validate(choice(profile=profile, tags=tags))
            reader, psp = languages.selection(plan["languages"])
            self.assertIn("C", reader)
            self.assertIn("en_US", psp)
            r, p = languages.CATALOGS[tag]
            self.assertTrue(not r or r in reader)
            self.assertTrue(set(p.split()) <= psp)
            self.assertRaises(ValueError, selection.split_options, plan)
        # A matching release name or a legacy full-image hash cannot bind
        # source languages. Refuse even an unmodified "all" request.
        for profile in ("native", "full", "multilib"):
            self.assertRaises(ValueError, selection.match, choice(profile=profile),
                              {"runtime": {update.SYSTEM: [1, update.FULL_SHA]}})

    def test_dispatch(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, clear=True):
            path = Path(d)/"plan"
            for plan, command, names in (
                    (choice(["music", "sys-gb"]), ["select-packs", "travel", "music", "sys-gb"], ["travel"]),
                    (choice(profile="native", tags="en,tl"), ["system-native"], []),
                    (choice(profile="full"), ["system-full"], []),
                    (choice(profile="multilib", tags="ar,en"), ["system-multilib"], [])):
                path.write_bytes(update.encode(plan))
                with patch.object(packs.subprocess, "run") as run:
                    packs.from_plan(["--compose-selection", str(path), *names])
                    run.assert_called_once_with([SYSTEM/"build.sh", *command], check=True,
                                                env={"BIRD_LANGUAGES": plan["languages"]})
            for mode in ("native-update-test", "native-boot-test"):
                path.write_bytes(update.encode(choice(profile="full")))
                result = subprocess.run([SYSTEM/"build.sh", mode, path], stderr=subprocess.PIPE, text=True,
                                        env={"PATH": os.defpath})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("expected a native selection", result.stderr)
            for name in ("../old", "--providers", "a;false", ""):
                path.write_bytes(update.encode(choice()))
                result = subprocess.run([SYSTEM/"build.sh", "compose-selection", path, name],
                                        stderr=subprocess.PIPE, env={"PATH": os.defpath})
                self.assertEqual(result.returncode, 2)


class NativeReadback(unittest.TestCase):
    def setUp(self):
        require_readback()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # Mirror the real replay's canonical sysroot, including /var on macOS.
        self.root = Path(temp.name).resolve(strict=True)
        self.image = self.root / "console-native"

    def test_actual_repertoire_and_abi(self):
        import admission
        plan = choice(profile="native", tags="be,en,es,he,tl,vi")
        tree = native_stage(self.root, plan)
        native_image(tree, self.image, plan)
        original = admission.measure(self.image, plan)
        self.assertEqual(original["selection"], selection.digest(plan))
        self.assertEqual(original["system"], update.record(self.image / "SYSTEM"))
        self.assertEqual(original["abi"], "aarch64")
        for unsupported in ("full", "multilib", "packs"):
            self.assertRaises(ValueError, admission.measure, self.image, choice(profile=unsupported))
        manifest = self.image / "manifest.sha256"
        manifest.write_bytes(manifest.read_bytes() + manifest.read_bytes().splitlines()[0] + b"\n")
        self.assertRaisesRegex(ValueError, "manifest differs", admission.measure, self.image, plan)
        for path in ("usr/bin/start_ppsspp.sh", "usr/bin/start_OpenBOR.sh"):
            (tree / path).chmod(0o644)
            native_image(tree, self.image, plan)
            self.assertRaisesRegex(ValueError, "non-executable", admission.measure, self.image, plan)
            (tree / path).chmod(0o755)
        cores = "usr/lib/libretro/"
        ini = "usr/config/ppsspp/assets/lang/"
        for one, other in ((cores + "gambatte_libretro.so", cores + "a5200_libretro.so"),
                           (cores + "gambatte_libretro.info", cores + "a5200_libretro.info"),
                           (ini + "es_ES.ini", ini + "tg_PH.ini"),
                           ("usr/bin/ppsspp", cores + "gambatte_libretro.so")):
            with self.subTest(one=one):
                first, second = tree / one, tree / other
                left, right = first.read_bytes(), second.read_bytes()
                first.write_bytes(right)
                second.write_bytes(left)
                native_image(tree, self.image, plan)
                self.assertRaisesRegex(ValueError, "origin|libretro", admission.measure, self.image, plan)
                first.write_bytes(left)
                second.write_bytes(right)
        armhf = self.root / "armhf.so"
        shared_object(armhf, "arm-linux-gnueabihf")
        # Recreate the build sidecars as well: a consistent recipe, manifest
        # and image are insufficient without the independent readback rules.
        for path, replacement, error in (
                ("usr/bin/mpv", armhf.read_bytes(), "AArch64"),
                ("usr/lib/libretroarch-media.so", None, "native providers"),
                ("usr/lib/libretroarch-media.so", armhf.read_bytes(), "AArch64"),
                ("usr/lib/libretro/gambatte_libretro.so",
                 (tree / "usr/lib/libretro/a5200_libretro.so").read_bytes(), "duplicated core"),
                ("usr/lib/libretro/a5200_libretro.info", b"", "native providers"),
                ("usr/bin/box86", armhf.read_bytes(), "incompatible provider"),
                ("usr/config/ppsspp/assets/lang/en_US.ini", None, "PPSSPP"),
                ("usr/config/ppsspp/assets/lang/es_LA.ini", None, "PPSSPP"),
                ("usr/config/ppsspp/assets/lang/he_IL_invert.ini", None, "PPSSPP"),
                ("usr/config/ppsspp/assets/lang/tg_PH.ini", None, "PPSSPP"),
                ("usr/lib/koreader/l10n/be/koreader.lj", None, "repertoire"),
                ("usr/lib/koreader/l10n/vi_VN/koreader.lj", b"\x1bLJ\x02different", "alias"),
                ("usr/lib/koreader/frontend/ui/language.lua", b'    self:genLanguageSubItem("be"),\n', "visible"),
                ("usr/lib/koreader/reader.lua", b"    _.changeLang(lang_locale)\n", "fallback")):
            with self.subTest(path=path):
                file = tree / path
                previous = file.read_bytes() if file.exists() else None
                if replacement is None:
                    file.rename(self.root / "withheld")
                else:
                    file.write_bytes(replacement)
                native_image(tree, self.image, plan)
                self.assertRaisesRegex(ValueError, error, admission.measure, self.image, plan)
                if replacement is None:
                    (self.root / "withheld").rename(file)
                elif previous is None:
                    file.unlink()
                else:
                    file.write_bytes(previous)

    def test_reader_replay_checks_guest_loader_and_abi(self):
        from selection_fixture import reader_command
        lib = self.root / "lib"
        lib.mkdir()
        vm = self.root / "vm"
        shared_object(vm)
        loader = "ld-linux-aarch64.so.1"
        names = ["/lib/" + loader, "libm.so.6", "libc.so.6"]
        for name in names:
            shutil.copyfile(vm, lib / Path(name).name)
        listed = "".join(f"{name} => {lib / Path(name).name} (0x0001)\n" for name in names)
        args = (["qemu-aarch64"], self.root, self.root, vm)
        with patch.object(subprocess, "check_output", return_value=listed) as resolve:
            self.assertEqual(reader_command(*args)[-5:],
                             [lib / loader, "--inhibit-cache", "--library-path", lib, vm])
            resolve.return_value = listed.replace(str(lib / "libm.so.6"), "/other/libm.so.6")
            self.assertRaisesRegex(ValueError, "outside expected", reader_command, *args)
            shared_object(lib / loader, "arm-linux-gnueabihf")
            self.assertRaisesRegex(ValueError, "AArch64", reader_command, *args)
            self.assertEqual(resolve.call_count, 2)

    def test_reader_replay_refuses_changed_payload_before_execution(self):
        from selection_fixture import reader_runtime
        plan = choice(profile="native", tags="en,es")
        tree = native_stage(self.root, plan)
        native_image(tree, self.image, plan)
        ko = tree/"usr/lib/koreader"
        (ko/"l10n/es/koreader.lj").write_bytes(b"changed after packing")
        with patch.object(subprocess, "run", wraps=subprocess.run) as run:
            self.assertRaisesRegex(ValueError, "differs from the verified local build",
                                   reader_runtime, self.root, ko/"luajit", [], self.root)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][0], "unsquashfs")

    def test_all_retains_hidden_catalogs(self):
        import admission
        plan = choice(profile="native")
        tree = native_stage(self.root, plan)
        native_image(tree, self.image, plan)
        self.assertEqual(admission.measure(self.image, plan)["selection"], selection.digest(plan))
        lost = tree / "usr/lib/koreader/l10n/af_ZA/koreader.lj"
        lost.unlink()
        native_image(tree, self.image, plan)
        self.assertRaisesRegex(ValueError, "repertoire", admission.measure, self.image, plan)


class SourceRehearsal(unittest.TestCase):
    def test_source_update_driver_with_synthetic_build_inputs(self):
        self.drive()

    def test_signed_readback_round_trip(self):
        require_readback()
        self.drive(choice(profile="native", tags="en"))

    def drive(self, measured=None):
        # Run the actual source update/recovery driver, including its negative
        # checks. Substitute fixture builds, kernel checks and guest boot.
        # Never change the reference pins.
        import updates
        runner = ROOT/"kernel/rocknix/stock-root/run-content.sh"
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        source = Path(temp.name)
        for profile, name in (("full", updates.FULL), ("native", updates.NATIVE), ("packs", updates.SPLIT)):
            fixture.put(source, f"console-{profile}/SYSTEM", name.encode())
        request = None
        if measured is not None:
            request = source/"bird-selection.json"
            request.write_bytes(update.encode(measured))
            native_image(native_stage(source, measured), source/"console-native", measured)
        fixture.put(source, "fixture/card/bird/run-content.sh", runner.read_bytes())
        seed = source/"console-full/STORAGE"
        with seed.open("xb") as out:
            out.truncate(256 << 20)
            out.seek(1080)
            out.write(b"\x53\xef")
        reference = update.PAIRINGS.copy()

        def compose(root, scratch, release, boot, runtime):
            options = ["music", "sys-gb"] if release == updates.SPLIT else []
            fixture.fixture(boot, runtime, release, options)
            dest = boot/"bird/run-content.sh"
            shutil.copyfile(root/"fixture/card/bird/run-content.sh", dest)
            if release == updates.SPLIT:
                # As in specialize(), bind routes before adding the base SYSTEM.
                (runtime/update.SYSTEM).rename(scratch)
                updates.payload.bind_routes(boot, runtime, release)
                scratch.rename(runtime/update.SYSTEM)
            else:
                (runtime/"components.json").unlink()
                if release == updates.NATIVE:
                    updates.bind_native(dest)
                    shutil.copyfile(root/"console-native/SYSTEM", runtime/update.SYSTEM)
            system = runtime/update.SYSTEM
            manifest = boot/"deploy-manifest.tsv"
            rows = ["schema\tbird-deploy-v1", "release\t" + release]
            for name in updates.INPUT_PATHS:
                size, digest = update.record(boot/name if name in ("KERNEL", "dtb.img") else system)
                rows.append(f"input\t{name}\t644\t{size}\t{digest}\tfixture")
            for name, (size, digest) in update.inventory(boot).items():
                if name not in (manifest.name, ".complete"):
                    rows.append(f"file\t{name}\t644\t{size}\t{digest}")
            manifest.write_text("\n".join(rows)+"\n")
            (boot/".complete").write_text(update.record(manifest)[1])

        for target in ((updates.NATIVE,) if measured else (updates.NATIVE, updates.SPLIT)):
            lab = updates.laboratory(source, target, plan=measured)
            # Pin the two fixture versions independently of the installed trees.
            lab.PAIRINGS = {
                (hashlib.sha256(("KERNEL" + version).encode()).hexdigest(),
                 hashlib.sha256(("dtb.img" + version).encode()).hexdigest(),
                 update.record(source/("console-" + profile)/"SYSTEM")[1])
                for version, profile in ((updates.FULL, "full"), (target, "native" if target == updates.NATIVE else "packs"))
            }
            work = source/target
            work.mkdir()
            with self.subTest(target=target), patch.object(updates, "runpy"), \
                    patch.object(updates, "specialize", compose), patch.object(updates, "boot_target") as boot, \
                    patch.object(updates, "SEED", update.record(seed)[1]), \
                    patch.object(updates, "laboratory", return_value=lab):
                if measured:
                    (source / "console-native/STORAGE").hardlink_to(seed)
                    guest = source / "standalone"
                    guest.mkdir()
                    updates.native_boot(source, guest, request=request)
                    boot.assert_called_once()
                    boot.reset_mock()
                updates.rehearse(source, work, target, request=request)
                boot.assert_called_once()
                self.assertEqual(update.PAIRINGS, reference)
                signed = work/"bundle", work/"pub"
                self.assertRaisesRegex(ValueError, "incompatible update", update.verify, *signed)
                if target == updates.SPLIT:
                    wanted = choice(["music", "sys-gb"])
                    self.assertNotEqual(update.SPLIT_SHA, lab.SPLIT_SHA)
                    meta = lab.verify(*signed, plan=wanted)
                    self.assertEqual(meta["target"]["runtime"][lab.SYSTEM][1], lab.SPLIT_SHA)
                    self.assertRaisesRegex(ValueError, "requested provider", lab.verify,
                                           *signed, plan=choice(["movies", "sys-gb"]))
                    self.assertRaisesRegex(ValueError, "no verified selection", selection.match,
                                           wanted, meta["target"])

            if measured:
                # Independent verifier: recompute from local inputs before
                # seeing the delivery ZIP. A recipe or signer alone is not enough.
                checked = updates.laboratory(source, target, plan=measured)
                checked.PAIRINGS = lab.PAIRINGS.copy()  # test fixture KERNEL/DTB
                meta = checked.verify(*signed, plan=measured)
                self.assertEqual(meta["contract"]["measured"]["selection"], selection.digest(measured))
                for other in (choice(profile="native"), choice(profile="native", tags="en,es"),
                              choice(profile="full"), choice(["music"])):
                    self.assertRaisesRegex(ValueError, "different measured", checked.verify, *signed, plan=other)
                self.assertRaisesRegex(ValueError, "no verified selection", selection.match, measured, meta["target"])
                self.assertRaisesRegex(ValueError, "incompatible update",
                                       updates.laboratory(source, target).signed_transition, *signed)
                self.assertRaisesRegex(ValueError, "requires pinned compatibility", checked.compatible,
                                       meta["target"]["boot"], meta["target"]["runtime"],
                                       checked.CONTRACT["bootloader"], release=target, pinned=False)
                self.assertRaisesRegex(ValueError, "wrong measured source release", checked.compatible,
                                       meta["target"]["boot"], meta["target"]["runtime"],
                                       checked.CONTRACT["bootloader"], release=updates.FULL)
                wrong = dict(meta["target"]["boot"])
                wrong["bird/run-content.sh"] = update.record(runner)
                self.assertRaisesRegex(ValueError, "wrong native provider policy", checked.compatible,
                                       wrong, meta["target"]["runtime"], checked.CONTRACT["bootloader"],
                                       release=updates.NATIVE)
                drift = source/"changed-graph.json"
                drift.write_bytes(components.CATALOG.read_bytes() + b"\n")
                with patch.object(components, "CATALOG", drift):
                    other = updates.laboratory(source, target, plan=measured)
                    self.assertRaisesRegex(ValueError, "incompatible update", other.signed_transition, *signed)


class Transition(fixture.UpdateFixture):
    @unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"),
                         "requires squashfs-tools")
    def test_split_core_requires_exact_metadata_and_no_cache(self):
        root = self.bundle.parent
        name, release = "core-gambatte", "v6.23-cloud"
        so = "usr/lib/libretro/gambatte_libretro.so"
        info = "usr/lib/libretro/gambatte_libretro.info"
        for case in ("valid", "missing-so", "missing-info", "other-info", "zero", "cache",
                     "wrong-body", "link-so", "link-info", "hardlink"):
            with self.subTest(case=case):
                source, tree, dest = root/case, root/("tree-"+case), root/("selected-"+case)
                source.mkdir()
                lines = ["birdpack\t1", "id\t"+name, "release\t"+release]
                for path in (so, info):
                    if case == "missing-"+path.rsplit(".", 1)[-1]:
                        continue
                    if path == info and case == "other-info":
                        path = info.replace("gambatte", "mgba")
                    body = b"" if path == info and case == "zero" else path.encode()
                    if case in ("link-so", "link-info", "hardlink"):
                        body = b"shared"  # Matching bytes do not legitimize an alias.
                    lines.append(f"{path}\t{len(body)}\t{hashlib.sha256(body).hexdigest()}")
                    if case == "wrong-body" and path == info:
                        body = b"x"*len(body)
                    fixture.put(tree, path, body)
                if case in ("link-so", "link-info", "hardlink"):
                    alias, original = (so, info) if case == "link-so" else (info, so)
                    (tree/alias).unlink()
                    if case == "hardlink":
                        (tree/alias).hardlink_to(tree/original)
                    else:
                        (tree/alias).symlink_to(Path(original).name)
                if case == "cache":
                    fixture.put(tree, "usr/lib/libretro/core_info.cache", b"stale")
                fixture.put(tree, "pack.tsv", ("\n".join(lines)+"\n").encode())
                target = source/(name+".birdpack")
                subprocess.run(["mksquashfs", tree, target, "-noappend", "-no-progress", "-processors", "1"],
                               check=True, stdout=subprocess.DEVNULL)
                length, sha = update.record(target)
                entry = dict(file=target.name, files=len(lines)-3, bytes=length, sha256=sha)
                (source/"packs-manifest.json").write_bytes(update.encode(
                    dict(schema=1, release=release, packs={name: entry})))
                if case == "valid":
                    components.assemble(source, dest, release, ["sys-gbc"])
                    self.assertEqual(update.record(dest/"packs"/target.name), [length, sha])
                else:
                    with self.assertRaisesRegex(ValueError, "core"):
                        components.assemble(source, dest, release, ["sys-gbc"])
                    self.assertFalse(dest.exists())

    def test_pack_plan_through_real_signed_install(self):
        if not (shutil.which("mksquashfs") and shutil.which("unsquashfs")):
            print("skip - install squashfs-tools for the signed source selection round trip")
            return
        root = self.bundle.parent
        source = root/"packs"
        source.mkdir()
        writer = runpy.run_path(str(ROOT/"configurator/build-packs.py"))["build_pack"]
        release = "v6.23-cloud"
        manifest = dict(schema=1, release=release, packs={})
        plan = choice(["movies", "music", "sys-gb", "sys-gbc"])
        path = root/"plan.json"
        path.write_bytes(update.encode(plan))
        for name, entries in (("core-gambatte", ["usr/lib/libretro/gambatte_libretro.so",
                                                   "usr/lib/libretro/gambatte_libretro.info"]),
                              ("mpv", ["usr/bin/mpv"])):
            for entry in entries:
                fixture.put(root/"system", entry, entry.encode())
            manifest["packs"][name] = writer(name, entries, root/"system", {}, release, source, "mksquashfs")
        index = source/"packs-manifest.json"
        index.write_bytes(update.encode(manifest))
        providers = root/"components"
        result = subprocess.check_output([sys.executable, "-B", components.__file__, source,
                                          providers, release, "--selection", path])
        self.assertEqual(json.loads(result)["packs"], ["core-gambatte", "mpv"])
        packs.select(source, root/"shared", release, plan["options"])
        packs.select(source, root/"bare", release, [])
        packs.select(source, root/"again", release, plan["options"])
        self.assertEqual(update.inventory(root/"shared"), update.inventory(root/"again"))
        self.assertEqual(update.inventory(providers), update.inventory(root/"shared/selection"))
        self.assertEqual(list((root/"bare/selection/packs").iterdir()), [])

        # The release path may be atomically replaced between reads. A route
        # must reference the copied and checked bytes, never a stale first hash.
        alternate = root/"alternate"
        alternate.mkdir()
        fixture.put(root/"system", "usr/bin/mpv", b"second build")
        replacement = writer("mpv", ["usr/bin/mpv"], root/"system", {}, release, alternate, "mksquashfs")
        (alternate/index.name).write_bytes(update.encode(dict(schema=1, release=release, packs={"mpv": replacement})))
        assemble = components.assemble

        def swap(before, *args, **kwargs):
            return assemble(alternate, *args, **kwargs)

        with patch.object(components, "assemble", swap):
            packs.select(source, root/"swapped", release, ["music"])
        self.assertIn(replacement["sha256"], (root/"swapped/route.sh").read_text())
        self.assertEqual(replacement["sha256"], update.record(root/"swapped/selection/packs/mpv.birdpack")[1])

        # Replacing a good selection or publishing a damaged one is never implicit.
        self.assertRaises(ValueError, packs.select, source, root/"shared", release, [])
        damaged = source/"mpv.birdpack"
        damaged.write_bytes(b"x" * damaged.stat().st_size)
        self.assertRaises(ValueError, packs.select, source, root/"reject", release, ["music"])
        self.assertFalse((root/"reject").exists())

        bundle = root/"split"
        pins = split_fixture(bundle, plan["options"], providers=providers, native_routes=True)
        route_name = "bird/core-routes.tsv"
        expected_route = (root/"shared/core-routes.tsv").read_bytes()
        self.assertEqual((bundle/"boot"/route_name).read_bytes(), expected_route)
        args = self.flash, self.data, bundle, self.pub
        with patch.object(update, "PAIRINGS", update.PAIRINGS | {pins}), patch.object(update, "SPLIT_SHA", pins[-1]):
            update.sign(*args[:3], self.key)
            selection_file = selection.read(path)
            report = update.preflight(*args, plan=selection_file)
            self.assertEqual(report["options"], plan["options"])
            # Same physical packs, different authorized routes.
            wrong = choice(["music", "sys-gb"])
            self.assertRaisesRegex(ValueError, "requested provider", update.install, *args, plan=wrong)
            self.assertEqual(update.current(self.flash, self.data), self.base)
            for dest in update.paths(self.flash, self.data, release):
                self.assertFalse(dest.exists() or update.staging(dest).exists())
            update.install(*args, plan=selection_file)
            installed_boot, _ = update.paths(self.flash, self.data, release)
            self.assertEqual((installed_boot/route_name).read_bytes(), expected_route)
            update.revert(*args)
            self.assertEqual(update.current(self.flash, self.data), self.base)
            update.install(*args, plan=selection_file)
            update.install(*args, accept=True)
            self.assertEqual(update.current(self.flash, self.data)["options"], plan["options"])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--language-inputs"]:
        import argparse
        from selection_fixture import check_pinned_languages
        parser = argparse.ArgumentParser(description="Offline pinned UI replay")
        parser.add_argument("--language-inputs", type=Path, required=True)
        parser.add_argument("--aarch64", type=Path, metavar="SYSROOT")
        args = parser.parse_args()
        check_pinned_languages(args.language_inputs, sysroot=args.aarch64)
    else:
        unittest.main()
