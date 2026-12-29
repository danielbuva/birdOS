#!/usr/bin/env python3
"""Host tests for the birdOS release configurator catalog, the published site and the pack builder."""

import re
import html
import hashlib
import importlib.util
import json
import pathlib
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
spec = importlib.util.spec_from_file_location("build_catalog", HERE / "build-catalog.py")
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)


class Catalog(unittest.TestCase):
    def setUp(self):
        self.model = bc.build_model()
        self.by_id = {o["id"]: o for o in self.model["options"]}

    def test_no_preset_adds_an_option_that_is_added_by_hand(self):
        by_hand = {o["id"] for o in self.model["options"] if o.get("by_hand")}
        self.assertIn("nds-dsperate", by_hand)
        for preset in self.model["presets"]:
            self.assertFalse(by_hand & set(preset["options"]), preset["id"])

    def test_generated_catalog_is_current(self):
        r = subprocess.run([sys.executable, str(HERE / "build-catalog.py"), "--check"])
        self.assertEqual(r.returncode, 0)

    def test_source_choices_match_provider_routes_and_resources(self):
        source = bc.source_choices(self.model)
        provider = runpy.run_path(str(ROOT / "kernel/rocknix/provision/components.py"))
        supported = []
        for oid in self.by_id:
            try:
                options, packs = provider["resolve"]([oid])
                provider["routes"](options, {p: "a" * 64 for p in packs})
            except ValueError:
                continue
            supported.append(oid)
        self.assertEqual(source["options"], sorted(supported))
        self.assertTrue({"music", "movies", "sys-gb"} <= set(supported))
        languages = runpy.run_path(str(ROOT / "tools/system/languages.py"))
        self.assertEqual(source["languages"].keys(), languages["CATALOGS"].keys())
        for tag, entry in source["languages"].items():
            reader, psp = languages["CATALOGS"][tag]
            self.assertEqual(entry["reader"], "saved" if reader in languages["HIDDEN_READER"]
                             else "menu" if reader else "")
            self.assertEqual(entry["psp"], bool(psp))

    @unittest.skipUnless(shutil.which("node"), "Node.js needed for the plan parser tests")
    def test_page_and_source_builder_share_selection_vectors(self):
        script = (ROOT / "site/plans.js").read_text()
        scenario = r"""
const assert = require('node:assert/strict');
const catalog = require('./site/catalog.json');
const vectors = require('./configurator/selection-vectors.json');
const parse = raw => birdPlans.source(birdPlans.parse(raw), catalog);
for (const {name, valid, plan} of vectors) {
  const input = JSON.stringify(plan);
  if (valid) assert.deepEqual(parse(input), plan, name);
  else assert.throws(() => parse(input), name);
}
const shared = vectors.find(v => v.name === "shared").plan;
const dup = JSON.stringify(shared).replace('{','{"profile":"native",');
assert.throws(() => parse(dup), /Duplicate/);
assert.throws(() => parse(dup.replace('"profile"', '"profi\\u006ce"')), /Duplicate/);
for (const tag of Object.keys(catalog.source.languages)) {
  const langs = Array.from(new Set([tag, 'en'])).sort().join(',');
  const plan = {schema:shared.schema, profile:'native', options:[], languages:langs};
  assert.deepEqual(parse(JSON.stringify(plan)), plan);
}
const card = {schema:1, release:null, preset:'minimal', options:['wifi','portmaster'],
  packs:['portmaster-runtime','python','wifi']};
assert.deepEqual(birdPlans.card(card,catalog), card);
for (const diff of [
  {options:['portmaster']}, {options:['wifi','wifi']}, {options:['constructor']},
  {options:['homebrew']}, {packs:['wifi']}, {packs:[...card.packs,'other']},
  {dtb:'hdmi-on'}, {schema:2}, {release:'v1/2'}, {menu:'../menu'},
  {preset:'unknown'}, {backgroundColor:'#111111'}, {other:1}
]) assert.throws(() => birdPlans.card({...card,...diff},catalog));
"""
        subprocess.run(["node", "-"], cwd=ROOT, input=script + scenario, text=True, check=True)

    def test_portmaster_pack_cannot_fall_back_to_system_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "out"
            result = subprocess.run([sys.executable, str(HERE / "build-packs.py"),
                                     "--out", str(out), "--system-root", tmp,
                                     "--release", "fixture", "--only", "portmaster-runtime"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("requires --portmaster-archive", result.stderr)
            self.assertFalse((out / "packs-manifest.json").exists())

    def test_every_dispatched_folder_has_an_option(self):
        folders = {o.get("folder") for o in self.model["options"]}
        self.assertEqual(set(bc.dispatcher_tuples()) - folders, set())

    def test_dispatcher_launcher_and_indexer_agree_on_folders(self):
        # A folder the dispatcher runs but the launcher or the on-device
        # indexer doesn't know would never show up in the menu.
        dispatched = set(bc.dispatcher_tuples())
        self.assertEqual(set(bc.display_names()), dispatched)
        index = ROOT / "bird-library-index.py"
        text = index.read_text()
        block = text[text.index("ROM_ALIASES"):text.index("MEDIA_ALIASES")]
        import re
        self.assertEqual(set(re.findall(r'^    "([^"]+)":', block, re.M)), dispatched)

    def test_untested_and_noted_systems_are_dispatched(self):
        dispatched = set(bc.dispatcher_tuples())
        self.assertLessEqual(bc.UNTESTED | set(bc.NOTES) | set(bc.BIOS) | bc.COMPUTERS, dispatched)
        for folder in bc.UNTESTED:
            self.assertEqual(self.by_id["sys-" + folder.lower()]["status"], "untested")

    def test_portmaster_needs_wifi(self):
        self.assertIn("wifi", self.by_id["portmaster"]["requires"])

    def test_presets_are_closed_under_requires_and_nested(self):
        sets = {}
        for p in self.model["presets"]:
            s = set(p["options"])
            for oid in s:
                self.assertTrue(set(self.by_id[oid]["requires"]) <= s, (p["id"], oid))
                self.assertIn(self.by_id[oid]["status"], bc.SELECTABLE)
            sets[p["id"]] = s
        order = ["ultra-minimal", "minimal", "standard", "full"]
        for a, b in zip(order, order[1:]):
            self.assertTrue(sets[a] < sets[b], (a, b))

    def test_hdmi_is_a_dtb_choice_left_out_of_small_presets(self):
        self.assertEqual(self.by_id["hdmi"]["dtb"], "hdmi-on")
        # Delivered as a tiny DTB pack so it can be added to a card later.
        self.assertEqual(self.by_id["hdmi"]["packs"], ["dtb-hdmi-on"])
        presets = {p["id"]: p["options"] for p in self.model["presets"]}
        for small in ("ultra-minimal", "minimal", "standard"):
            self.assertNotIn("hdmi", presets[small])
        self.assertIn("hdmi", presets["full"])

    def test_menu_rows_are_ones_the_launcher_can_hide(self):
        catalog = json.loads((ROOT / "site/catalog.json").read_text())
        menu, header = catalog["menu"], (ROOT / "launcher/menu.generated.h").read_text()
        ids = [r["id"] for r in menu["rows"]]
        self.assertEqual(len(ids), len(set(ids)))
        for row in ids:
            self.assertIn(f'"{row}"', header)
            # The rules of the rescue tool and the updater for a line of choices.txt.
            self.assertRegex(row, r"^[a-z0-9-]{1,40}$")
        self.assertEqual(len(menu["tiles"]), 9)
        self.assertEqual(len(menu["roots"]), 11)
        self.assertLess(set(menu["fixed"]), set(menu["tiles"]))
        # Nothing here may take away updating or switching off.
        for kept in ("menu-manage-system-updates", "menu-quit-shutdown"):
            self.assertIn(f'"{kept}"', header)
            self.assertFalse([r for r in ids if kept == r or kept.startswith(r + "-")])
        # Nor speak of what the page doesn't offer yet.
        if "wifi" in catalog["offer"]["hidden"]:
            self.assertNotIn("menu-manage-network-wifi", ids)

    def test_card_parts_are_checked_before_the_site_serves_them(self):
        check = runpy.run_path(str(ROOT / "configurator/check-card.py"))["check"]
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp)
            choices = json.loads((ROOT / "site/catalog.json").read_text())["offer"]["choices"]
            body = b"part"
            (folder / "000.gz").write_bytes(body)
            plan = dict(schema=1, name="v1", tiles=[0, 128], packs={c["part"]: {} for c in choices},
                        parts=[dict(file="000.gz", bytes=4, sha256=hashlib.sha256(body).hexdigest())])
            (folder / "card.json").write_text(json.dumps(plan))
            digest = hashlib.sha256((folder / "card.json").read_bytes()).hexdigest()
            offer = dict(choices=choices, cleared=["original"], download=dict(release="v1", sha256=digest))
            self.assertEqual(check(folder, offer), plan)
            for bad in (dict(release="v2", sha256=digest), dict(release="v1", sha256="0" * 64)):
                with self.assertRaises(SystemExit):
                    check(folder, dict(offer, download=bad))
            with self.assertRaises(SystemExit):
                check(folder, dict(offer, choices=choices[1:]))
            (folder / "extra.gz").write_bytes(b"")
            with self.assertRaises(SystemExit):
                check(folder, offer)
            (folder / "extra.gz").unlink()
            (folder / "000.gz").write_bytes(b"trap")
            with self.assertRaises(SystemExit):
                check(folder, offer)

    def test_a_release_offers_only_cleared_themes(self):
        tool = runpy.run_path(str(ROOT / "configurator/build-catalog.py"))
        options = json.loads((ROOT / "configurator/options.json").read_text())
        release = dict(release="v0.1.0-alpha.1-i0000000", sha256="0" * 64)
        with tempfile.TemporaryDirectory() as tmp:
            changed = pathlib.Path(tmp) / "options.json"
            tool["offer"].__globals__["OPTIONS"] = changed

            def offered(download, cleared):
                options["offer"].update(download=download, cleared=cleared)
                changed.write_text(json.dumps(options))
                return tool["offer"](self.model)["looks"]

            self.assertEqual(set(offered(None, [])), set(options["offer"]["looks"]))
            # The page names the build it gives out, and no version before it gives one out.
            self.assertIsNone(tool["offer"](self.model)["version"])
            options["offer"].update(download=dict(release="v0.0.9-dev.1-i0000000", sha256="0" * 64), cleared=["original"])
            changed.write_text(json.dumps(options))
            self.assertEqual(tool["offer"](self.model)["version"], "0.0.9-dev.1")
            with self.assertRaises(SystemExit):
                offered(dict(release="newest", sha256="0" * 64), ["original"])
            self.assertEqual(list(offered(release, ["original", "weaver"])), ["weaver"])
            self.assertEqual(offered(release, ["original"]), {})
            for cleared in ([], ["weaver"], ["original", "no-such-theme"]):
                with self.assertRaises(SystemExit):
                    offered(release, cleared)

        # Nor may the card a release is made of carry one.
        check = runpy.run_path(str(ROOT / "configurator/check-card.py"))["check"]
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp)
            plan = dict(schema=1, name="v1", tiles=[0, 128], packs={}, parts=[], apps={"weaver": {"menu": "weaver"}})
            (folder / "card.json").write_text(json.dumps(plan))
            download = dict(release="v1", sha256=hashlib.sha256((folder / "card.json").read_bytes()).hexdigest())
            with self.assertRaisesRegex(SystemExit, "not cleared: weaver"):
                check(folder, dict(choices=[], cleared=["original"], download=download))
            self.assertEqual(check(folder, dict(choices=[], cleared=["original", "weaver"], download=download)), plan)

    def test_a_card_may_greet_with_a_program_that_is_no_theme(self):
        check = runpy.run_path(str(ROOT / "configurator/check-card.py"))["check"]
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp)

            def checked(looks, **more):
                first = dict(looks={look: {} for look in looks}, files={})
                plan = dict(schema=1, name="v1", tiles=[0, 128], packs={}, parts=[], first=first,
                            apps={"weaver": {"menu": "weaver"}}, **more)
                (folder / "card.json").write_text(json.dumps(plan))
                download = dict(release="v1", sha256=hashlib.sha256((folder / "card.json").read_bytes()).hexdigest())
                return check(folder, dict(choices=[], cleared=["original", "weaver"], download=download)) == plan

            greets = dict(unused={"app:welcome": {}})
            self.assertTrue(checked(["", "weaver"]))
            self.assertTrue(checked(["", "weaver", "welcome"], **greets))
            for looks, more in ((["", "weaver", "welcome"], {}), (["", "welcome"], greets),
                                (["", "weaver", "welcome", "jay"], greets)):
                with self.assertRaisesRegex(SystemExit, "other themes"):
                    checked(looks, **more)

    def test_radio_packs_carry_firmware_and_modules(self):
        wifi = self.model["packs"]["wifi"]
        self.assertTrue(any("firmware/rtw88" in p for p in wifi))
        self.assertTrue(any("realtek/rtw88" in p for p in wifi))
        bt = self.model["packs"]["bluetooth"]
        self.assertTrue(any("firmware/rtl_bt" in p for p in bt))
        self.assertTrue(any("kernel/net/bluetooth" in p for p in bt))

    def test_usb_host_pack_owns_its_modules(self):
        usb = self.model["packs"]["usb-host"]
        for module in ("usb/host/ehci-hcd.ko", "usb/storage/usb-storage.ko", "hid/usbhid/usbhid.ko",
                       "sound/usb/snd-usb-audio.ko"):
            self.assertTrue(any(p.endswith(module) for p in usb), module)
        presets = {p["id"]: p["options"] for p in self.model["presets"]}
        self.assertIn("usb-host", presets["full"])
        self.assertNotIn("usb-host", presets["standard"])

    def test_every_pack_is_sized(self):
        sizes = bc.load_sizes()
        for pid in self.model["packs"]:
            self.assertIn(pid, sizes)

    def test_prefix_matching(self):
        self.assertTrue(bc.matches("usr/lib/iwd/x", "usr/lib/iwd"))
        self.assertFalse(bc.matches("usr/lib/iwdx", "usr/lib/iwd"))
        self.assertTrue(bc.matches("usr/lib/libbluetooth.so.3.19", "usr/lib/libbluetooth.so"))
        self.assertTrue(bc.matches("usr/lib/systemd/system/hdmi-hotplug.path", "usr/lib/systemd/system/hdmi-hotplug."))


class Site(unittest.TestCase):
    """What the workflow puts online. test_chooser.py uses it in a browser."""

    def publish(self, source=ROOT / "site", *more):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        out = pathlib.Path(folder.name) / "public"
        result = subprocess.run([sys.executable, "-B", source / "publish.py", out, *more], capture_output=True, text=True)
        return out, result

    def copy(self, offer):
        """The sources with another offer, in place of the real one."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        for entry in ROOT.iterdir():
            if entry.name not in ("site", ".git"):
                (root / entry.name).symlink_to(entry)
        shutil.copytree(ROOT / "site", root / "site")
        catalog = json.loads((root / "site/catalog.json").read_text())
        catalog["offer"].update(offer)
        (root / "site/catalog.json").write_text(json.dumps(catalog))
        return root / "site"

    def files(self, out):
        return {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}

    def test_the_public_files_are_only_what_the_page_uses(self):
        out, result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        catalog = json.loads((out / "catalog.json").read_text())
        offer = catalog["offer"]
        self.assertIsNone(offer["download"], "dani decides when the download goes up")
        # Other tools read this address: converter/fetch.go, and cards made from a link.
        self.assertEqual((out / "catalog.json").read_bytes(), (ROOT / "site/catalog.json").read_bytes())
        wanted = {"index.html", "site.css", "app.js", "build.js", "screen.js", "pad.js", "live.js", "menu.js", "plans.js", "compose.js", "code.js", "codes.json",
                  "catalog.json", "apps.json", "menu-data.json", "looks-live/looks.json", "launcher.woff", "backdrop.png", "menu.png", "icon.svg", "favicon.png", "logo.svg", "social.png",
                  "tangi.svg",
                  # The theme maker (create.html) and what it takes from tools/.
                  "create.html", "create.js", "create.css", "create/model.js", "create/templates.js", "create-lib/Nunito.ttf", "create-lib/Nunito-OFL.txt",
                  *(f"create-lib/es-theme/{n}.js" for n in ("convert", "theme", "xml", "layout", "systems", "pack")),
                  *(f"create-lib/theme-script/{n}.js" for n in ("build", "compile"))}
        looks = {look[k] for look in offer["looks"].values() if not look.get("off") for k in ("picture", "clip") if look.get(k)}
        apps = json.loads((out / "apps.json").read_text())
        pictures = {a["picture"] for a in apps.values() if a.get("picture")}
        self.assertTrue(looks and pictures)
        # So no card, no update, no credits of a release, no background, no themes.json, no notes and no sources.
        self.assertEqual(self.files(out), wanted | looks | pictures)
        for name, look in offer["looks"].items():
            if look.get("off"):
                self.assertNotIn(name, apps)
                self.assertFalse([f for f in self.files(out) if name in f])
        self.assertFalse([p for p in out.rglob("*") if p.is_symlink()])

    def test_running_looks_come_with_licenses_and_the_source_of_this_commit(self):
        offered = json.loads((ROOT / "site/catalog.json").read_text())["offer"]["looks"]
        out, result = self.publish()
        self.assertEqual(json.loads((out / "looks-live/looks.json").read_text()), dict(source="", looks={}))
        with tempfile.TemporaryDirectory() as tmp:
            built = pathlib.Path(tmp)
            (built / "look.mjs").write_text("runs them")
            (built / "looks.json").write_text("sizes")
            # Also one that is off, as if somebody had built it by name. "weaver" is the one that was not built.
            for look in offered.keys() - {"weaver"}:
                (built / f"{look}.wasm").write_text(look)
                (built / "licenses" / look).mkdir(parents=True)
                (built / "licenses" / look / "GPL-2.0.txt").write_text("license")
            out, result = self.publish(ROOT / "site", "--looks", built)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Clips: weaver\n", result.stderr)
            on = {look for look, about in offered.items() if not about.get("off")} - {"weaver"}
            self.assertEqual({f for f in self.files(out) if f.startswith("looks-live/")},
                             {"looks-live/look.mjs", "looks-live/looks.json"} | {f"looks-live/{look}.wasm" for look in on} |
                             {f"looks-live/licenses/{look}/GPL-2.0.txt" for look in on})
            head = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
            self.assertEqual(json.loads((out / "looks-live/looks.json").read_text()),
                             dict(source=head, looks={look: ["GPL-2.0.txt"] for look in sorted(on)}))
            (built / "licenses/gannet/GPL-2.0.txt").unlink()
            out, result = self.publish(ROOT / "site", "--looks", built)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("gannet has no license files", result.stderr)

    def test_the_page_asks_nobody_else_for_anything(self):
        out, result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        import re
        page = (out / "index.html").read_text()
        self.assertNotRegex(page, r'(?:src|srcset)="(?:https?:)?//')
        self.assertFalse([t for t in re.findall(r"<link [^>]*>", page) if "//" in t])
        self.assertNotRegex((out / "site.css").read_text(), r"@import|url\([\"']?(?:https?:)?//")
        for name in ("app.js", "build.js", "screen.js", "pad.js", "live.js", "menu.js", "plans.js", "compose.js"):
            self.assertNotRegex((out / name).read_text(), r"""(?:fetch|getJSON|picture|import|Beacon|WebSocket|importScripts)\(["'`](?:https?:)?//""")

    def test_a_release_brings_its_files_to_the_same_addresses(self):
        site = self.copy(dict(download=dict(release="v1", sha256="0" * 64)))
        out, result = self.publish(site)
        self.assertNotEqual(result.returncode, 0)  # the workflow didn't fetch them
        for name in ("card/card.json", "card/000.gz", "update/newest", "update/languages"):
            (site / name).parent.mkdir(exist_ok=True)
            (site / name).write_text(name)
        out, result = self.publish(site)
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in ("card/card.json", "card/000.gz", "update/newest", "update/languages"):
            self.assertEqual((out / name).read_text(), name)
        self.assertEqual((out / "credits.txt").read_bytes(), (ROOT / "tools/system/credits.txt").read_bytes())

    def test_background_files_follow_the_offer(self):
        parts = json.loads((ROOT / "site/catalog.json").read_text())["offer"]["parts"]
        files = {"default-background.png", "themes.json", "menu-colors.js"}
        for on in (False, True):
            out, result = self.publish(self.copy(dict(parts=dict(parts, background=on))))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(files & self.files(out), files if on else set())

    def test_the_workflow_puts_only_the_published_folder_online(self):
        workflow = (ROOT / ".github/workflows/pages.yml").read_text()
        self.assertIn('python3 -B site/publish.py "$RUNNER_TEMP/public" --looks "$RUNNER_TEMP/looks"\n', workflow)
        # No names: a look named here would be built also when it is off.
        self.assertIn('tools/look-web/build.py "$RUNNER_TEMP/looks"\n', workflow)
        self.assertIn("path: ${{ runner.temp }}/public\n", workflow)
        self.assertNotIn("path: site\n", workflow)
        # publish.py has to run after what it copies was fetched.
        self.assertGreater(workflow.index("site/publish.py"), workflow.index("--dir site/update"))
        self.assertGreater(workflow.index("site/publish.py"), workflow.index("check-card.py site/card"))
        self.assertGreater(workflow.index("site/publish.py"), workflow.index("tools/look-web/build.py"))
        # A look's screen changes with these, so the page goes up again.
        for path in ("site/**", "launcher/**", "apps/**", "tools/look/**", "tools/look-web/**"):
            self.assertIn(f'      - "{path}"\n', workflow)


class Backdrop(unittest.TestCase):
    GEN = ROOT / "firmware/generate-launcher-bootlogo.py"

    def png(self, path, rgb):
        import struct, zlib, binascii
        raw = b"".join(b"\0" + bytes(rgb) * 720 for _ in range(480))
        def chunk(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", binascii.crc32(t + d) & 0xFFFFFFFF)
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 720, 480, 8, 2, 0, 0, 0))
                         + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))

    def test_theme_backdrop_is_pinned_by_its_own_digest(self):
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            self.png(tmp / "bg.png", (10, 20, 30))
            digest = hashlib.sha256((tmp / "bg.png").read_bytes()).hexdigest()
            r = subprocess.run([sys.executable, str(self.GEN), str(tmp / "a.bmp"), "--backdrop", str(tmp / "bg.png")],
                               capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            subprocess.run([sys.executable, str(self.GEN), str(tmp / "a.bmp"), "--backdrop", str(tmp / "bg.png"),
                            "--backdrop-sha256", digest, "--static-base-output", str(tmp / "a.xrgb"),
                            "--contract", str(tmp / "c")], check=True, capture_output=True)
            base = (tmp / "a.xrgb").read_bytes()
            self.assertEqual(len(base), 852848)
            self.assertEqual(base[:4], bytes((30, 20, 10, 0)))  # B,G,R,X
            self.assertIn(f"backdrop-sha256\t{digest}", (tmp / "c").read_text())


class Layouts(unittest.TestCase):
    def test_each_emulator_layout(self):
        """alpha-parts.py LAYOUT: what leaves SYSTEM is chosen there, and the page follows."""
        builder = runpy.run_path(str(HERE / "build-catalog.py"))
        alpha = runpy.run_path(str(HERE.parent / "tools/system/alpha-parts.py"))
        source = json.loads((HERE / "options.json").read_text())["offer"]
        catalog = json.loads((HERE.parent / "site/catalog.json").read_text())
        by_id = {o["id"]: o for o in catalog["options"]}
        seen = {}
        for layout in ("parts", "retroarch-in-system", "in-system"):
            built = alpha["lay_out"](alpha["EVERY"], layout)
            rows, shared, switched, kept = builder["choices"](source["choices"], by_id, source["shared"], built)
            seen[layout] = ({r["part"] for r in rows}, shared, {r["id"] for r in switched}, kept)
        self.assertEqual(seen["parts"][2:], (set(), 0))
        self.assertEqual(seen["retroarch-in-system"][0], seen["parts"][0])
        self.assertEqual(seen["retroarch-in-system"][1:], ({}, set(), source["shared"]["retroarch"]))
        parts, shared, switched, kept = seen["in-system"]
        self.assertEqual({p for p in parts if p.startswith("core-")}, alpha["CHOSEN"])
        self.assertFalse(parts & {"openbor", "mpv"})
        self.assertIn("openbor", switched)
        self.assertIn("core-mgba", switched)
        self.assertEqual(shared, {})
        self.assertIn("arcade", parts)
        self.assertGreater(kept, source["shared"]["retroarch"])
        self.assertTrue(catalog["offer"]["choices"])


class PackInputs(unittest.TestCase):
    def test_explicit_requests_never_omit_a_pack_or_use_metadata_as_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            so = root / "system/usr/lib/libretro/gambatte_libretro.so"
            so.parent.mkdir(parents=True)
            so.with_suffix(".info").write_text("metadata only")
            out = root / "result"
            command = [sys.executable, HERE / "build-packs.py", "--system-root", root / "system",
                       "--release", "test-1", "--out", out, "--only", "core-gambatte"]
            for extra, error in [("unknown", "unknown pack"), ("koreader", "--koreader-archive"),
                                 ("dtb-hdmi-on", "--hdmi-dtb"), (None, "missing regular core"),
                                 ("linked", "missing regular core")]:
                if extra == "linked":
                    so.symlink_to(so.with_suffix(".info").name)
                args = [extra] if extra and extra != "linked" else []
                result = subprocess.run(command + args, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertFalse(out.exists())

    def test_inventory_keeps_shared_owners_and_sorted_directory_order(self):

        inventory = runpy.run_path(str(HERE / "build-packs.py"))["pack_files"]
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "lib/sub").mkdir(parents=True)
            names = ["lib/shared.so.1", "lib/shared.so.2", "lib/sub/data"]
            for name in reversed(names):
                (root / name).touch()
            groups = {"all": ["lib"], "versioned": ["lib/shared.so"], "external": []}
            self.assertEqual(inventory(root, groups), {"all": names, "versioned": names[:2], "external": []})
            with self.assertRaises(FileNotFoundError):
                inventory(root / "missing", groups)


@unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"), "squashfs-tools missing")
class Packs(unittest.TestCase):
    def test_failed_second_pack_is_private_and_rerun_preserves_finished_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            out = root / "packs"
            lib = root / "system/usr/lib/libretro"
            lib.mkdir(parents=True)
            for name in ("gambatte", "snes9x"):
                (lib / f"{name}_libretro.so").write_bytes(b"test core")
            fail = root / "fail-second"
            fail.write_text('#!/bin/sh\ncase "$2" in */core-snes9x.birdpack) echo partial >"$2"; exit 1;; esac\n'
                            'exec mksquashfs "$@"\n')
            fail.chmod(0o755)
            command = [sys.executable, HERE / "build-packs.py", "--system-root", root / "system",
                       "--release", "test-1", "--out", out, "--only", "core-gambatte", "core-snes9x"]
            result = subprocess.run(command + ["--mksquashfs", fail], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("core-gambatte:", result.stdout)
            self.assertFalse(out.exists())
            out.mkdir()
            subprocess.run(command, check=True, capture_output=True)
            before = {p.name: p.read_bytes() for p in out.iterdir()}
            self.assertEqual(set(before), {"core-gambatte.birdpack", "core-snes9x.birdpack", "packs-manifest.json"})
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("new or empty", result.stderr)
            self.assertEqual({p.name: p.read_bytes() for p in out.iterdir()}, before)

    def test_same_pack_across_build_roots_and_private_umasks(self):
        import errno
        import os
        with tempfile.TemporaryDirectory() as tmp:
            results = []
            for i, mask in enumerate((0o022, 0o077)):
                root = pathlib.Path(tmp) / str(i)
                core = root / "system/usr/lib/libretro/gambatte_libretro.so"
                core.parent.mkdir(parents=True)
                core.write_bytes(b"test core")
                core.chmod(0o755)
                info = core.with_suffix(".info")
                info.write_bytes(b"test description")
                info.chmod(0o644)
                os.utime(info, (i, i))
                env = os.environ.copy()
                env.pop("SOURCE_DATE_EPOCH", None)
                if i:
                    env["SOURCE_DATE_EPOCH"] = "1794939800"
                    if hasattr(os, "setxattr"):
                        try:
                            os.setxattr(info, "user.bird-test", b"builder only")
                        except OSError as e:
                            if e.errno not in (errno.ENOTSUP, errno.EPERM):
                                raise
                out = root / "packs"
                subprocess.run([sys.executable, str(HERE / "build-packs.py"),
                                "--system-root", root / "system", "--release", "test-1",
                                "--out", out, "--only", "core-gambatte"],
                               check=True, env=env, umask=mask, capture_output=True)
                results.append({p.name: p.read_bytes() for p in out.iterdir()})
            self.assertEqual(results[0], results[1])
            unpacked = pathlib.Path(tmp) / "unpacked"
            subprocess.run(["unsquashfs", "-d", unpacked, out / "core-gambatte.birdpack"],
                           check=True, capture_output=True)
            for path, mode in [("usr/lib/libretro", 0o755), ("pack.tsv", 0o644),
                               ("usr/lib/libretro/gambatte_libretro.so", 0o755),
                               ("usr/lib/libretro/gambatte_libretro.info", 0o644)]:
                self.assertEqual((unpacked / path).stat().st_mode & 0o777, mode, path)

    def test_build_core_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            sysroot = tmp / "system"
            core = sysroot / "usr/lib/libretro/snes9x_libretro.so"
            core.parent.mkdir(parents=True)
            core.write_bytes(b"\x7fELF" + b"x" * 1000)
            (sysroot / "usr/lib/libretro/mgba_libretro.so").write_bytes(b"other")
            out = tmp / "out"
            subprocess.run([sys.executable, str(HERE / "build-packs.py"), "--system-root", str(sysroot),
                            "--release", "test-1", "--out", str(out), "--only", "core-snes9x"],
                           check=True, capture_output=True)
            manifest = json.loads((out / "packs-manifest.json").read_text())
            self.assertEqual(list(manifest["packs"]), ["core-snes9x"])
            subprocess.run(["unsquashfs", "-d", str(tmp / "x"), str(out / "core-snes9x.birdpack")],
                           check=True, capture_output=True)
            header = (tmp / "x/pack.tsv").read_text().splitlines()
            self.assertEqual(header[:3], ["birdpack\t1", "id\tcore-snes9x", "release\ttest-1"])
            self.assertTrue(header[3].startswith("usr/lib/libretro/snes9x_libretro.so\t1004\t"))
            self.assertFalse((tmp / "x/usr/lib/libretro/mgba_libretro.so").exists())

    def test_build_hdmi_dtb_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "system").mkdir()
            dtb = tmp / "dtb.img"
            dtb.write_bytes(b"\xd0\x0d\xfe\xed" + b"d" * 100)
            out = tmp / "out"
            subprocess.run([sys.executable, str(HERE / "build-packs.py"), "--system-root", str(tmp / "system"),
                            "--release", "test-1", "--out", str(out), "--only", "dtb-hdmi-on",
                            "--hdmi-dtb", str(dtb)], check=True, capture_output=True)
            subprocess.run(["unsquashfs", "-d", str(tmp / "x"), str(out / "dtb-hdmi-on.birdpack")],
                           check=True, capture_output=True)
            self.assertEqual((tmp / "x/boot/dtb-hdmi-on.dtb").read_bytes(), dtb.read_bytes())



class MenuPaths(unittest.TestCase):
    """A way through the menu that the page tells, such as Settings > System > Language, is in launcher/menu.tsv."""

    def test_every_path_on_the_page_exists(self):
        root = ROOT
        rows = [line.split("\t") for line in (root/"launcher/menu.tsv").read_text().split("\n# setting\t")[0].splitlines()]
        labels = {r[0]: r[1].lower() for r in rows if len(r) > 2 and not r[0].startswith("#")}
        # A row may sit on another page than its name says (the seventh column).
        place = {r[0]: r[6] if len(r) > 6 and r[6] else r[0].rpartition(".")[0] for r in rows if len(r) > 2}
        below = lambda parent: {v: k for k, v in labels.items() if place[k] == parent}
        found = 0
        for name in ("index.html", "create.html", "app.js", "create.js", "menu.js", "build.js"):
            text = html.unescape((root/"site"/name).read_text())
            for line in text.splitlines():
                first, *rest = line.split(" > ")
                if not rest or not re.search("[A-Z][a-z]* > [A-Z]", line):
                    continue
                at = next((v for k, v in below("").items() if first.lower().endswith(k)), None)
                for n, step in enumerate(rest):
                    with self.subTest(name, path=line.strip()[:120]):
                        self.assertIsNotNone(at, "no such page before '> %s'" % step[:30])
                        matches = [k for k in below(at) if step.lower().startswith(k)]
                        self.assertTrue(matches, "no '%s' under %s" % (step[:30], at))
                        at = below(at)[max(matches, key=len)]
                        found += 1
                    if at is None or not step.lower().startswith(labels[at]):
                        break
                    if step[len(labels[at]):].strip():  # The path ended here; the rest of the line is prose.
                        break
        self.assertGreater(found, 3)

if __name__ == "__main__":
    unittest.main()
