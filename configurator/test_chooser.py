#!/usr/bin/env python3
"""Exercise the real Pages picker and downloads in an offline browser, without a server."""
import gzip
import hashlib
import runpy
import importlib.util
import io
import json
import os
import random
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlsplit
from zipfile import ZipFile

try:
    from playwright.sync_api import Error as PlaywrightError, expect, sync_playwright
except ImportError:
    if __name__ == "__main__":
        print("SKIP: install Python Playwright and Chromium for the offline picker check")
        sys.exit(77)
    raise unittest.SkipTest("Python Playwright unavailable")

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
CHECK = ROOT / "tools/system/build.sh"
ASSEMBLE = ROOT / "kernel/rocknix/provision/components.py"
BASE = "http://localhost/"
VECTORS = {v["name"]: v["plan"] for v in json.loads((ROOT / "configurator/selection-vectors.json").read_bytes())}
# Pre-menu schema 1: options, not a diff against today's preset, are authoritative.
OLD = dict(schema=1, release="v1", preset="minimal", options=["sys-gb"], packs=["core-gambatte"])


def asset(name, data):
    return dict(file=name, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def every_emulator_a_part():
    """The catalogue of the "parts" layout (alpha-parts.py LAYOUT), which most
    checks here are written for. The committed one is of the layout that ships."""
    spec = importlib.util.spec_from_file_location("build_catalog", ROOT / "configurator/build-catalog.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    alpha = runpy.run_path(str(ROOT / "tools/system/alpha-parts.py"))
    built, choices = alpha["lay_out"](alpha["EVERY"], "parts"), builder.choices
    builder.choices = lambda hand, by_id, shared: choices(hand, by_id, shared, built)
    catalog = json.loads((SITE / "catalog.json").read_text())
    catalog["offer"] = builder.offer(builder.build_model())
    catalog["menu"] = builder.menu(catalog["offer"])
    return json.dumps(catalog)


def parts_of(choices):
    """The parts the card gets for these rows."""
    return {part for c in choices for part in (c["part"], *c["shared"])}


class Chooser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine = sync_playwright().start()
        cls.addClassCleanup(engine.stop)
        name = os.environ.get("PLAYWRIGHT_BROWSER", "chromium")
        if name not in ("chromium", "firefox", "webkit"):
            raise ValueError(f"unsupported Playwright browser: {name}")
        exe = os.environ.get(f"PLAYWRIGHT_{name.upper()}_EXECUTABLE_PATH")
        if name == "chromium" and not exe:
            exe = shutil.which("chromium-headless-shell")
        try:
            cls.browser = getattr(engine, name).launch(headless=True, executable_path=exe,
                                                       timeout=15000)
        except PlaywrightError as error:
            if not exe and "Executable doesn't exist" in str(error):
                raise unittest.SkipTest(f"{name} is not installed") from error
            raise
        cls.addClassCleanup(cls.browser.close)
        cls.layout = every_emulator_a_part()

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 390, "height": 844}, service_workers="block")
        self.page.set_default_timeout(4000)
        self.addCleanup(self.page.context.close)
        self.errors, self.files, self.requests, self.downloads = [], {}, [], []
        # Most checks cover the whole page, also the parts the public one hides.
        self.catalog = json.loads(self.layout)
        self.offer = self.catalog["offer"]
        self.public = json.loads(json.dumps(self.offer))
        self.offer.update(hidden=[], parts=dict.fromkeys(self.offer["parts"], True), download=dict(
            release="v0", sha256="0"*64))
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on("download", lambda d: self.downloads.append(d))
        self.page.route("**/*", self.route)

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def route(self, route):
        # WebKit routes the user-selected local image's generated blob URL;
        # Chromium may decode it without routing. It is browser-local data,
        # not an HTTP request. Leave only this same-origin image decode to
        # the engine; every network URL is still fixture-fulfilled or refused.
        if (route.request.resource_type == "image" and
                route.request.url.startswith("blob:" + BASE)):
            return route.continue_()
        # Fulfill only named, local fixtures. Even release metadata never leaves the browser.
        u = urlsplit(route.request.url)
        if u.hostname == "localhost":
            path = u.path.lstrip("/") or "index.html"
            self.requests.append(path)
            if path == "catalog.json":
                return route.fulfill(json=self.catalog)
            if path in ("index.html", "plans.js", "compose.js", "themes.json", "menu.png", "logo.svg", "icon.svg", "menu-colors.js") or path.startswith("looks/"):
                return route.fulfill(path=SITE / path)
            if path == "default-background.png":
                return route.fulfill(path=ROOT / "firmware/assets/bird-launcher-backdrop.png")
            if path in self.files:
                data = self.files[path]
                if data is None:
                    return route.abort("failed")
                if isinstance(data, bytes):
                    return route.fulfill(body=data, content_type="application/octet-stream")
                return route.fulfill(json=data)
        return route.fulfill(status=404)

    def open(self, fragment=""):
        self.page.goto(BASE + fragment)
        self.page.locator(".preset:visible, #addon-load:visible").first.wait_for()
        # The bar is there while the card is being made.
        self.page.evaluate("document.getElementById('make').scrollIntoView()")
        self.assertFalse(self.page.evaluate("document.documentElement.scrollWidth > innerWidth"))

    def option(self, name):
        return self.page.locator(f'#groups input[value="{name}"]')

    def upload(self, obj, selector="#plan-file"):
        data = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.page.locator(selector).set_input_files({"name": "plan.json", "mimeType": "application/json", "buffer": data})

    def download(self, suffix=".zip"):
        with self.page.expect_download() as event:
            self.page.locator("#download").click()
        self.assertTrue(event.value.suggested_filename.endswith(suffix))
        return event.value.path().read_bytes()

    def source(self):
        return json.loads(self.download("bird-selection.json"))

    def test_languages_and_profiles(self):
        self.open()
        self.page.locator("#mode-source").click()
        self.assertEqual(self.source(), dict(VECTORS["fixed"], profile="native"))
        self.page.locator('input[name=languages][value="chosen"]').check()
        languages = self.page.locator("#language-choices input")
        self.assertEqual(languages.count(), len(json.loads((SITE / "catalog.json").read_text())["source"]["languages"]))
        en = self.page.locator('#language-choices input[value="en"]')
        expect(en).to_be_disabled()
        expect(en).to_be_checked()
        for tag in ("ar", "en-GB", "es", "zh-Hant"):
            self.page.locator(f'#language-choices input[value="{tag}"]').check()
        self.assertEqual(self.source(), VECTORS["regional"])
        self.page.locator('[data-profile="multilib"]').click()
        self.assertEqual(self.source(), dict(VECTORS["regional"], profile="multilib"))
        self.upload(VECTORS["regional"])
        expect(self.page.locator("#plan-status")).to_contain_text("Loaded")
        self.page.locator('[data-profile="full"]').click()
        expect(self.page.locator("#plan-diff")).to_contain_text("App sets differ")
        self.page.locator("#reset-plan").click()
        self.assertEqual(self.source(), VECTORS["regional"])
        self.page.reload()
        expect(self.page.locator("#mode-source")).to_have_attribute("aria-pressed", "true")
        self.assertEqual(self.source(), VECTORS["regional"])

    def test_shared_packs_and_invalid_imports(self):
        self.open("#source=packs&languages=all&options=")
        self.assertEqual(self.source(), VECTORS["bare"])
        self.upload(VECTORS["shared"])
        expect(self.page.locator("#plan-status")).to_contain_text("Loaded")
        self.assertEqual(self.source(), VECTORS["shared"])
        expect(self.page.locator("#sum-detail")).to_contain_text("2 packs")
        expect(self.option("wifi")).to_have_count(0)
        expect(self.option("sys-ps")).to_have_count(0)
        self.option("music").uncheck()
        self.option("sys-gbc").uncheck()
        expect(self.page.locator("#plan-diff")).to_contain_text("Same packs")
        self.option("music").check()
        self.option("sys-gbc").check()
        self.assertEqual(self.source(), VECTORS["shared"])
        duplicate = json.dumps(VECTORS["shared"]).replace("{", '{"profile":"full",', 1).encode()
        self.upload(duplicate)
        expect(self.page.locator("#plan-status")).to_contain_text("Duplicate")
        self.upload(VECTORS["legacy-addon"])
        expect(self.page.locator("#plan-status")).to_contain_text("supported packs")
        self.upload(json.dumps(VECTORS["shared"]).encode() + b" " * 8192)
        expect(self.page.locator("#plan-status")).to_contain_text("too large")
        self.assertEqual(self.source(), VECTORS["shared"])
        feedback = self.page.locator('a[data-template="bug.yml"]').last
        feedback.focus()
        self.assertNotIn("config=", feedback.get_attribute("href"))
        self.page.locator("#mode-new").click()
        self.page.locator("#mode-source").click()
        self.assertEqual(self.source(), VECTORS["shared"])
        self.assertFalse(any(p.endswith(".birdpack") for p in self.requests))

    @unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"), "squashfs-tools missing")
    def test_browser_plan_to_real_source_checker_and_squashfs_assembly(self):
        self.open("#source=packs&languages=all&options=")
        for oid in ("music", "sys-gbc", "sys-gb", "movies"):
            self.option(oid).check()
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            saved, packs, system, output = (work / name for name in ("plan.json", "packs", "system", "chosen"))
            saved.write_bytes(self.download("bird-selection.json"))
            checked = json.loads(subprocess.check_output([CHECK, "check-selection", saved]))
            self.assertEqual(checked["plan"], VECTORS["shared"])
            self.assertEqual(checked["packs"], ["core-gambatte", "mpv"])
            # Real LZ4/squashfs tooling, disposable bytes, no firmware or ROMs.
            for name in ("usr/bin/mpv", "usr/lib/libretro/gambatte_libretro.so", "usr/lib/libretro/gambatte_libretro.info"):
                leaf = system / name
                leaf.parent.mkdir(parents=True, exist_ok=True)
                leaf.write_bytes(name.encode())
            subprocess.run([sys.executable, "-B", ROOT / "configurator/build-packs.py", "--system-root",
                            system, "--out", packs, "--release", "v6.23-cloud", "--only", *checked["packs"]],
                           stdout=subprocess.PIPE, check=True)
            def assemble(release):
                return subprocess.run([sys.executable, "-B", ASSEMBLE, packs, output, release, "--selection", saved],
                                      capture_output=True)
            self.assertNotEqual(assemble("v6.23-other").returncode, 0)
            self.assertFalse(output.exists())
            result = assemble("v6.23-cloud")
            self.assertEqual(result.returncode, 0, result.stderr)
            staged = json.loads((output / "components.json").read_bytes())
            self.assertEqual(staged["options"], checked["plan"]["options"])
            self.assertEqual(staged["packs"], checked["packs"])
            self.assertEqual(len(list((output / "packs").glob("*.birdpack"))), 2)
            self.page.locator('[data-profile="native"]').click()
            self.upload(VECTORS["regional"])
            expect(self.page.locator("#plan-status")).to_contain_text("Loaded")
            saved.write_bytes(self.download("bird-selection.json"))
            fixed = json.loads(subprocess.check_output([CHECK, "check-selection", saved]))
            self.assertEqual(fixed["plan"], VECTORS["regional"])
            self.assertEqual(fixed["packs"], [])
            saved.write_text(json.dumps(VECTORS["legacy-addon"]))
            self.assertNotEqual(subprocess.run([CHECK, "check-selection", saved], capture_output=True).returncode, 0)

    def test_source_choice_matrix_matches_canonical_checker(self):
        # Source choices are separate from the seven published-card parts.
        # Exercise real checkbox selection and download, not fabricated plans.
        ids = self.catalog["source"]["options"]
        opts = {o["id"]: o for o in self.catalog["options"]}
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(opts[name]["status"] == "supported" for name in ids))
        self.open("#source=packs&languages=all&options=")
        self.assertCountEqual(self.page.locator("#groups input").evaluate_all(
            "elements => elements.map(e => e.value)"), ids)
        rng = random.Random(80)
        cases = [set(), set(ids)] + [{i} for i in ids]
        cases += [{i for i in ids if rng.getrandbits(1)} for _ in range(3)]

        def closure(requested):
            selected = set(requested)
            while True:
                required = selected | {d for i in selected for d in opts[i]["requires"]}
                self.assertLessEqual(required, set(ids))
                if required == selected:
                    return selected
                selected = required

        def size_text(n):
            if not n:
                return "0 B"
            if n >= 1_000_000_000:
                d = (n + 50_000_000) // 100_000_000
                return f"{d//10}.{d%10} GB"
            if n >= 100_000_000:
                return f"{(n + 500_000)//1_000_000} MB"
            if n >= 1_000_000:
                d = (n + 50_000) // 100_000
                return f"{d//10}.{d%10} MB"
            return f"{max(1, (n + 500)//1000)} KB"

        with tempfile.TemporaryDirectory() as tmp:
            saved = Path(tmp) / "bird-selection.json"
            def check_download(profile, selected, packs):
                saved.write_bytes(self.download("bird-selection.json"))
                expected = dict(schema=self.catalog["source"]["schema"], profile=profile,
                                options=sorted(selected), languages="all")
                self.assertEqual(json.loads(saved.read_bytes()), expected)
                result = json.loads(subprocess.check_output([CHECK, "check-selection", saved]))
                self.assertEqual(result["plan"], expected)
                self.assertEqual(result["packs"], sorted(packs))

            for requested in cases:
                with self.subTest(requested=sorted(requested)):
                    # Independent scenarios start from a fresh document.
                    # Rapidly replaying all 30 scenarios in one document can
                    # exceed WebKit's History API rate limit, unlike one plan.
                    self.page.goto("about:blank")
                    self.open("#source=packs&languages=all&options=")
                    expect(self.page.locator("#groups input:checked")).to_have_count(0)
                    for name in sorted(requested):
                        self.option(name).check()
                    selected = closure(requested)
                    self.assertEqual(set(self.page.locator("#groups input:checked").evaluate_all(
                        "elements => elements.map(e => e.value)")), selected)
                    packs = {part for name in selected for part in opts[name]["packs"]}
                    # Shared providers count once. Catalog sizes are reference
                    # estimates, not an actual constructed source image.
                    n = sum(self.catalog["packs"][p].get("download_bytes") or
                            (42 * self.catalog["packs"][p]["bytes"] + 50)//100 for p in packs)
                    expect(self.page.locator("#sum-size")).to_have_text(f"About {size_text(n)} of packs")
                    expect(self.page.locator("#sum-detail")).to_have_text(
                        f"{len(selected)} choices · {len(packs)} packs · excludes base system")
                    check_download("packs", selected, packs)

            # All fixed profiles export their explicit fixed plan rather than
            # silently importing optional choices; returning preserves the UI.
            for profile in self.catalog["source"]["profiles"]:
                if profile != "packs":
                    self.page.locator(f'[data-profile="{profile}"]').click()
                    expect(self.page.locator("#groups")).to_be_hidden()
                    check_download(profile, set(), set())
            self.page.locator('[data-profile="packs"]').click()
            self.assertEqual(set(self.page.locator("#groups input:checked").evaluate_all(
                "elements => elements.map(e => e.value)")), selected)
            check_download("packs", selected, packs)

    def test_settings_without_a_zip_and_keyboard_focus(self):
        self.open()
        self.page.locator("#omit-untested").click()
        expect(self.page.locator("#preview-only")).to_be_hidden()
        self.option("music").focus()
        self.page.keyboard.press("Space")
        expect(self.option("music")).to_be_focused()
        with self.page.expect_download() as event:
            self.page.locator("#save-settings").click()
        self.assertEqual(event.value.suggested_filename, "bird-config.json")
        cfg = json.loads(event.value.path().read_bytes())
        self.assertIsNone(cfg["release"])
        self.assertNotIn("music", cfg["options"])
        self.assertIn("movies", cfg["options"])
        self.assertEqual(cfg["packs"].count("mpv"), 1)
        self.page.locator('[data-preset="full"]').click()
        self.upload(cfg)
        expect(self.option("music")).not_to_be_checked()
        expect(self.option("movies")).to_be_checked()
        expect(self.page.locator("#preview-only")).to_be_hidden()

    def test_revise_add_and_reopen_an_old_card(self):
        self.open("#add")
        self.upload(OLD, "#addon-file")
        expect(self.option("sys-gb")).to_be_disabled()
        self.option("sys-gbc").check()
        expect(self.page.locator("#sum-size")).to_contain_text("0 B")
        self.page.locator("#edit-card").click()
        expect(self.option("sys-gb")).to_be_enabled()
        self.option("sys-gb").uncheck()
        expect(self.page.locator("#plan-diff")).to_contain_text("Same packs")
        with ZipFile(io.BytesIO(self.download())) as z:
            plan = json.loads(z.read("BIRD/bird-config.json"))
            self.assertEqual(plan["options"], ["sys-gbc"])
            self.assertEqual(plan["packs"], OLD["packs"])
            self.assertIsNone(plan["release"])
            self.assertIn("sys-gb", plan["remove"])
            self.assertNotIn("sys-gbc", plan["remove"])
            self.assertIn(b"Not an installer", z.read("README.txt"))
            self.assertFalse(any(f.endswith(".birdpack") for f in z.namelist()))
        self.page.locator("#reset-plan").click()
        feedback = self.page.locator('a[data-template="bug.yml"]').last
        feedback.focus()
        self.assertNotIn("config=", feedback.get_attribute("href"))
        expect(self.option("sys-gb")).to_be_checked()
        expect(self.option("sys-gbc")).not_to_be_checked()
        self.upload(dict(OLD, packs=[]))
        expect(self.page.locator("#plan-status")).to_contain_text("does not match")
        expect(self.option("sys-gb")).to_be_checked()
        self.upload(plan)
        expect(self.option("sys-gbc")).to_be_checked()
        self.option("portmaster").check()
        expect(self.option("wifi")).to_be_checked()
        self.option("wifi").uncheck()
        expect(self.option("portmaster")).not_to_be_checked()
        self.page.locator("#mode-add").click()
        expect(self.option("sys-gbc")).to_be_checked()
        expect(self.option("sys-gb")).to_be_disabled()

    def test_published_pack_size_checksum_and_release(self):
        body = b"synthetic provider"
        entry = asset("mpv.birdpack", body)
        self.files["packs/packs-manifest.json"] = dict(schema=1, release="v1", packs={"mpv":entry})
        self.files["packs/mpv.birdpack"] = body
        self.open("#add")
        for wrong in ("v2", None):
            self.upload(dict(OLD, release=wrong), "#addon-file")
            origin = "from " + wrong if wrong else "from an unpublished plan"
            expect(self.page.locator("#addon-status")).to_contain_text(origin)
            self.option("movies").check()
            expect(self.page.locator("#download")).to_be_disabled()
            expect(self.page.locator("#status")).to_contain_text("require birdOS v1")
        self.assertNotIn("packs/mpv.birdpack", self.requests)
        self.upload(OLD, "#addon-file")
        expect(self.option("sys-gb")).to_be_disabled()
        expect(self.option("sys-gb")).to_be_checked()
        self.option("music").check()
        self.option("movies").check()
        with ZipFile(io.BytesIO(self.download())) as z:
            self.assertEqual(z.read("BIRD-DATA/Bird/packs/mpv.birdpack"), body)
            self.assertEqual(z.getinfo("BIRD-DATA/Bird/packs/mpv.birdpack").date_time, (1980, 1, 1, 0, 0, 0))
            cfg = json.loads(z.read("BIRD/bird-config.json"))
            self.assertEqual(set(cfg["options"]), {"sys-gb", "music", "movies"})
            self.assertEqual(cfg["packs"], ["core-gambatte", "mpv"])
            self.assertIn(b"not a signed update", z.read("README.txt"))
        self.assertEqual(self.requests.count("packs/mpv.birdpack"), 1)
        for tampered, reason in [(body[:-1], "wrong size"), (body.upper(), "checksum")]:
            self.files["packs/mpv.birdpack"] = tampered
            self.page.locator("#download").click()
            expect(self.page.locator("#status")).to_contain_text(reason)
        self.assertEqual(len(self.downloads), 1)

    def test_interrupted_download_retry_and_no_buffer_transfer(self):
        body = b"test pack"
        self.page.add_init_script("ArrayBuffer.prototype.transfer = undefined")
        self.files["packs/packs-manifest.json"] = dict(schema=1, release="v1", packs={
            "mpv": asset("mpv.birdpack", body), "core-mgba": asset("core-mgba.birdpack", body)})
        self.files["packs/core-mgba.birdpack"] = body
        self.files["packs/mpv.birdpack"] = None
        self.open("#add")
        self.upload(OLD, "#addon-file")
        self.option("music").check()
        self.option("sys-gba").check()
        self.page.locator("#download").click()
        expect(self.page.locator("#status")).to_contain_text("Download failed")
        self.assertFalse(self.downloads)
        expect(self.option("music")).to_be_checked()
        self.files["packs/mpv.birdpack"] = body
        with ZipFile(io.BytesIO(self.download())) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read("BIRD-DATA/Bird/packs/core-mgba.birdpack"), body)
            self.assertEqual(z.read("BIRD-DATA/Bird/packs/mpv.birdpack"), body)

    def test_incompatible_choices_are_plan_only(self):
        entry = asset("dtb-hdmi-on.birdpack", b"synthetic tree")
        self.files["packs/packs-manifest.json"] = dict(schema=1, release="v1", packs={"dtb-hdmi-on":entry})
        self.open("#add")
        self.upload(OLD, "#addon-file")
        self.option("hdmi").check()
        expect(self.page.locator("#download")).to_be_disabled()
        expect(self.page.locator("#status")).to_contain_text("Untested")
        self.assertNotIn("packs/dtb-hdmi-on.birdpack", self.requests)

    def test_same_selection_produces_a_repeatable_archive(self):
        self.open("#p=ultra-minimal")
        first = self.download()
        with ZipFile(io.BytesIO(first)) as z:
            self.assertEqual({f.date_time for f in z.infolist()}, {(1980, 1, 1, 0, 0, 0)})
            plan = json.loads(z.read("BIRD/bird-config.json"))
        self.page.locator('[data-preset="full"]').click()
        self.upload(plan)
        expect(self.page.locator("#plan-status")).to_contain_text("Loaded")
        self.assertEqual(self.download(), first)

    def test_invalid_manifest_is_plan_only(self):
        entry = asset("not-mpv.birdpack", b"demo")
        self.files["packs/packs-manifest.json"] = dict(schema=1, release="v1", packs={"mpv":entry})
        self.open()
        expect(self.page.locator("#status")).to_contain_text("Plans only")
        with ZipFile(io.BytesIO(self.download())) as z:
            self.assertIsNone(json.loads(z.read("BIRD/bird-config.json"))["release"])
        self.assertFalse(any(p.endswith(".birdpack") for p in self.requests))

    def test_background_round_trip(self):
        self.open()
        self.unfold("background", "menu-layout", "rows-fold", "apps", "themes")
        self.page.locator('input[name=bg][value="color"]').check()
        with ZipFile(io.BytesIO(self.download())) as z:
            cfg = json.loads(z.read("BIRD/bird-config.json"))
            self.assertEqual(cfg["backgroundColor"], "#1f3a5f")
            self.assertIn(b"color #1f3a5f", z.read("BIRD/bird-theme/theme.tsv"))
        self.page.locator('input[name=bg][value="none"]').check()
        self.upload(cfg)
        expect(self.page.locator('input[name=bg][value="color"]')).to_be_checked()
        self.upload(dict(OLD, background="bird-theme"))
        expect(self.page.locator("#download")).to_be_disabled()
        self.page.locator('input[name=bg][value="default"]').check()
        expect(self.page.locator("#download")).to_be_enabled()
        self.page.locator("#bg-file").set_input_files(ROOT / "firmware/assets/bird-launcher-backdrop.png")
        expect(self.page.locator('input[name=bg][value="custom"]')).to_be_checked()
        with ZipFile(io.BytesIO(self.download())) as z:
            self.assertIsNone(z.testzip())
            self.assertIn(b"background-kind\tpicture", z.read("BIRD/bird-theme/theme.tsv"))
            self.assertEqual(len(z.read("BIRD/bird-theme/launcher-base.xrgb")), 852848)
            self.assertNotIn(b"menu-colors", z.read("BIRD/bird-theme/theme.tsv"))  # off unless asked for
        self.page.locator("#bg-tint").check()
        self.page.wait_for_function("window.birdColors")
        with ZipFile(io.BytesIO(self.download())) as z:
            self.assertRegex(z.read("BIRD/bird-theme/theme.tsv"), rb"menu-colors\t42434f4c4f525331[0-9a-f]{96}\n")
            self.assertEqual(len(z.read("BIRD/bird-theme/launcher-base.xrgb")), 852848)

    def test_public_page_offers_only_what_is_ready(self):
        self.offer.update(self.public)
        self.assertIsNone(self.offer["download"], "dani decides when the download goes up")
        self.assertEqual([part for part, on in self.offer["parts"].items() if on], ["menu"])
        raw = (SITE / "index.html").read_text()
        self.assertIn("Not out yet", raw)  # also without JavaScript
        # Presets, links from before with hidden choices, and hidden parts.
        for fragment, status in [("", ""), ("#p=full", ""), ("#p=ultra-minimal&add=wifi,hdmi,music,sys-mame", "Left out"),
                                 ("#p=standard&del=wifi", ""), ("#p=minimal&add=nonsense", ""),
                                 ("#add", "isn't available yet"),
                                 ("#source=packs&languages=all&options=", "isn't available yet")]:
            with self.subTest(fragment):
                self.page.goto("about:blank")
                self.open(fragment)
                expect(self.page.locator("#release-body")).to_contain_text("isn't out yet")
                expect(self.page.locator("#lede-preview")).to_be_visible()
                expect(self.page.locator("#status")).to_contain_text(status)
                if "nonsense" in fragment:
                    expect(self.page.locator("#linked-text")).to_contain_text("left out: nonsense")
                for name in self.offer["hidden"]:
                    expect(self.option(name)).to_have_count(0)
                for part in ("#download", "#restore", "#modes", "#addon-load", "#background",
                             "#lede-new", "#card-note", "#preview-only", "#languages"):
                    expect(self.page.locator(part)).to_be_hidden()
                text = self.page.locator("main").inner_text().lower()
                for word in ("bluetooth", "hdmi", "cartridge menu", "download the"):
                    self.assertNotIn(word, text)
        # Choices are the parts a card can leave out. The rest is listed, not offered.
        self.open()
        offered = self.page.locator("#groups input").evaluate_all("e => e.map(i => i.value)")
        self.assertEqual([i for i in offered if not i.startswith("core-")],
                         ["books", "arcade", "psp", "nds", "openbor", "music", "movies", "portmaster",
                          "port-compat", "scummvm", "scummvm-cjk", "scummvm-ultima"])
        # Every other emulator is a choice too, and RetroArch never is.
        self.assertEqual(len(offered), 63)
        self.assertNotIn("retroarch", offered)
        # ScummVM is added here by whoever wants it (dani): no preset most people take has it.
        self.assertEqual(self.page.locator("#groups input:checked").evaluate_all(
            "e => e.map(i => i.value).filter(v => v.startsWith('scummvm'))"), [])
        presets = self.page.locator("[data-preset]").evaluate_all("e => e.map(i => i.dataset.preset)")
        self.assertEqual(presets, ["ultra-minimal", "minimal", "standard", "full"])
        expect(self.page.locator("#sum-size")).to_have_text("About 316 MB to download")
        expect(self.page.locator("label.opt", has_text="Arcade").locator(".pill")).to_have_text("untested")
        expect(self.page.locator("label.opt", has_text="PSP").locator(".pill")).to_have_count(0)
        expect(self.page.locator("label.opt", has=self.page.locator('input[value="core-snes9x"]')).locator(".pill")).to_have_count(0)
        self.page.locator('[data-preset="ultra-minimal"]').click()
        expect(self.page.locator("#sum-size")).to_have_text("About 137 MB to download")
        # Old links name the systems inside a part.
        def chosen():
            return self.page.locator("#groups input:checked").evaluate_all("e => e.map(i => i.value)")
        for fragment, there, gone in [
                ("#p=minimal&add=sys-mame,music", ["arcade", "music", "core-gambatte"], ["psp"]),
                ("#p=full&del=sys-mame,sys-gb,psp", ["books", "arcade", "core-gambatte"], ["psp"]),
                ("#p=standard&del=sys-cps1,sys-cps2,sys-cps3,sys-fbneo,sys-hbmame,sys-mame,sys-neogeo,sys-gb,sys-gbc",
                 ["books", "psp"], ["arcade", "core-gambatte"])]:
            self.page.goto("about:blank")
            self.open(fragment)
            now = chosen()
            self.assertEqual([i for i in there + gone if i in now], there, fragment)
        # A saved file can't bring hidden choices back, even if someone reaches the input.
        for old in (dict(OLD, options=["wifi"], packs=["wifi"]), dict(OLD, menu="demo"), dict(OLD, background="bird-theme")):
            self.upload(old)
            expect(self.page.locator("#plan-status")).to_contain_text("Couldn't open this file")
            self.page.evaluate("document.getElementById('plan-status').textContent = ''")
        # The tab's icon is asked for only by some browsers, and some of the time.
        self.assertEqual(set(self.requests) - {"icon.svg"},
                         {"index.html", "plans.js", "compose.js", "catalog.json", "menu.png", "logo.svg"})

    def card(self, varied=False):
        """A made-up build: base, a cluster the page edits, and one part per choice."""
        parts, packs, at = [], {}, 0

        def add(body, plain=False, pack=None):
            nonlocal at
            data = body if plain else gzip.compress(body, mtime=0)
            row = dict(file=f"{len(parts):03}" + (".bin" if plain else ".gz"), bytes=len(data),
                       sha256=hashlib.sha256(data).hexdigest(), raw=len(body))
            if plain:
                row["at"] = at
            if pack:
                row["pack"] = pack
            parts.append(row)
            self.files["card/" + row["file"]] = data
            at += len(body)
        # Two rows can be one part (the players), and some parts have no row.
        ids = list(dict.fromkeys([*(c["part"] for c in self.offer["choices"]), *self.offer["shared"]]))
        wide = (len(ids) + 7) // 8
        # Edited cluster: a bitmap bit per part, one directory entry per part, 1000 bytes for the choices, 128 for the tiles.
        add(b"base" * 1000)
        # The matrix needs distinguishable download sizes even after KB
        # rounding. Keep the small original fixture for the PSP/retry check.
        bodies = {pack: (hashlib.shake_256(pack.encode()).digest(400 * (n+1))
                         if varied else (pack.encode() * 3000)[:3000])
                  for n, pack in enumerate(ids)}
        for n, pack in enumerate(ids):
            packs[pack] = dict(bytes=len(bodies[pack]), entries=[4000 + wide + n], bits=[4000, n, 1])
        add(b"\xff" * wide + b"\x85" * len(ids) + b" " * 999 + b"\n" + b" " * 127 + b"\n", plain=True)
        for pack in ids:
            add(bodies[pack], pack=pack)
        plan = dict(schema=1, name="v0.1.0-alpha.1-i0000000", raw=at, choices=[4000 + wide + len(ids), 1000],
                    tiles=[5000 + wide + len(ids), 128], parts=parts, packs=packs)
        data = json.dumps(plan).encode()
        self.files["card/card.json"] = data
        self.offer.update(self.public, download=dict(release=plan["name"], sha256=hashlib.sha256(data).hexdigest()))
        return ids

    def choice_fixture(self):
        ids = self.card(varied=True)
        # Exercise every catalog choice in the test, including held choices.
        # Neither the actual offer file nor its public visibility changes.
        self.offer["hidden"] = []
        return ids

    def unfold(self, *ids):
        for name in ids:
            self.page.locator("#" + name).evaluate("e => e.open = true")

    def clear_choices(self):
        self.page.locator('#groups [data-all="None"]').click()
        expect(self.page.locator("#groups input:checked")).to_have_count(0)

    def test_the_shipped_layout_switches_what_stays_in_system(self):
        self.catalog = json.loads((SITE / "catalog.json").read_text())
        switches = [c["id"] for c in self.catalog["offer"]["switches"]]
        self.open()
        boxes = self.page.locator('#groups [data-group="switches"] input')
        self.assertCountEqual(boxes.evaluate_all("e => e.map(i => i.value)"), switches)
        if switches:  # Every one starts on: switching off saves no room.
            expect(self.page.locator('#groups [data-group="switches"] input:checked')).to_have_count(len(switches))

    def test_choice_matrix_uses_exact_parts_and_sizes(self):
        ids = self.choice_fixture()
        choices = {c["id"]: c for c in self.offer["choices"]}
        plan = json.loads(self.files["card/card.json"])
        self.open()
        self.assertEqual(self.page.locator("#groups input").evaluate_all(
            "els => els.map(e => e.value)"), list(choices))
        # Every singleton (including dependencies), neither/every part, and
        # reproducible mixed requests. Dependency closure comes from catalog.
        rng = random.Random(80)
        cases = [set(), set(choices)] + [{name} for name in choices]
        cases += [{name for name in choices if rng.getrandbits(1)} for _ in range(6)]
        for case in cases:
            with self.subTest(requested=sorted(case)):
                self.clear_choices()
                selected = set(case)
                while True:
                    required = selected | {dep for name in selected
                                           for dep in choices[name]["requires"]}
                    if required == selected:
                        break
                    selected = required
                for name in choices:
                    if name in case:
                        self.option(name).check()
                self.assertEqual(set(self.page.locator("#groups input:checked").evaluate_all(
                    "els => els.map(e => e.value)")), selected)
                wanted = parts_of(choices[name] for name in selected)
                self.assert_choice_download(ids, plan, wanted)

    def test_apps_reach_the_card(self):
        """Off until apps are out. Then only what a person ticks is fetched and listed."""
        ids = self.card()
        plan = json.loads(self.files["card/card.json"])
        self.assertFalse(self.offer["parts"]["apps"])
        at, raw = plan["raw"], b"\x85\x85\x85\xff" + b" " * 1000 + b" " * 31 + b"\n"
        plan.update(raw=at + len(raw), list=[at + 4, 1000], look=[at + 1004, 32], apps={})
        self.files["card/list"] = raw
        plan["parts"].append(dict(file="list", bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), raw=len(raw), at=at))
        for n, (app, name, more) in enumerate((("tiny", "Tiny Web", {"pick": "FAST, BUT NO VIDEO", "later": 5_000_000}),
                                               ("aweb", "A Web", {"pick": "OPENS EVERY PAGE"}),
                                               ("night", "Night", {"menu": "1", "job": None, "needs": []}))):
            body = gzip.compress(app.encode() * 1000, mtime=0)
            self.files["card/" + app] = body
            plan["parts"].append(dict(file=app, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
                                      raw=len(app) * 1000, pack="app:" + app))
            plan["raw"] += len(app) * 1000
            plan["apps"][app] = {"bytes": len(app) * 1000, "entries": [at + n], "bits": [at + 3, n, 1], "name": name,
                                 "about": "A browser", "needs": ["wifi"], "later": 0, "job": "web",
                                 "lines": [f"app\t{app}\t1\t1.0\t{len(app) * 1000}\t{name.upper()}", f"row\t{app}\ttools\tWEB"], **more}
        data = json.dumps(plan).encode()
        self.files["card/card.json"] = data
        self.offer["download"]["sha256"] = hashlib.sha256(data).hexdigest()
        self.open()
        self.unfold("background", "menu-layout", "rows-fold", "apps", "themes")
        expect(self.page.locator("#apps")).to_be_hidden()
        self.offer["parts"] = dict(self.offer["parts"], apps=True)
        self.page.goto("about:blank")
        self.open("#apps=tiny,gone")
        self.unfold("apps", "themes")
        expect(self.page.locator("#apps")).to_be_visible()
        boxes = self.page.locator("#app-list input")
        self.assertEqual(boxes.evaluate_all("els => els.map(e => [e.value, e.checked])"), [["aweb", False], ["tiny", True]])
        expect(self.page.locator("#app-list")).to_contain_text("Fast, but no video")
        expect(self.page.locator("#app-list")).to_contain_text("Downloads another 5.0 MB on the handheld")
        expect(self.page.locator("#sum-detail")).to_contain_text("1 app")
        if os.environ.get("BIRD_SHOTS"):
            self.page.locator("#apps").screenshot(path=os.environ["BIRD_SHOTS"] + "/page-apps.png")
        self.requests.clear()
        out = gzip.decompress(self.download(".img.gz"))
        self.assertIn("card/tiny", self.requests)
        self.assertNotIn("card/aweb", self.requests)
        self.assertEqual(out[at:at + 4], b"\x85\x05\x05\xf9")
        text = out[at + 4:at + 1004].decode()
        self.assertTrue(text.startswith("bird-apps 1\napp\ttiny\t1\t1.0\t4000\tTINY WEB\nrow\ttiny\ttools\tWEB\npad\t"))
        self.assertTrue(text.endswith("  \nend\t3\n"))
        self.assertEqual(out[at + 1004:at + 1036], b" " * 31 + b"\n")  # the birdOS menu starts
        self.assertEqual(out[at + 1036:], b"tiny" * 1000 + bytes(4000) + bytes(5000))
        # A theme stands apart and is counted as one.
        theme = self.page.locator("#theme-list input")
        self.assertEqual(theme.evaluate_all("els => els.map(e => e.value)"), ["night"])
        theme.check()
        # What a look costs is shown only once a handheld has measured it.
        expect(self.page.locator("#look-unmeasured")).to_contain_text("Not measured yet for any other look")
        expect(self.page.locator("#look-mine")).to_contain_text("Night")
        # No look has a handheld's numbers, so nothing is compared.
        expect(self.page.locator("#look-compare")).to_be_hidden()
        # The page that switches looks stays while there is one to switch to.
        expect(self.page.locator('#menu-layout input[value="menu-manage-appearance"]')).to_be_disabled()
        expect(self.page.locator("#picked")).to_contain_text("switch on the handheld")
        expect(self.page.locator("#sum-detail")).to_contain_text("1 app · 1 extra look")
        # The birdOS menu starts the card until a picked look is asked to.
        start = self.page.locator("#look-start")
        expect(start).to_have_value("")
        start.select_option("night")
        expect(self.page.locator("#look-start-note")).to_contain_text("Quit > Shutdown or Restart")
        expect(self.page.locator("#picked")).to_contain_text("Starts with Night after Quit > Shutdown or Restart")
        self.assertIn("&look=night", self.page.url)
        out = gzip.decompress(self.download(".img.gz"))
        self.assertEqual(out[at + 1004:at + 1036], b"night".ljust(31) + b"\n")
        theme.uncheck()
        expect(self.page.locator("#look-start-row")).to_be_hidden()
        self.assertNotIn("look=", self.page.url)
        boxes.nth(1).uncheck()
        self.assertNotIn("apps=", self.page.url)

    def test_menu_reaches_the_card(self):
        ids = self.choice_fixture()
        plan = json.loads(self.files["card/card.json"])
        self.open()
        self.unfold("background", "menu-layout", "rows-fold", "apps", "themes")
        section = self.page.locator("#menu-layout")
        tiles = section.locator("select")

        def order():
            return tiles.evaluate_all("els => els.map(e => e.value)")
        usual = order()
        expect(self.page.locator("#tile-spare")).to_contain_text("Favorites has no tile")
        # The one waiting takes a tile. One that has a tile swaps.
        tiles.nth(4).select_option("favorites")
        expect(self.page.locator("#tile-spare")).to_contain_text("Create has no tile. You find it at the end of Manage")
        tiles.nth(0).select_option("quit")
        wanted = ["quit", *usual[1:4], "favorites", *usual[5:8], "play"]
        self.assertEqual(order(), wanted)
        # Manage and Quit can move, but not lose their tile.
        self.assertEqual(tiles.nth(0).locator("option:disabled").evaluate_all("els => els.map(e => e.value)"), ["create", "collections"])
        self.assertEqual(tiles.nth(8).locator("option:disabled").count(), 0)

        def row(name):
            return section.locator(f'input[value="{name}"]')
        row("menu-manage-hardware-tester").uncheck()
        row("menu-manage-hardware").uncheck()
        row("menu-quit-sleep").uncheck()
        expect(row("menu-manage-hardware-battery")).to_be_disabled()
        expect(section.locator("#rows-fold summary")).to_have_text("Hide menu entries (advanced) · 2 hidden")
        expect(self.page.locator("#sum-detail")).to_contain_text("menu changed")
        self.assertFalse(self.page.evaluate("document.documentElement.scrollWidth > innerWidth"))
        hidden = ["menu-manage-hardware", "menu-quit-sleep"]
        checked = set(self.page.locator("#groups input:checked").evaluate_all("els => els.map(e => e.value)"))
        parts = parts_of(c for c in self.offer["choices"] if c["id"] in checked)
        self.assert_choice_download(ids, plan, parts, hidden, " ".join(wanted))

        # The link carries it, a broken one is refused, and a row that is gone is skipped.
        link = self.page.evaluate("location.hash")
        for fragment, tile_order, status in (
                (link, wanted, ""), ("#p=full&tiles=play,listen", wanted, "could not be read"),
                ("#p=full&hide=menu-gone,menu-quit-sleep", usual, "")):
            self.page.goto("about:blank")
            self.open(fragment)
            self.unfold("menu-layout", "rows-fold")
            self.assertEqual(order(), tile_order)
            if status:
                expect(self.page.locator("#linked-text")).to_contain_text(status)
        self.assertFalse(row("menu-quit-sleep").is_checked())
        tiles.nth(1).select_option("read")
        self.page.locator("#menu-usual").click()
        self.assertEqual(order(), usual)
        expect(self.page.locator("#menu-usual")).to_be_hidden()

    def test_menu_in_saved_settings(self):
        tiles = "manage listen read watch favorites tools recent play quit".split()
        self.open()
        self.unfold("background", "menu-layout", "rows-fold", "apps", "themes")
        self.upload(dict(OLD, tiles=tiles, hide=["menu-play-ports"]))
        expect(self.page.locator("#plan-status")).to_contain_text("Loaded settings")
        expect(self.page.locator("#plan-diff")).to_contain_text("Same features")
        self.assertEqual(self.page.locator("#tiles select").evaluate_all("els => els.map(e => e.value)"), tiles)
        with self.page.expect_download() as event:
            self.page.locator("#save-settings").click()
        saved = json.loads(event.value.path().read_bytes())
        self.assertEqual((saved["tiles"], saved["hide"]), (tiles, ["menu-play-ports"]))
        self.page.locator("#menu-usual").click()
        expect(self.page.locator("#plan-diff")).to_contain_text("Menu changed.")
        for bad in (dict(tiles=tiles[:8]), dict(tiles=["create", *tiles[1:]]), dict(tiles=[*tiles[:8], "play"]),
                    dict(hide=["menu-quit-shutdown"]), dict(hide=["menu-play-ports"] * 2), dict(hide="menu-play-ports")):
            self.upload(dict(OLD, **bad))
            expect(self.page.locator("#plan-status")).to_contain_text("Couldn't open this file")

    def assert_choice_download(self, ids, plan, wanted, hidden=(),
                               tiles="play listen read watch create tools recent manage quit"):
        # The browser only assembles the selected fixture bytes; this does not
        # establish an installable image or replace signed-build verification.
        parts = [p for p in plan["parts"] if not p.get("pack") or p["pack"] in wanted]
        requested_bytes = sum(p["bytes"] for p in parts)
        # All fixtures are smaller than 1 MB; JS's Math.round is
        # half-up for these positive values.
        self.assertLess(requested_bytes, 1_000_000)
        expect(self.page.locator("#sum-size")).to_have_text(
            f"{max(1, (requested_bytes + 500)//1000)} KB to download")
        self.requests.clear()
        compressed = self.download(".img.gz")
        expect(self.page.locator("#status")).to_contain_text("Saved. Next: put it on a card")
        raw = gzip.decompress(compressed)
        self.assertEqual(len(raw), plan["raw"])
        self.assertEqual(raw[:4000], b"base" * 1000)
        # Test the bytes the choice writes and leaves untouched, not
        # only whether the browser saved a file.
        wide = (len(ids) + 7) // 8
        allocation = -1 << len(ids) & (1 << 8 * wide) - 1
        allocation |= sum(1 << i for i, part in enumerate(ids) if part in wanted)
        self.assertEqual(int.from_bytes(raw[4000:4000+wide], "little"), allocation)
        self.assertEqual(raw[4000+wide:4000+wide+len(ids)], bytes(
            0x85 if part in wanted else 0x05 for part in ids))
        text = "bird-choices 1\n" + "".join(
            f"{'' if part in wanted else '-'}{part}\n" for part in sorted(ids))
        text += "".join(f"-{row}\n" for row in hidden)
        start, length = plan["choices"]
        self.assertEqual(raw[start:start+length], text.ljust(length-1).encode() + b"\n")
        start, length = plan["tiles"]
        self.assertEqual(raw[start:start+length], (tiles + "\n").ljust(length-1).encode() + b"\n")
        at = start + length
        for row in plan["parts"]:
            pack = row.get("pack")
            if pack:
                body = (gzip.decompress(self.files["card/" + row["file"]])
                        if pack in wanted else bytes(row["raw"]))
                self.assertEqual(raw[at:at+len(body)], body, pack)
                at += len(body)
        self.assertEqual(at, len(raw))
        self.assertCountEqual(
            [r for r in self.requests if r.startswith("card/")],
            ["card/" + row["file"] for row in parts])

    def assert_choice_tree(self, choices, selected):
        # Compare roles, name prefixes and checked states from the actual
        # ARIA snapshot, not presentation text, layout or heading nesting.
        # Names include dynamic size/description text which may differ.
        snapshot = self.page.locator("#groups").aria_snapshot()
        # A name with a colon comes quoted: - 'checkbox "A: b ..." [checked]'
        rows = [re.sub(r"^- '(.*)'$", r"- \1", line.strip()) for line in snapshot.splitlines()]
        rows = [line for line in rows if re.match(r"- checkbox(?:\s|$)", line)]
        self.assertEqual(len(rows), len(choices), snapshot)
        for choice in choices:
            prefix = '- checkbox "' + choice["name"]
            # Not "ScummVM" for "ScummVM: ..." too.
            matching = [line for line in rows if line.startswith((prefix + " ", prefix + '"'))]
            self.assertEqual(len(matching), 1, snapshot)
            attrs = matching[0].rsplit('"', 1)[-1]
            self.assertEqual("[checked]" in attrs, choice["id"] in selected, snapshot)
        for action in ("Select all", "Clear all"):
            self.assertIn(f'- button "{action}"', [line.strip() for line in snapshot.splitlines()],
                          snapshot)

    def test_public_download_all_still_omits_held_parts(self):
        # Unlike the all-seven fixture, this keeps the real public visibility
        # mask. A made-up published release must not fetch hidden packs.
        ids = self.card(varied=True)
        choices = self.offer["choices"]
        visible = {c["id"] for c in choices if c["id"] not in self.offer["hidden"]}
        wanted = parts_of(c for c in choices if c["id"] in visible)
        self.assertLess(wanted, set(ids))
        self.open()
        self.assertEqual(set(self.page.locator("#groups input").evaluate_all(
            "els => els.map(e => e.value)")), visible)
        visible_choices = [c for c in choices if c["id"] in visible]
        self.clear_choices()
        self.assert_choice_tree(visible_choices, set())
        self.page.locator("#groups").get_by_role("button", name="Select all", exact=True).click()
        self.assertEqual(set(self.page.locator("#groups input:checked").evaluate_all(
            "els => els.map(e => e.value)")), visible)
        self.assert_choice_tree(visible_choices, visible)
        self.assert_choice_download(ids, json.loads(self.files["card/card.json"]), wanted)

    def test_choices_are_operable_by_keyboard_with_accessible_names(self):
        self.choice_fixture()
        choices = self.offer["choices"]
        self.open()
        self.clear_choices()
        group = self.page.locator("#groups")
        group.get_by_role("button", name="Select all", exact=True).focus()
        self.page.keyboard.press("Tab")
        expect(group.get_by_role("button", name="Clear all", exact=True)).to_be_focused()
        selected = set()
        self.assert_choice_tree(choices, selected)
        # Tab moves through real labeled checkboxes in visible order; Space
        # toggles the focused option without losing focus. Role/name and
        # checked queries use the browser's accessibility semantics.
        for choice in choices:
            # Playwright can't carry a slash in a pattern.
            name = re.compile("^" + re.escape(choice["name"]).replace("/", ".") + "(?!:)")
            checkbox = group.get_by_role("checkbox", name=name)
            expect(checkbox).to_have_count(1)
            self.page.keyboard.press("Tab")
            expect(checkbox).to_be_focused()
            self.page.keyboard.press("Space")
            expect(checkbox).to_be_focused()
            expect(group.get_by_role("checkbox", name=name, checked=True)).to_have_count(1)
            selected.add(choice["id"])
            self.assert_choice_tree(choices, selected)
        expect(group.get_by_role("checkbox", checked=True)).to_have_count(len(choices))
        group.get_by_role("button", name="Clear all", exact=True).focus()
        self.page.keyboard.press("Space")
        expect(group.get_by_role("checkbox", checked=True)).to_have_count(0)
        self.assert_choice_tree(choices, set())
        group.get_by_role("button", name="Select all", exact=True).focus()
        self.page.keyboard.press("Enter")
        expect(group.get_by_role("checkbox", checked=True)).to_have_count(len(choices))
        self.assert_choice_tree(choices, {c["id"] for c in choices})
        group.get_by_role("button", name="Clear all", exact=True).focus()
        self.page.keyboard.press("Space")
        expect(group.get_by_role("checkbox", checked=True)).to_have_count(0)
        self.assert_choice_tree(choices, set())
        # Selecting only the dependent by keyboard pulls in its required part;
        # removing the requirement also clears the dependent.
        compat = group.get_by_role("checkbox", name=re.compile("^32-bit ports"))
        portmaster = group.get_by_role("checkbox", name=re.compile("^PortMaster"))
        compat.focus()
        self.page.keyboard.press("Space")
        expect(compat).to_be_checked()
        expect(portmaster).to_be_checked()
        self.assert_choice_tree(choices, {"port-compat", "portmaster"})
        portmaster.focus()
        self.page.keyboard.press("Space")
        expect(compat).not_to_be_checked()
        expect(portmaster).not_to_be_checked()
        self.assert_choice_tree(choices, set())
        self.assertIn('- button "Download"', self.page.locator("#download").aria_snapshot().splitlines())
        # The ready-to-download action must also have an accessible name and
        # be activatable by keyboard in the offline fixture.
        with self.page.expect_download() as event:
            self.page.locator("#download").focus()
            self.page.keyboard.press("Enter")
        self.assertTrue(event.value.suggested_filename.endswith(".img.gz"))

    def test_download_a_card_made_from_choices(self):
        ids = self.card()
        self.open("#p=ultra-minimal")
        self.clear_choices()
        self.option("psp").check()
        for part in ("#lede-preview", "#restore", "#card-note", "#lede-new"):
            expect(self.page.locator(part)).to_be_hidden()
        self.assertNotIn("isn't out", self.page.locator("#release-body").inner_text())
        with self.page.expect_download() as event:
            self.page.locator("#download").click()
        self.assertEqual(event.value.suggested_filename, "birdOS-0.1.0-alpha.1.img.gz")
        compressed = event.value.path().read_bytes()
        image = gzip.decompress(compressed)
        plan = json.loads(self.files["card/card.json"])
        self.assertEqual(len(image), plan["raw"])
        self.assertEqual(image[:4000], b"base" * 1000)
        # libarchive reads every gzip member. The final trailer does not
        # declare the complete image size; Imager's capacity estimate reads it.
        if bsdcat := shutil.which("bsdcat"):
            unpacked = subprocess.run([bsdcat], input=compressed, capture_output=True,
                                      check=True).stdout
            self.assertEqual(unpacked, image)
        else:
            print("skip - libarchive bsdcat is not installed")
        isize = int.from_bytes(compressed[-4:], "little")
        print(f"joined gzip: {len(compressed)} compressed, {len(image)} raw, final ISIZE {isize}")
        expect(self.page.locator("#status")).to_contain_text("Saved. Next: put it on a card")
        expect(self.page.locator("#done")).to_be_visible()
        n = ids.index("ppsspp")
        wide = (len(ids) + 7) // 8
        self.assertEqual(int.from_bytes(image[4000:4000+wide], "little"),  # other files keep their space
                         1 << n | -1 << len(ids) & (1 << 8 * wide) - 1)
        self.assertEqual([b >> 7 for b in image[4000+wide:4000+wide+len(ids)]], [int(i == n) for i in range(len(ids))])
        self.assertEqual(image[4000+wide+len(ids):][:1000], ("bird-choices 1\n" + "".join(f"{'' if p == 'ppsspp' else '-'}{p}\n" for p in sorted(ids)))
                         .ljust(999).encode() + b"\n")
        body = image[5128+wide+len(ids):]
        for i, pack in enumerate(ids):
            self.assertEqual(body[3000*i:3000*(i+1)], (pack.encode()*3000)[:3000] if i == n else bytes(3000))
        fetched = [r for r in self.requests if r.startswith("card/0")]
        self.assertEqual(len(fetched), 3)  # base, the edited part and PSP only
        # A damaged part is refused and nothing is saved. A retry works.
        name = "card/" + next(p["file"] for p in json.loads(self.files["card/card.json"])["parts"] if p.get("pack") == "ppsspp")
        good, self.files[name] = self.files[name], self.files[name][::-1]
        self.page.evaluate("document.getElementById('make').scrollIntoView()")
        self.page.locator("#download").click()
        expect(self.page.locator("#status")).to_contain_text("damaged")
        self.assertEqual(len(self.downloads), 1)
        self.files[name] = good
        with self.page.expect_download():
            self.page.evaluate("document.getElementById('make').scrollIntoView()")
            self.page.locator("#download").click()
        # A dropped connection is tried again before the download gives up.
        self.files[name] = None
        before = self.requests.count(name)
        self.page.evaluate("document.getElementById('make').scrollIntoView()")
        self.page.locator("#download").click()
        expect(self.page.locator("#status")).to_contain_text("Download failed", timeout=8000)
        self.assertEqual(self.requests.count(name) - before, 3)
        expect(self.page.locator("#progress")).to_be_hidden()

    def test_jumps_go_back_and_keep_choices(self):
        self.offer.update(self.public)
        self.open("#p=ultra-minimal&add=psp")
        self.page.locator("#jump").scroll_into_view_if_needed()
        was = self.page.evaluate("scrollY")
        self.page.locator('#jump a[href="#help"]').click()
        expect(self.page.locator("#help-title")).to_be_focused()
        self.page.go_back()
        self.page.wait_for_function("was => Math.abs(scrollY - was) < 5", arg=was)
        self.assertEqual(self.page.evaluate("location.hash"), "#p=ultra-minimal&add=psp")
        # A link over other choices says so and takes it back.
        self.page.goto("about:blank")
        self.open("#p=standard&del=psp")
        expect(self.page.locator("#linked-text")).to_contain_text("replaced")
        self.page.reload()
        self.page.locator("#bring-back").click()
        expect(self.option("psp")).to_be_checked()
        expect(self.option("books")).not_to_be_checked()

    def test_a_link_pasted_into_an_open_page_is_read(self):
        self.offer.update(self.public)
        self.open()
        self.page.evaluate("location.hash = '#p=ultra-minimal&add=psp'")
        expect(self.option("psp")).to_be_checked()
        expect(self.option("books")).not_to_be_checked()
        # Untouched Standard was here: nothing of this browser's to bring back.
        expect(self.page.locator("#bring-back")).to_be_hidden()
        self.page.evaluate("location.hash = '#p=standard&del=psp'")
        expect(self.option("books")).to_be_checked()
        expect(self.page.locator("#linked-text")).to_contain_text("replaced")
        self.page.locator("#bring-back").click()
        expect(self.option("books")).not_to_be_checked()

    def test_a_link_for_standard_says_so(self):
        self.offer.update(self.public)
        self.open("#p=ultra-minimal")
        self.page.evaluate("location.hash = '#p=standard'")
        expect(self.option("books")).to_be_checked()
        expect(self.page.locator("#linked-text")).to_contain_text("Standard")
        expect(self.page.locator("#linked-text")).to_contain_text("replaced")
        self.page.locator("#bring-back").click()
        expect(self.option("books")).not_to_be_checked()

    def test_back_from_the_folder_list(self):
        self.offer.update(self.public, download={"release": "v1", "version": "0.1.0-alpha.1", "mb": 289})
        self.open()
        self.page.evaluate("document.getElementById('q-move').open = true")
        link = self.page.locator('#q-move a[href="#folders"]')
        link.scroll_into_view_if_needed()
        before = link.bounding_box()["y"]
        link.click()
        expect(self.page.locator("#folders")).to_have_attribute("open", "")
        self.page.go_back()
        expect(self.page.locator("#folders")).not_to_have_attribute("open", "")
        self.page.wait_for_function(
            "y => Math.abs(document.querySelector('#q-move a[href=\"#folders\"]').getBoundingClientRect().y - y) < 3", arg=before)

    def test_reload_keeps_what_was_open(self):
        self.offer.update(self.public)
        self.open()
        self.page.evaluate("document.getElementById('menu-layout').open = true")
        self.page.reload()
        expect(self.page.locator("#menu-layout")).to_have_attribute("open", "")

    def test_find_and_undo(self):
        self.offer.update(self.public)
        self.open()
        find, found = self.page.locator("#find"), self.page.locator("#found li")
        find.fill("snes")
        expect(found.first).to_contain_text("Optional part")
        for typed, name in (("n64", "Nintendo 64"), ("megadrive", "Mega Drive"), ("neo-geo", "Neo Geo"), ("Mega CD", "Sega CD"),
                            ("sms", "Master System"), ("gg", "Game Gear"), ("ngp", "Neo Geo Pocket"), ("pce", "PC Engine"),
                            ("pico8", "PICO-8"), ("pokemon", "Pok\u00e9mon Mini"), ("nes", "NES / Famicom")):
            find.fill(typed)
            expect(found.first).to_contain_text(name)
        find.fill("genesis")
        expect(found.first).to_contain_text("Mega Drive")
        find.fill("zzz")
        expect(found).to_contain_text("Nothing called")
        find.fill("gba")
        expect(found.first).to_contain_text("Game Boy Advance")
        find.fill("bluetooth")
        expect(found.first).to_contain_text("not yet tried")
        find.fill("psp")
        found.first.get_by_role("button", name="Show").click()
        self.option("psp").uncheck()
        expect(self.page.locator("#sum-detail")).to_contain_text("without PSP")
        picked = self.page.locator("#picked li")
        expect(picked).to_have_count(1)
        picked.get_by_role("button", name="Put back").click()
        expect(self.option("psp")).to_be_checked()
        expect(picked).to_have_count(0)
        self.unfold("menu-layout")
        self.page.locator("#tiles select").nth(0).select_option("read")
        self.option("psp").uncheck()
        self.page.locator("#start-over").click()
        expect(picked).to_have_count(0)
        expect(self.option("psp")).to_be_checked()
        self.page.locator("#status").get_by_role("button", name="Undo").click()
        expect(picked).to_have_count(2)
        expect(self.option("psp")).not_to_be_checked()
        # A link says what it brought, and search can add and remove.
        link = self.page.evaluate("location.hash")
        self.page.goto("about:blank")
        self.open(link)
        expect(self.page.locator("#linked")).to_contain_text("without PSP")
        self.page.locator('[data-preset="ultra-minimal"]').click()
        self.page.locator("#status").get_by_role("button", name="Undo").click()
        expect(self.option("books")).to_be_checked()
        expect(self.option("psp")).not_to_be_checked()
        find.fill("psp")
        found.first.get_by_role("button", name="Add PSP").click()
        expect(self.option("psp")).to_be_checked()

    def test_languages_reach_the_card(self):
        ids = self.card()
        plan = json.loads(self.files["card/card.json"])
        at = plan["raw"]
        room = b" " * 15 + b"\n"
        self.files["card/room"] = room
        plan["parts"].append(dict(file="room", bytes=16, sha256=hashlib.sha256(room).hexdigest(), raw=16, at=at))
        plan.update(raw=at + 16, language=[at, 16], languages={})
        for n, code in enumerate(("es", "pt")):
            body = gzip.compress(code.encode() * 100, mtime=0)
            self.files["card/" + code] = body
            plan["parts"].append(dict(file=code, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), raw=200,
                                      pack="lang:" + code))
            plan["languages"][code] = dict(bytes=200, entries=[4000 + (len(ids) + 7) // 8 + len(ids) + n], bits=[4000, 0, 0])
            plan["raw"] += 200
        data = json.dumps(plan).encode()
        self.files["card/card.json"] = data
        self.offer["download"]["sha256"] = hashlib.sha256(data).hexdigest()
        self.page.add_init_script('Object.defineProperty(navigator, "languages", {get: () => ["pt-BR", "en"]})')
        self.open()
        self.unfold("tongues")
        # The browser's language is offered, not chosen.
        expect(self.page.locator("#lang-list input:checked")).to_have_count(1)
        self.page.locator("#lang-hint-add").click()
        expect(self.page.locator("#start-in")).to_have_value("pt")
        expect(self.page.locator("#lang-hint")).to_be_hidden()
        self.page.locator('#lang-list input[value="es"]').check()
        expect(self.page.locator("#start-in")).to_have_value("pt")
        self.page.locator("#start-in").select_option("es")
        self.assertIn("&lang=es,pt&start=es", self.page.url)
        self.page.locator('#lang-list input[value="pt"]').uncheck()
        self.requests.clear()
        out = gzip.decompress(self.download(".img.gz"))
        self.assertIn("card/es", self.requests)
        self.assertNotIn("card/pt", self.requests)
        self.assertEqual(out[at:at + 16], b"es" + b" " * 13 + b"\n")
        self.assertEqual(out[at + 16:], b"es" * 100 + bytes(200))

    def test_no_download_when_the_build_list_is_wrong(self):
        self.card()
        self.files["card/card.json"] += b" "
        self.open()
        expect(self.page.locator("#download")).to_be_disabled()
        expect(self.page.locator("#status")).to_contain_text("isn't available right now")


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.testsRun and result.skipped:
        print("SKIP: " + result.skipped[0][1])
        sys.exit(77)
    sys.exit(0 if result.wasSuccessful() else 1)
