#!/usr/bin/env python3
"""Tests for the read-only source graph command (no Docker, device or publishing)."""
import argparse
import hashlib
from itertools import combinations
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
RECIPE = ROOT/"tools/system"
sys.path.insert(0, str(RECIPE))
import release_inputs as r
import packs

PID = "core-gambatte"
STEM = "usr/lib/libretro/gambatte_libretro"
RELEASE = "v6.23-input-review"


def choice(*options, profile="packs", language="all"):
    return dict(schema=r.selection.SCHEMA, profile=profile, options=sorted(options), languages=language)


class Graph(unittest.TestCase):
    def test_all_single_pair_and_boundary_choices(self):
        public = json.loads((ROOT/"site/catalog.json").read_bytes())
        eligible = public["source"]["options"]
        self.assertEqual(len(eligible), 25)
        self.assertEqual(len(public["options"]), 63)
        catalog_paths = {row["id"]:(row["folder"]+":"+row["core"], row["packs"][0])
                         for row in public["options"] if row["id"] in eligible and row.get("core")}
        catalog_paths.update(music=("LISTEN:mpv","mpv"), movies=("WATCH:mpv","mpv"))
        # Check locked identities, not yesterday's total. The common locks
        # may legitimately gain or lose sources without changing selection.
        def locked_rows(name):
            return [line.split() for line in (RECIPE/name).read_text().splitlines()
                    if line.strip() and not line.lstrip().startswith("#")]
        common_locks = {name for _, name, _ in locked_rows("sources")} | {
            "boot/" + name for _, name, _ in locked_rows("boot.sources")}
        core_locks = {}
        for _, name, _, checkout, _, _ in locked_rows("cores.lock"):
            suffix = "" if checkout == "." else "-" + checkout.rsplit("/", 1)[-1]
            key = "core-" + name.replace("_", "-")
            core_locks.setdefault(key, set()).add(f"core/{name}{suffix}.tgz")
        stocked = common_locks.union(*core_locks.values())
        cases = [(), tuple(eligible), *((x,) for x in eligible), *combinations(eligible,2)]
        self.assertEqual(len(cases),327)
        for options in cases:
            with self.subTest(options=options):
                facts = r.compile_plan(choice(*options))
                expected = {key:catalog_paths[key] for key in options}
                self.assertEqual({v["choice"]:(v["selector"],v["provider"]) for v in facts["routes"]},expected)
                owners = {p for _,p in expected.values()}
                self.assertEqual({v["id"] for v in facts["providers"]}, owners)
                self.assertEqual(set(facts["build_scope"]["existing_top_level_names"]), stocked)
                original = {x["file"] for x in facts["top_level_archives"]}
                expected_archives = common_locks.union(
                    *(core_locks[owner] for owner in owners if owner != "mpv"))
                self.assertEqual(original, expected_archives)
                defer = set(facts["build_scope"]["deferred_top_level_names"])
                self.assertTrue(original.isdisjoint(defer))
                self.assertEqual(original|defer,set(facts["build_scope"]["existing_top_level_names"]))
                self.assertFalse(facts["distribution"]["can_publish"])
                self.assertEqual(re.fullmatch("[0-9a-f]{64}", facts["graph_inputs_sha256"])[0],facts["graph_inputs_sha256"])
        full = r.compile_plan(choice(*eligible))
        self.assertEqual(len(full["build_scope"]["requested_cores"]),16)
        self.assertEqual(len(full["providers"]),17)
        common = {r["file"] for r in full["top_level_archives"] if r["lock"] == "boot.sources"}
        self.assertTrue({"boot/musl-1.2.6.tar.gz", "boot/fortify-headers-3.0.2.tar.gz"} <= common)

    def test_early_core_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp)/"plan.json"
            cache = Path(tmp)/"absent"
            env = dict(os.environ, BIRD_SOURCE_DIR=str(cache))
            for options, owners in (([], ""), (["movies", "music"], ""),
                                    (["sys-gb", "sys-gbc"], "gambatte")):
                plan.write_text(json.dumps(choice(*options)))
                cmd = [RECIPE/"build.sh", "release-inputs", plan, "--core-owners"]
                self.assertEqual(subprocess.check_output(cmd, text=True).strip(), owners)
                if not owners:
                    for action in ("fetch-selected-cores", "selected-cores"):
                        subprocess.run([RECIPE/"build.sh", action, plan], env=env, check=True)
                        self.assertFalse(cache.exists())
            plan.write_text(json.dumps(choice(profile="native")))
            for action in ("fetch-selected-cores", "selected-cores"):
                self.assertNotEqual(subprocess.run([RECIPE/"build.sh", action, plan], env=env,
                                                   capture_output=True).returncode, 0)
                self.assertFalse(cache.exists())

    def test_selected_core_outer_source_boundary(self):
        # Real adapter and checksums; disposable archives and a Docker boundary spy.
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            recipe = base/"tools/system"
            recipe.mkdir(parents=True)
            for name in ("build.sh", "release_inputs.py", "compose.sh"):
                (recipe/name).symlink_to(RECIPE/name)
            cache = base/"inputs"
            seed = base/"seed"
            (seed/"core").mkdir(parents=True)
            required = {"buildroot.tar.xz"} | r.CORE_INPUTS
            def digest(name):
                (seed/name).write_bytes(name.encode())
                return hashlib.sha256(name.encode()).hexdigest()
            (recipe/"sources").write_text("".join(
                f"{digest(n)} {n} https://unused.invalid/{n}\n" for n in sorted(required | {"mpv.tgz"})))
            (recipe/"cores.lock").write_text("".join(
                f"{digest('core/'+n+'.tgz')} {n} {n}-lr . local/core pin\n"
                for n in ("gambatte", "nestopia")))
            for name, body in {"curl": 'dest=${!#}; cp "$SEED/${dest%.part}" "$dest"',
                               "docker": 'printf "%s\\n" "$@" > "$SPY"'}.items():
                (base/name).write_text("#!/bin/bash\nset -eu\n"+body+"\n")
                (base/name).chmod(0o755)
            plan = base/"plan"
            plan.write_text(json.dumps(choice("sys-gb", "sys-gbc")))
            spy = base/"docker-call"
            env = dict(os.environ, PATH=str(base)+":"+os.environ["PATH"], SEED=str(seed),
                       SPY=str(spy), BIRD_SOURCE_DIR=str(cache))
            def run(*args):
                return subprocess.run([recipe/"build.sh", *args], env=env, capture_output=True)
            self.assertEqual(run("fetch-selected-cores", plan).returncode, 0)
            self.assertEqual({str(p.relative_to(cache)) for p in cache.rglob("*") if p.is_file()},
                             required | {"core/gambatte.tgz"})
            self.assertFalse(spy.exists())
            self.assertEqual(run("selected-cores", plan).returncode, 0)
            argv = spy.read_text().splitlines()
            self.assertEqual(argv[-3:], ["compose", "cores", "gambatte"])
            self.assertEqual(argv[argv.index("--network")+1], "none")
            spy.unlink()
            self.assertNotEqual(run("cores", "gambatte").returncode, 0)  # legacy checks all
            for name in sorted(required | {"core/gambatte.tgz"}):
                (cache/name).write_text("changed")
                self.assertNotEqual(run("fetch-selected-cores", plan).returncode, 0)
                if name in required:
                    self.assertNotEqual(run("selected-cores", plan).returncode, 0)
                shutil.copyfile(seed/name, cache/name)
            self.assertFalse(spy.exists())

    def test_stage_only_selected_compiled_core(self):
        from selection_fixture import require_readback, shared_object
        require_readback()
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base/"cores"
            so = root/PID/(STEM+".so")
            so.parent.mkdir(parents=True)
            shared_object(so)
            so.with_suffix(".info").write_text('corename = "synthetic metadata"\n')
            (root/"core-unused").write_text("not a provider; must not be examined")
            plan = base/"plan"
            dest = base/"stage"
            cmd = [RECIPE/"build.sh", "stage-selected-cores", plan, root, dest, RELEASE]
            plan.write_text(json.dumps(choice("movies", "sys-gb")))
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertFalse(dest.exists())
            plan.write_text(json.dumps(choice("sys-gb", "sys-gbc")))
            subprocess.run(cmd, check=True)
            self.assertEqual([p.name for p in (dest/"selection/packs").iterdir()], [PID+".birdpack"])
            self.assertEqual(so.read_bytes()[:4], b"\x7fELF")
            self.assertFalse(so.is_symlink())

    def test_native_stage_table_projection(self):
        eligible = json.loads((ROOT/"site/catalog.json").read_bytes())["source"]["options"]
        facts = r.compile_plan(choice(*eligible))
        options = r.selection.split_options(facts["plan"])
        hashes = {p["id"]: "a"*64 for p in facts["providers"]}
        leaves = {p["id"]: {v["path"]: ("b" if v["path"].endswith(".so") else "c")*64
                           for v in p["outputs"]} for p in facts["providers"]}
        table = r.components.render_native(RELEASE, options, hashes, leaves)
        routes = sorted(f'{v["selector"].replace(":", chr(9))}\t{v["provider"]}'
                        for v in facts["routes"] if v["provider"] != "mpv")
        self.assertEqual(table.splitlines()[1:],
                         ["\t".join((row, "a"*64, "b"*64, "c"*64)) for row in routes])
        self.assertTrue(table.endswith("\n"))
        self.assertEqual(r.components.render_native(RELEASE, ["music"], {"mpv": "a"*64}, {}),
                         f"bird-core-routes\t1\t{RELEASE}\n")
        self.assertNotIn("LISTEN", table)
        self.assertNotIn("WATCH", table)
        with self.assertRaisesRegex(ValueError, "release ID"):
            r.components.render_native("v6.23-" + "x"*60, [], {}, {})

    def test_projected_game_routes_match_the_runner(self):
        script = (ROOT/"kernel/rocknix/stock-root/run-content.sh").read_text()
        body, = re.findall(r"^rocknix_tuple\(\) \{\n.*?^\}", script, re.M | re.S)
        options = json.loads((ROOT/"site/catalog.json").read_bytes())["source"]["options"]
        facts = r.compile_plan(choice(*options))
        games = [row for row in facts["routes"] if row["provider"] != "mpv"]
        self.assertEqual(len(games), 23)
        for route in games:
            folder, core = route["selector"].split(":")
            result = subprocess.check_output(
                ["bash", "-c", body + '\nHOST_PATH="/storage/roms/$1/sample"; rocknix_tuple',
                 "tuple", folder], text=True)
            self.assertEqual(result.split()[1:], ["retroarch", core])
        # The runner currently requires six files regardless of which MSX
        # boot model is chosen. Do not conflate that with upstream options.
        setup, = re.findall(r"^prepare_fmsx_bios\(\) \{\n.*?^\}", script, re.M | re.S)
        names, = re.findall(r"for BIOS in (.*?); do", setup)
        info = facts["external_inputs"]["additional_bios_evidence"]["sys-msx"]
        preflight = info["birdOS_runner_preflight"]
        self.assertEqual(preflight["required"], [name+".ROM" for name in names.split()])
        self.assertIn("KANJI.ROM", preflight["required"])
        self.assertIn("prepare_fmsx_bios || return 1", script)
        self.assertIn("/storage/roms/bios/Machines/Shared Roms", setup)
        self.assertIn("ports.sha256", str(facts["separate_checks"]))

    def test_share_bytes_never_share_routes_or_bios(self):
        g = r.compile_plan(choice("sys-atomiswave","sys-naomi","sys-dreamcast","sys-msx"))
        self.assertEqual(len(g["providers"]),2)
        reqs = {row["choice"]:row["catalog_declared_bios"] for row in g["routes"]}
        self.assertEqual(reqs["sys-naomi"],["dc/naomi.zip"])
        self.assertEqual(reqs["sys-atomiswave"],["dc/awbios.zip"])
        self.assertEqual(reqs["sys-dreamcast"],["dc/dc_boot.bin","dc/dc_flash.bin"])
        self.assertEqual(reqs["sys-msx"],[])
        self.assertEqual(g["external_inputs"]["additional_bios_evidence"]["sys-msx"]["boot_rom_sets_by_model"]["MSX1"],
                         ["MSX.ROM"])
        self.assertEqual(r.compile_plan(choice("sys-gb"))["external_inputs"]["additional_bios_evidence"],{})
        self.assertNotIn(".rom", "".join(x["file"] for x in g["top_level_archives"]).lower())
        selected = r.compile_plan(choice("sys-pico"))
        source = {x["file"]:x for x in selected["top_level_archives"] if x["lock"]=="cores.lock"}
        self.assertEqual(set(source),{"core/fake08.tgz","core/fake08-z8lua.tgz"})
        self.assertEqual(source["core/fake08-z8lua.tgz"]["checkout"],"libs/z8lua")

    def test_fixed_build_keeps_every_core_and_full_output_abi(self):
        g = [r.compile_plan(choice(profile=p,language="be,en,es,he,tl,vi")) for p in
             ("native","full","multilib")]
        for result in g:
            self.assertEqual(len(result["build_scope"]["requested_cores"]),35)
            self.assertEqual(len(result["providers"]),36)
            self.assertEqual(result["routes"],[])
            self.assertFalse(result["build_scope"]["deferred_top_level_names"])
            lr = result["languages"]
            self.assertEqual(lr["reader"]["fallback"],"C")
            self.assertEqual(lr["ppsspp"]["fallback"],"en_US")
            self.assertEqual(lr["reader"]["saved_aliases"],{"vi_VN":"vi"})
            self.assertTrue({"be","vi","vi_VN"} <= set(lr["reader"]["catalog_ids"]))
            self.assertNotIn("be",lr["reader"]["menu_ids"])
            self.assertTrue({"es_ES","es_LA","he_IL","he_IL_invert","tg_PH"} <= set(lr["ppsspp"]["ini_ids"]))
        self.assertNotIn("drastic",{o["id"] for o in g[0]["optional_outputs"]})
        self.assertIn("drastic",{o["id"] for o in g[1]["optional_outputs"]})
        a32={x["id"] for x in g[2]["optional_outputs"] if x.get("abi")==r.ABI32}
        self.assertEqual(a32,{"box86","retroarch32","gpsp","desmume","pcsx_rearmed32"})
        a32_entries = {x["id"]: x["entry"] for x in g[2]["optional_outputs"] if x.get("abi") == r.ABI32}
        self.assertEqual(a32_entries["box86"], "usr/bin/box86")
        self.assertEqual(a32_entries["pcsx_rearmed32"], "usr/lib/libretro/pcsx_rearmed32_libretro.so")
        all_lang = r.compile_plan(choice(profile="native"))
        self.assertTrue(r.languages.LEGACY_READER <= set(all_lang["languages"]["reader"]["catalog_ids"]))

    def test_fixed_profiles_report_binary_inputs_even_in_source_archives(self):
        def inputs(profile):
            return {row["file"]: row["kind"] for row in
                    r.compile_plan(choice(profile=profile))["top_level_archives"]}

        opaque = {"providers/" + name for name in (
            "drastic.tar.gz", "koreader.zip", "compat.tar.gz", "PortMaster.zip", "box64.tgz"
        )}
        for profile in ("native", "full", "multilib"):
            with self.subTest(profile=profile):
                files = inputs(profile)
                self.assertEqual(files["boot/regdb.tar.xz"], "signed-data")
                self.assertEqual(files["boot/rtl8821cs_fw.bin"], "vendor-firmware")
                expected = set() if profile == "native" else opaque
                if profile == "multilib":
                    expected = expected | {"box86.tgz", "providers/box86.tgz"}
                elif profile == "full":
                    expected = expected | {"providers/box86.tgz"}
                self.assertEqual({name for name, kind in files.items() if kind == "mixed-or-prebuilt"},
                                 expected)

    def test_policy_refuses_custom_local_guesses(self):
        base = choice("sys-gb")
        cases = [dict(base, options=["sys-gb","sys-ms"]), dict(base, options=["sys-ngp"]),
                 dict(base, options=["music","music"]), dict(base, languages="en"),
                 dict(base, options=["sys-gbc","sys-gb"]), dict(base, profile="native"),
                 dict(base, provider_override="/storage/cores/custom.so"), dict(base,schema=2),
                 dict(choice(profile="native"),languages="be"), dict(base,options=["wifi"])]
        for plan in cases:
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                r.compile_plan(plan)

    def test_source_cache_no_substitution(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/"core").mkdir()
            name = "core/source.tgz"
            expected = r.hashlib.sha256(b"match").hexdigest()
            graph = {"top_level_archives":[dict(file=name,sha256=expected)]}
            file = root/name
            self.assertEqual(r.cache_matches(graph,[root]),{name:"missing"})
            file.write_bytes(b"stale")
            self.assertEqual(r.cache_matches(graph,[root]),{name:"mismatch"})
            file.write_bytes(b"match")
            self.assertEqual(r.cache_matches(graph,[root]),{name:"verified"})
            file.unlink()
            file.symlink_to("/dev/null")
            with self.assertRaisesRegex(ValueError,"symlink"):
                r.cache_matches(graph,[root])

    def test_source_cache_conflict_is_not_hidden_by_a_good_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            empty, good, stale = (root/name for name in ("empty", "good", "stale"))
            for cache in (empty, good, stale):
                (cache/"core").mkdir(parents=True)
            name = "core/source.tgz"
            valid = b"locked bytes"
            old = b"older bytes"
            (good/name).write_bytes(valid)
            (stale/name).write_bytes(old)
            expected = r.hashlib.sha256(valid).hexdigest()
            graph = {"top_level_archives": [dict(file=name, sha256=expected)]}

            self.assertEqual(r.cache_matches(graph, [empty, good]), {name: "verified"})
            for roots in ([empty, good, stale], [stale, good, empty]):
                with self.subTest(roots=[cache.name for cache in roots]):
                    self.assertEqual(r.cache_matches(graph, roots), {name: "mismatch"})
            self.assertFalse((empty/name).exists())
            self.assertEqual((good/name).read_bytes(), valid)
            self.assertEqual((stale/name).read_bytes(), old)

    def test_stage_routes_add_omit_restore_and_ownership(self):
        from selection_fixture import require_readback, shared_object
        require_readback()
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            put = lambda p,body: (p.parent.mkdir(parents=True,exist_ok=True), p.write_bytes(body))
            prefs = {work/"bird-config.json":b'{"schema":1,"preferences":{"style":"owner-only"}}',
                     work/"DATA/.config/retroarch/config.cfg":b"owner config",
                     work/"DATA/cores/gambatte_libretro.so":b"private override, never read",
                     work/"DATA/ROMS/GB/Owner.sav":b"owner progress",
                     work/"DATA/.config/koreader/settings.reader.lua":b"lang_locale='vi_VN'"}
            for f,raw in prefs.items():
                put(f,raw)
            before = {p:(r.digest(p),p.stat().st_mtime_ns) for p in prefs}
            src = work/"source"
            src.mkdir()
            writer = runpy.run_path(str(ROOT/"configurator/build-packs.py"))["build_pack"]
            image = work/"root"
            (image/STEM).parent.mkdir(parents=True)
            shared_object(image/(STEM+".so"))
            put(image/(STEM+".info"), b'corename = "synthetic metadata"\n')
            leaves = [STEM+".info", STEM+".so"]
            rec = writer(PID,leaves,image,{},RELEASE,src,"mksquashfs")
            (src/"packs-manifest.json").write_bytes(r.stable(dict(schema=1,release=RELEASE,packs={PID:rec})))

            def invoke(index, selected):
                dest = work/f"stage-{index}"
                plans = work/f"plan-{index}.json"
                plan = choice(*selected)
                plans.write_bytes(r.stable(plan))
                packs.select(src,dest,RELEASE,plan["options"])
                process = subprocess.run(["bash", RECIPE/"build.sh", "release-inputs", plans,"--stage",
                                          dest,"--release",RELEASE],
                                         check=False, capture_output=True, text=True,
                                         env={**os.environ,"BIRD_SOURCE_DIR":"/absent"})
                self.assertEqual(process.returncode,0,process.stderr)
                measured = json.loads(process.stdout)
                table = measured["stage_readback"]
                native = dest/"core-routes.tsv"
                self.assertEqual(table["native_route_sha256"], r.digest(native))
                rows = [row.split("\t") for row in native.read_text().splitlines()]
                self.assertEqual(rows[0], ["bird-core-routes", "1", RELEASE])
                self.assertEqual([row[0] for row in rows[1:]],
                                 [f.upper().removeprefix("SYS-") for f in selected])
                for row in rows[1:]:
                    self.assertEqual(row[1:], ["gambatte", PID, rec["sha256"],
                                               r.digest(image/(STEM+".so")),
                                               r.digest(image/(STEM+".info"))])
                self.assertEqual(table["route_script_sha256"],r.digest(dest/"route.sh"))
                self.assertEqual(table["route_table"],
                                 [line for line in (dest/"route.sh").read_text().splitlines()
                                  if ") bird_mount_provider " in line])
                self.assertEqual(list(table["pack_sha256"]),[PID] if selected else [])
                self.assertEqual(measured["plan"],plan)
                return table

            all_, gbc, none, restore = [invoke(i,x) for i,x in enumerate(
                [("sys-gb","sys-gbc"),("sys-gbc",),(),("sys-gb","sys-gbc")])]
            self.assertEqual(all_,restore)
            self.assertEqual(all_["pack_sha256"],gbc["pack_sha256"])
            self.assertEqual(gbc["route_table"],[all_["route_table"][1]])
            self.assertEqual(none["route_table"],[])
            self.assertEqual({p:(r.digest(p),p.stat().st_mtime_ns) for p in prefs},before)
            refuse = subprocess.run(["bash", RECIPE/"build.sh", "release-inputs",work/"bird-config.json"],
                                    capture_output=True, text=True)
            self.assertNotEqual(refuse.returncode,0)
            self.assertEqual({p:p.read_bytes() for p in prefs},prefs)
            g = r.compile_plan(choice("sys-gb"))
            with self.assertRaisesRegex(ValueError,"differs"):
                r.checked_stage(g,work/"stage-3",RELEASE)
            out = work/"stage-3"
            extra = out/"selection/packs/unknown.birdpack"
            extra.touch()
            with self.assertRaisesRegex(ValueError,"extra"):
                r.checked_stage(r.compile_plan(choice("sys-gb","sys-gbc")),out,RELEASE)
            extra.unlink()
            request = r.compile_plan(choice("sys-gb", "sys-gbc"))
            native = out/"core-routes.tsv"
            valid = native.read_bytes()
            native.write_bytes(valid.replace(b"GB\tgambatte", b"NES\tgambatte", 1))
            with self.assertRaisesRegex(ValueError, "core-routes.tsv"):
                r.checked_stage(request, out, RELEASE)
            native.write_bytes(valid)
            route = out/"route.sh"
            route.write_bytes(route.read_bytes() + b"# stale runtime\n")
            with self.assertRaisesRegex(ValueError, "route.sh"):
                r.checked_stage(request, out, RELEASE)
            route.unlink()
            with self.assertRaisesRegex(ValueError, "route.sh"):
                r.checked_stage(request, out, RELEASE)
            wrong_dir = work/"foreign"
            wrong_dir.mkdir()
            shared_object(image/(STEM+".so"), "arm-linux-gnueabihf")
            replacement = writer(PID,leaves,image,{},RELEASE,wrong_dir,"mksquashfs")
            (wrong_dir/"packs-manifest.json").write_bytes(r.stable(
                dict(schema=1,release=RELEASE,packs={PID:replacement})))
            packs.select(wrong_dir,work/"bad",RELEASE,["sys-gb"])
            with self.assertRaisesRegex(ValueError,"AArch64"):
                r.checked_stage(g,work/"bad",RELEASE)


def real(root):
    # Recompose from the trusted original private source-built pack manifests.
    # Do not silently use a stale route.sh from an earlier runtime revision.
    base = Path(root).resolve(strict=True)
    corpus = {
        "v6.23-playbase": choice("sys-gb","sys-gbc"),
        "v6.23-playnext": choice("sys-gbc"),
        "v6.23-playnone": choice(),
        "v6.23-playboth": choice("sys-gb","sys-gbc"),
    }
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        for release, plan in corpus.items():
            stage = tmp/release
            packs.select(base/release/"packs", stage, release, plan["options"])
            facts = r.compile_plan(plan)
            req = tmp/"request.json"
            req.write_bytes(r.stable(plan))
            got = json.loads(subprocess.check_output(["bash",RECIPE/"build.sh","release-inputs",req,
                                       "--stage",stage,"--release",release],text=True))
            artifact = got["stage_readback"]
            assert artifact["route_script_sha256"] == r.digest(stage/"route.sh")
            assert len(artifact["route_table"]) == len(facts["routes"])
            print(release,len(artifact["route_table"]),artifact["pack_sha256"],artifact["route_script_sha256"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, add_help=False)
    p.add_argument("--actual-stages",type=Path)
    args, test = p.parse_known_args()
    result = unittest.main(argv=[sys.argv[0],*test],exit=False).result
    if not result.wasSuccessful():
        raise SystemExit(1)
    if args.actual_stages:
        real(args.actual_stages)
